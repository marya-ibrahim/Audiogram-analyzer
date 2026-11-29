"""
طبقة العرض (Presentation): استقبال الطلب، التحقق من المدخلات، استدعاء خدمة واحدة،
وإرجاع الاستجابة. لا استعلامات ORM ولا منطق أعمال هنا — راجع services/.
أخطاء الخدمات (404/400/403) يحوّلها common.exception_handler تلقائياً.
"""
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from ..services import (
    AdaptiveTestService,
    AudiogramService,
    ClassificationService,
    HistoryService,
    SessionService,
    ToneService,
)
from .serializers import TestSessionSerializer, ToneRequestSerializer


class GenerateToneView(APIView):
    """POST /api/audio/generate-tone/"""
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = ToneRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return Response(ToneService().generate(**serializer.validated_data))


class TestSessionView(APIView):
    """
    POST /api/audio/sessions/      — إنشاء جلسة
    GET  /api/audio/sessions/{id}/ — عرض جلسة
    DELETE /api/audio/sessions/{id}/ — حذف جلسة المستخدم (204)
    كلاهما يُرجع next_tone: النغمة التي يجب عزفها الآن {frequency, db} (أو null إن اكتملت).
    """
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = TestSessionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        session = SessionService().create_session(request.user, serializer.validated_data)
        data = TestSessionSerializer(session).data
        data['next_tone'] = AdaptiveTestService().current_tone(request.user, session.id)
        return Response(data, status=status.HTTP_201_CREATED)

    def get(self, request, session_id):
        session = SessionService().get_session(request.user, session_id)
        data = TestSessionSerializer(session).data
        data['next_tone'] = AdaptiveTestService().current_tone(request.user, session.id)
        return Response(data)

    def delete(self, request, session_id):
        SessionService().delete_session(request.user, session_id)
        return Response(status=status.HTTP_204_NO_CONTENT)


class RecordResponseView(APIView):
    """POST /api/audio/sessions/{id}/respond/"""
    permission_classes = [IsAuthenticated]

    def post(self, request, session_id):
        result = AdaptiveTestService().record_response(
            request.user, session_id, request.data.get('heard')
        )
        return Response(result)


class SessionEventsView(APIView):
    """GET /api/audio/sessions/{id}/events/ — مسار الفحص: كل نغمة وإجابتها بالترتيب"""
    permission_classes = [IsAuthenticated]

    def get(self, request, session_id):
        return Response(AdaptiveTestService().session_events(request.user, session_id))


class RetestFrequencyView(APIView):
    """POST /api/audio/sessions/{id}/retest/   {"frequency": 1000}"""
    permission_classes = [IsAuthenticated]

    def post(self, request, session_id):
        return Response(AdaptiveTestService().retest_frequency(
            request.user, session_id, request.data.get('frequency')
        ))


class ThresholdSubmitView(APIView):
    """POST /api/audio/sessions/{id}/threshold/"""
    permission_classes = [IsAuthenticated]

    def post(self, request, session_id):
        frequency = request.data.get('frequency')
        threshold_db = request.data.get('threshold_db')
        SessionService().submit_threshold(request.user, session_id, frequency, threshold_db)
        return Response({'ok': True, 'frequency': frequency, 'threshold_db': threshold_db})


class SaveResultsView(APIView):
    """POST /api/audio/results/"""
    permission_classes = [IsAuthenticated]

    def post(self, request):
        data = SessionService().save_manual_results(
            request.user,
            ear=request.data.get('ear'),
            session_type=request.data.get('session_type', 'air'),
            thresholds=request.data.get('thresholds', {}),
        )
        return Response(data, status=status.HTTP_201_CREATED)


class MyHistoryView(APIView):
    """GET /api/audio/my-history/"""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(HistoryService().my_history(request.user))


class ClassifyView(APIView):
    """GET /api/audio/sessions/{id}/classify/"""
    permission_classes = [IsAuthenticated]

    def get(self, request, session_id):
        return Response(ClassificationService().classify_session(request.user, session_id))


class AudiogramRenderView(APIView):
    """GET /api/audio/sessions/{id}/audiogram/"""
    permission_classes = [IsAuthenticated]

    def get(self, request, session_id):
        return Response(AudiogramService().render_session(request.user, session_id))


class CombinedAudiogramView(APIView):
    """GET /api/audio/sessions/{id}/audiogram/combined/"""
    permission_classes = [IsAuthenticated]

    def get(self, request, session_id):
        return Response(
            AudiogramService().render_combined_for_bone_session(request.user, session_id)
        )


class SessionHistoryView(APIView):
    """GET /api/audio/history/  و  GET /api/audio/users/{id}/history/"""
    permission_classes = [IsAuthenticated]

    def get(self, request, user_id=None):
        sessions = HistoryService().patient_sessions(request.user, user_id)
        return Response(TestSessionSerializer(sessions, many=True).data)
