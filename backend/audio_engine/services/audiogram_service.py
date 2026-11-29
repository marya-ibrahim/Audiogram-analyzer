from common.exceptions import BadRequestError, NotFoundError

from ..domain.audiogram_renderer import render_audiogram, render_combined
from ..repositories import HearingResultRepository, SessionRepository
from ._lookup import get_patient_session_or_404


class AudiogramService:
    """تجهيز بيانات رسم الأوديوغرام (هوائي، أو هوائي+عظمي معاً)."""

    def __init__(self, sessions: SessionRepository | None = None,
                 results: HearingResultRepository | None = None):
        self.sessions = sessions or SessionRepository()
        self.results = results or HearingResultRepository()

    def render_session(self, patient, session_id: int) -> dict:
        session = get_patient_session_or_404(self.sessions, patient, session_id)
        thresholds = self.results.completed_thresholds(session)
        if not thresholds:
            raise BadRequestError('لا توجد نتائج مكتملة بعد')
        return render_audiogram(thresholds, session.ear,
                                self.results.no_response_frequencies(session))

    def render_combined_for_bone_session(self, patient, bone_session_id: int) -> dict:
        bone_session = self.sessions.get_bone_for_patient(bone_session_id, patient)
        if bone_session is None:
            raise NotFoundError('جلسة عظمية غير موجودة')

        air_session = self.sessions.latest_completed_air(patient, bone_session.ear)
        if air_session is None:
            raise NotFoundError('لا توجد جلسة هوائية مكتملة لهذه الأذن')

        bone_thresholds = self.results.completed_thresholds(bone_session)
        if not bone_thresholds:
            raise BadRequestError('الجلسة العظمية لم تكتمل بعد')

        return render_combined(
            self.results.completed_thresholds(air_session),
            bone_thresholds,
            bone_session.ear,
            air_no_response=self.results.no_response_frequencies(air_session),
            bone_no_response=self.results.no_response_frequencies(bone_session),
        )
