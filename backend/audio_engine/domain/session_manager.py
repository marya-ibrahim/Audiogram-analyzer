import math

from .strategies.factory import StrategyFactory

AIR_FREQUENCIES  = [1000, 2000, 4000, 8000, 500, 250]
BONE_FREQUENCIES = [1000, 2000, 4000, 500, 250]

GPC_FIRST_START_DB = 40.0       # بداية GPC في أول تردد
GPC_NEXT_FREQ_OFFSET_DB = 5.0   # بداية كل تردد لاحق = عتبة السابق + 5 dB


class HughsonWestlake:
    """محرك خوارزمية لتردد واحد."""

    def __init__(self, strategy, start_db: float = 30.0):
        self.strategy   = strategy
        self.current_db = start_db
        self.responses: list[tuple[float, bool]] = []
        self.threshold: float | None = None

    @property
    def is_complete(self) -> bool:
        return self.threshold is not None

    def record_response(self, heard: bool) -> dict:
        self.responses.append((self.current_db, heard))
        threshold = self.strategy.is_threshold_reached(self.responses)
        if threshold is not None:
            self.threshold = threshold
            return {'is_complete': True, 'threshold': threshold, 'current_db': self.current_db}
        self.current_db = self.strategy.calculate_next_db(self.current_db, heard)
        return {'is_complete': False, 'current_db': self.current_db}


