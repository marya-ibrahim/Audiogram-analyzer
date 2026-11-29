import re

from common.exceptions import NotFoundError, PermissionDeniedError

from ..repositories import UserRepository
from . import identifiers

ROLE_AUDIOLOGIST = 'audiologist'


class UserService:
    """تسجيل المستخدمين وإدارة حساباتهم وصلاحيات الوصول إليها."""

    def __init__(self, users: UserRepository | None = None):
        self.users = users or UserRepository()

    # ── التسجيل ──────────────────────────────────────────────────

    def identifier_in_use(self, identifier: str) -> str | None:
        """رسالة الخطأ إن كان الإيميل/الهاتف مسجلاً مسبقاً، وإلا None."""
        if identifiers.is_email(identifier) and self.users.email_exists(identifier):
            return 'This email is already registered.'
        if identifiers.is_phone(identifier) and self.users.phone_exists(identifier):
            return 'This phone number is already registered.'
        return None

    def register(self, name: str, identifier: str, password: str):
        username = self._unique_username(name)
        if identifiers.is_email(identifier):
            fields = {'username': username, 'email': identifier, 'first_name': name}
        else:
            fields = {'username': username, 'phone_number': identifier, 'first_name': name}
        return self.users.create_with_password(password, **fields)

    def _unique_username(self, name: str) -> str:
        base = re.sub(r'[^a-zA-Z0-9]', '', name.lower()) or 'user'
        username = base
        counter = 1
        while self.users.username_exists(username):
            username = f'{base}{counter}'
            counter += 1
        return username

    # ── الحساب ───────────────────────────────────────────────────

    def update_profile(self, user, data: dict):
        return self.users.update(user, **data)

    def get_user(self, requester, user_id: int):
        self._ensure_self_or_audiologist(requester, user_id)
        return self._get_or_404(user_id)

    def delete_user(self, requester, user_id: int) -> None:
        self._ensure_self_or_audiologist(requester, user_id)
        self.users.delete(self._get_or_404(user_id))

    # ── internals ────────────────────────────────────────────────

    @staticmethod
    def _ensure_self_or_audiologist(requester, user_id: int) -> None:
        if requester.role != ROLE_AUDIOLOGIST and requester.id != user_id:
            raise PermissionDeniedError()

    def _get_or_404(self, user_id: int):
        user = self.users.get_by_id(user_id)
        if user is None:
            raise NotFoundError('المستخدم غير موجود')
        return user
