from common.exceptions import BadRequestError

from ..domain.classification import classify_hearing
from ..domain.constants import (
    AIR_RESULT_FREQUENCIES,
    BONE_RESULT_FREQUENCIES,
    INITIAL_CURRENT_DB,
)
from ..repositories import HearingResultRepository, SessionRepository
from ._lookup import get_patient_session_or_404
from .active_sessions import ActiveSessionRegistry, active_sessions


class SessionService:
    """إدارة جلسات الفحص: إنشاء، عرض، إدخال عتبات يدوياً، حفظ نتائج جاهزة."""

    def __init__(self, sessions: SessionRepository | None = None,
                 results: HearingResultRepository | None = None,
                 registry: ActiveSessionRegistry | None = None):
        self.sessions = sessions or SessionRepository()
        self.results = results or HearingResultRepository()
        self.registry = registry or active_sessions

    def create_session(self, patient, data: dict):
        """ينشئ جلسة (بيانات مُتحقَّق منها) مع صفوف النتائج الفارغة لكل تردد."""
        session = self.sessions.create(patient=patient, **data)
        frequencies = (
            AIR_RESULT_FREQUENCIES if session.session_type == 'air'
            else BONE_RESULT_FREQUENCIES
        )
        self.results.bulk_create_for_session(session, frequencies, INITIAL_CURRENT_DB)
        return session

    def get_session(self, patient, session_id: int):
        return get_patient_session_or_404(self.sessions, patient, session_id)

    def delete_session(self, patient, session_id: int) -> None:
        """Deletes one of the patient's own sessions (404 if it is not theirs)."""
        session = get_patient_session_or_404(self.sessions, patient, session_id)
        self.sessions.delete(session)
        self.registry.discard(session_id)

    def submit_threshold(self, patient, session_id: int, frequency, threshold_db) -> None:
        """إدخال عتبة يدوياً؛ وتُغلق الجلسة عند اكتمال كل الترددات."""
        if frequency is None or threshold_db is None:
            raise BadRequestError('frequency و threshold_db مطلوبان')

        session = get_patient_session_or_404(self.sessions, patient, session_id)
        self.results.save_manual_threshold(session, frequency, threshold_db)

        total, done = self.results.progress(session)
        if total > 0 and done >= total:
            self.sessions.mark_completed(session)

    def save_manual_results(self, patient, ear, session_type, thresholds) -> dict:
        """ينشئ جلسة مكتملة من عتبات جاهزة ويعيد التصنيف مع رقم الجلسة."""
        if not ear or not thresholds:
            raise BadRequestError('ear و thresholds مطلوبان')

        ear_code = 'L' if ear == 'left' else 'R'
        session = self.sessions.create(
            patient=patient,
            ear=ear_code,
            session_type=session_type,
            status='completed',
            strategy_type='traditional',
        )
        for freq, threshold in thresholds.items():
            self.results.create_completed(session, int(freq), float(threshold))

        classification = classify_hearing({int(k): v for k, v in thresholds.items()})
        return {'session_id': session.id, **classification}
