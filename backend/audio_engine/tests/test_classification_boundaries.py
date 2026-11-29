"""
Tests: تصنيف درجة السمع بلا فجوات — كل معدل PTA (بما فيه الكسور) له فئة واحدة،
والجداول الثلاثة في الكود تعطي نفس الفئة دائماً.
"""
import numpy as np
import pytest

from audio_engine.domain.audiogram_renderer import _get_hearing_zone, render_combined
from audio_engine.domain.classification import classify_hearing, hearing_level
from audio_engine.domain.tone_generator import classify_hearing_loss

# الاسم في tone_generator ← الاسم في classification
LEGACY_NAMES = {
    'normal': 'Normal', 'mild': 'Mild', 'moderate': 'Moderate',
    'moderately_severe': 'Moderately Severe', 'severe': 'Severe', 'profound': 'Profound',
}


@pytest.mark.parametrize('pta,expected', [
    (-15, 'Normal'), (-10, 'Normal'), (0, 'Normal'), (25, 'Normal'),
    (25.1, 'Mild'), (25.5, 'Mild'), (40, 'Mild'),
    (40.5, 'Moderate'), (55, 'Moderate'),
    (55.4, 'Moderately Severe'), (70, 'Moderately Severe'),
    (70.2, 'Severe'), (90, 'Severe'),
    (90.5, 'Profound'), (120, 'Profound'), (130, 'Profound'),
])
def test_boundaries(pta, expected):
    assert hearing_level(pta)[0] == expected
    assert _get_hearing_zone(pta)['label'] == expected
    assert LEGACY_NAMES[classify_hearing_loss(pta)] == expected


def test_no_gaps_and_all_tables_agree_over_whole_range():
    for pta in np.round(np.arange(-15, 125.01, 0.1), 1):
        eng, ar = hearing_level(pta)
        assert eng != 'Unknown' and ar != 'غير معروف', pta
        assert _get_hearing_zone(pta)['label'] == eng, pta
        assert _get_hearing_zone(pta)['label_ar'] == ar, pta
        assert LEGACY_NAMES[classify_hearing_loss(pta)] == eng, pta


def test_fractional_pta_from_real_thresholds():
    """الحالات التي كانت تعطي "غير معروف" قبل الإصلاح."""
    for t, expected in [
        ({500: 25, 1000: 26, 2000: 25, 4000: 26}, 'Mild'),          # PTA 25.5
        ({500: 40, 1000: 41, 2000: 40, 4000: 41}, 'Moderate'),      # PTA 40.5
        ({500: 55, 1000: 55.4, 2000: 55, 4000: 56}, 'Moderately Severe'),  # PTA 55.4
    ]:
        assert classify_hearing(t)['classification'] == expected


def test_zero_pta_has_zone_in_combined_audiogram():
    """PTA = 0 (سمع ممتاز) كان يُعامل كأنه غير موجود فلا تظهر منطقة السمع."""
    zero = {500: 0, 1000: 0, 2000: 0, 4000: 0}
    data = render_combined(zero, zero, 'R')
    assert data['air_conduction']['hearing_zone']['label'] == 'Normal'
    assert data['bone_conduction']['hearing_zone']['label'] == 'Normal'
