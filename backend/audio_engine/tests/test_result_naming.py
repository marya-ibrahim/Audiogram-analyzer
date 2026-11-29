"""
Tests: أسماء حقول التصنيف عند انتهاء الجلسة.
  classification       → تصنيف هذه الجلسة دائماً
  bone_classification  → في الجلسة العظمية فقط
  air_classification   → اسم قديم بقي للتوافق (نفس محتوى classification)
"""
from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from audio_engine.services import active_sessions

AIR = {250: 40, 500: 45, 1000: 50, 2000: 55, 4000: 60, 8000: 65}
BONE = {250: 15, 500: 20, 1000: 20, 2000: 25, 4000: 30}   # توصيلي: العظمي شبه طبيعي


class TestResultNaming(TestCase):

    def setUp(self):
        active_sessions.clear()
        user = get_user_model().objects.create_user(username='names', password='testpass123')
        self.client = APIClient()
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {RefreshToken.for_user(user).access_token}')

    def _run(self, session_id, tone, truth):
        last = None
        while tone:
            last = self.client.post(f'/api/audio/sessions/{session_id}/respond/',
                                    {'heard': tone['db'] >= truth[tone['frequency']]}, format='json').data
            tone = last['next_tone']
        return last

    def test_air_and_bone_naming(self):
        s = self.client.post('/api/audio/sessions/', {
            'ear': 'R', 'session_type': 'air', 'strategy_type': 'traditional'}, format='json').data
        air = self._run(s['id'], s['next_tone'], AIR)

        self.assertEqual(air['session_type'], 'air')
        self.assertEqual(air['classification'], air['air_classification'])   # الاسم القديم يعمل
        self.assertNotIn('bone_classification', air)
        self.assertEqual(air['classification']['thresholds'][1000], 50)

        bone_s = self.client.get(f"/api/audio/sessions/{air['bone_session_id']}/").data
        bone = self._run(bone_s['id'], bone_s['next_tone'], BONE)

        self.assertEqual(bone['session_type'], 'bone')
        self.assertEqual(bone['bone_classification'], bone['classification'])
        self.assertEqual(bone['air_classification'], bone['classification'])  # توافق مع الواجهة الحالية
        # المحتوى عتبات العظمي فعلاً (لا الهوائي)
        self.assertEqual(bone['bone_classification']['thresholds'][1000], 20)
        self.assertNotIn(8000, bone['bone_classification']['thresholds'])
        self.assertEqual(bone['loss_type']['loss_type'], 'Conductive')
