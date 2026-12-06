"""
Django settings for the RiceMandi project.

One service: templates + JSON API share these models and these settings.
Local dev uses SQLite; production swaps in Postgres via DATABASE_URL.
"""

import os
import sys
from pathlib import Path

import dj_database_url
from decouple import RepositoryEnv, config
from django.core.exceptions import ImproperlyConfigured

# True while `manage.py test` is running. Several settings below branch on it,
# most importantly static file storage: the manifest backend raises
# "Missing staticfiles manifest entry" for every {% static %} tag because no
# collectstatic has run against the throwaway test database.
TESTING = "test" in sys.argv or bool(os.environ.get("PYTEST_CURRENT_TEST"))

# backend/ -- the folder that gets deployed to Render
BASE_DIR = Path(__file__).resolve().parent.parent

# frontend/ sits next to backend/ and owns all templates, static assets, and
# locale translation files.  Django is pointed at it via the three settings
# below so the two halves stay completely independent on disk.
FRONTEND_DIR = BASE_DIR.parent / "frontend"

# Load .env.local (e.g. written by `neon deploy` at the repo root) without
# overriding explicit process environment variables.
for _env_local in (BASE_DIR / ".env.local", BASE_DIR.parent / ".env.local"):
    if _env_local.is_file():
        for _k, _v in RepositoryEnv(str(_env_local)).data.items():
            os.environ.setdefault(_k, _v)

DEBUG = config("DEBUG", default=True, cast=bool)

# No insecure fallback key is provided here.  Set SECRET_KEY in your .env
# file for local development, and in the hosting provider's environment for
# production.  Generate one with:
#   python -c "import secrets; print(secrets.token_urlsafe(64))"
SECRET_KEY = config("SECRET_KEY", default="")

if not SECRET_KEY:
    if DEBUG or TESTING:
        # Dev convenience: auto-generate an ephemeral key so the server
        # starts without a .env file.  It rotates on every restart, which
        # invalidates sessions — perfectly acceptable locally.
        import secrets as _secrets
        SECRET_KEY = "django-insecure-dev-" + _secrets.token_urlsafe(40)
    else:
        raise ImproperlyConfigured(
            "SECRET_KEY must be set in the environment when DEBUG is False. "
            "Generate one with: python -c \"import secrets; print(secrets.token_urlsafe(64))\""
        )

ALLOWED_HOSTS = [
    h.strip()
    for h in config("ALLOWED_HOSTS", default="*").split(",")
    if h.strip()
]

CSRF_TRUSTED_ORIGINS = [
    o.strip()
    for o in config("CSRF_TRUSTED_ORIGINS", default="").split(",")
    if o.strip()
]


# ---------------------------------------------------------------- applications

