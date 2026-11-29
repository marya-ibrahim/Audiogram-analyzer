# التوافق مع تطبيق الـ APK

## الدخول والتسجيل بالصيغتين
`POST /api/auth/login/` و `POST /api/users/register/` يقبلان:
- الصيغة الحالية: `{ "identifier": "...", "password": "..." }`
- الصيغة القديمة: `{ "credentials": base64('{"identifier":"...","password":"..."}') }`

ورد الدخول يحمل حقول الواجهتين معاً: `name` و`phone` للحالية، و`username` و`first_name` و`last_name` و`role` للقديمة.
فك الصيغة القديمة موجود في `users/api/credentials.py`، أي في طبقة العرض، لأنه يخص شكل الطلب فقط.

**الاختبارات:** 9 اختبارات جديدة في `users/tests/test_credentials_formats.py`، والمجموع 174.

## تشغيل السيرفر ليصل إليه الجوال (بدون Render)
```
python manage.py migrate
python manage.py runserver 0.0.0.0:8000
```
- الجوال والكمبيوتر على نفس الشبكة: عنوان الباك إند في الواجهة هو `http://<IP الكمبيوتر>:8000/api`.
- `ALLOWED_HOSTS` يقبل أي عنوان افتراضياً، ولا حاجة لـ CORS في تطبيق الجوال.
- للتشغيل بأكثر من عملية: `gunicorn audiogram.wsgi -w 4 -b 0.0.0.0:8000`، وهو آمن الآن بفضل سجل الأحداث (`EVENT_LOG.md`).

## ما على الواجهة قبل بناء الـ APK
- `src/config/index.js`: ضبط `baseURL` على عنوان السيرفر، فهو حالياً `10.0.2.2` ويعمل على المحاكي فقط.
- السماح بـ HTTP في Android إن لم يكن الاتصال HTTPS.
