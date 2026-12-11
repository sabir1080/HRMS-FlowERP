"""
Police-15, Calling Center HRMS settings.

Values can be overridden from a `.env` file in the project root (see `.env.example`).
Everything (CSS, JS, icons, fonts) is served locally, so the system runs fully
offline on the office network. Internet access is optional (see README).
"""
import os
import secrets
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def _load_env(path: Path) -> None:
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_env(BASE_DIR / ".env")


def env(key, default=None):
    return os.environ.get(key, default)


def env_bool(key, default=False):
    value = os.environ.get(key)
    if value is None:
        return default
    return value.strip().lower() in ("1", "true", "yes", "on")


def env_list(key, default=""):
    return [x.strip() for x in env(key, default).split(",") if x.strip()]


def _secret_key() -> str:
    if env("SECRET_KEY"):
        return env("SECRET_KEY")
    key_file = BASE_DIR / "data" / "secret_key.txt"
    key_file.parent.mkdir(exist_ok=True)
    if not key_file.exists():
        key_file.write_text(secrets.token_urlsafe(50), encoding="utf-8")
    return key_file.read_text(encoding="utf-8").strip()


SECRET_KEY = _secret_key()
DEBUG = env_bool("DEBUG", False)

# Render.com (or similar cloud host) sets this automatically. Cloud = demo only, never real data.
RENDER_HOST = env("RENDER_EXTERNAL_HOSTNAME")

# ---------------------------------------------------------------- How the system is reached
# SERVER_MODE=standalone (default): works only on the computer where it is installed.
#   The server listens on 127.0.0.1 only, so no other computer can even reach it.
# SERVER_MODE=network: other computers on the office network can open it too (see OFFICE_SETUP.md).
SERVER_MODE = "network" if RENDER_HOST else env("SERVER_MODE", "standalone").strip().lower()
STANDALONE = SERVER_MODE != "network"

# Standalone: the address in the browser must be this computer's name, localhost or an office-network IP
# (checked in core.security.LanOnlyMiddleware), which blocks DNS-rebinding tricks from other websites
# while still letting the "Doosre Computers" open http://<this-computer-ip>:8000 even if that IP changes.
# (Off while running the test suite, whose client uses the host name "testserver"; tested separately.)
import sys as _sys

LOCAL_HOST_CHECK = STANDALONE and not env("ALLOWED_HOSTS") and "test" not in _sys.argv[1:2]
ALLOWED_HOSTS = env_list("ALLOWED_HOSTS", "*")
CSRF_TRUSTED_ORIGINS = env_list("CSRF_TRUSTED_ORIGINS", "")
CSRF_FAILURE_VIEW = "core.views.csrf_failure"
if RENDER_HOST:
    CSRF_TRUSTED_ORIGINS.append(f"https://{RENDER_HOST}")
    os.environ.setdefault("HTTPS", "true")

# ---------------------------------------------------------------- Address lock
# Requests from any address outside ALLOWED_NETWORKS get "Access denied".
# Standalone: this computer only. Network mode: private office addresses (narrow it in .env).
# Turned off automatically on the cloud demo (Render).
LAN_ONLY = env_bool("LAN_ONLY", not RENDER_HOST)
ALLOWED_NETWORKS = env_list(
    "ALLOWED_NETWORKS",
    "127.0.0.0/8,::1/128" if STANDALONE else "127.0.0.0/8,::1/128,10.0.0.0/8,172.16.0.0/12,192.168.0.0/16")
# Logged-in screen left alone this long -> logged out (0 = off).
IDLE_LOGOUT_MINUTES = int(env("IDLE_LOGOUT_MINUTES", "30"))
# Wrong password this many times -> that username is locked for LOGIN_LOCK_MINUTES.
LOGIN_MAX_ATTEMPTS = int(env("LOGIN_MAX_ATTEMPTS", "5"))
LOGIN_LOCK_MINUTES = int(env("LOGIN_LOCK_MINUTES", "15"))

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.humanize",
    # Project apps. Future modules (leaves, attendance, payroll) are added here
    # and register themselves with core.registry in their AppConfig.ready().
    "accounts",
    "core",
    "employees",
    "reports",
    "leaves",
    "attendance",
    "payroll",
]

