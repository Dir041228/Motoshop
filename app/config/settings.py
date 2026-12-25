"""Django settings for the MotoShop offline Inventory & POS system.

Folder layout used by the portable distribution:

    <root>/launch_motoshop.bat
    <root>/launcher.py
    <root>/app/       Django source code, templates, static files (replaceable)
    <root>/runtime/   bundled Python runtime and packages (replaceable)
    <root>/data/      SQLite database, backups, logs, secret key (never replaced)

``data/`` can be moved elsewhere with the ``MOTOSHOP_DATA_DIR`` environment
variable. Business data is never stored inside ``app/``.
"""

import os
from pathlib import Path

from apps.core.storage import (
    ensure_data_dirs,
    load_or_create_secret_key,
    resolve_data_dir,
)

# BASE_DIR is the Django application folder (the folder that contains manage.py).
# PROJECT_ROOT is the distribution folder that contains app/, runtime/ and data/.
BASE_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BASE_DIR.parent


def env_flag(name: str, default: bool) -> bool:
    """Read a boolean environment variable such as DJANGO_DEBUG=1."""
    value = os.environ.get(name)
    if value is None:
        return default
    return value.strip().lower() not in {"0", "false", "no", "off", ""}


# ---------------------------------------------------------------------------
# Persistent data folder (outside the replaceable application code)
# ---------------------------------------------------------------------------
DATA_DIR = resolve_data_dir(PROJECT_ROOT)
DATA_PATHS = ensure_data_dirs(DATA_DIR)
DATABASE_PATH = DATA_PATHS["database"]
BACKUP_DIR = DATA_PATHS["backups"]
LOG_DIR = DATA_PATHS["logs"]
SECRET_KEY_FILE = DATA_PATHS["secret_key"]

# ---------------------------------------------------------------------------
# Core security settings (local single-computer, localhost HTTP only)
# ---------------------------------------------------------------------------
# The key is generated once with a secure random source and stored in
# data/secret_key.txt. An explicit DJANGO_SECRET_KEY environment variable wins.
SECRET_KEY = load_or_create_secret_key(DATA_DIR)

# Packaged/production default is DEBUG=False. Developers can set DJANGO_DEBUG=1.
DEBUG = env_flag("DJANGO_DEBUG", False)

ALLOWED_HOSTS = [
    host.strip()
    for host in os.environ.get(
        "DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1,[::1],testserver"
    ).split(",")
    if host.strip()
]

# This application is intentionally served over http://127.0.0.1 only. HTTPS
# redirects, HSTS and secure-only cookies would break that local usage, so they
# stay disabled on purpose (see README.md, "Localhost security settings").
SECURE_SSL_REDIRECT = False
SECURE_HSTS_SECONDS = 0
SECURE_HSTS_INCLUDE_SUBDOMAINS = False
SECURE_HSTS_PRELOAD = False
SESSION_COOKIE_SECURE = False
CSRF_COOKIE_SECURE = False
SESSION_COOKIE_HTTPONLY = True
# Log out when the browser closes; startup session clearing also logs out
# after the computer or MotoShop is restarted.
SESSION_EXPIRE_AT_BROWSER_CLOSE = True
X_FRAME_OPTIONS = "DENY"

# ---------------------------------------------------------------------------
# Applications
# ---------------------------------------------------------------------------
INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # Shared presentation helpers (template tags / icons) and storage tools.
    "apps.core.apps.CoreConfig",
    # Functional modules. Each app owns its URLs, views and templates.
    "apps.dashboard.apps.DashboardConfig",
    "apps.inventory.apps.InventoryConfig",
    "apps.cashier.apps.CashierConfig",
    "apps.sales.apps.SalesConfig",
    "apps.reports.apps.ReportsConfig",
    "apps.shop_settings.apps.ShopSettingsConfig",
    "apps.user_management.apps.UserManagementConfig",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    # WhiteNoise serves CSS, JS, icons and images directly from STATIC_ROOT
    # when DEBUG=False. It works with Waitress, the packaged WSGI server.
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        # Global layout + reusable UI components live in app/templates.
        # App-specific pages live in app/apps/<app>/templates/<app>/.
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "apps.core.context_processors.app_info",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

# ---------------------------------------------------------------------------
# Database — local SQLite file in the data folder, no server required
# ---------------------------------------------------------------------------
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": DATABASE_PATH,
        # Wait briefly if another local process is writing instead of failing.
        "OPTIONS": {"timeout": 20},
    }
}

# ---------------------------------------------------------------------------
# Authentication
# ---------------------------------------------------------------------------
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LOGIN_URL = "/login/"
LOGIN_REDIRECT_URL = "/"
LOGOUT_REDIRECT_URL = "/login/"

# ---------------------------------------------------------------------------
# Internationalization
# ---------------------------------------------------------------------------
LANGUAGE_CODE = "en-us"

# Default to the shop's local clock (Philippines) so "today's sales" and the
# 7-day chart use local day boundaries. Override with DJANGO_TIME_ZONE.
TIME_ZONE = os.environ.get("DJANGO_TIME_ZONE", "Asia/Manila")

USE_I18N = True
USE_TZ = True

# ---------------------------------------------------------------------------
# Static files (CSS, JS, images, icons, fonts)
# ---------------------------------------------------------------------------
STATIC_URL = "static/"

# Source assets. Tailwind compiles static/css/input.css -> static/css/output.css.
STATICFILES_DIRS = [BASE_DIR / "static"]

# Target for `manage.py collectstatic` (run by scripts/build_release.ps1).
STATIC_ROOT = BASE_DIR / "staticfiles"

STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {
        "BACKEND": "whitenoise.storage.CompressedStaticFilesStorage",
    },
}

# Development convenience (only when DEBUG is on): WhiteNoise can read source
# static files through Django's finders before collectstatic has been run.
# In production (DEBUG=False) WhiteNoise serves the collected STATIC_ROOT.
WHITENOISE_USE_FINDERS = DEBUG
WHITENOISE_MAX_AGE = 60 * 60 * 24 * 30

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# ---------------------------------------------------------------------------
# Logging — application logs stay inside the data folder
# ---------------------------------------------------------------------------
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "verbose": {
            "format": "{asctime} {levelname} {name}: {message}",
            "style": "{",
        },
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "formatter": "verbose",
        },
        "file": {
            "class": "logging.handlers.RotatingFileHandler",
            "filename": str(LOG_DIR / "motoshop.log"),
            "maxBytes": 2_000_000,
            "backupCount": 3,
            "formatter": "verbose",
            "encoding": "utf-8",
            "delay": True,
        },
    },
    "root": {
        "handlers": ["console", "file"],
        "level": "INFO",
    },
    "loggers": {
        "django.request": {
            "handlers": ["console", "file"],
            "level": "ERROR",
            "propagate": False,
        },
        "django.security": {
            "handlers": ["console", "file"],
            "level": "WARNING",
            "propagate": False,
        },
        "motoshop": {
            "handlers": ["console", "file"],
            "level": "INFO",
            "propagate": False,
        },
        # PDF rendering is verbose at INFO level; keep only warnings and errors.
        "fontTools": {
            "handlers": ["console", "file"],
            "level": "WARNING",
            "propagate": False,
        },
        "weasyprint": {
            "handlers": ["console", "file"],
            "level": "WARNING",
            "propagate": False,
        },
    },
}
