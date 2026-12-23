"""Template context shared by every page."""

from .version import APP_VERSION


def app_info(request):
    return {"APP_VERSION": APP_VERSION}
