from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler

from .exceptions import ServiceError


def service_exception_handler(exc, context):
    """
    يحوّل ServiceError إلى {'error': message} بنفس الشكل الذي كانت تعيده الـ views سابقاً،
    ويترك باقي الأخطاء (401 / 400 للـ serializers ...) لمعالج DRF الافتراضي.
    """
    if isinstance(exc, ServiceError):
        return Response({'error': exc.message}, status=exc.status_code)
    return drf_exception_handler(exc, context)
