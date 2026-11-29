"""
GPC Core — تقدير العتبة بـ Gaussian Process Classification
==========================================================
محرك لتردد واحد: يبني نموذجاً احتمالياً لدالة السمع P(سمع | شدة الصوت)
من كل إجابات المريض، ويعرض النغمة التالية عند النقطة الأكثر غموضاً
(P ≈ 0.5)، ويعتبر العتبة هي الشدة التي يعبر عندها P(سمع) قيمة 0.5.

المرجع العام للفكرة: Song et al. (2015), Ear and Hearing — PMID 26258575.

المراحل:
1. مرحلة الحصر (bracketing): قبل أن يكون عندنا "سمع" و"لم يسمع" معاً لا يمكن
   تدريب المصنِّف، فننزل 10 dB عند السماع ونصعد 10 dB عند عدم السماع.
2. مرحلة GPC: تدريب المصنِّف على كل الإجابات وعرض النغمة التالية عند P = 0.5.
3. التوقف: عندما يستقر تقدير العتبة (آخر 3 تقديرات ضمن 4 dB) بعد حد أدنى
   من النغمات، أو عند بلوغ حد أقصى من النغمات.

ملاحظات تصميم (إصلاحات مقارنة بالنسخة السابقة):
• قرار التوقف يُبنى على كل الإجابات بما فيها الإجابة الأخيرة
  (كانت النسخة السابقة تتأخر إجابة كاملة).
• لا توجد عقوبة على الاقتراب من العتبة: الفحص المتكرر قربها هو ما يحدّدها بدقة.
• شبكة التقدير بدقة 0.5 dB بدل 5.2 dB.
• معاملات النواة (kernel) ثابتة ومعايرة لمدى الشدة، بدل تحسينها من 4–6 نقاط فقط
  (كان التحسين غير مستقر ويطلق ConvergenceWarning في كل طلب).
• دالة السمع رتيبة (كلما ارتفع الصوت زاد احتمال السماع)، فنأخذ أول عبور لـ 0.5
  بعد فرض الرتابة، ولا نسمح بتقدير بعيد عن المستويات التي فُحصت فعلاً.
"""

import warnings

import numpy as np
from sklearn.exceptions import ConvergenceWarning
from sklearn.gaussian_process import GaussianProcessClassifier
from sklearn.gaussian_process.kernels import RBF, ConstantKernel, DotProduct


# ─── ثوابت ──────────────────────────────────────────────────────
_DB_MIN = -10.0
_DB_MAX = 120.0

_DB_CENTER = 50.0      # مركز تطبيع الشدة
_DB_SCALE = 20.0       # كل 20 dB = وحدة واحدة في فضاء الميزات

BRACKET_STEP_DOWN = 10.0
BRACKET_STEP_UP = 10.0

MIN_TRIALS = 6         # أقل عدد نغمات قبل السماح بالتوقف
MAX_TRIALS = 12        # حد أقصى للنغمات في التردد الواحد
STABLE_WINDOW = 3      # عدد آخر التقديرات التي يجب أن تستقر
STABLE_DB = 4.0        # أقصى فرق مسموح بين هذه التقديرات
MIN_EACH_CLASS = 2     # أقل عدد من "سمع" ومن "لم يسمع" قبل التوقف
EDGE_CONFIRM = 2       # مرات السماع عند الحد الأدنى (أو عدمه عند الأقصى) لإنهاء التردد

_GRID_STEP = 0.5       # دقة شبكة التقدير (dB)


def _features(db) -> np.ndarray:
    db = np.asarray(db, dtype=float).reshape(-1, 1)
    return (db - _DB_CENTER) / _DB_SCALE


def _make_kernel():
    """
    • DotProduct: الجزء الخطي — احتمال السماع يزيد مع الشدة (دالة نفسية رتيبة).
    • RBF صغير: مرونة بسيطة لشكل المنحنى.
    المعاملات ثابتة (optimizer=None) لأن عدد النقاط قليل جداً لتعلّمها بثبات.
    """
    linear = ConstantKernel(9.0, 'fixed') * DotProduct(sigma_0=1.0, sigma_0_bounds='fixed')
    smooth = ConstantKernel(1.0, 'fixed') * RBF(length_scale=1.0, length_scale_bounds='fixed')
    return linear + smooth


