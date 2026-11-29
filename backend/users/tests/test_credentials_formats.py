"""
Tests: الدخول والتسجيل يقبلان الصيغة الحالية والصيغة القديمة (base64) معاً،
حتى يعمل الـ APK أياً كانت الواجهة التي بُني منها.
"""
import base64
import json

from django.test import TestCase
from rest_framework.test import APIClient

from users.api.credentials import normalize_credentials


def b64(identifier, password):
    return base64.b64encode(json.dumps({'identifier': identifier, 'password': password}).encode()).decode()


class TestNormalize(TestCase):

    def test_plain_unchanged(self):
        self.assertEqual(normalize_credentials({'identifier': 'a@b.com', 'password': 'x'}),
                         {'identifier': 'a@b.com', 'password': 'x'})

    def test_base64_decoded_and_other_fields_kept(self):
        out = normalize_credentials({'name': 'Leen', 'credentials': b64('a@b.com', 'secret1')})
        self.assertEqual(out, {'name': 'Leen', 'identifier': 'a@b.com', 'password': 'secret1'})

    def test_invalid_base64_ignored(self):
        self.assertEqual(normalize_credentials({'credentials': '%%%not-base64'}), {})


class TestBothFormatsOverHTTP(TestCase):

    def setUp(self):
        self.client = APIClient()

    def test_register_and_login_old_format(self):
        r = self.client.post('/api/users/register/',
                             {'name': 'Old', 'credentials': b64('old@x.com', 'secret123')}, format='json')
        self.assertEqual(r.status_code, 201, r.data)
        self.assertIn('last_name', r.data)

        r = self.client.post('/api/auth/login/', {'credentials': b64('old@x.com', 'secret123')}, format='json')
        self.assertEqual(r.status_code, 200, r.data)
        self.assertIn('access', r.data)
        self.assertIn('refresh', r.data)
        user = r.data['user']
        for key in ('id', 'username', 'email', 'first_name', 'last_name', 'role'):   # القديمة
            self.assertIn(key, user)
        for key in ('name', 'phone'):                                                # الحالية
            self.assertIn(key, user)

    def test_register_and_login_current_format(self):
        r = self.client.post('/api/users/register/',
                             {'name': 'New', 'identifier': '0991112223', 'password': 'secret123'}, format='json')
        self.assertEqual(r.status_code, 201, r.data)
        r = self.client.post('/api/auth/login/', {'identifier': '0991112223', 'password': 'secret123'}, format='json')
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data['user']['phone'], '0991112223')

    def test_mixed_formats_same_account(self):
        """حساب أُنشئ بالصيغة الحالية يدخل بالقديمة، والعكس."""
        self.client.post('/api/users/register/',
                         {'name': 'M', 'identifier': 'm@x.com', 'password': 'secret123'}, format='json')
        r = self.client.post('/api/auth/login/', {'credentials': b64('m@x.com', 'secret123')}, format='json')
        self.assertEqual(r.status_code, 200)

    def test_old_format_wrong_password_rejected(self):
        self.client.post('/api/users/register/',
                         {'name': 'W', 'credentials': b64('w@x.com', 'secret123')}, format='json')
        r = self.client.post('/api/auth/login/', {'credentials': b64('w@x.com', 'WRONG999')}, format='json')
        self.assertEqual(r.status_code, 400)
        self.assertNotIn('access', r.data)

    def test_garbage_credentials_rejected(self):
        r = self.client.post('/api/auth/login/', {'credentials': 'garbage!!'}, format='json')
        self.assertEqual(r.status_code, 400)

    def test_token_works_for_audio_api(self):
        self.client.post('/api/users/register/',
                         {'name': 'T', 'credentials': b64('t@x.com', 'secret123')}, format='json')
        token = self.client.post('/api/auth/login/',
                                 {'credentials': b64('t@x.com', 'secret123')}, format='json').data['access']
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {token}')
        r = self.client.post('/api/audio/sessions/', {'ear': 'R', 'session_type': 'air'}, format='json')
        self.assertEqual(r.status_code, 201)
        self.assertIsNotNone(r.data['next_tone'])
