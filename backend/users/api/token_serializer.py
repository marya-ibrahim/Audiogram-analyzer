from rest_framework import serializers
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer

from ..services import AuthService, InvalidCredentialsError


class EmailOrPhoneTokenSerializer(TokenObtainPairSerializer):
    """Login with email OR phone number + password."""

    username_field = 'identifier'

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['identifier'] = serializers.CharField()
        self.fields.pop('username', None)

    def validate(self, attrs):
        try:
            user = AuthService().authenticate(
                identifier=attrs.get('identifier', ''),
                password=attrs.get('password', ''),
            )
        except InvalidCredentialsError as exc:
            raise serializers.ValidationError({exc.field: exc.message})

        refresh = self.get_token(user)
        return {
            'refresh': str(refresh),
            'access':  str(refresh.access_token),
            'user': {
                'id':    user.id,
                'name':  user.first_name or user.username,
                'email': user.email,
                'phone': user.phone_number,
                # حقول الواجهة القديمة
                'username':   user.username,
                'first_name': user.first_name,
                'last_name':  user.last_name,
                'role':       user.role,
            }
        }
