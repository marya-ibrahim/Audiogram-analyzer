"""
Tests: GPCCore / GPCStrategy / SessionManager مع خوارزمية GPC.
لا تحتاج قاعدة بيانات.
"""
import random

import pytest

from audio_engine.domain.session_manager import SessionManager
from audio_engine.domain.strategies.factory import StrategyFactory
from audio_engine.domain.strategies.gpc_engine.core import MAX_TRIALS, GPCCore
from audio_engine.domain.strategies.hughson_westlake import HughsonWestlakeStrategy


def _run_core(core: GPCCore, true_threshold: float, start: float = 40.0):
    """يحاكي مريضاً مثالياً عبر نفس تسلسل الاستدعاء في SessionManager."""
    responses, level = [], start
    for _ in range(50):
        heard = level >= true_threshold
        responses.append((level, heard))
        threshold = core.is_threshold_reached(responses)
        if threshold is not None:
            return threshold, len(responses)
        level = core.calculate_next_db(level, heard)
    raise AssertionError('GPC لم يتوقف')


class TestGPCCore:

    @pytest.mark.parametrize('truth', [-5, 7, 22, 38, 55, 73, 95])
    def test_accurate_for_ideal_patient(self, truth):
        threshold, _ = _run_core(GPCCore(), truth)
        assert abs(threshold - truth) <= 3

    def test_stops_within_max_trials(self):
        _, n = _run_core(GPCCore(), 50)
        assert n <= MAX_TRIALS

    def test_uses_latest_response_for_stopping(self):
        """قرار التوقف يجب أن يرى الإجابة الأخيرة (كانت متأخرة إجابة كاملة سابقاً)."""
        core = GPCCore()
        responses = [(40, True), (30, False), (35, True), (32, False), (34, True), (33, False)]
        for i in range(1, len(responses) + 1):
            core.is_threshold_reached(responses[:i])
        assert len(core._obs) == len(responses)

    def test_heard_at_minimum_returns_minimum(self):
        threshold, _ = _run_core(GPCCore(min_db=-10), -40)
        assert threshold == -10

    def test_never_heard_returns_maximum(self):
        threshold, _ = _run_core(GPCCore(max_db=45), 200, start=30)
        assert threshold == 45

    def test_next_level_stays_in_limits(self):
        core = GPCCore(min_db=-10, max_db=45)
        assert core.calculate_next_db(45, False) <= 45
        core = GPCCore(min_db=-10, max_db=45)
        assert core.calculate_next_db(-10, True) >= -10

    def test_robust_to_noisy_responses(self):
        rng = random.Random(3)
        errors = []
        for _ in range(30):
            truth = rng.uniform(0, 80)
            core, responses, level = GPCCore(), [], 40.0
            while True:
                heard = level >= truth if rng.random() > 0.05 else not (level >= truth)
                responses.append((level, heard))
                t = core.is_threshold_reached(responses)
                if t is not None:
                    break
                level = core.calculate_next_db(level, heard)
            errors.append(abs(t - truth))
        assert sum(errors) / len(errors) < 5


class TestGPCInSession:

    def _run(self, session_type, truth):
        m = SessionManager(1, 'R', session_type=session_type, algorithm='gaussian_process',
                           has_hearing_loss=(session_type == 'bone'))
        while not m.is_complete:
            f = m.current_frequency
            m.record_response(m.algorithms[f].current_db >= truth[f])
        return m.get_all_thresholds()

    def test_full_air_session(self):
        truth = {250: 15, 500: 20, 1000: 30, 2000: 45, 4000: 60, 8000: 70}
        result = self._run('air', truth)
        for f, t in truth.items():
            assert abs(result[f] - t) <= 3

    def test_bone_respects_device_limits(self):
        for f, limit in HughsonWestlakeStrategy.BONE_MAX_DB_PER_FREQ.items():
            if f == 8000:
                continue
            strategy = StrategyFactory.get_strategy('bone', 'gaussian_process', f, True)
            assert strategy.max_db == limit

    def test_full_bone_session(self):
        truth = {250: 20, 500: 25, 1000: 35, 2000: 45, 4000: 55}
        result = self._run('bone', truth)
        for f, t in truth.items():
            assert abs(result[f] - t) <= 3

    def test_next_frequency_starts_near_previous_threshold(self):
        m = SessionManager(1, 'R', session_type='air', algorithm='gaussian_process')
        first = m.current_frequency
        while m.current_frequency == first:
            m.record_response(m.algorithms[first].current_db >= 50)
        nxt = m.algorithms[m.current_frequency]
        assert 50 <= nxt.current_db <= 60
