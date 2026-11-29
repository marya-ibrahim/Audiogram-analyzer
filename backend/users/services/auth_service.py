from ..repositories import UserRepository
from . import identifiers


class InvalidCredentialsError(Exception):
    """بيانات دخول خاطئة؛ field هو الحقل الذي يُنسب إليه الخطأ في الاستجابة."""

    def __init__(self, field: str, message: str):
        self.field = field
        self.message = message
        super().__init__(message)


class AuthService:
    """التحقق من بيانات الدخول (إيميل أو هاتف + كلمة مرور)."""

    def __init__(self, users: UserRepository | None = None):
        self.users = users or UserRepository()

    def authenticate(self, identifier: str, password: str):
        identifier = identifier.strip()

        if identifiers.is_email(identifier):
            user = self.users.find_by_email(identifier)
        else:
            user = self.users.find_by_phone(identifier)

        if not user:
            raise InvalidCredentialsError('identifier', 'No account found with this email or phone.')
        if not user.check_password(password):
            raise InvalidCredentialsError('password', 'Incorrect password.')
        if not user.is_active:
            raise InvalidCredentialsError('identifier', 'This account is inactive.')
        return user
