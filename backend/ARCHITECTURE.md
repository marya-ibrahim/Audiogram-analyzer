# معمارية الـ Backend (Layered Architecture)

اتجاه الاعتماد من الأعلى إلى الأسفل فقط، ولا تعرف أي طبقة شيئاً عمّا فوقها:

```
 HTTP request
     │
     ▼
 ┌─────────────────────────────────────────────┐
 │ api/            (Presentation)              │  views · serializers · urls
 └──────────────┬──────────────────────────────┘
                ▼
 ┌─────────────────────────────────────────────┐
 │ services/       (Application / Business)    │  تنسيق العمليات + الصلاحيات
 └───────┬─────────────────────────┬───────────┘
         ▼                         ▼
 ┌───────────────────┐   ┌─────────────────────┐
 │ repositories/     │   │ domain/             │  قواعد صرفة بلا Django:
 │ (Data access)     │   │ (Core logic)        │  تصنيف · خوارزميات · رسم · نغمات
 └─────────┬─────────┘   └─────────────────────┘
           ▼
 ┌───────────────────┐
 │ models.py (ORM)   │  تعريف الجداول فقط
 └───────────────────┘
```

| الطبقة | المسؤولية | ممنوع فيها |
|---|---|---|
| `api/` | استقبال الطلب، التحقق من شكل المدخلات، استدعاء **خدمة واحدة**، إرجاع الرد | استعلامات ORM، منطق أعمال |
| `services/` | تسلسل العمليات، قواعد الصلاحيات، رفع أخطاء الأعمال (`common.exceptions`) | `rest_framework`، معرفة HTTP |
| `repositories/` | كل استعلامات قاعدة البيانات | منطق أعمال |
| `domain/` | التصنيف السمعي، خوارزميات Hughson-Westlake و GPC، بيانات الرسم، توليد النغمات | `django` بكل أشكاله |
| `models.py` | تعريف الجداول والعلاقات | منطق أعمال واستعلامات |

## الهيكل

```
backend/
├── audiogram/            إعدادات المشروع (settings, urls, wsgi)
├── common/               أخطاء الخدمات + معالج الأخطاء الموحّد
├── audio_engine/
│   ├── models.py
│   ├── domain/           classification · audiogram_renderer · tone_generator ·
│   │                     session_manager · constants · strategies/ (+ gpc_engine/)
│   ├── repositories/     session_repository · result_repository
│   ├── services/         session · testing(adaptive) · classification ·
│   │                     audiogram · history · tone · active_sessions
│   ├── api/              views · serializers · urls
│   └── tests/
└── users/
    ├── models.py
    ├── repositories/     user_repository
    ├── services/         user_service · auth_service · identifiers
    ├── api/              views · serializers · token_serializer · urls
    └── tests/
```

## أين أضع الكود الجديد؟

- **endpoint جديد** ← `api/views.py` + `api/urls.py`، والمنطق في خدمة.
- **قاعدة سمعية/خوارزمية جديدة** ← `domain/` (وسجّلها في `strategies/factory.py` إن كانت خوارزمية).
- **استعلام جديد** ← دالة في الـ repository المناسب.
- **خطأ يراه المستخدم** ← ارفع `NotFoundError` / `BadRequestError` / `PermissionDeniedError` من الخدمة،
  فيتحول تلقائياً إلى `{"error": "..."}` بالـ status المناسب.

## الحماية من التراجع

`audio_engine/tests/test_architecture.py` يفحص الاستيرادات ويفشل إن استورد أحدهم
`rest_framework` داخل خدمة، أو `django` داخل `domain/`، أو ما شابه.
الخدمات تقبل المستودعات في الـ constructor، فتُختبر بلا قاعدة بيانات (`tests/test_services.py`).

## تشغيل الاختبارات

```bash
pytest            # كل الاختبارات (audio_engine + users)
```
