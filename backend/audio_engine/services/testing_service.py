from django.db import transaction

from common.exceptions import BadRequestError

from ..domain.classification import classify_hearing, classify_loss_type
from ..domain.constants import (
    BONE_FOLLOWUP_PTA_THRESHOLD,
    BONE_RESULT_FREQUENCIES,
    INITIAL_CURRENT_DB,
)
from ..repositories import EventRepository, HearingResultRepository, SessionRepository
from ._lookup import get_patient_session_or_404
from .active_sessions import ActiveSessionRegistry, active_sessions


class AdaptiveTestService:
    """
    تشغيل الفحص التكيفي (Hughson-Westlake / GPC): استقبال إجابة المريض،
    حفظ العتبة عند اكتمال التردد، وإغلاق الجلسة مع تصنيفها وإنشاء الجلسة
    العظمية اللاحقة أو تحديد نوع الفقدان عند الحاجة.
    """

    def __init__(self, sessions: SessionRepository | None = None,
                 results: HearingResultRepository | None = None,
                 registry: ActiveSessionRegistry | None = None,
                 events: EventRepository | None = None):
        self.sessions = sessions or SessionRepository()
        self.results = results or HearingResultRepository()
        self.registry = registry or active_sessions
        self.events = events or EventRepository()

    def record_response(self, patient, session_id: int, heard) -> dict:
        if heard is None:
            raise BadRequestError('heard مطلوب')

        session = get_patient_session_or_404(self.sessions, patient, session_id)
        if session.status == 'completed':
            raise BadRequestError('الجلسة مكتملة بالفعل')

        events, manager = self._sync(session)
        tone = manager.next_tone
        if tone is None:
            raise BadRequestError('لا توجد نغمة متبقية في هذه الجلسة')

        with transaction.atomic():
            # الحدث يُحفظ أولاً: هو المرجع الذي تُبنى منه الحالة في أي عملية
            event = self.events.add(session, len(events) + 1, 'response',
                                    tone['frequency'], tone['db'], bool(heard))
            if event is None:
                self.registry.discard(session.id)
                raise BadRequestError('وصلت إجابة أخرى لنفس الجلسة في نفس اللحظة — أعد المحاولة')

            result = manager.apply_event('response', tone['frequency'], tone['db'], bool(heard))
            if result.get('is_complete'):
                self.results.save_threshold(session_id, result['frequency'], result['threshold'],
                                            no_response=result.get('no_response', False))
            if result.get('session_complete'):
                self._finish_session(session, result)

        self.registry.mark_applied(session.id, manager, events + [event])
        if result.get('session_complete'):
            self.registry.discard(session.id)
        return result

    def current_tone(self, patient, session_id: int) -> dict | None:
        """النغمة التي يجب عزفها الآن في جلسة جارية، أو None إن كانت مكتملة."""
        session = get_patient_session_or_404(self.sessions, patient, session_id)
        if session.status != 'active':
            return None
        return self._sync(session)[1].next_tone

    def retest_frequency(self, patient, session_id: int, frequency) -> dict:
        """
        إعادة فحص تردد واحد (أثناء الجلسة أو بعد انتهائها): تمسح نتيجته،
        وتعيد فتح الجلسة إن كانت مكتملة، وتجعله التردد الجاري.
        """
        try:
            frequency = int(frequency)
        except (TypeError, ValueError):
            raise BadRequestError('frequency مطلوب')

        session = get_patient_session_or_404(self.sessions, patient, session_id)
        events, manager = self._sync(session)
        if frequency not in manager.frequencies:
            raise BadRequestError('هذا التردد ليس ضمن ترددات الجلسة')

        with transaction.atomic():
            event = self.events.add(session, len(events) + 1, 'retest', frequency)
            if event is None:
                self.registry.discard(session.id)
                raise BadRequestError('وصل طلب آخر لنفس الجلسة في نفس اللحظة — أعد المحاولة')
            self.results.clear_threshold(session.id, frequency)
            if session.status != 'active':
                self.sessions.mark_active(session)
            manager.apply_event('retest', frequency)

        self.registry.mark_applied(session.id, manager, events + [event])
        return {'session_id': session.id, 'next_tone': manager.next_tone}

    def session_events(self, patient, session_id: int) -> list[dict]:
        """مسار الفحص كاملاً: كل نغمة وإجابتها، وكل إعادة فحص — للمراجعة والتقرير."""
        session = get_patient_session_or_404(self.sessions, patient, session_id)
        return [
            {'sequence': e.sequence, 'kind': e.kind, 'frequency': e.frequency,
             'db_hl': e.db_hl, 'heard': e.heard, 'created_at': e.created_at.isoformat()}
            for e in self.events.for_session(session)
        ]

    # ── internals ────────────────────────────────────────────────

    def _sync(self, session):
        """(الأحداث المحفوظة، حالة الجلسة بعد تطبيقها)."""
        events = self.events.for_session(session)
        manager = self.registry.sync(
            session, events,
            self.results.completed_thresholds(session),
            self.results.no_response_frequencies(session),
        )
        return events, manager

    def _finish_session(self, session, result: dict) -> None:
        self.sessions.mark_completed(session)

        # تصنيف هذه الجلسة (هوائية أو عظمية)
        classification = classify_hearing(
            self.results.completed_thresholds(session),
            self.results.no_response_frequencies(session),
        )
        pta = classification.get('pta')

        # الاسم الصحيح لكل نوع جلسة:
        #   classification       → تصنيف هذه الجلسة دائماً (يُنصح باستعماله)
        #   bone_classification  → في الجلسة العظمية فقط
        #   air_classification   → قديم: بقي للتوافق مع الواجهة الحالية، ويحمل تصنيف
        #                          هذه الجلسة حتى لو كانت عظمية (لذلك كان مضللاً)
        result['classification'] = classification
        result['air_classification'] = classification
        if session.session_type == 'bone':
            result['bone_classification'] = classification

        if (session.session_type == 'air' and pta is not None
                and pta > BONE_FOLLOWUP_PTA_THRESHOLD):
            # بعد إعادة فحص تردد تُغلق الجلسة مرة ثانية — لا ننشئ جلسة عظمية مكررة
            bone_session = self.sessions.bone_followup_for(session)
            if bone_session is None:
                bone_session = self.sessions.create(
                    patient=session.patient,
                    audiologist=session.audiologist,
                    ear=session.ear,
                    session_type='bone',
                    strategy_type=session.strategy_type,
                    has_hearing_loss=True,
                )
                self.results.bulk_create_for_session(
                    bone_session, BONE_RESULT_FREQUENCIES, INITIAL_CURRENT_DB
                )
            result['requires_bone'] = True
            result['bone_session_id'] = bone_session.id
        else:
            result['requires_bone'] = False

        if session.session_type == 'bone':
            air_session = self.sessions.latest_completed_air(session.patient, session.ear)
            if air_session:
                result['loss_type'] = classify_loss_type(
                    air_thresholds=self.results.completed_thresholds(air_session),
                    bone_thresholds=self.results.completed_thresholds(session),
                    air_no_response=self.results.no_response_frequencies(air_session),
                    bone_no_response=self.results.no_response_frequencies(session),
                )
