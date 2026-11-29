from ..models import User


class UserRepository:
    """الوصول إلى جدول المستخدمين — الاستعلامات فقط، بلا منطق أعمال."""

    def get_by_id(self, user_id: int) -> User | None:
        return User.objects.filter(id=user_id).first()

    def find_by_email(self, email: str) -> User | None:
        return User.objects.filter(email__iexact=email).first()

    def find_by_phone(self, phone: str) -> User | None:
        return User.objects.filter(phone_number=phone).first()

    def email_exists(self, email: str) -> bool:
        return User.objects.filter(email__iexact=email).exists()

    def phone_exists(self, phone: str) -> bool:
        return User.objects.filter(phone_number=phone).exists()

    def username_exists(self, username: str) -> bool:
        return User.objects.filter(username=username).exists()

    def create_with_password(self, password: str, **fields) -> User:
        user = User(**fields)
        user.set_password(password)
        user.save()
        return user

    def update(self, user: User, **fields) -> User:
        for attr, value in fields.items():
            setattr(user, attr, value)
        user.save()
        return user

    def delete(self, user: User) -> None:
        user.delete()
