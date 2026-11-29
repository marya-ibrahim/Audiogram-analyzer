"""
Tests: مولّد النغمات — دقة المستويات، تصحيح التردد، القناة، النقاء، والـ API.
القياس يتم على ملف WAV الناتج فعلاً (بعد القراءة)، لا على الحسابات الداخلية.
"""
import base64
import io

import numpy as np
import pytest
from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken
from scipy.io import wavfile

from audio_engine.domain.tone_generator import (
    DEFAULT_RETSPL,
    RAMP_SECONDS,
    SAMPLE_RATE,
    generate_tone,
    max_db_hl,
)

FREQS = [250, 500, 1000, 2000, 4000, 8000]


def _read(wav: bytes) -> np.ndarray:
    sr, x = wavfile.read(io.BytesIO(wav))
    assert sr == SAMPLE_RATE
    return x.astype(np.float64)


def _level_db(x: np.ndarray) -> float:
    """مستوى RMS (dB) للجزء الثابت من النغمة (بعد الصعود وقبل الهبوط)."""
    ramp = int(RAMP_SECONDS * SAMPLE_RATE)
    core = x[ramp:-ramp]
    return 20 * np.log10(np.sqrt(np.mean(core ** 2)))


class TestLevels:

    @pytest.mark.parametrize('freq', FREQS)
    def test_every_step_is_exact_across_whole_range(self, freq):
        """كل 5 dB على الشاشة = 5 dB في الملف، من -10 حتى أقصى مستوى ممكن."""
        top = int(max_db_hl(freq)) // 5 * 5
        levels = list(range(-10, top + 1, 5))
        measured = [_level_db(_read(generate_tone(freq, db, 0.5, 'R')['wav'])[:, 1]) for db in levels]
        steps = np.diff(measured)
        assert np.allclose(steps, 5.0, atol=0.01), steps

    def test_low_levels_are_not_silent(self):
        for db in (-10, 0, 5):
            x = _read(generate_tone(1000, db, 0.5, 'R')['wav'])[:, 1]
            assert np.abs(x).max() > 0

    def test_low_level_is_a_pure_tone(self):
        """عند -10 dB HL يجب أن تبقى نغمة نقية (كانت سابقاً صمتاً أو موجة مربعة)."""
        x = _read(generate_tone(1000, -10, 1.0, 'R')['wav'])[:, 1]
        spectrum = np.abs(np.fft.rfft(x * np.hanning(len(x))))
        freqs = np.fft.rfftfreq(len(x), 1 / SAMPLE_RATE)
        peak = freqs[np.argmax(spectrum)]
        assert abs(peak - 1000) < 2
        main = spectrum[np.abs(freqs - 1000) < 20].sum()
        rest = spectrum[np.abs(freqs - 1000) >= 20].sum()
        assert rest / main < 0.01

    def test_frequency_correction(self):
        """نفس dB HL يحتاج طاقة أكبر عند 250 Hz منه عند 1000 Hz (بفرق جدول RETSPL)."""
        l250 = _level_db(_read(generate_tone(250, 40, 0.5, 'R')['wav'])[:, 1])
        l1000 = _level_db(_read(generate_tone(1000, 40, 0.5, 'R')['wav'])[:, 1])
        assert l250 - l1000 == pytest.approx(DEFAULT_RETSPL[250] - DEFAULT_RETSPL[1000], abs=0.01)

    def test_high_levels_are_distinguishable_until_limit(self):
        limit = max_db_hl(1000)
        a = _level_db(_read(generate_tone(1000, limit - 10, 0.5, 'R')['wav'])[:, 1])
        b = _level_db(_read(generate_tone(1000, limit, 0.5, 'R')['wav'])[:, 1])
        assert b - a == pytest.approx(10, abs=0.01)


class TestLimitsAndChannels:

    def test_clipped_when_above_device_limit(self):
        t = generate_tone(1000, 120, 0.5, 'R')
        assert t['clipped'] is True
        assert t['db_hl'] == t['max_db_hl'] == max_db_hl(1000)
        x = _read(t['wav'])
        assert np.abs(x).max() <= 1.0

    def test_not_clipped_within_limit(self):
        t = generate_tone(1000, 40, 0.5, 'R')
        assert t['clipped'] is False and t['db_hl'] == 40

    @pytest.mark.parametrize('ear,on,off', [('L', 0, 1), ('R', 1, 0)])
    def test_sound_only_in_requested_ear(self, ear, on, off):
        x = _read(generate_tone(1000, 40, 0.5, ear)['wav'])
        assert x.shape[1] == 2
        assert np.abs(x[:, on]).max() > 0
        assert np.abs(x[:, off]).max() == 0

    def test_ramp_avoids_click(self):
        x = _read(generate_tone(1000, 60, 0.5, 'R')['wav'])[:, 1]
        assert abs(x[0]) < 1e-6 and abs(x[-1]) < 1e-3

    def test_custom_calibration(self):
        t = generate_tone(1000, 40, 0.5, 'R', full_scale_spl=100.0)
        assert t['max_db_hl'] == 100.0 - DEFAULT_RETSPL[1000]


class TestToneAPI(TestCase):

    def setUp(self):
        user = get_user_model().objects.create_user(username='tone', password='testpass123')
        self.client = APIClient()
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {RefreshToken.for_user(user).access_token}')

    def test_generate_tone_response(self):
        r = self.client.post('/api/audio/generate-tone/',
                             {'frequency': 1000, 'db_hl': 0, 'ear': 'L'}, format='json')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data['channels'], 2)
        self.assertFalse(r.data['clipped'])
        x = _read(base64.b64decode(r.data['audio']))
        self.assertGreater(np.abs(x[:, 0]).max(), 0)   # يسار: صوت (كان صمتاً عند 0 dB)
        self.assertEqual(np.abs(x[:, 1]).max(), 0)     # يمين: صمت

    def test_generate_tone_reports_clipping(self):
        r = self.client.post('/api/audio/generate-tone/',
                             {'frequency': 1000, 'db_hl': 110, 'ear': 'R'}, format='json')
        self.assertTrue(r.data['clipped'])
        self.assertEqual(r.data['requested_db_hl'], 110)
        self.assertLess(r.data['db_hl'], 110)
