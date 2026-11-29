"""
Tests: next_tone (النغمة التي يجب عزفها) + إعادة فحص تردد + استئناف الجلسة.
الواجهة تعتمد على next_tone وحده: تعزفه، ترسل الإجابة، تأخذ next_tone الجديد.
"""
from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from audio_engine.domain.session_manager import SessionManager
from audio_engine.models import HearingResult, TestSession
from audio_engine.services import active_sessions

User = get_user_model()

AIR_TRUTH = {250: 20, 500: 35, 1000: 45, 2000: 55, 4000: 65, 8000: 70}
BONE_TRUTH = {250: 15, 500: 30, 1000: 40, 2000: 50, 4000: 60}


# ── Domain ─────────────────────────────────────────────────────────

class TestSessionManagerNextTone:

    def test_first_tone(self):
        hw = SessionManager(1, 'R', 'air', 'hughson_westlake')
        assert hw.next_tone == {'frequency': 1000, 'db': 30.0}
        gpc = SessionManager(1, 'R', 'air', 'gaussian_process')
        assert gpc.next_tone == {'frequency': 1000, 'db': 40.0}

    def test_bone_first_tone_respects_device_limit(self):
        m = SessionManager(1, 'R', 'bone', 'gaussian_process', has_hearing_loss=True)
        m.restart_frequency(250)  # حد الهزاز عند 250Hz = 45 dB
        assert m.next_tone['db'] <= 45

    def test_next_tone_is_exactly_what_is_scored(self):
        """كل إجابة تُحتسب على مستوى next_tone الذي سبقها — هذا جوهر الإصلاح."""
        for algo in ('hughson_westlake', 'gaussian_process'):
            m = SessionManager(1, 'R', 'air', algo)
            tone = m.next_tone
            while tone is not None:
                algo_obj = m.algorithms[tone['frequency']]
                assert algo_obj.current_db == tone['db']
                r = m.record_response(tone['db'] >= AIR_TRUTH[tone['frequency']])
                assert algo_obj.responses[-1][0] == tone['db']
                tone = r['next_tone']
            assert m.is_complete

    def test_restart_frequency_during_session(self):
        m = SessionManager(1, 'R', 'air', 'hughson_westlake')
        m.record_response(True)
        m.restart_frequency(1000)
        assert m.next_tone == {'frequency': 1000, 'db': 30.0}
        assert m.algorithms[1000].responses == []

    def test_restart_completed_frequency_then_continue(self):
        m = SessionManager(1, 'R', 'air', 'hughson_westlake')
        while not m.is_complete:
            t = m.next_tone
            m.record_response(t['db'] >= AIR_TRUTH[t['frequency']])
        m.restart_frequency(2000)
        assert not m.is_complete and m.current_frequency == 2000
        while not m.is_complete:
            t = m.next_tone
            m.record_response(t['db'] >= AIR_TRUTH[t['frequency']])
        assert set(m.get_all_thresholds()) == set(AIR_TRUTH)

    def test_load_completed_resumes(self):
        m = SessionManager(1, 'R', 'air', 'gaussian_process')
        m.load_completed({1000: 45.0, 2000: 55.0})
        assert m.current_frequency == 4000
        assert m.next_tone['db'] == 60.0  # أقرب تردد مكتمل (2000) + 5


# ── API ────────────────────────────────────────────────────────────

class TestNextToneAPI(TestCase):

    def setUp(self):
        active_sessions.clear()
        self.client = APIClient()
        self.user = User.objects.create_user(username='nt', password='testpass123')
        token = str(RefreshToken.for_user(self.user).access_token)
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {token}')

    def _create(self, strategy='traditional', session_type='air'):
        r = self.client.post('/api/audio/sessions/', {
            'ear': 'R', 'session_type': session_type, 'strategy_type': strategy,
            'has_hearing_loss': session_type == 'bone',
        })
        self.assertEqual(r.status_code, 201)
        return r.data

    def _run(self, session_id, tone, truth):
        """نفس حلقة الواجهة: اعزف next_tone ← أرسل الإجابة ← خذ next_tone الجديد."""
        last = None
        for _ in range(400):
            if tone is None:
                return last
            r = self.client.post(f'/api/audio/sessions/{session_id}/respond/',
                                 {'heard': tone['db'] >= truth[tone['frequency']]}, format='json')
            self.assertEqual(r.status_code, 200, r.data)
            last, tone = r.data, r.data['next_tone']
        self.fail('الجلسة لم تنتهِ')

    def test_create_returns_next_tone(self):
        data = self._create()
        self.assertEqual(data['next_tone'], {'frequency': 1000, 'db': 30.0})

    def test_full_flow_both_algorithms(self):
        for strategy in ('traditional', 'gpc'):
            s = self._create(strategy)
            last = self._run(s['id'], s['next_tone'], AIR_TRUTH)
            self.assertTrue(last['session_complete'])
            self.assertIsNone(last['next_tone'])
            got = last['air_classification']['thresholds']
            for f, t in AIR_TRUTH.items():
                self.assertLessEqual(abs(got[f] - t), 5)
            self.assertTrue(last['requires_bone'])

            bone = self.client.get(f"/api/audio/sessions/{last['bone_session_id']}/").data
            last_b = self._run(bone['id'], bone['next_tone'], BONE_TRUTH)
            self.assertIn('loss_type', last_b)

    def test_get_session_resumes_after_restart(self):
        s = self._create('gpc')
        tone = s['next_tone']
        while tone['frequency'] == 1000:
            r = self.client.post(f"/api/audio/sessions/{s['id']}/respond/",
                                 {'heard': tone['db'] >= 45}, format='json')
            tone = r.data['next_tone']
        active_sessions.discard(s['id'])  # يحاكي إعادة تشغيل الخادم
        resumed = self.client.get(f"/api/audio/sessions/{s['id']}/").data
        self.assertEqual(resumed['next_tone']['frequency'], 2000)

    def test_retest_after_completion(self):
        s = self._create()
        last = self._run(s['id'], s['next_tone'], AIR_TRUTH)
        bone_id = last['bone_session_id']

        r = self.client.post(f"/api/audio/sessions/{s['id']}/retest/", {'frequency': 2000}, format='json')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data['next_tone']['frequency'], 2000)
        self.assertEqual(TestSession.objects.get(id=s['id']).status, 'active')
        self.assertFalse(HearingResult.objects.get(session_id=s['id'], frequency=2000).is_completed)

        last2 = self._run(s['id'], r.data['next_tone'], AIR_TRUTH)
        self.assertTrue(last2['session_complete'])
        self.assertEqual(last2['bone_session_id'], bone_id)  # لا جلسة عظمية مكررة
        self.assertEqual(TestSession.objects.filter(session_type='bone').count(), 1)

    def test_retest_invalid_frequency(self):
        s = self._create(session_type='bone')
        r = self.client.post(f"/api/audio/sessions/{s['id']}/retest/", {'frequency': 8000}, format='json')
        self.assertEqual(r.status_code, 400)

    def test_retest_other_users_session(self):
        s = self._create()
        other = User.objects.create_user(username='other', password='testpass123')
        c = APIClient()
        c.credentials(HTTP_AUTHORIZATION=f'Bearer {RefreshToken.for_user(other).access_token}')
        r = c.post(f"/api/audio/sessions/{s['id']}/retest/", {'frequency': 1000}, format='json')
        self.assertEqual(r.status_code, 404)
