from .base import ThresholdStrategy
from .gpc_engine.gpc_strategy import GPCStrategy
from .hughson_westlake import HughsonWestlakeStrategy


def _cap(max_db: float, device_max_db: float | None) -> float:
    """الحد الأعلى = الأقل بين حد البروتوكول وحد الجهاز (مقرّباً للأسفل لأقرب 1 dB)."""
    if device_max_db is None:
        return max_db
    return min(max_db, float(int(device_max_db)))


class StrategyFactory:
    """
    المصنع (Factory) المسؤول عن إنشاء الاستراتيجية المناسبة
    بناءً على نوع الجلسة (هوائي/عظمي) والخوارزمية المطلوبة
    """
    
    @staticmethod
    def get_strategy(
        session_type: str,
        algorithm: str = 'hughson_westlake',
        frequency: int = None,
        has_hearing_loss: bool = False,
        device_max_db: float | None = None,
    ) -> ThresholdStrategy:
        """
        Args:
            session_type: 'air' للهوائي، 'bone' للعظمي
            algorithm: 'hughson_westlake' أو 'gaussian_process'
            frequency: التردد بالهيرتز
            has_hearing_loss: إذا كان True، تبدأ الخوارزمية من مستويات أعلى (30dB)
            device_max_db: أعلى مستوى يستطيع مولّد الصوت إخراجه عند هذا التردد.
                الخوارزمية لا تطلب أعلى منه أبداً (وإلا سُجّلت إجابة على صوت لم يُعزف).
        """
        
        if algorithm == 'hughson_westlake':
            return StrategyFactory._get_hw_strategy(
                session_type, frequency, has_hearing_loss, device_max_db
            )
        
        elif algorithm == 'gaussian_process':
            return StrategyFactory._get_gpc_strategy(
                session_type, frequency, has_hearing_loss, device_max_db
            )
        
        else:
            raise ValueError(f"خوارزمية غير مدعومة: {algorithm}")

    @staticmethod
    def _get_hw_strategy(session_type: str, frequency: int, 
                         has_hearing_loss: bool,
                         device_max_db: float | None = None) -> ThresholdStrategy:
        """تكوين خوارزمية Hughson-Westlake"""
        
        if session_type == 'air':
            # الهوائي: نطاق واسع -10 إلى 120
            return HughsonWestlakeStrategy(
                min_db=-10,
                max_db=_cap(120, device_max_db),
                frequency=frequency,
                is_bone=False,
                start_db=30.0 if has_hearing_loss else -10.0
            )
        
        elif session_type == 'bone':
            # العظمي: حدود مختلفة حسب التردد
            if frequency is None:
                raise ValueError('يجب تحديد التردد للاختبار العظمي')
            
            max_db = _cap(HughsonWestlakeStrategy.BONE_MAX_DB_PER_FREQ.get(frequency, 70), device_max_db)
            return HughsonWestlakeStrategy(
                min_db=-10,
                max_db=max_db,
                frequency=frequency,
                is_bone=True,
                start_db=30.0 if has_hearing_loss else 0.0  # العظمي غالباً يبدأ من 0 أو 30
            )
        
        else:
            raise ValueError(f"نوع الاختبار غير معروف: {session_type}")

    @staticmethod
    def _get_gpc_strategy(session_type: str, frequency: int,
                          has_hearing_loss: bool,
                          device_max_db: float | None = None) -> GPCStrategy:
        """تكوين خوارزمية Gaussian Process"""
        
        start_db = 30.0 if has_hearing_loss else -10.0

        # العظمي محدود بأقصى خرج للهزاز عند كل تردد (نفس حدود H-W)
        max_db = 120
        if session_type == 'bone' and frequency is not None:
            max_db = HughsonWestlakeStrategy.BONE_MAX_DB_PER_FREQ.get(frequency, 70)
        max_db = _cap(max_db, device_max_db)

        # تهيئة الخوارزمية
        strategy = GPCStrategy(
            max_db=max_db,
            current_frequency=frequency or 1000,
            start_db=start_db
        )
        
        if frequency:
            strategy.set_frequency(frequency)
        
        return strategy
