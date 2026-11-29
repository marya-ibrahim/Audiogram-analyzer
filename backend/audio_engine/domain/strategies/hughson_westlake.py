from .base import ThresholdStrategy


class HughsonWestlakeStrategy(ThresholdStrategy):
    """
    خوارزمية Hughson-Westlake التقليدية
    تدعم الآن كلاً من الاختبار الهوائي (Air) والعظمي (Bone)
    """
    
    # الحد الأقصى لكل تردد عظمي حسب المعاير الطبية
    BONE_MAX_DB_PER_FREQ = {
        250: 45,
        500: 65,
        1000: 70,
        2000: 75,
        4000: 80,
        8000: 80,
    }

    def __init__(self, min_db: float = -10, max_db: float = 120, 
                 frequency: float = None, is_bone: bool = False, 
                 start_db: float = None):
        """
        Args:
            min_db: الحد الأدنى للديسيبل
            max_db: الحد الأقصى للديسيبل
            frequency: التردد الحالي
            is_bone: هل هذا اختبار عظمي؟
            start_db: نقطة البداية (تحكم بها اليدوي أو عبر has_hearing_loss)
        """
        self.min_db = min_db
        self.max_db = max_db
        self.frequency = frequency
        self.is_bone = is_bone
        
        # تحديد نقطة البداية إذا لم تمرر يدوياً
        if start_db is not None:
            self.start_db = start_db
        elif is_bone:
            # في العظمي، نبدأ عادة من 30dB إذا كان هناك اشتباه بضعف سمع
            # ولكن هنا نضع القيمة الافتراضية ويمكن تعديلها من الـ Factory
            self.start_db = 30.0 
        else:
            self.start_db = -10.0

    def calculate_next_db(self, current_db: float, heard: bool) -> float:
        """
        خوارزمية Hughson-Westlake:
        - إذا سمع: إنقص 10 ديسيبل
        - إذا لم يسمع: ارفع 5 ديسيبل
        """
        if heard:
            next_db = current_db - 10
        else:
            next_db = current_db + 5
        
        # الالتزام بالحدود
        return max(self.min_db, min(self.max_db, next_db))

    def is_threshold_reached(self, responses: list) -> float | None:
        """
        تحديد العتبة: سماع نفس المستوى مرتين (2 out of any presentations)
        مطابق لمنطق الفرونت
        """
        heard_count = {}
        for db, heard in responses:
            if heard:
                heard_count[db] = heard_count.get(db, 0) + 1
                if heard_count[db] >= 2:
                    return float(db)

        # لا استجابة: لم يسمع مرتين عند أعلى مستوى ممكن، ولم يسمع عنده أبداً
        at_max = [heard for db, heard in responses if db >= self.max_db]
        if len(at_max) >= 2 and not any(at_max):
            return float(self.max_db)

        # Safety: بعد 20 محاولة نأخذ أدنى مستوى سُمع
        if len(responses) >= 20:
            heard_levels = [db for db, heard in responses if heard]
            if heard_levels:
                return float(min(heard_levels))
            return float(responses[-1][0])

        return None

    def get_limits(self) -> dict:
        return {
            'start_db': self.start_db,
            'min_db': self.min_db,
            'max_db': self.max_db,
            'step_down': 10,
            'step_up': 5,
            'required_correct': 2,
            'total_presentations': 3,
            'frequency': self.frequency,
            'algorithm': 'Hughson-Westlake',
        }