INSTALLED_APPS = [
    # Project apps first so their templates override admin/third-party ones.
    "apps.core",
    "apps.accounts",
    "apps.market",
    "apps.chat",
    "apps.notifications",
    # Django
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # Third party
    "rest_framework",
    "rest_framework.authtoken",
    "drf_spectacular",
    "allauth",
    "allauth.account",
    "allauth.socialaccount",
    "allauth.socialaccount.providers.google",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.locale.LocaleMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    # Must sit after AuthenticationMiddleware: it reads request.user.
    "apps.accounts.middleware.LanguagePreferenceMiddleware",
    "allauth.account.middleware.AccountMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [FRONTEND_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                # Makes LANGUAGES and LANGUAGE_CODE available in every template.
                "django.template.context_processors.i18n",
                # Unread notification count for the navbar bell.
                "apps.core.context_processors.unread_notifications",
                # Feature flags (e.g. google_login_enabled) for templates.
                "apps.core.context_processors.site_settings",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"


# --------------------------------------------------------------------- database

# Neon provides a pooled URL (DATABASE_URL, via PgBouncer) for app traffic and
# a direct URL (DATABASE_URL_UNPOOLED) for migrations and admin tasks.
_DIRECT_DB_COMMANDS = {
    "migrate",
    "makemigrations",
    "showmigrations",
    "sqlmigrate",
    "inspectdb",
    "dbshell",
}
_use_direct_db = len(sys.argv) > 1 and sys.argv[1] in _DIRECT_DB_COMMANDS

if TESTING:
    _database_url = config("TEST_DATABASE_URL", default="")
elif _use_direct_db:
    _database_url = config("DATABASE_URL_UNPOOLED", default="") or config("DATABASE_URL", default="")
else:
    _database_url = config("DATABASE_URL", default="")

if _database_url:
    _db_config = dj_database_url.parse(
        _database_url,
        conn_max_age=600,
        conn_health_checks=True,
    )
    if "-pooler" in _db_config.get("HOST", ""):
        # PgBouncer transaction pooling does not support server-side cursors
        # or psycopg3 prepared statements across pooled transactions.
        _db_config["DISABLE_SERVER_SIDE_CURSORS"] = True
        _db_config.setdefault("OPTIONS", {})["prepare_threshold"] = None
    DATABASES = {"default": _db_config}
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
        }
    }

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# The custom user must be declared before the first migration is ever created.
AUTH_USER_MODEL = "accounts.User"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LOGIN_URL = "accounts:login"
# Goes via accounts:profile because Google users have no phone number yet.
# That view bounces straight to the dashboard once the profile is complete.
LOGIN_REDIRECT_URL = "accounts:profile"
LOGOUT_REDIRECT_URL = "core:home"

# django-allauth
AUTHENTICATION_BACKENDS = [
    "django.contrib.auth.backends.ModelBackend",
    "allauth.account.auth_backends.AuthenticationBackend",
]
SITE_ID = 1
ACCOUNT_LOGIN_METHODS = {"username"}
ACCOUNT_SIGNUP_FIELDS = ["username*", "password1*", "password2*"]
ACCOUNT_EMAIL_VERIFICATION = "none"

# Google OAuth
SOCIALACCOUNT_PROVIDERS = {
    "google": {
        "APP": {
            "client_id": config("GOOGLE_CLIENT_ID", default=""),
            "secret": config("GOOGLE_CLIENT_SECRET", default=""),
        },
        "SCOPE": ["profile", "email"],
        "AUTH_PARAMS": {"access_type": "online"},
    }
}

# Google users arrive without a phone number or a role. This adapter fills in
# safe defaults and leaves the rest to accounts:profile.
SOCIALACCOUNT_ADAPTER = "apps.accounts.adapters.RiceMandiSocialAccountAdapter"
# Create the account on the first Google sign-in instead of showing a form.
SOCIALACCOUNT_AUTO_SIGNUP = True
# Send the browser straight to Google on a GET. allauth otherwise renders an
# unstyled "Sign In Via Google / Continue" interstitial, which reads like a
# broken button on our themed login page.
SOCIALACCOUNT_LOGIN_ON_GET = True
# Google is only used to prove who you are. We never call a Google API, so the
# OAuth access token is not worth keeping in the database.
SOCIALACCOUNT_STORE_TOKENS = False


# ------------------------------------------------------------ internationalization

LANGUAGE_CODE = "en"

# Kannada first: it is the yard default. English is the fallback.
LANGUAGES = [
    ("kn", "ಕನ್ನಡ"),
    ("en", "English"),
]

LOCALE_PATHS = [FRONTEND_DIR / "locale"]

TIME_ZONE = "Asia/Kolkata"

USE_I18N = True

USE_TZ = True

# Email configuration
EMAIL_BACKEND = config(
    "EMAIL_BACKEND",
    default="django.core.mail.backends.console.EmailBackend" if DEBUG else "django.core.mail.backends.smtp.EmailBackend",
)
EMAIL_HOST = config("EMAIL_HOST", default="smtp.gmail.com")
EMAIL_PORT = config("EMAIL_PORT", default=587, cast=int)
EMAIL_USE_TLS = config("EMAIL_USE_TLS", default=True, cast=bool)
EMAIL_HOST_USER = config("EMAIL_HOST_USER", default="")
EMAIL_HOST_PASSWORD = config("EMAIL_HOST_PASSWORD", default="")
DEFAULT_FROM_EMAIL = config("DEFAULT_FROM_EMAIL", default="noreply@ricemandi.com")
SERVER_EMAIL = DEFAULT_FROM_EMAIL


