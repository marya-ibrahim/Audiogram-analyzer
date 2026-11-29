from datetime import timedelta
from pathlib import Path

from decouple import config
from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent

# ── البيئة (تُقرأ من متغيرات البيئة أو من ملف backend/.env — انظر .env.example) ──
_DEV_SECRET_KEY = 'dev-secret-key-change-in-production'
SECRET_KEY = config('SECRET_KEY', default=_DEV_SECRET_KEY)
DEBUG = config('DEBUG', default=True, cast=bool)
ALLOWED_HOSTS = [h.strip() for h in config('ALLOWED_HOSTS', default='*').split(',') if h.strip()]
# مطلوب فقط إن استُخدمت لوحة /admin/ عبر رابط HTTPS خارجي (نفق أو استضافة)
CSRF_TRUSTED_ORIGINS = [o.strip() for o in config('CSRF_TRUSTED_ORIGINS', default='').split(',') if o.strip()]

# Render tells the app its own public address; trust it automatically.
_render_host = config('RENDER_EXTERNAL_HOSTNAME', default='')
if _render_host:
    if _render_host not in ALLOWED_HOSTS and '*' not in ALLOWED_HOSTS:
        ALLOWED_HOSTS.append(_render_host)
    _render_origin = 'https://' + _render_host
    if _render_origin not in CSRF_TRUSTED_ORIGINS:
        CSRF_TRUSTED_ORIGINS.append(_render_origin)

# حماية: لا يُسمح بالإقلاع خارج وضع التطوير بالمفتاح السري الافتراضي المعروف
if not DEBUG and SECRET_KEY == _DEV_SECRET_KEY:
    raise ImproperlyConfigured(
        'DEBUG=False يتطلب SECRET_KEY خاصاً بك (متغير بيئة أو ملف backend/.env). '
        'ولّد مفتاحاً بالأمر: python -c "from django.core.management.utils import get_random_secret_key as g; print(g())"'
    )

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'rest_framework',
    'rest_framework_simplejwt',
    'corsheaders',
    'audio_engine',
    'users',
]

MIDDLEWARE = [
    'corsheaders.middleware.CorsMiddleware',
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'audiogram.urls'
WSGI_APPLICATION = 'audiogram.wsgi.application'

AUTH_USER_MODEL = 'users.User'

CORS_ALLOW_ALL_ORIGINS = DEBUG  # في الإنتاج يجب تحديد الأصول

# Local: SQLite. Hosted: set DATABASE_URL (PostgreSQL) so data survives deploys.
_database_url = config('DATABASE_URL', default='')
if _database_url:
    import dj_database_url
    DATABASES = {
        'default': dj_database_url.parse(_database_url, conn_max_age=600)
    }
else:
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.sqlite3',
            'NAME': BASE_DIR / 'db.sqlite3',
        }
    }

# Behind the host's HTTPS proxy (Render, PythonAnywhere, a tunnel)
if not DEBUG:
    SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')

REST_FRAMEWORK = {
    'DEFAULT_AUTHENTICATION_CLASSES': [
        'rest_framework_simplejwt.authentication.JWTAuthentication',
    ],
    'DEFAULT_PERMISSION_CLASSES': [
        'rest_framework.permissions.IsAuthenticated',
    ],
    'DEFAULT_RENDERER_CLASSES': [
        'rest_framework.renderers.JSONRenderer',
    ],
    'EXCEPTION_HANDLER': 'common.exception_handler.service_exception_handler',
}

# Allow login with email instead of username
SIMPLE_JWT = {
    'USER_ID_FIELD': 'id',
    'USER_ID_CLAIM': 'user_id',
    # الافتراضي 5 دقائق يقطع جلسة فحص طويلة؛ 60 دقيقة تطابق tokenExpiry في إعدادات التطبيق
    'ACCESS_TOKEN_LIFETIME': timedelta(minutes=60),
    'REFRESH_TOKEN_LIFETIME': timedelta(days=7),
}

# Disable password validators in development
AUTH_PASSWORD_VALIDATORS = [] if DEBUG else [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator'},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

# ── معايرة الصوت (انظر audio_engine/domain/tone_generator.py) ──────────
# FULL_SCALE_SPL: مستوى الصوت (dB SPL) الذي تُخرجه السماعة عند أقصى إشارة بمستوى صوت ثابت
#                 للجهاز — يُقاس لكل سماعة. RETSPL: تعديل اختياري لجدول التصحيح لكل تردد.
AUDIO_CALIBRATION = {
    'FULL_SCALE_SPL': config('AUDIO_FULL_SCALE_SPL', default=94.0, cast=float),
    'RETSPL': {},
}

STATIC_URL = '/static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'
STORAGES = {
    'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
    'staticfiles': {'BACKEND': 'whitenoise.storage.CompressedStaticFilesStorage'},
}
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'
LANGUAGE_CODE = 'en-us'
TIME_ZONE = 'Asia/Riyadh'
USE_TZ = True