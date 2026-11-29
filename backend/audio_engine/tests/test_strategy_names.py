"""
The app creates GPC sessions with strategy_type='gaussian_process' (and History shows the
GPC badge from that value). The backend must run GPC for it, not Hughson-Westlake.
"""
import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

from audio_engine.domain.constants import is_gpc_strategy
from audio_engine.services import active_sessions

User = get_user_model()


@pytest.mark.parametrize('name,expected', [
    ('gpc', True), ('gaussian_process', True), ('GPC', True),
    ('hughson_westlake', False), ('traditional', False), ('', False), (None, False),
])
def test_is_gpc_strategy(name, expected):
    assert is_gpc_strategy(name) is expected


def _algorithm_used(strategy_type):
    active_sessions.clear()
    user = User.objects.create_user(username=f'u-{strategy_type}', password='pass12345')
    client = APIClient()
    client.force_authenticate(user)
    session = client.post('/api/audio/sessions/', {
        'ear': 'R', 'session_type': 'air', 'strategy_type': strategy_type,
    }, format='json').data
    result = client.post(f"/api/audio/sessions/{session['id']}/respond/", {'heard': True}, format='json').data
    return result['algorithm']


@pytest.mark.django_db
@pytest.mark.parametrize('strategy_type,expected', [
    ('gaussian_process', 'gaussian_process'),   # what the app sends
    ('gpc', 'gaussian_process'),
    ('hughson_westlake', 'hughson_westlake'),   # what the app sends for Traditional
    ('traditional', 'hughson_westlake'),
])
def test_app_strategy_names_select_the_right_algorithm(strategy_type, expected):
    assert _algorithm_used(strategy_type) == expected


@pytest.mark.django_db
def test_stored_strategy_type_is_kept_for_history_badge():
    user = User.objects.create_user(username='badge', password='pass12345')
    client = APIClient()
    client.force_authenticate(user)
    session = client.post('/api/audio/sessions/', {
        'ear': 'L', 'session_type': 'air', 'strategy_type': 'gaussian_process',
    }, format='json').data
    assert session['strategy_type'] == 'gaussian_process'
