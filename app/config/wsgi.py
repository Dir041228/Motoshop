"""
WSGI config for the MotoShop project.

This is the entry point the future one-click desktop launcher will use to
start the local server (e.g. with waitress) before opening the browser.
"""

import os

from django.core.wsgi import get_wsgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

application = get_wsgi_application()
