import pytest
from rest_framework.test import APIClient


def _logged_in_client():
    anon = APIClient()
    anon.post('/api/users/register/', {'name': 'Sam', 'identifier': 'sam@example.com', 'password': 'secret1'}, format='json')
    token = anon.post('/api/auth/login/', {'identifier': 'sam@example.com', 'password': 'secret1'}, format='json').data['access']
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f'Bearer {token}')
    return client


@pytest.mark.django_db
def test_patient_cannot_promote_self_to_audiologist():
    client = _logged_in_client()
    resp = client.put('/api/users/me/', {'role': 'audiologist', 'first_name': 'Sam B'}, format='json')
    assert resp.status_code == 200
    assert resp.data['first_name'] == 'Sam B'      # الحقول المسموحة تتحدث
    assert resp.data['role'] == 'patient'          # role يُتجاهل
    assert client.get('/api/users/me/').data['role'] == 'patient'


@pytest.mark.django_db
def test_promoted_attempt_does_not_unlock_other_users_history():
    client = _logged_in_client()
    client.put('/api/users/me/', {'role': 'audiologist'}, format='json')
    assert client.get('/api/audio/users/999/history/').status_code == 403