class GPCCore:
    """محرك GPC لتردد واحد."""

    def __init__(self, min_db: float = _DB_MIN, max_db: float = _DB_MAX, start_db: float = 40.0):
        self.min_db = float(min_db)
        self.max_db = float(max_db)
        self._start_db = float(start_db)

        self._obs: list[tuple[float, bool]] = []
        self._estimates: list[float] = []   # تقدير العتبة بعد كل نغمة في مرحلة GPC
        self._estimate: float | None = None
        self._threshold: float | None = None
        self._synced = False                # هل أُضيفت آخر إجابة عبر is_threshold_reached؟
        self._grid = np.arange(self.min_db, self.max_db + _GRID_STEP / 2, _GRID_STEP)

        self.phase = 'bracketing'

    # ── الواجهة الرئيسية (تستدعيها GPCStrategy) ─────────────────

    def is_threshold_reached(self, responses: list) -> float | None:
        """
        responses: قائمة (db, heard) لكل النغمات في هذا التردد، بما فيها الأخيرة.
        تُرجع العتبة عند الاكتمال، وإلا None.
        """
        self._sync(responses)
        self._synced = True
        return self._threshold

    def calculate_next_db(self, current_db: float, heard: bool, last_heard: bool | None = None) -> float:
        """تُرجع شدة النغمة التالية."""
        if not self._synced:
            # استدعاء مباشر بدون is_threshold_reached: سجّل الإجابة هنا
            self._sync(self._obs + [(float(current_db), bool(heard))])
        self._synced = False

        if self._estimate is None:
            self.phase = 'bracketing'
            step = -BRACKET_STEP_DOWN if heard else BRACKET_STEP_UP
            return self._clamp(current_db + step)

        self.phase = 'gpc'
        # Uncertainty sampling: النقطة الأكثر غموضاً هي حيث P(سمع) = 0.5 أي العتبة المقدّرة
        return self._clamp(round(self._estimate))

    @property
    def reversals(self) -> int:
        heard = [h for _, h in self._obs]
        return sum(1 for a, b in zip(heard, heard[1:]) if a != b)

    def get_confidence(self) -> float:
        """0..1 — مدى استقرار تقدير العتبة في آخر النغمات (للعرض في الواجهة)."""
        if len(self._estimates) < STABLE_WINDOW:
            return 0.0
        spread = max(self._estimates[-STABLE_WINDOW:]) - min(self._estimates[-STABLE_WINDOW:])
        return round(max(0.0, 1.0 - spread / 10.0), 2)

    # ── دوال داخلية ─────────────────────────────────────────────

    def _clamp(self, db: float) -> float:
        return float(max(self.min_db, min(self.max_db, db)))

    def _sync(self, responses: list) -> None:
        obs = [(float(db), bool(h)) for db, h in responses]
        if obs == self._obs:
            return
        if obs[:len(self._obs)] != self._obs:
            # سجل مختلف عن السابق (ليس امتداداً له): ابدأ التقدير من جديد
            self._estimates.clear()
            self._estimate = None
            self._threshold = None
        self._obs = obs
        self._update()

    def _update(self) -> None:
        n = len(self._obs)
        if n == 0:
            return
        heard = [h for _, h in self._obs]
        n_heard = sum(heard)
        n_missed = n - n_heard

        # حالات الحدود: يسمع عند أدنى مستوى، أو لا يسمع عند أقصى مستوى
        at_min_heard = sum(1 for db, h in self._obs if h and db <= self.min_db)
        at_max_missed = sum(1 for db, h in self._obs if not h and db >= self.max_db)
        if at_min_heard >= EDGE_CONFIRM and n_missed == 0:
            self._threshold = self.min_db
            return
        if at_max_missed >= EDGE_CONFIRM and n_heard == 0:
            self._threshold = self.max_db
            return

        if n_heard == 0 or n_missed == 0:
            # ما زلنا في مرحلة الحصر
            if n >= MAX_TRIALS:
                self._threshold = self.max_db if n_heard == 0 else self.min_db
            return

        self._estimate = self._fit_threshold()
        self._estimates.append(self._estimate)

        stable = (
            len(self._estimates) >= STABLE_WINDOW
            and max(self._estimates[-STABLE_WINDOW:]) - min(self._estimates[-STABLE_WINDOW:]) <= STABLE_DB
        )
        enough = n >= MIN_TRIALS and n_heard >= MIN_EACH_CLASS and n_missed >= MIN_EACH_CLASS
        if (stable and enough) or n >= MAX_TRIALS:
            self._threshold = round(self._estimate, 1)

    def _fit_threshold(self) -> float:
        X = _features([db for db, _ in self._obs])
        y = np.array([int(h) for _, h in self._obs])
        gpc = GaussianProcessClassifier(kernel=_make_kernel(), optimizer=None, max_iter_predict=200)
        with warnings.catch_warnings():
            warnings.simplefilter('ignore', ConvergenceWarning)
            gpc.fit(X, y)
            proba = gpc.predict_proba(_features(self._grid))[:, 1]

        # دالة السمع رتيبة: نفرضها ثم نأخذ أول عبور لـ 0.5
        proba = np.maximum.accumulate(proba)
        idx = int(np.argmax(proba >= 0.5)) if np.any(proba >= 0.5) else len(self._grid) - 1
        if idx > 0 and proba[idx] >= 0.5:
            p0, p1 = proba[idx - 1], proba[idx]
            d0, d1 = self._grid[idx - 1], self._grid[idx]
            estimate = d0 if p1 == p0 else d0 + (0.5 - p0) / (p1 - p0) * (d1 - d0)
        else:
            estimate = float(self._grid[idx])

        # لا نقدّر خارج ما بين أعلى مستوى لم يُسمع وأدنى مستوى سُمع بهامش 5 dB
        missed = [db for db, h in self._obs if not h]
        heard = [db for db, h in self._obs if h]
        low = min(missed + heard) - 5.0
        high = max(missed + heard) + 5.0
        return float(max(low, min(high, estimate)))
