from common.exceptions import BadRequestError

from ..domain.classification import classify_hearing
from ..repositories import HearingResultRepository, SessionRepository
from ._lookup import get_patient_session_or_404


class ClassificationService:
    """تصنيف درجة فقدان السمع لجلسة."""

    def __init__(self, sessions: SessionRepository | None = None,
                 results: HearingResultRepository | None = None):
        self.sessions = sessions or SessionRepository()
        self.results = results or HearingResultRepository()

    def classify_session(self, patient, session_id: int) -> dict:
        """تصنيف جلسة المريض؛ يرفع خطأ إن لم توجد نتائج مكتملة."""
        session = get_patient_session_or_404(self.sessions, patient, session_id)
        thresholds = self.results.completed_thresholds(session)
        if not thresholds:
            raise BadRequestError('لا توجد نتائج مكتملة بعد')
        return classify_hearing(thresholds, self.results.no_response_frequencies(session))

    def summarize(self, session) -> dict | None:
        """تصنيف مختصر للجلسة (None إن لم توجد نتائج) — يُستعمل في الـ serializer."""
        thresholds = self.results.completed_thresholds(session)
        if not thresholds:
            return None
        return classify_hearing(thresholds, self.results.no_response_frequencies(session))
