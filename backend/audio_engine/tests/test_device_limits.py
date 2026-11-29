"""
Tests: الخوارزميات لا تطلب أعلى مما يستطيع المولّد إخراجه، ومن لا يسمع عند أعلى مستوى
يُسجَّل "لا استجابة" (لا رقم مختلق مثل 120).
"""
import pytest
from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from audio_engine.domain.session_manager import SessionManager
from audio_engine.domain.strategies.hughson_westlake import HughsonWestlakeStrategy
from audio_engine.domain.tone_generator import generate_tone
from audio_engine.models import HearingResult
from audio_engine.services import active_sessions
from audio_engine.services.tone_service import device_limits

LIMITS = device_limits()
ALGOS = ['hughson_westlake', 'gaussian_process']


def _run_frequency(algo, freq, truth, session_type='air'):
    """مريض يسمع الصوت الذي يُعزف فعلاً (بعد حد المولّد)، لا الرقم المطلوب."""
    m = SessionManager(1, 'R', session_type, algo, has_hearing_loss=session_type == 'bone',
                       device_limits=LIMITS)
    m.restart_frequency(freq)
    m.pending = [freq]
    requested = []
    while not m.is_complete:
        t = m.next_tone
        requested.append(t['db'])
        played = generate_tone(freq, t['db'], 0.05, 'R')['db_hl']
        r = m.record_response(played >= truth)
    return r, requested


class TestDeviceLimits:

    @pytest.mark.parametrize('algo', ALGOS)
    @pytest.mark.parametrize('freq', [250, 1000, 8000])
    def test_never_requests_above_device(self, algo, freq):
        _, requested = _run_frequency(algo, freq, truth=200)
        assert max(requested) <= LIMITS[freq]

    @pytest.mark.parametrize('algo', ALGOS)
    def test_bone_limit_is_lowest_of_protocol_and_device(self, algo):
        m = SessionManager(1, 'R', 'bone', algo, True, device_limits=LIMITS)
        for f in m.frequencies:
            expected = min(HughsonWestlakeStrategy.BONE_MAX_DB_PER_FREQ[f], int(LIMITS[f]))
            assert m.algorithms[f].strategy.max_db == expected

    def test_without_limits_behaviour_unchanged(self):
        m = SessionManager(1, 'R', 'air', 'hughson_westlake')
        assert m.algorithms[1000].strategy.max_db == 120


class TestNoResponse:

    @pytest.mark.parametrize('algo', ALGOS)
    def test_unheard_is_no_response_not_120(self, algo):
        r, requested = _run_frequency(algo, 1000, truth=95)   # الجهاز يصل 87 فقط
        assert r['no_response'] is True
        assert r['threshold'] == int(LIMITS[1000])
        assert r['threshold'] != 120

    def test_hw_stops_quickly_at_limit(self):
        _, requested = _run_frequency('hughson_westlake', 1000, truth=95)
        assert len(requested) <= 15

    @pytest.mark.parametrize('algo', ALGOS)
    def test_threshold_just_below_limit_is_measured(self, algo):
        r, _ = _run_frequency(algo, 1000, truth=82)
        assert r['no_response'] is False
        assert abs(r['threshold'] - 82) <= 3   # GPC كان يعطي 81.6 لعتبة 85 بسبب بيانات ملوثة

    def test_heard_at_limit_is_real_threshold(self):
        limit = int(LIMITS[1000])
        r, _ = _run_frequency('hughson_westlake', 1000, truth=limit)
        assert r['threshold'] == limit and r['no_response'] is False


class TestNoResponseAPI(TestCase):

    def setUp(self):
        active_sessions.clear()
        user = get_user_model().objects.create_user(username='nr', password='testpass123')
        self.client = APIClient()
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {RefreshToken.for_user(user).access_token}')

    def _session(self, strategy):
        s = self.client.post('/api/audio/sessions/', {
            'ear': 'R', 'session_type': 'air', 'strategy_type': strategy}, format='json').data
        # 8000 Hz: الجهاز يصل 81 dB والعتبة الحقيقية 95 → لا استجابة
        truth = {250: 20, 500: 30, 1000: 40, 2000: 50, 4000: 60, 8000: 95}
        tone, last = s['next_tone'], None
        while tone:
            self.assertLessEqual(tone['db'], LIMITS[tone['frequency']])
            played = generate_tone(tone['frequency'], tone['db'], 0.05, 'R')['db_hl']
            last = self.client.post(f"/api/audio/sessions/{s['id']}/respond/",
                                    {'heard': played >= truth[tone['frequency']]}, format='json').data
            tone = last['next_tone']
        return s['id'], last

    def test_no_response_reported_everywhere(self):
        for strategy in ('traditional', 'gpc'):
            sid, last = self._session(strategy)
            cls = last['air_classification']
            self.assertEqual(cls['no_response_frequencies'], [8000])
            self.assertFalse(cls['pta_is_lower_bound'])   # 8000 ليس من ترددات PTA
            self.assertIn('note_ar', cls)
            self.assertNotEqual(cls['thresholds'][8000], 120)

            self.assertTrue(HearingResult.objects.get(session_id=sid, frequency=8000).no_response)
            points = self.client.get(f'/api/audio/sessions/{sid}/audiogram/').data['points']
            self.assertEqual([p['frequency'] for p in points if p['no_response']], [8000])
            session = self.client.get(f'/api/audio/sessions/{sid}/').data
            self.assertTrue(next(r for r in session['results'] if r['frequency'] == 8000)['no_response'])

        history = self.client.get('/api/audio/my-history/').data
        self.assertTrue(all(h['no_response'] == [8000] for h in history if h['session_type'] == 'air'))

    def test_retest_clears_no_response(self):
        sid, _ = self._session('traditional')
        self.client.post(f'/api/audio/sessions/{sid}/retest/', {'frequency': 8000}, format='json')
        self.assertFalse(HearingResult.objects.get(session_id=sid, frequency=8000).no_response)
