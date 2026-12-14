import os

SECRET_KEY = os.environ["DJANGO_SECRET_KEY"]
DEBUG = False
ALLOWED_HOSTS = os.getenv("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")
ROOT_URLCONF = "studio_db.urls"
WSGI_APPLICATION = "studio_db.wsgi.application"
INSTALLED_APPS = [
    "studio_db",
    "rest_framework",
    "django_filters",
    "drf_spectacular",
    "accounts",
    "catalog",
    "schedule",
    "appointments",
    "inventory",
    "reports",
]
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
USE_TZ = True
TIME_ZONE = "Europe/Moscow"

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.getenv("DB_NAME", "studio"),
        "USER": os.environ["DB_USER"],
        "PASSWORD": os.environ["DB_PASSWORD"],
        "HOST": os.getenv("DB_HOST", "db"),
        "PORT": os.getenv("DB_PORT", "5432"),
        "OPTIONS": {"options": "-c search_path=studio,public"},
    }
}

REST_FRAMEWORK = {
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_FILTER_BACKENDS": [
        "django_filters.rest_framework.DjangoFilterBackend",
        "rest_framework.filters.OrderingFilter",
    ],
    "DEFAULT_PAGINATION_CLASS": "api.pagination.StandardPagination",
    "PAGE_SIZE": 20,
    "EXCEPTION_HANDLER": "api.exception_handler.exception_handler",
    "UNAUTHENTICATED_USER": None,
    "UNAUTHENTICATED_TOKEN": None,
    "DEFAULT_AUTHENTICATION_CLASSES": ["accounts.authentication.JWTAuthentication"],
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
}

SPECTACULAR_SETTINGS = {
    "TITLE": "Studio API",
    "VERSION": "1.0.0",
    "DESCRIPTION": (
        "Ошибки БД переводятся в HTTP-коды: 23P01 ⭢ 409 (пересечение по времени), "
        "U0001 ⭢ 422 (вне рабочего интервала), U0002 ⭢ 422 (услуга не назначена мастеру), "
        "U0003 ⭢ 409 (недопустимый переход статуса), U0004 ⭢ 422 (нет материала), "
        "U0005 ⭢ 403 (журнал склада неизменяем), U0006 ⭢ 422 (нет цены), "
        "23514 ⭢ 400, 23505 ⭢ 409, 23503 ⭢ 409. В ответе есть поля detail и code."
    ),
    "SERVE_INCLUDE_SCHEMA": False,
}

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": ["django.template.context_processors.request"],
        },
    }
]

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "loggers": {"django.request": {"handlers": ["console"], "level": "ERROR"}},
}

JWT_LIFETIME_MINUTES = int(os.getenv("JWT_LIFETIME_MINUTES", "60"))
