"""
اختبارات خدمات المستخدمين بدون قاعدة بيانات (مستودع وهمي).
"""
from types import SimpleNamespace

import pytest

from common.exceptions import NotFoundError, PermissionDeniedError
from users.services import AuthService, InvalidCredentialsError, UserService


class FakeUsers:
    def __init__(self, existing_usernames=(), emails=(), phones=(), user=None):
        self.usernames = set(existing_usernames)
        self.emails = set(emails)
        self.phones = set(phones)
        self.user = user
        self.created = None
        self.deleted = None

    def username_exists(self, username):
        return username in self.usernames

    def email_exists(self, email):
        return email in self.emails

    def phone_exists(self, phone):
        return phone in self.phones

    def create_with_password(self, password, **fields):
        self.created = (password, fields)
        return SimpleNamespace(**fields)

    def find_by_email(self, email):
        return self.user

    def find_by_phone(self, phone):
        return self.user

    def get_by_id(self, user_id):
        return self.user

    def delete(self, user):
        self.deleted = user


def make_user(password='secret1', active=True):
    return SimpleNamespace(
        id=1, role='patient', is_active=active,
        check_password=lambda p: p == password,
    )


# ── UserService.register ────────────────────────────────────────

def test_register_generates_unique_username():
    repo = FakeUsers(existing_usernames={'leen', 'leen1'})
    UserService(repo).register('Leen', 'a@b.com', 'secret1')
    assert repo.created[1]['username'] == 'leen2'


def test_register_with_email_sets_email_field():
    repo = FakeUsers()
    UserService(repo).register('Sam', 'a@b.com', 'secret1')
    assert repo.created[1]['email'] == 'a@b.com' and 'phone_number' not in repo.created[1]


def test_register_with_phone_sets_phone_field():
    repo = FakeUsers()
    UserService(repo).register('Sam', '+963944123456', 'secret1')
    assert repo.created[1]['phone_number'] == '+963944123456'


def test_non_latin_name_falls_back_to_user():
    repo = FakeUsers()
    UserService(repo).register('ليان', 'a@b.com', 'secret1')
    assert repo.created[1]['username'] == 'user'


def test_identifier_in_use_messages():
    svc = UserService(FakeUsers(emails={'a@b.com'}, phones={'+963944123456'}))
    assert svc.identifier_in_use('a@b.com') == 'This email is already registered.'
    assert svc.identifier_in_use('+963944123456') == 'This phone number is already registered.'
    assert svc.identifier_in_use('new@b.com') is None


# ── UserService permissions ─────────────────────────────────────

def test_patient_cannot_view_other_user():
    with pytest.raises(PermissionDeniedError):
        UserService(FakeUsers(user=make_user())).get_user(SimpleNamespace(id=1, role='patient'), 2)


def test_audiologist_missing_user_is_not_found():
    with pytest.raises(NotFoundError):
        UserService(FakeUsers(user=None)).get_user(SimpleNamespace(id=9, role='audiologist'), 2)


def test_delete_self_allowed():
    repo = FakeUsers(user=make_user())
    UserService(repo).delete_user(SimpleNamespace(id=1, role='patient'), 1)
    assert repo.deleted is repo.user


# ── AuthService ─────────────────────────────────────────────────

def test_authenticate_unknown_account():
    with pytest.raises(InvalidCredentialsError) as e:
        AuthService(FakeUsers(user=None)).authenticate('x@y.com', 'p')
    assert e.value.field == 'identifier'


def test_authenticate_wrong_password():
    with pytest.raises(InvalidCredentialsError) as e:
        AuthService(FakeUsers(user=make_user())).authenticate('x@y.com', 'wrong')
    assert e.value.field == 'password'


def test_authenticate_inactive_account():
    with pytest.raises(InvalidCredentialsError) as e:
        AuthService(FakeUsers(user=make_user(active=False))).authenticate('x@y.com', 'secret1')
    assert e.value.field == 'identifier'


def test_authenticate_success_strips_identifier():
    user = make_user()
    assert AuthService(FakeUsers(user=user)).authenticate('  x@y.com ', 'secret1') is user
