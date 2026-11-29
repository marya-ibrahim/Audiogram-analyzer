from django.db import IntegrityError, transaction

from ..models import TestEvent, TestSession


class EventRepository:
    """الوصول إلى جدول TestEvent — الاستعلامات فقط، بلا منطق أعمال."""

    def for_session(self, session: TestSession) -> list[TestEvent]:
        return list(TestEvent.objects.filter(session=session).order_by('sequence'))

    def add(self, session: TestSession, sequence: int, kind: str, frequency: int,
            db_hl: float | None = None, heard: bool | None = None) -> TestEvent | None:
        """
        يضيف حدثاً برقم ترتيب محدد. يُرجع None إن كان هذا الرقم مأخوذاً
        (طلبان متزامنان لنفس الجلسة) — على المستدعي أن يرفض الطلب.
        """
        try:
            with transaction.atomic():
                return TestEvent.objects.create(
                    session=session, sequence=sequence, kind=kind,
                    frequency=frequency, db_hl=db_hl, heard=heard,
                )
        except IntegrityError:
            return None
