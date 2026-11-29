"""
قبول صيغتين لبيانات الدخول في نفس الطلب (طبقة العرض فقط — تخص شكل الطلب لا منطق الأعمال):

  الحالية:  { "identifier": "...", "password": "..." }
  القديمة:  { "credentials": base64('{"identifier": "...", "password": "..."}') }

الصيغة القديمة تستعملها الواجهات/الـ APK المبنية على الباك إند القديم.
"""
import base64
import binascii
import json


def normalize_credentials(data) -> dict:
    """يُرجع نسخة من بيانات الطلب فيها identifier و password مباشرة أياً كانت الصيغة."""
    normalized = dict(data.items()) if hasattr(data, 'items') else {}
    encoded = normalized.pop('credentials', None)
    if not encoded or (normalized.get('identifier') and normalized.get('password')):
        return normalized
    try:
        decoded = json.loads(base64.b64decode(encoded, validate=True).decode('utf-8'))
    except (binascii.Error, ValueError, UnicodeDecodeError):
        return normalized  # صيغة غير صالحة → سيرفض الـ serializer الطلب لنقص الحقول
    if isinstance(decoded, dict):
        for key in ('identifier', 'password'):
            if decoded.get(key) and not normalized.get(key):
                normalized[key] = decoded[key]
    return normalized
