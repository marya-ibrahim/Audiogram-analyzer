"""
اختبارات طبقة الخدمات بدون قاعدة بيانات: مستودعات وهمية تُحقن في الخدمات.
"""
from types import SimpleNamespace

import pytest

from audio_engine.services import (
    AdaptiveTestService,
    ClassificationService,
    HistoryService,
    SessionService,
)
from common.exceptions import BadRequestError, NotFoundError, PermissionDeniedError


class FakeSessions:
    def __init__(self, session=None, completed=None):
        self.session = session
        self.completed = completed or []
        self.marked = []

    def get_for_patient(self, session_id, patient):
        return self.session

    def mark_completed(self, session):
        self.marked.append(session)

    def list_completed_for_patient(self, patient_id):
        self.listed_for = patient_id
        return self.completed


class FakeResults:
    def __init__(self, thresholds=None, progress=(0, 0)):
        self.thresholds = thresholds or {}
        self._progress = progress
        self.saved = []

    def completed_thresholds(self, session):
        return self.thresholds

    def no_response_frequencies(self, session):
        return set()

    def progress(self, session):
        return self._progress

    def save_manual_threshold(self, session, frequency, threshold_db):
        self.saved.append((frequency, threshold_db))


PATIENT = SimpleNamespace(id=1, role='patient')
AUDIOLOGIST = SimpleNamespace(id=2, role='audiologist')


# ── HistoryService ──────────────────────────────────────────────

def test_history_own_sessions_allowed():
    sessions = FakeSessions()
    HistoryService(sessions, FakeResults()).patient_sessions(PATIENT)
    assert sessions.listed_for == 1


def test_history_other_patient_denied_for_patient():
    with pytest.raises(PermissionDeniedError):
        HistoryService(FakeSessions(), FakeResults()).patient_sessions(PATIENT, user_id=99)


def test_history_other_patient_allowed_for_audiologist():
    sessions = FakeSessions()
    HistoryService(sessions, FakeResults()).patient_sessions(AUDIOLOGIST, user_id=99)
    assert sessions.listed_for == 99


# ── ClassificationService ───────────────────────────────────────

def test_classify_missing_session_raises_not_found():
    with pytest.raises(NotFoundError):
        ClassificationService(FakeSessions(session=None), FakeResults()).classify_session(PATIENT, 5)


def test_classify_without_results_raises_bad_request():
    svc = ClassificationService(FakeSessions(session=object()), FakeResults({}))
    with pytest.raises(BadRequestError):
        svc.classify_session(PATIENT, 5)


def test_classify_uses_completed_thresholds():
    svc = ClassificationService(
        FakeSessions(session=object()),
        FakeResults({500: 30, 1000: 35, 2000: 30, 4000: 35}),
    )
    assert svc.classify_session(PATIENT, 5)['classification'] == 'Mild'


def test_summarize_returns_none_without_results():
    assert ClassificationService(FakeSessions(), FakeResults({})).summarize(object()) is None


# ── SessionService.submit_threshold ─────────────────────────────

def test_submit_threshold_requires_both_values():
    with pytest.raises(BadRequestError):
        SessionService(FakeSessions(), FakeResults()).submit_threshold(PATIENT, 1, None, 40)


def test_submit_threshold_completes_session_when_all_frequencies_done():
    session = object()
    sessions = FakeSessions(session=session)
    results = FakeResults(progress=(6, 6))
    SessionService(sessions, results).submit_threshold(PATIENT, 1, 1000, 40)
    assert results.saved == [(1000, 40)]
    assert sessions.marked == [session]


def test_submit_threshold_keeps_session_open_when_incomplete():
    sessions = FakeSessions(session=object())
    SessionService(sessions, FakeResults(progress=(6, 2))).submit_threshold(PATIENT, 1, 1000, 40)
    assert sessions.marked == []


# ── AdaptiveTestService guards ──────────────────────────────────

def test_record_response_requires_heard():
    with pytest.raises(BadRequestError):
        AdaptiveTestService(FakeSessions(), FakeResults()).record_response(PATIENT, 1, None)


def test_record_response_rejects_completed_session():
    session = SimpleNamespace(status='completed')
    with pytest.raises(BadRequestError):
        AdaptiveTestService(FakeSessions(session=session), FakeResults()).record_response(PATIENT, 1, True)