MIDDLEWARE = [
    "core.security.LanOnlyMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "core.security.IdleLogoutMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "core.middleware.CurrentUserMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "core.context_processors.app_context",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

# ---------------------------------------------------------------- Database
(BASE_DIR / "data").mkdir(exist_ok=True)
if env("DATABASE_URL"):
    # postgres://user:password@host:port/name  (given by Render / Heroku style hosts)
    from urllib.parse import parse_qsl, unquote, urlparse

    _db = urlparse(env("DATABASE_URL"))
    # ?sslmode=require&channel_binding=require (Neon) are passed to psycopg as-is
    _db_options = dict(parse_qsl(_db.query))
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": _db.path.lstrip("/"),
            "USER": unquote(_db.username or ""),
            "PASSWORD": unquote(_db.password or ""),
            "HOST": _db.hostname,
            "PORT": str(_db.port or 5432),
            "CONN_MAX_AGE": 60,
            "CONN_HEALTH_CHECKS": True,
            "OPTIONS": _db_options,
        }
    }
elif env("DB_ENGINE", "sqlite").lower() == "postgres":
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": env("DB_NAME", "police15_hrms"),
            "USER": env("DB_USER", "postgres"),
            "PASSWORD": env("DB_PASSWORD", ""),
            "HOST": env("DB_HOST", "localhost"),
            "PORT": env("DB_PORT", "5432"),
        }
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": env("SQLITE_PATH", str(BASE_DIR / "data" / "db.sqlite3")),
            "OPTIONS": {
                "timeout": 20,
                "transaction_mode": "IMMEDIATE",
                "init_command": "PRAGMA journal_mode=WAL; PRAGMA synchronous=NORMAL;",
            },
        }
    }

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
AUTH_USER_MODEL = "accounts.User"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 8}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
]

LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "dashboard"
LOGOUT_REDIRECT_URL = "login"

# ---------------------------------------------------------------- Locale
LANGUAGE_CODE = "en-us"
TIME_ZONE = "Asia/Karachi"
USE_I18N = True
USE_TZ = True
DATE_FORMAT = "d-m-Y"
SHORT_DATE_FORMAT = "d-m-Y"
DATETIME_FORMAT = "d-m-Y H:i"

# ---------------------------------------------------------------- Static / media
STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [BASE_DIR / "static"]
WHITENOISE_USE_FINDERS = True
WHITENOISE_AUTOREFRESH = DEBUG

# Media (employee photos, documents) is served only to logged-in users
# through core.views.protected_media, never publicly.
MEDIA_URL = "media/"
MEDIA_ROOT = Path(env("MEDIA_ROOT", str(BASE_DIR / "data" / "media")))

FILE_UPLOAD_MAX_MEMORY_SIZE = 5 * 1024 * 1024
DATA_UPLOAD_MAX_MEMORY_SIZE = 10 * 1024 * 1024

# ---------------------------------------------------------------- Sessions & security
# Own cookie names: other apps on this computer (e.g. another TechFlow Minds app on 127.0.0.1 with a
# different port) share the same cookie jar, and Django's default "csrftoken"/"sessionid" would clash.
SESSION_COOKIE_NAME = "hrms_sessionid"
CSRF_COOKIE_NAME = "hrms_csrftoken"
SESSION_COOKIE_AGE = 60 * 60 * 10  # 10 hours (one shift + margin)
SESSION_EXPIRE_AT_BROWSER_CLOSE = True
X_FRAME_OPTIONS = "DENY"
SECURE_CONTENT_TYPE_NOSNIFF = True

# HTTPS=true only for the cloud demo behind HTTPS. The office system is never put on the internet.
if env_bool("HTTPS", False):
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": "WARNING"},
}
