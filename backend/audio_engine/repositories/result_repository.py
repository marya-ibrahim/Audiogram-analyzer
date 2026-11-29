from ..models import HearingResult, TestSession


class HearingResultRepository:
    """الوصول إلى جدول HearingResult — الاستعلامات فقط، بلا منطق أعمال."""

    def bulk_create_for_session(self, session: TestSession, frequencies, current_db: float) -> None:
        HearingResult.objects.bulk_create([
            HearingResult(session=session, frequency=freq, current_db=current_db)
            for freq in frequencies
        ])

    def save_threshold(self, session_id: int, frequency, threshold_db,
                       no_response: bool = False) -> None:
        """يحفظ عتبة نهائية لتردد (نتيجة الخوارزمية التكيفية)."""
        HearingResult.objects.update_or_create(
            session_id=session_id,
            frequency=frequency,
            defaults={
                'threshold_db': threshold_db,
                'is_completed': True,
                'no_response': no_response,
            },
        )

    def save_manual_threshold(self, session: TestSession, frequency, threshold_db) -> None:
        """يحفظ عتبة أُدخلت يدوياً (تحدّث current_db أيضاً)."""
        HearingResult.objects.update_or_create(
            session=session,
            frequency=frequency,
            defaults={
                'threshold_db': threshold_db,
                'is_completed': True,
                'current_db': threshold_db,
                'no_response': False,
            },
        )

    def create_completed(self, session: TestSession, frequency: int, threshold_db: float) -> None:
        HearingResult.objects.create(
            session=session,
            frequency=frequency,
            threshold_db=threshold_db,
            current_db=threshold_db,
            is_completed=True,
        )

    def clear_threshold(self, session_id: int, frequency: int) -> None:
        """يمسح نتيجة تردد قبل إعادة فحصه."""
        HearingResult.objects.filter(session_id=session_id, frequency=frequency).update(
            threshold_db=None, is_completed=False, no_response=False,
        )

    def completed_thresholds(self, session: TestSession) -> dict:
        """{التردد: العتبة} للنتائج المكتملة في الجلسة."""
        return {
            r.frequency: r.threshold_db
            for r in session.results.filter(is_completed=True)
        }

    def no_response_frequencies(self, session: TestSession) -> set[int]:
        """ترددات الجلسة المكتملة بـ "لا استجابة"."""
        return set(
            session.results.filter(is_completed=True, no_response=True)
            .values_list('frequency', flat=True)
        )

    def progress(self, session: TestSession) -> tuple[int, int]:
        """(عدد صفوف الجلسة، عدد المكتمل منها)."""
        return session.results.count(), session.results.filter(is_completed=True).count()
