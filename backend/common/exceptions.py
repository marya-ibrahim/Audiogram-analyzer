"""
أخطاء طبقة الخدمات.

الخدمات (services) لا تعرف شيئاً عن HTTP: ترفع هذه الاستثناءات فقط،
ويحوّلها common.exception_handler إلى استجابة {'error': <message>} المناسبة.
"""


class ServiceError(Exception):
    """أساس كل أخطاء الخدمات."""

    status_code = 400
    default_message = "حدث خطأ"

    def __init__(self, message: str | None = None):
        self.message = message or self.default_message
        super().__init__(self.message)


class BadRequestError(ServiceError):
    status_code = 400


class PermissionDeniedError(ServiceError):
    status_code = 403
    default_message = "غير مصرح"


class NotFoundError(ServiceError):
    status_code = 404