# --------------------------------------------------------- static files and media

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [FRONTEND_DIR / "static"]

MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"

STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    # Hashed filenames in production for far-future caching; plain lookups in
    # tests, where no collectstatic manifest exists.
    "staticfiles": {
        "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"
        if TESTING
        else "whitenoise.storage.CompressedManifestStaticFilesStorage",
    },
}

# Lot and variety photos: merchants upload from a phone on a yard connection.
MAX_UPLOAD_SIZE_MB = 5
DATA_UPLOAD_MAX_MEMORY_SIZE = MAX_UPLOAD_SIZE_MB * 1024 * 1024
FILE_UPLOAD_MAX_MEMORY_SIZE = 2 * 1024 * 1024


# ------------------------------------------------------------------ DRF / API

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework.authentication.TokenAuthentication",
        "rest_framework.authentication.SessionAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticatedOrReadOnly",
    ],
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.LimitOffsetPagination",
    "PAGE_SIZE": 50,
    "DEFAULT_VERSIONING_CLASS": "rest_framework.versioning.URLPathVersioning",
    "DEFAULT_VERSION": "v1",
    "ALLOWED_VERSIONS": ["v1"],
    "DEFAULT_THROTTLE_CLASSES": [
        "rest_framework.throttling.AnonRateThrottle",
        "rest_framework.throttling.UserRateThrottle",
    ],
    "DEFAULT_THROTTLE_RATES": {
        "anon": "100/hour",
        "user": "1000/hour",
        "login": "5/min",
    },
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
}

SPECTACULAR_SETTINGS = {
    "TITLE": "RiceMandi API",
    "DESCRIPTION": (
        "B2B rice and paddy marketplace API. "
        "Authenticate with `Authorization: Token <token>` obtained from `/api/v1/auth/token/`."
    ),
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "CONTACT": {"name": "RiceMandi", "email": "api@ricemandi.com"},
    "LICENSE": {"name": "Proprietary"},
    "TAGS": [
        {"name": "auth",          "description": "Token authentication"},
        {"name": "varieties",     "description": "Rice variety catalog"},
        {"name": "lots",          "description": "Merchant lot listings"},
        {"name": "bookings",      "description": "FCFS booking queue"},
        {"name": "negotiations",  "description": "Price negotiation workflow"},
        {"name": "enquiries",     "description": "Buyer lot enquiries"},
    ],
    # Resolve drf-spectacular W001: multiple models share a "status" field
    # with different choice sets (Booking, Negotiation, Enquiry).
    # We give each its own unambiguous enum name in the OpenAPI schema.
    "ENUM_NAME_OVERRIDES": {
        "BookingStatusEnum":     "apps.market.models.Booking.STATUS_CHOICES",
        "NegotiationStatusEnum": "apps.market.models.Negotiation.STATUS_CHOICES",
        "EnquiryStatusEnum":     "apps.market.models.Enquiry.STATUS_CHOICES",
    },
    # Suppress the graceful-fallback warning for the api_root function view
    # (we document it via inline_serializer + @extend_schema instead).
    "POSTPROCESSING_HOOKS": [
        "drf_spectacular.hooks.postprocess_schema_enums",
    ],
}


# -------------------------------------------------------------------- production

