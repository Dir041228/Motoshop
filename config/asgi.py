"""
ASGI config for the MotoShop project.

Only needed if the project is later served by an ASGI server. The local
development server and the future desktop launcher use WSGI (config.wsgi).
"""

import os

from django.core.asgi import get_asgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

application = get_asgi_application()
