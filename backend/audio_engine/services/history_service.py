from common.exceptions import PermissionDeniedError

from ..domain.classification import classify_hearing
from ..repositories import HearingResultRepository, SessionRepository

ROLE_AUDIOLOGIST = 'audiologist'


class HistoryService:
    """سجل الفحوصات: للمريض نفسه، أو لأخصائي السمع على مرضاه."""

    def __init__(self, sessions: SessionRepository | None = None,
                 results: HearingResultRepository | None = None):
        self.sessions = sessions or SessionRepository()
        self.results = results or HearingResultRepository()

    def my_history(self, patient) -> list[dict]:
        """ملخص الجلسات المكتملة للمريض الحالي (الشكل الذي تقرؤه الواجهة)."""
        data = []
        for s in self.sessions.list_completed_for_patient(patient.id):
            thresholds = self.results.completed_thresholds(s)
            no_response = self.results.no_response_frequencies(s)
            classification = classify_hearing(thresholds, no_response) if thresholds else {}
            data.append({
                'id':                s.id,
                'date':              s.created_at.isoformat(),
                'ear':               'left' if s.ear == 'L' else 'right',
                'session_type':      s.session_type,
                'results':           thresholds,
                'no_response':       sorted(no_response),
                'avg_threshold':     classification.get('pta'),
                'hearing_level':     classification.get('classification'),
                'classification_ar': classification.get('classification_ar'),
            })
        return data

    def patient_sessions(self, requester, user_id: int | None = None):
        """الجلسات المكتملة لمريض؛ لا يراها غير صاحبها إلا أخصائي السمع."""
        target_id = user_id if user_id else requester.id
        if target_id != requester.id and requester.role != ROLE_AUDIOLOGIST:
            raise PermissionDeniedError()
        return self.sessions.list_completed_for_patient(target_id)