if not DEBUG:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_SSL_REDIRECT = config("SECURE_SSL_REDIRECT", default=True, cast=bool)
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = config("SECURE_HSTS_SECONDS", default=31536000, cast=int)
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = True
    SECURE_CONTENT_TYPE_NOSNIFF = True
    SECURE_BROWSER_XSS_FILTER = True
    SECURE_REFERRER_POLICY = "same-origin"
    X_FRAME_OPTIONS = "DENY"

    # Content-Security-Policy
    # - default-src 'self': block anything not explicitly allowed
    # - script-src: allow our own files + jsDelivr CDN (Bootstrap, HTMX, Chart.js)
    # - style-src:  allow our own files + jsDelivr + Google Fonts stylesheets
    # - font-src:   allow Google Fonts binary files + jsDelivr (Bootstrap Icons)
    # - img-src:    allow self + data URIs (inline SVG avatars) + media uploads
    # - connect-src 'self': HTMX polling stays on-origin
    # - frame-ancestors 'none': equivalent to X-Frame-Options DENY
    CONTENT_SECURITY_POLICY = (
        "default-src 'self'; "
        "script-src 'self' cdn.jsdelivr.net 'unsafe-inline'; "
        "style-src 'self' cdn.jsdelivr.net fonts.googleapis.com 'unsafe-inline'; "
        "font-src 'self' cdn.jsdelivr.net fonts.gstatic.com; "
        "img-src 'self' data:; "
        "connect-src 'self' cdn.jsdelivr.net; "
        "frame-ancestors 'none';"
    )
    # Django doesn't have a built-in CSP setting — the middleware below reads
    # CONTENT_SECURITY_POLICY and sets the header on every response.
    # We inject it via a lightweight custom middleware rather than a third-party
    # package so there are zero new dependencies.
    MIDDLEWARE += ["apps.core.middleware.ContentSecurityPolicyMiddleware"]  # type: ignore[name-defined]

# Render / Heroku style. Needed for the paid web service behind a proxy.
if port := os.environ.get("PORT"):
    ALLOWED_HOSTS.append(f"0.0.0.0:{port}")

# ---------------------------------------------------------------------------
# Logging
# In development, emit a human-readable line per record.
# In production (DEBUG=False) emit newline-delimited JSON so log-aggregation
# tools (Render, Papertrail, Datadog …) can index every field without regex.
# ---------------------------------------------------------------------------

class _JsonFormatter:
    """Minimal stdlib-only JSON log formatter; no extra packages required."""

    def format(self, record):
        import json as _json
        import traceback as _tb

        payload = {
            "time": self.formatTime(record),  # type: ignore[attr-defined]
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        # Attach a request-id when Django's logging filter has added one.
        if rid := getattr(record, "request_id", None):
            payload["request_id"] = rid
        if record.exc_info:
            payload["exc"] = _tb.format_exception(*record.exc_info)
        return _json.dumps(payload, ensure_ascii=False)

    # Required by logging.Formatter protocol
    def formatTime(self, record, datefmt=None):  # noqa: N802
        import datetime
        return datetime.datetime.utcfromtimestamp(record.created).isoformat() + "Z"


import logging as _logging
_logging.setLoggerClass(_logging.Logger)
# Register the class so Django's dictConfig can reference it by dotted path.
# (dictConfig resolves "()": path as a factory; we use the class directly.)


LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "verbose": {
            "format": "[{asctime}] {levelname} {name} {message}",
            "style": "{",
        },
        "json": {
            "()": "config.settings._JsonFormatter",
        },
    },
    "filters": {
        "require_debug_false": {"()": "django.utils.log.RequireDebugFalse"},
        "require_debug_true":  {"()": "django.utils.log.RequireDebugTrue"},
    },
    "handlers": {
        # Human-readable lines for local development
        "console_dev": {
            "class": "logging.StreamHandler",
            "formatter": "verbose",
            "filters": ["require_debug_true"],
        },
        # Structured JSON for production / log-aggregation pipelines
        "console_prod": {
            "class": "logging.StreamHandler",
            "formatter": "json",
            "filters": ["require_debug_false"],
        },
    },
    "root": {
        "handlers": ["console_dev", "console_prod"],
        "level": "INFO",
    },
    "loggers": {
        # Silence noisy third-party loggers in production
        "django.security.DisallowedHost": {"level": "ERROR", "propagate": True},
    },
}
