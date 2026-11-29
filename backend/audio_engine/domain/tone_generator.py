import numpy as np
from scipy.io import wavfile
import io

from .constants import AUDIOGRAM_FREQUENCIES  # noqa: F401  (re-exported for backward compatibility)


# Hearing loss classification thresholds (dB HL)
HEARING_LOSS_LEVELS = {
    "normal": (None, 25),
    "mild": (26, 40),
    "moderate": (41, 55),
    "moderately_severe": (56, 70),
    "severe": (71, 90),
    "profound": (91, None),
}

SAMPLE_RATE = 44100  # Hz

# ── المعايرة ─────────────────────────────────────────────────────
# العلاقة بين مستوى السمع (dB HL) وقوة الإشارة في الملف (dBFS):
#
#     dBFS = dB_HL + RETSPL[f] − FULL_SCALE_SPL
#
# • RETSPL[f]: مستوى ضغط الصوت (dB SPL) الذي يطابق 0 dB HL عند التردد f.
#   الأذن أقل حساسية عند الترددات المنخفضة والعالية، فتحتاج طاقة أكبر لنفس dB HL.
# • FULL_SCALE_SPL: مستوى الصوت الذي تُخرجه السماعة عند أقصى إشارة (1.0) بمستوى صوت
#   ثابت للجهاز. يعتمد على السماعة والجهاز ويجب قياسه — انظر AUDIO_CALIBRATION في settings.
#
# القيم الافتراضية مطابقة لجدول CAL المستعمل حالياً في الواجهة، حتى يكون الصوت متطابقاً
# أينما وُلِّد. هي قيم تقريبية لسماعة رأس عامة وليست معايرة لجهاز محدد.
DEFAULT_RETSPL = {250: 26.5, 500: 14.0, 1000: 7.0, 2000: 9.0, 4000: 9.5, 8000: 13.0}
DEFAULT_FULL_SCALE_SPL = 94.0

# مدة الصعود/الهبوط التدريجي لبداية النغمة ونهايتها: بدونها تُسمع "طقة"
# تحتوي ترددات أخرى غير التردد المطلوب
RAMP_SECONDS = 0.025


def max_db_hl(frequency: int, retspl: dict | None = None,
              full_scale_spl: float = DEFAULT_FULL_SCALE_SPL) -> float:
    """أعلى مستوى سمع يمكن إخراجه عند هذا التردد (عند أقصى إشارة)."""
    retspl = retspl or DEFAULT_RETSPL
    return float(full_scale_spl - retspl[frequency])


def db_hl_to_dbfs(db_hl: float, frequency: int = 1000, retspl: dict | None = None,
                  full_scale_spl: float = DEFAULT_FULL_SCALE_SPL) -> float:
    retspl = retspl or DEFAULT_RETSPL
    return float(db_hl + retspl[frequency] - full_scale_spl)


def db_hl_to_amplitude(db_hl: float, frequency: int = 1000, retspl: dict | None = None,
                       full_scale_spl: float = DEFAULT_FULL_SCALE_SPL) -> float:
    """
    قوة الإشارة الخطية (0..1) لمستوى سمع عند تردد. كل 1 dB = تغيّر 1 dB بالضبط،
    بلا حد أدنى. فوق أقصى ما يمكن إخراجه تُثبَّت على 1.0 (انظر max_db_hl).
    """
    amplitude = 10 ** (db_hl_to_dbfs(db_hl, frequency, retspl, full_scale_spl) / 20.0)
    return float(min(amplitude, 1.0))


