from ..domain.constants import is_gpc_strategy
from ..domain.session_manager import SessionManager
from .tone_service import device_limits


class ActiveSessionRegistry:
    """
    حالة جلسات الفحص الجارية (SessionManager لكل جلسة).

    المرجع هو سجل الأحداث في قاعدة البيانات (TestEvent): الحالة تُبنى بإعادة تطبيق
    الأحداث بالترتيب. الذاكرة هنا مجرد تسريع: تحفظ الحالة مع عدد الأحداث المطبّقة،
    وفي كل طلب تُطبَّق فقط الأحداث الجديدة (التي ربما أضافتها عملية أخرى في gunicorn).
    لذلك تعمل الجلسة صحيحة مع أي عدد من العمليات، وبعد إعادة تشغيل الخادم.
    """

    def __init__(self):
        # session_id → (manager, عدد الأحداث المطبّقة, رقم آخر حدث مطبّق)
        self._cache: dict[int, tuple[SessionManager, int, int | None]] = {}

    def sync(self, session, events: list, completed_thresholds: dict | None = None,
             no_response: set | None = None) -> SessionManager:
        """يُرجع حالة الجلسة بعد تطبيق كل الأحداث المحفوظة."""
        cached = self._cache.get(session.id)
        manager, applied = None, 0
        if cached is not None:
            c_manager, c_applied, c_last_id = cached
            # نستعمل الذاكرة فقط إن كانت جزءاً أول من السجل الحالي
            if c_applied <= len(events) and (
                c_applied == 0 or events[c_applied - 1].id == c_last_id
            ):
                manager, applied = c_manager, c_applied

        if manager is None:
            manager = self._build(session)
            for ev in events:
                manager.apply_event(ev.kind, ev.frequency, ev.db_hl, ev.heard)
            # جلسات قديمة بلا سجل أحداث، أو عتبات أُدخلت يدوياً
            if completed_thresholds:
                manager.load_completed(completed_thresholds, no_response)
        else:
            for ev in events[applied:]:
                manager.apply_event(ev.kind, ev.frequency, ev.db_hl, ev.heard)

        self._remember(session.id, manager, events)
        return manager

    def mark_applied(self, session_id: int, manager: SessionManager, events: list) -> None:
        """بعد تطبيق حدث جديد مباشرة على الحالة (بدل إعادة القراءة من قاعدة البيانات)."""
        self._remember(session_id, manager, events)

    def discard(self, session_id: int) -> None:
        self._cache.pop(session_id, None)

    def clear(self) -> None:
        """للاختبارات: تفريغ الذاكرة (أرقام الجلسات تتكرر بين اختبار وآخر)."""
        self._cache.clear()

    # ── internals ────────────────────────────────────────────────

    def _remember(self, session_id, manager, events):
        self._cache[session_id] = (manager, len(events), events[-1].id if events else None)

    @staticmethod
    def _build(session) -> SessionManager:
        # strategy_type 'gpc' أو 'gaussian_process' (ما يرسله التطبيق) → GPC، غير ذلك → hughson_westlake
        algorithm = 'gaussian_process' if is_gpc_strategy(session.strategy_type) else 'hughson_westlake'
        return SessionManager(
            session_id=session.id,
            ear=session.ear,
            session_type=session.session_type,
            algorithm=algorithm,
            has_hearing_loss=session.has_hearing_loss,
            device_limits=device_limits(),
        )


# نسخة واحدة على مستوى العملية (تسريع فقط — المرجع قاعدة البيانات)
active_sessions = ActiveSessionRegistry()
