import base64

from django.conf import settings

from ..domain.constants import AUDIOGRAM_FREQUENCIES
from ..domain.tone_generator import (
    DEFAULT_FULL_SCALE_SPL,
    DEFAULT_RETSPL,
    generate_tone,
    max_db_hl,
)


def _calibration() -> tuple[dict, float]:
    """المعايرة من settings.AUDIO_CALIBRATION (القيم الافتراضية إن لم تُحدَّد)."""
    cal = getattr(settings, 'AUDIO_CALIBRATION', {}) or {}
    retspl = {**DEFAULT_RETSPL, **{int(k): float(v) for k, v in (cal.get('RETSPL') or {}).items()}}
    full_scale = float(cal.get('FULL_SCALE_SPL', DEFAULT_FULL_SCALE_SPL))
    return retspl, full_scale


def device_limits() -> dict[int, float]:
    """أعلى dB HL يستطيع المولّد إخراجه لكل تردد — بنفس معايرة generate-tone."""
    retspl, full_scale = _calibration()
    return {f: max_db_hl(f, retspl, full_scale) for f in AUDIOGRAM_FREQUENCIES}


class ToneService:
    """توليد نغمة نقية (WAV) بتردد ومستوى سمع محددين، في قناة الأذن المطلوبة."""

    def generate(self, frequency, db_hl, duration, ear) -> dict:
        retspl, full_scale = _calibration()
        tone = generate_tone(
            frequency=int(frequency), db_hl=db_hl, duration=duration, ear=ear,
            retspl=retspl, full_scale_spl=full_scale,
        )
        return {
            'audio':      base64.b64encode(tone['wav']).decode('utf-8'),
            'format':     'wav',
            'encoding':   'float32',
            'channels':   2,
            'frequency':  frequency,
            'db_hl':      tone['db_hl'],         # المستوى الذي أُخرج فعلاً
            'requested_db_hl': db_hl,
            'max_db_hl':  tone['max_db_hl'],     # أعلى مستوى ممكن عند هذا التردد
            'clipped':    tone['clipped'],       # المطلوب أعلى من قدرة الجهاز
            'ear':        ear,
        }
