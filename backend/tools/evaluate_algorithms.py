"""
أداة قياس دقة خوارزميات الفحص (Hughson-Westlake و GPC) بمحاكاة مرضى.

التشغيل من داخل مجلد backend:
    python tools/evaluate_algorithms.py            # 300 مريض لكل حالة
    python tools/evaluate_algorithms.py --n 1000

لكل مريض محاكى:
  - عتبة حقيقية لكل تردد (أوديوغرام متصل منطقياً بين الترددات).
  - إجابة احتمالية واقعية (دالة نفسية-فيزيائية):
        P(سمع | L) = fa + (1 - fa - lapse) * logistic((L - T) / slope)
    fa    = احتمال الضغط دون سماع (false alarm)
    lapse = احتمال تفويت صوت مسموع بوضوح

تقيس الأداة: متوسط الخطأ المطلق (dB)، الانحياز، نسبة النتائج ضمن ±5 و ±10 dB،
ومتوسط عدد النغمات للجلسة كاملة.
"""
import argparse
import math
import os
import random
import statistics
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from audio_engine.domain.session_manager import SessionManager  # noqa: E402
from audio_engine.domain.strategies.hughson_westlake import HughsonWestlakeStrategy  # noqa: E402

BONE_MAX = HughsonWestlakeStrategy.BONE_MAX_DB_PER_FREQ

FREQS = [250, 500, 1000, 2000, 4000, 8000]


def random_audiogram(rng: random.Random, session_type: str) -> dict:
    """أوديوغرام عشوائي واقعي: مستوى أساسي + ميل نحو الترددات العالية + تذبذب بسيط."""
    base = rng.uniform(-5, 60)
    slope = rng.uniform(-5, 15)  # dB لكل أوكتاف
    truth = {}
    for i, f in enumerate(FREQS):
        t = base + slope * i + rng.gauss(0, 4)
        # العظمي محدود بأقصى خرج للهزاز عند كل تردد — نبقي العتبة ضمن ما يمكن قياسه
        upper = BONE_MAX.get(f, 80) - 5 if session_type == 'bone' else 100
        truth[f] = max(-10.0, min(upper, t))
    return truth


def respond(rng, level, threshold, slope=2.0, fa=0.02, lapse=0.02, ideal=False):
    if ideal:
        return level >= threshold
    p = fa + (1 - fa - lapse) / (1 + math.exp(-(level - threshold) / slope))
    return rng.random() < p


def run_session(algorithm, session_type, truth, rng, ideal, has_loss=False):
    m = SessionManager(1, 'R', session_type=session_type,
                       algorithm=algorithm, has_hearing_loss=has_loss)
    presentations = 0
    while not m.is_complete:
        freq = m.current_frequency
        level = m.algorithms[freq].current_db  # المستوى الذي يُعرض فعلاً
        m.record_response(respond(rng, level, truth[freq], ideal=ideal))
        presentations += 1
        if presentations > 500:
            raise RuntimeError('الجلسة لم تنتهِ')
    return m.get_all_thresholds(), presentations


def evaluate(algorithm, session_type, n, seed, ideal):
    rng = random.Random(seed)
    errors, counts = [], []
    for _ in range(n):
        truth = random_audiogram(rng, session_type)
        has_loss = session_type == 'bone'
        est, count = run_session(algorithm, session_type, truth, rng, ideal, has_loss)
        counts.append(count)
        for f, t in est.items():
            errors.append(t - truth[f])
    abs_err = [abs(e) for e in errors]
    return {
        'mae': statistics.mean(abs_err),
        'bias': statistics.mean(errors),
        'within5': 100 * sum(e <= 5 for e in abs_err) / len(abs_err),
        'within10': 100 * sum(e <= 10 for e in abs_err) / len(abs_err),
        'worst': max(abs_err),
        'tones': statistics.mean(counts),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--n', type=int, default=300)
    ap.add_argument('--seed', type=int, default=1)
    ap.add_argument('--algorithms', default='hughson_westlake,gaussian_process')
    args = ap.parse_args()

    header = f"{'الخوارزمية':<18}{'النوع':<6}{'المريض':<8}{'متوسط الخطأ':>12}{'الانحياز':>10}{'±5dB%':>8}{'±10dB%':>8}{'أسوأ':>7}{'نغمات':>8}"
    print(header)
    print('-' * len(header))
    for algorithm in args.algorithms.split(','):
        for session_type in ('air', 'bone'):
            for ideal in (True, False):
                r = evaluate(algorithm, session_type, args.n, args.seed, ideal)
                label = 'مثالي' if ideal else 'واقعي'
                print(f"{algorithm:<18}{session_type:<6}{label:<8}{r['mae']:>12.1f}{r['bias']:>10.1f}"
                      f"{r['within5']:>8.0f}{r['within10']:>8.0f}{r['worst']:>7.0f}{r['tones']:>8.1f}")


if __name__ == '__main__':
    main()