def generate_pure_tone(frequency: float, duration: float, amplitude: float = 0.5) -> np.ndarray:
    """نغمة نقية (float64) مع صعود/هبوط تدريجي بشكل جيب التمام."""
    n = int(SAMPLE_RATE * duration)
    t = np.arange(n) / SAMPLE_RATE
    tone = amplitude * np.sin(2 * np.pi * frequency * t)

    ramp = min(int(RAMP_SECONDS * SAMPLE_RATE), n // 2)
    if ramp > 0:
        window = 0.5 * (1 - np.cos(np.pi * np.arange(ramp) / ramp))
        tone[:ramp] *= window
        tone[-ramp:] *= window[::-1]
    return tone


def generate_tone(frequency: int, db_hl: float, duration: float = 1.0, ear: str | None = None,
                  retspl: dict | None = None,
                  full_scale_spl: float = DEFAULT_FULL_SCALE_SPL) -> dict:
    """
    يولّد نغمة لأذن محددة ويُرجع:
        wav         — ملف WAV بصيغة float32 (لا يفقد دقة المستويات المنخفضة؛
                      صيغة 16-bit كانت تجعل 0 dB HL صمتاً تاماً)
        db_hl       — المستوى الذي أُخرج فعلاً (أقل من المطلوب إن تجاوز قدرة الجهاز)
        max_db_hl   — أعلى مستوى ممكن عند هذا التردد
        clipped     — True إن كان المطلوب أعلى من قدرة الجهاز
    ear: 'L' أو 'R' → الصوت في تلك القناة فقط (ستيريو). None → القناتان.
    """
    limit = max_db_hl(frequency, retspl, full_scale_spl)
    clipped = db_hl > limit
    actual_db = min(db_hl, limit)

    tone = generate_pure_tone(
        frequency, duration, db_hl_to_amplitude(actual_db, frequency, retspl, full_scale_spl)
    )
    silent = np.zeros_like(tone)
    left = tone if ear in (None, 'L') else silent
    right = tone if ear in (None, 'R') else silent
    stereo = np.column_stack([left, right]).astype(np.float32)

    buffer = io.BytesIO()
    wavfile.write(buffer, SAMPLE_RATE, stereo)
    return {
        'wav': buffer.getvalue(),
        'db_hl': float(actual_db),
        'max_db_hl': limit,
        'clipped': bool(clipped),
    }


def generate_tone_wav(frequency: float, db_hl: float, duration: float = 1.0) -> bytes:
    """للتوافق مع الكود القديم: نغمة في القناتين."""
    return generate_tone(int(frequency), db_hl, duration)['wav']


def classify_hearing_loss(threshold_db: float) -> str:
    """
    Classify hearing loss based on a threshold in dB HL.

    Args:
        threshold_db: Pure tone threshold in dB HL

    Returns:
        Hearing loss category string
    """
    # كل فئة تُحدَّد بحدّها الأعلى، حتى لا تبقى فجوات (25.5 كانت تقع بين فئتين)
    for level, (_low, high) in HEARING_LOSS_LEVELS.items():
        if high is None or threshold_db <= high:
            return level
    return "profound"


def analyze_audiogram(thresholds: dict) -> dict:
    """
    Analyze an audiogram given thresholds per frequency.

    Args:
        thresholds: Dict mapping frequency (int Hz) to threshold (float dB HL)
                    e.g. {250: 20, 500: 25, 1000: 40, 2000: 55, 4000: 70, 8000: 80}

    Returns:
        Dict with per-frequency classification and overall PTA (Pure Tone Average)
    """
    results = {}

    for freq in AUDIOGRAM_FREQUENCIES:
        db = thresholds.get(freq)
        if db is not None:
            results[freq] = {
                "threshold_db": db,
                "classification": classify_hearing_loss(db),
            }

    # Pure Tone Average: average of 500, 1000, 2000 Hz (speech frequencies)
    pta_freqs = [500, 1000, 2000]
    pta_values = [thresholds[f] for f in pta_freqs if f in thresholds]
    pta = round(sum(pta_values) / len(pta_values), 1) if pta_values else None

    return {
        "frequencies": results,
        "pure_tone_average": pta,
        "overall_classification": classify_hearing_loss(pta) if pta is not None else None,
    }
