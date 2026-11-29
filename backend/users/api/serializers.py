from rest_framework import serializers

from ..models import User
from ..services import UserService
from ..services import identifiers


class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ['id', 'username', 'email', 'first_name', 'last_name', 'phone_number', 'role']
        # role للقراءة فقط: وإلا استطاع أي مريض ترقية نفسه إلى audiologist عبر PUT /users/me/
        read_only_fields = ['id', 'role']


class RegisterSerializer(serializers.Serializer):
    """
    التسجيل بـ: اسم + (إيميل أو هاتف) + باسورد
    حقل واحد 'identifier' يقبل إيميل أو رقم هاتف
    """
    name       = serializers.CharField(max_length=150)
    identifier = serializers.CharField(max_length=150, help_text='Email or phone number')
    password   = serializers.CharField(write_only=True, min_length=6)

    def validate_identifier(self, value):
        value = value.strip()
        if not identifiers.is_email(value) and not identifiers.is_phone(value):
            raise serializers.ValidationError('Enter a valid email or phone number.')
        in_use_message = UserService().identifier_in_use(value)
        if in_use_message:
            raise serializers.ValidationError(in_use_message)
        return value

    def create(self, validated_data):
        return UserService().register(
            name=validated_data['name'],
            identifier=validated_data['identifier'],
            password=validated_data['password'],
        )
