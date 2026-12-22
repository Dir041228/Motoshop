"""
Django settings for the MotoShop offline Inventory & POS system.

This application is designed to run on a single, offline computer using SQLite.
Every value that could change between machines (secret key, debug flag, time
zone) can be overridden with an environment variable, with safe local defaults.
"""

import os
from pathlib import Path

# BASE_DIR points to the repository root (the folder that contains manage.py).
BASE_DIR = Path(__file__).resolve().parent.parent


def env_flag(name: str, default: bool) -> bool:
    """Read a boolean environment variable such as DJANGO_DEBUG=0."""
    value = os.environ.get(name)
    if value is None:
        return default
    return value.strip().lower() not in {"0", "false", "no", "off", ""}


# ---------------------------------------------------------------------------
# Core security settings (local single-computer defaults)
# ---------------------------------------------------------------------------
# Set DJANGO_SECRET_KEY in the environment before packaging/deploying.
SECRET_KEY = os.environ.get(
    "DJANGO_SECRET_KEY",
    "django-insecure-local-dev-only-change-me-before-packaging-8f2c1a7d4e9b",
)

DEBUG = env_flag("DJANGO_DEBUG", True)

ALLOWED_HOSTS = [
    host.strip()
    for host in os.environ.get(
        "DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1,[::1],testserver"
    ).split(",")
    if host.strip()
]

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
    # Shared presentation helpers (template tags / icons). No business logic.
    "apps.core.apps.CoreConfig",
    # Functional modules. Each app owns its URLs, views and templates.
    "apps.dashboard.apps.DashboardConfig",
    "apps.inventory.apps.InventoryConfig",
    "apps.cashier.apps.CashierConfig",
    "apps.sales.apps.SalesConfig",
    "apps.reports.apps.ReportsConfig",
    "apps.shop_settings.apps.ShopSettingsConfig",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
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
        # Global layout + reusable UI components live in /templates.
        # App-specific pages live in apps/<app>/templates/<app>/.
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
# Database — local SQLite file, no server required
# ---------------------------------------------------------------------------
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / "database" / "db.sqlite3",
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

# Target for `collectstatic` when the app is packaged for distribution.
STATIC_ROOT = BASE_DIR / "staticfiles"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
