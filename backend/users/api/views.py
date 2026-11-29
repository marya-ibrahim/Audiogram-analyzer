"""
طبقة العرض (Presentation) لتطبيق users — لا استعلامات ولا منطق أعمال هنا؛
راجع services/ (المنطق) و repositories/ (الاستعلامات).
"""
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import InvalidToken, TokenError
from rest_framework_simplejwt.views import TokenObtainPairView

from ..services import UserService
from .credentials import normalize_credentials
from .serializers import RegisterSerializer, UserSerializer
from .token_serializer import EmailOrPhoneTokenSerializer


class LoginView(TokenObtainPairView):
    """
    POST /api/auth/login/ — دخول بإيميل أو هاتف + كلمة مرور.
    يقبل { identifier, password } أو الصيغة القديمة { credentials: base64(...) }.
    """
    serializer_class = EmailOrPhoneTokenSerializer

    def post(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=normalize_credentials(request.data))
        try:
            serializer.is_valid(raise_exception=True)
        except TokenError as exc:
            raise InvalidToken(exc.args[0])
        return Response(serializer.validated_data, status=status.HTTP_200_OK)


class RegisterView(APIView):
    """
    POST /api/users/register/ — تسجيل مستخدم جديد.
    يقبل { name, identifier, password } أو الصيغة القديمة { name, credentials: base64(...) }.
    """
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = RegisterSerializer(data=normalize_credentials(request.data))
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        return Response(UserSerializer(user).data, status=status.HTTP_201_CREATED)


class UserProfileView(APIView):
    """GET/PUT /api/users/me/ — عرض وتعديل بيانات المستخدم الحالي"""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(UserSerializer(request.user).data)

    def put(self, request):
        serializer = UserSerializer(request.user, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        user = UserService().update_profile(request.user, serializer.validated_data)
        return Response(UserSerializer(user).data)


class UserDetailView(APIView):
    """GET/DELETE /api/users/{id}/ — لصاحب الحساب أو أخصائي السمع"""
    permission_classes = [IsAuthenticated]

    def get(self, request, user_id):
        user = UserService().get_user(request.user, user_id)
        return Response(UserSerializer(user).data)

    def delete(self, request, user_id):
        UserService().delete_user(request.user, user_id)
        return Response({'message': 'تم حذف المستخدم بنجاح'})
