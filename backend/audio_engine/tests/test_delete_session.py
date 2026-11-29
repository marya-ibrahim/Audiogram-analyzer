"""
DELETE /api/audio/sessions/{id}/ — the app deletes a session from the history screen.
"""
import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

from audio_engine.models import HearingResult, TestEvent, TestSession
from audio_engine.services import active_sessions

User = get_user_model()


def _client(user):
    client = APIClient()
    client.force_authenticate(user)
    return client


def _create_session(client):
    resp = client.post('/api/audio/sessions/', {
        'ear': 'R', 'session_type': 'air', 'strategy_type': 'traditional',
    })
    assert resp.status_code == 201
    return resp.data['id']


@pytest.mark.django_db
def test_owner_can_delete_session_with_results_and_events():
    user = User.objects.create_user(username='owner', password='pass12345')
    client = _client(user)
    session_id = _create_session(client)
    client.post(f'/api/audio/sessions/{session_id}/respond/', {'heard': True})

    resp = client.delete(f'/api/audio/sessions/{session_id}/')

    assert resp.status_code == 204
    assert not TestSession.objects.filter(id=session_id).exists()
    assert not HearingResult.objects.filter(session_id=session_id).exists()
    assert not TestEvent.objects.filter(session_id=session_id).exists()
    assert session_id not in active_sessions._cache


@pytest.mark.django_db
def test_cannot_delete_another_users_session():
    owner = User.objects.create_user(username='owner', password='pass12345')
    other = User.objects.create_user(username='other', password='pass12345')
    session_id = _create_session(_client(owner))

    resp = _client(other).delete(f'/api/audio/sessions/{session_id}/')

    assert resp.status_code == 404
    assert TestSession.objects.filter(id=session_id).exists()


@pytest.mark.django_db
def test_delete_missing_session_returns_404():
    user = User.objects.create_user(username='owner', password='pass12345')
    assert _client(user).delete('/api/audio/sessions/99999/').status_code == 404


@pytest.mark.django_db
def test_delete_requires_login():
    assert APIClient().delete('/api/audio/sessions/1/').status_code == 401
