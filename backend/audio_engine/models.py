from django.db import models
from django.conf import settings

from .domain.constants import AUDIOGRAM_FREQUENCIES

# طبقة البيانات: تعريف الجداول فقط — لا منطق أعمال ولا استعلامات هنا
# (الاستعلامات في repositories/ والتصنيف في domain/ و services/).

FREQUENCY_CHOICES = [(f, f"{f} Hz") for f in AUDIOGRAM_FREQUENCIES]


class TestSession(models.Model):
    STATUS_CHOICES = [
        ('active', 'Active'),
        ('completed', 'Completed'),
        ('cancelled', 'Cancelled'),
    ]
    SESSION_TYPE_CHOICES = [
        ('air', 'Air Conduction'),
        ('bone', 'Bone Conduction'),
    ]
    EAR_CHOICES = [
        ('L', 'Left'),
        ('R', 'Right'),
    ]

    patient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='test_sessions',
    )
    audiologist = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name='conducted_test_sessions',
    )
    ear = models.CharField(max_length=1, choices=EAR_CHOICES)
    session_type = models.CharField(max_length=10, choices=SESSION_TYPE_CHOICES, default='air')
    status = models.CharField(max_length=15, choices=STATUS_CHOICES, default='active')
    strategy_type = models.CharField(max_length=20, default='traditional')
    has_hearing_loss = models.BooleanField(default=False)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"Session #{self.pk} - {self.patient} ({self.ear}, {self.session_type})"


class HearingResult(models.Model):
    session = models.ForeignKey(
        TestSession,
        on_delete=models.CASCADE,
        related_name='results',
    )
    frequency = models.IntegerField(choices=FREQUENCY_CHOICES)
    threshold_db = models.FloatField(null=True, blank=True, help_text="Final threshold in dB HL")
    current_db = models.FloatField(default=40.0, help_text="Current test level in dB HL")
    is_completed = models.BooleanField(default=False)
    no_response = models.BooleanField(
        default=False,
        help_text="لم يسمع المريض حتى أعلى مستوى يستطيع الجهاز إخراجه؛ threshold_db = ذلك المستوى (حد أدنى)",
    )

    class Meta:
        unique_together = ('session', 'frequency')
        ordering = ['frequency']

    def __str__(self):
        status = f"{self.threshold_db} dB" if self.is_completed else f"in progress @ {self.current_db} dB"
        return f"{self.frequency} Hz: {status}"


class TestEvent(models.Model):
    """
    سجل كل ما حدث في الفحص بالترتيب: كل نغمة عُزفت وإجابة المريض عليها، وكل إعادة فحص لتردد.
    حالة الخوارزمية تُبنى من هذا السجل، فلا تعتمد على ذاكرة عملية واحدة في الخادم.
    """
    KIND_RESPONSE = 'response'
    KIND_RETEST = 'retest'
    KIND_CHOICES = [
        (KIND_RESPONSE, 'Response'),
        (KIND_RETEST, 'Retest'),
    ]

    session = models.ForeignKey(TestSession, on_delete=models.CASCADE, related_name='events')
    sequence = models.PositiveIntegerField(help_text="ترتيب الحدث داخل الجلسة (1، 2، 3...)")
    kind = models.CharField(max_length=10, choices=KIND_CHOICES, default=KIND_RESPONSE)
    frequency = models.IntegerField(choices=FREQUENCY_CHOICES)
    db_hl = models.FloatField(null=True, blank=True, help_text="المستوى الذي عُزف (للإجابات فقط)")
    heard = models.BooleanField(null=True, blank=True, help_text="هل سمع المريض (للإجابات فقط)")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['session', 'sequence']
        constraints = [
            models.UniqueConstraint(fields=['session', 'sequence'], name='unique_event_sequence'),
        ]

    def __str__(self):
        if self.kind == self.KIND_RETEST:
            return f"#{self.sequence} retest {self.frequency} Hz"
        return f"#{self.sequence} {self.frequency} Hz @ {self.db_hl} dB → {'heard' if self.heard else 'not heard'}"
