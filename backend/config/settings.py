"""Django settings. Everything environment-specific comes from environment variables."""

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

DEBUG = os.environ.get("DJANGO_DEBUG", "0") == "1"

SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "")
if not SECRET_KEY:
    if not DEBUG and os.environ.get("DJANGO_ALLOW_INSECURE_KEY") != "1":
        raise RuntimeError("Set DJANGO_SECRET_KEY (or DJANGO_DEBUG=1 for local development).")
    SECRET_KEY = "insecure-development-key-do-not-use-in-production"

ALLOWED_HOSTS = [h for h in os.environ.get("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",") if h]

INSTALLED_APPS = [
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.postgres",
    "rest_framework",
    "apps.core",
    "apps.accounts",
    "apps.org",
    "apps.shifts",
    "apps.people",
    "apps.rostering",
    "apps.leave",
    "apps.attendance",
    "apps.expenses",
    "apps.assets",
    "apps.checklists",
    "apps.comms",
    "apps.talent",
    "apps.payroll",
]

# Order matters: TenantMiddleware must run after sessions (it reads the tenant from the
# session) and before authentication (loading the user is already tenant-scoped).
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "common.middleware.TenantMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.environ.get("POSTGRES_DB", "orbithr"),
        # The runtime role must NOT be a superuser and must NOT have BYPASSRLS,
        # otherwise row-level security does nothing. See docs/adr/0002-tenancy.md.
        "USER": os.environ.get("POSTGRES_USER", "orbit"),
        "PASSWORD": os.environ.get("POSTGRES_PASSWORD", "orbit"),
        "HOST": os.environ.get("POSTGRES_HOST", "localhost"),
        "PORT": os.environ.get("POSTGRES_PORT", "5432"),
        # Each request runs in one transaction; the tenant setting is transaction-local.
        "ATOMIC_REQUESTS": True,
    }
}

AUTH_USER_MODEL = "accounts.User"
AUTHENTICATION_BACKENDS = ["apps.accounts.backends.TenantBackend"]
# Usernames are unique per tenant, not globally (see apps/accounts/models.py).
SILENCED_SYSTEM_CHECKS = ["auth.E003", "auth.W004"]

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 10}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["rest_framework.authentication.SessionAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 50,
}

SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_SECURE = not DEBUG
CSRF_TRUSTED_ORIGINS = [o for o in os.environ.get("DJANGO_CSRF_TRUSTED_ORIGINS", "").split(",") if o]

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
LANGUAGE_CODE = "en-in"
TIME_ZONE = "Asia/Kolkata"
USE_TZ = True

# Uploaded papers. Private: there is deliberately no MEDIA_URL and no route that serves this folder.
MEDIA_ROOT = os.environ.get("ORBIT_FILES_DIR", str(BASE_DIR / "private_files"))

# Keys for encrypted columns, newest first (comma separated). Make one with:
#   python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
# Where the punch gateway leaves punches for the worker (`manage.py consume_punches`).
REDIS_URL = os.environ.get("REDIS_URL", "redis://localhost:6379/0")
PUNCH_STREAM = os.environ.get("PUNCH_STREAM", "punches")

FIELD_ENCRYPTION_KEYS = [k.strip() for k in os.environ.get("ORBIT_FIELD_KEYS", "").split(",") if k.strip()]