class SessionManager:
    """
    يدير جلسة فحص كاملة (كل الترددات) لأذن واحدة.

    • next_tone: النغمة التي يجب عزفها الآن بالضبط {frequency, db} أو None عند الانتهاء.
      الواجهة تعزفها كما هي ولا تحسب أي مستوى بنفسها.
    • load_completed: استئناف جلسة من عتبات محفوظة (بعد إعادة تشغيل الخادم مثلاً).
    • restart_frequency: إعادة فحص تردد واحد (أثناء الجلسة أو بعد انتهائها).
    """

    def __init__(
        self,
        session_id: int,
        ear: str,
        session_type: str = 'air',
        algorithm: str = 'hughson_westlake',
        has_hearing_loss: bool = False,
        device_limits: dict | None = None,
    ):
        """
        device_limits: {التردد: أعلى dB HL يستطيع مولّد الصوت إخراجه}.
        الخوارزميات لا تطلب أعلى منه، ومن لا يسمع عنده يُسجَّل "لا استجابة".
        """
        self.session_id       = session_id
        self.device_limits    = device_limits or {}
        self.ear              = ear
        self.session_type     = session_type
        self.algorithm        = algorithm
        self.has_hearing_loss = has_hearing_loss

        self.frequencies = (
            AIR_FREQUENCIES if session_type == 'air'
            else BONE_FREQUENCIES
        )
        # الترددات المتبقية بالترتيب؛ أولها هو التردد الجاري
        self.pending: list[int] = list(self.frequencies)
        self.completed_frequencies: list[dict] = []

        self.algorithms: dict[int, HughsonWestlake] = {
            freq: self._build_algorithm(freq) for freq in self.frequencies
        }

    # ── بناء خوارزمية تردد ────────────────────────────────────────

    def _default_start_db(self) -> float:
        if self.algorithm == 'gaussian_process':
            # GPC: يبدأ أول تردد من 40 dB (مسموع لمعظم المرضى دون أن يكون مزعجاً)،
            # ثم يبدأ كل تردد لاحق قرب عتبة أقرب تردد مكتمل (انظر _seed_start).
            return GPC_FIRST_START_DB
        # H-W يبدأ من 30 حسب البروتوكول الطبي
        return 30.0

    def _build_algorithm(self, freq: int) -> HughsonWestlake:
        strategy = StrategyFactory.get_strategy(
            session_type=self.session_type,
            algorithm=self.algorithm,
            frequency=freq,
            has_hearing_loss=self.has_hearing_loss,
            device_max_db=self.device_limits.get(freq),
        )
        if hasattr(strategy, 'set_frequency'):
            strategy.set_frequency(freq)
        # لا نبدأ فوق أقصى ما يستطيعه الجهاز عند هذا التردد (مهم في العظمي)
        return HughsonWestlake(
            strategy=strategy,
            start_db=min(self._default_start_db(), strategy.max_db),
        )

    def _seed_start(self, freq: int) -> None:
        """
        GPC فقط: العتبات في الترددات المتجاورة متقاربة عادةً، فنبدأ التردد
        فوق عتبة أقرب تردد مكتمل بـ 5 dB (مسموع غالباً) بدل البدء من رقم ثابت.
        H-W يبقى على بروتوكوله الطبي الثابت (30 dB).
        """
        if self.algorithm != 'gaussian_process' or not self.completed_frequencies:
            return
        nearest = min(
            self.completed_frequencies,
            key=lambda item: abs(math.log2(item['frequency'] / freq)),
        )
        algo = self.algorithms[freq]
        if algo.responses:
            return  # بدأ فعلاً — لا نغيّر مستواه
        start = 5 * round((nearest['threshold'] + GPC_NEXT_FREQ_OFFSET_DB) / 5)
        algo.current_db = float(max(algo.strategy.min_db, min(algo.strategy.max_db, start)))

    # ── الحالة ────────────────────────────────────────────────────

    @property
    def current_frequency(self) -> int | None:
        return self.pending[0] if self.pending else None

    @property
    def next_tone(self) -> dict | None:
        freq = self.current_frequency
        if freq is None:
            return None
        return {'frequency': freq, 'db': float(self.algorithms[freq].current_db)}

    @property
    def is_complete(self) -> bool:
        return not self.pending

    def get_all_thresholds(self) -> dict:
        return {
            item['frequency']: item['threshold']
            for item in self.completed_frequencies
        }

    # ── العمليات ──────────────────────────────────────────────────

    def record_response(self, heard: bool) -> dict:
        freq = self.current_frequency
        if freq is None:
            return {'error': 'جميع الترددات مكتملة', 'next_tone': None,
                    'session_complete': True}

        algo   = self.algorithms[freq]
        result = algo.record_response(heard)

        if algo.is_complete:
            no_response = self._is_no_response(algo)
            self._mark_done(freq, algo.threshold, no_response)
            result['no_response'] = no_response

        result['frequency']        = freq
        result['ear']              = self.ear
        result['session_type']     = self.session_type
        result['algorithm']        = self.algorithm
        result['next_frequency']   = self.current_frequency
        result['session_complete'] = self.is_complete
        result['next_tone']        = self.next_tone
        return result

    def apply_event(self, kind: str, frequency: int, db_hl: float | None = None,
                    heard: bool | None = None) -> dict | None:
        """
        يطبّق حدثاً محفوظاً (إجابة أو إعادة فحص) — تُستعمل لإعادة بناء الحالة من السجل
        بنفس العمليات التي حدثت أول مرة، فتكون النتيجة مطابقة تماماً.
        """
        frequency = int(frequency)
        if kind == 'retest':
            self.restart_frequency(frequency)
            return None

        if frequency not in self.pending:
            return None  # التردد مكتمل مسبقاً — لا يحدث مع سجل سليم
        if self.current_frequency != frequency:
            self.pending = [frequency] + [f for f in self.pending if f != frequency]
        if db_hl is not None:
            # المستوى الذي عُزف فعلاً هو المرجع (حتى لو تغيّر كود الخوارزمية لاحقاً)
            self.algorithms[frequency].current_db = float(db_hl)
        return self.record_response(bool(heard))

    def load_completed(self, thresholds: dict, no_response: set | None = None) -> None:
        """يعلّم ترددات مكتملة مسبقاً (من قاعدة البيانات) دون إعادة فحصها."""
        no_response = {int(f) for f in (no_response or ())}
        for freq, threshold in thresholds.items():
            freq = int(freq)
            if freq in self.pending and threshold is not None:
                self._mark_done(freq, float(threshold), freq in no_response)

    def get_no_response(self) -> list[int]:
        """الترددات التي لم يسمع عندها المريض حتى أعلى مستوى ممكن."""
        return sorted(item['frequency'] for item in self.completed_frequencies
                      if item.get('no_response'))

    @staticmethod
    def _is_no_response(algo) -> bool:
        """
        "لا استجابة" = العتبة عند الحد الأعلى ولم يسمع المريض عنده أبداً.
        (إن سمع عند الحد الأعلى فهي عتبة حقيقية عند هذا المستوى.)
        """
        max_db = algo.strategy.max_db
        if algo.threshold is None or algo.threshold < max_db:
            return False
        return not any(heard for db, heard in algo.responses if db >= max_db)

    def restart_frequency(self, freq: int) -> None:
        """يعيد فحص تردد من البداية ويجعله التردد الجاري."""
        freq = int(freq)
        if freq not in self.algorithms:
            raise ValueError(f'التردد {freq} ليس ضمن ترددات هذه الجلسة')
        self.completed_frequencies = [
            item for item in self.completed_frequencies if item['frequency'] != freq
        ]
        self.pending = [freq] + [f for f in self.pending if f != freq]
        self.algorithms[freq] = self._build_algorithm(freq)
        self._seed_start(freq)

    def _mark_done(self, freq: int, threshold: float, no_response: bool = False) -> None:
        self.completed_frequencies = [
            item for item in self.completed_frequencies if item['frequency'] != freq
        ] + [{'frequency': freq, 'threshold': threshold, 'no_response': no_response}]
        self.pending = [f for f in self.pending if f != freq]
        if self.current_frequency is not None:
            self._seed_start(self.current_frequency)
