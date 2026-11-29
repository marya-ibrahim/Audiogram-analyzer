from common.exceptions import NotFoundError

SESSION_NOT_FOUND = 'الجلسة غير موجودة'


def get_patient_session_or_404(sessions, patient, session_id):
    """يجلب جلسة تخص المريض أو يرفع NotFoundError (يُستعمل في أكثر من خدمة)."""
    session = sessions.get_for_patient(session_id, patient)
    if session is None:
        raise NotFoundError(SESSION_NOT_FOUND)
    return session
