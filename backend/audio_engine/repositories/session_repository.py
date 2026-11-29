from ..models import TestSession


class SessionRepository:
    """الوصول إلى جدول TestSession — الاستعلامات فقط، بلا منطق أعمال."""

    def create(self, **fields) -> TestSession:
        return TestSession.objects.create(**fields)

    def get_for_patient(self, session_id: int, patient) -> TestSession | None:
        return TestSession.objects.filter(id=session_id, patient=patient).first()

    def get_bone_for_patient(self, session_id: int, patient) -> TestSession | None:
        return TestSession.objects.filter(
            id=session_id, patient=patient, session_type='bone'
        ).first()

    def latest_completed_air(self, patient, ear: str) -> TestSession | None:
        return (
            TestSession.objects
            .filter(patient=patient, ear=ear, session_type='air', status='completed')
            .order_by('-created_at')
            .first()
        )

    def list_completed_for_patient(self, patient_id: int):
        return (
            TestSession.objects
            .filter(patient_id=patient_id, status='completed')
            .prefetch_related('results')
            .order_by('-created_at')
        )

    def bone_followup_for(self, air_session: TestSession) -> TestSession | None:
        """الجلسة العظمية التي أُنشئت بعد جلسة هوائية لنفس المريض والأذن (إن وُجدت)."""
        return (
            TestSession.objects
            .filter(patient=air_session.patient, ear=air_session.ear, session_type='bone',
                    created_at__gte=air_session.created_at)
            .order_by('created_at')
            .first()
        )

    def delete(self, session: TestSession) -> None:
        """Deletes the session; its results and events go with it (CASCADE)."""
        session.delete()

    def mark_active(self, session: TestSession) -> None:
        session.status = 'active'
        session.save()

    def mark_completed(self, session: TestSession) -> None:
        session.status = 'completed'
        session.save()
