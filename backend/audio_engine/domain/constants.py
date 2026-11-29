"""
ثوابت مشتركة لطبقة الـ domain.

مصدر واحد لقوائم الترددات كانت مكررة في views.py و models.py و serializers.py.
"""

# ترددات الأوديوغرام القياسية (Hz) — ترتيب عرض/تخزين النتائج
AUDIOGRAM_FREQUENCIES = [250, 500, 1000, 2000, 4000, 8000]

# الترددات التي تُنشأ لها صفوف نتائج عند بدء جلسة
AIR_RESULT_FREQUENCIES = AUDIOGRAM_FREQUENCIES
BONE_RESULT_FREQUENCIES = [250, 500, 1000, 2000, 4000]

# حد PTA الذي يتجاوزه المريض فتلزمه جلسة عظمية (dB HL)
BONE_FOLLOWUP_PTA_THRESHOLD = 25

# مستوى dB المبدئي المخزَّن في صفوف النتائج عند إنشاء الجلسة
INITIAL_CURRENT_DB = 30.0


# Names that mean "use the GPC algorithm" in TestSession.strategy_type.
# The app sends 'gaussian_process'; the backend tests and older clients use 'gpc'.
GPC_STRATEGY_NAMES = frozenset({'gpc', 'gaussian_process'})


def is_gpc_strategy(strategy_type) -> bool:
    return str(strategy_type or '').strip().lower() in GPC_STRATEGY_NAMES
