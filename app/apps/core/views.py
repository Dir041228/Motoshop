"""Small infrastructure views that are not tied to a shop module."""

from django.http import HttpResponse
from django.views.decorators.cache import never_cache

from .version import APP_VERSION


@never_cache
def health(request):
    """Local readiness probe used by launcher.py.

    The response identifies MotoShop so the launcher never mistakes another
    local web application on the same port for MotoShop.
    """
    response = HttpResponse(
        f"MotoShop {APP_VERSION}\n",
        content_type="text/plain; charset=utf-8",
    )
    response["Cache-Control"] = "no-store"
    response["X-MotoShop"] = APP_VERSION
    return response
