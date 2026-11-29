"""
Tests: سجل الأحداث (TestEvent) هو المرجع — الحالة المبنية منه مطابقة تماماً للحالة الحية،
فتعمل الجلسة صحيحة مع عدة عمليات (gunicorn workers) وبعد إعادة تشغيل الخادم.
"""
import random
from types import SimpleNamespace

import pytest
from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from audio_engine.domain.session_manager import SessionManager
from audio_engine.models import TestEvent, TestSession
from audio_engine.repositories import EventRepository
from audio_engine.services import AdaptiveTestService, active_sessions
from audio_engine.services.active_sessions import ActiveSessionRegistry
from audio_engine.services.tone_service import device_limits

TRUTH = {250: 20, 500: 35, 1000: 45, 2000: 55, 4000: 65, 8000: 90}
LIMITS = device_limits()


# ── Domain: إعادة البناء من السجل = الحالة الحية ──────────────────────

def _new(algo):
    return SessionManager(1, 'R', 'air', algo, device_limits=LIMITS)


@pytest.mark.parametrize('algo', ['hughson_westlake', 'gaussian_process'])
@pytest.mark.parametrize('seed', range(5))
def test_replay_equals_live_with_random_retests(algo, seed):
    rng = random.Random(seed)
    live, log = _new(algo), []
    for step in range(400):
        if live.is_complete:
            if len([e for e in log if e[0] == 'retest']) >= 3:
                break
        if rng.random() < 0.03 or live.is_complete:          # إعادة فحص عشوائية (أثناء الجلسة أو بعدها)
            f = rng.choice(live.frequencies)
            log.append(('retest', f, None, None))
            live.apply_event('retest', f)
            continue
        t = live.next_tone
        heard = t['db'] >= TRUTH[t['frequency']] if rng.random() > 0.05 else rng.random() < 0.5
        log.append(('response', t['frequency'], t['db'], heard))
        live.apply_event('response', t['frequency'], t['db'], heard)

        rebuilt = _new(algo)
        for ev in log:
            rebuilt.apply_event(*ev)
        assert rebuilt.next_tone == live.next_tone
        assert rebuilt.get_all_thresholds() == live.get_all_thresholds()
        assert rebuilt.get_no_response() == live.get_no_response()


# ── API: كل طلب في "عملية" مختلفة ──────────────────────────────────────

class TestMultiWorker(TestCase):

    def setUp(self):
        active_sessions.clear()
        self.user = get_user_model().objects.create_user(username='mw', password='testpass123')
        self.client = APIClient()
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {RefreshToken.for_user(self.user).access_token}')

    def _run(self, strategy, fresh_process_each_request):
        s = self.client.post('/api/audio/sessions/', {
            'ear': 'R', 'session_type': 'air', 'strategy_type': strategy}, format='json').data
        tone, last, n = s['next_tone'], None, 0
        while tone:
            if fresh_process_each_request:
                active_sessions.clear()        # الطلب يصل لعملية لم ترَ الجلسة من قبل
            last = self.client.post(f"/api/audio/sessions/{s['id']}/respond/",
                                    {'heard': tone['db'] >= TRUTH[tone['frequency']]}, format='json').data
            tone, n = last['next_tone'], n + 1
        return s['id'], last, n

    def test_same_result_with_or_without_memory(self):
        for strategy in ('traditional', 'gpc'):
            _, cached, n1 = self._run(strategy, fresh_process_each_request=False)
            _, fresh, n2 = self._run(strategy, fresh_process_each_request=True)
            self.assertEqual(cached['air_classification']['thresholds'],
                             fresh['air_classification']['thresholds'])
            self.assertEqual(n1, n2)
            self.assertEqual(fresh['air_classification']['no_response_frequencies'], [8000])

    def test_two_workers_alternating(self):
        """عمليتان بذاكرتين منفصلتين تتناوبان على الطلبات — كما في gunicorn."""
        workers = [AdaptiveTestService(registry=ActiveSessionRegistry()) for _ in range(2)]
        s = self.client.post('/api/audio/sessions/', {
            'ear': 'R', 'session_type': 'air', 'strategy_type': 'gpc'}, format='json').data
        tone, i = workers[0].current_tone(self.user, s['id']), 0
        while tone:
            r = workers[i % 2].record_response(self.user, s['id'], tone['db'] >= TRUTH[tone['frequency']])
            tone, i = r['next_tone'], i + 1
        got = r['air_classification']['thresholds']
        for f in (250, 500, 1000, 2000, 4000):
            self.assertLessEqual(abs(got[f] - TRUTH[f]), 5)

    def test_restart_mid_frequency_resumes_same_tone(self):
        s = self.client.post('/api/audio/sessions/', {
            'ear': 'R', 'session_type': 'air', 'strategy_type': 'traditional'}, format='json').data
        tone = s['next_tone']
        for _ in range(3):
            tone = self.client.post(f"/api/audio/sessions/{s['id']}/respond/",
                                    {'heard': tone['db'] >= 45}, format='json').data['next_tone']
        active_sessions.clear()                 # إعادة تشغيل الخادم
        resumed = self.client.get(f"/api/audio/sessions/{s['id']}/").data['next_tone']
        self.assertEqual(resumed, tone)         # نفس النغمة بالضبط، لا بداية التردد

    def test_retest_survives_restart(self):
        sid, _, _ = self._run('traditional', False)
        r = self.client.post(f'/api/audio/sessions/{sid}/retest/', {'frequency': 2000}, format='json').data
        active_sessions.clear()
        self.assertEqual(self.client.get(f'/api/audio/sessions/{sid}/').data['next_tone'], r['next_tone'])

    def test_events_endpoint(self):
        sid, _, n = self._run('traditional', False)
        events = self.client.get(f'/api/audio/sessions/{sid}/events/').data
        self.assertEqual(len(events), n)
        self.assertEqual([e['sequence'] for e in events], list(range(1, n + 1)))
        self.assertTrue(all(e['kind'] == 'response' and e['db_hl'] is not None for e in events))

        other = get_user_model().objects.create_user(username='other', password='testpass123')
        c = APIClient()
        c.credentials(HTTP_AUTHORIZATION=f'Bearer {RefreshToken.for_user(other).access_token}')
        self.assertEqual(c.get(f'/api/audio/sessions/{sid}/events/').status_code, 404)

    def test_duplicate_sequence_is_rejected_not_crash(self):
        session = TestSession.objects.create(patient=self.user, ear='R')
        repo = EventRepository()
        self.assertIsNotNone(repo.add(session, 1, 'response', 1000, 30, True))
        self.assertIsNone(repo.add(session, 1, 'response', 1000, 20, False))
        self.assertEqual(TestEvent.objects.filter(session=session).count(), 1)
