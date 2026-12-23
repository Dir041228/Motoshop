"""Template context shared by every page."""

from .roles import ROLE_ADMIN, ROLE_LABELS, role_of
from .version import APP_VERSION


def app_info(request):
    role = role_of(getattr(request, "user", None))
    return {
        "APP_VERSION": APP_VERSION,
        "USER_ROLE": role,
        "USER_ROLE_LABEL": ROLE_LABELS.get(role, ""),
        "IS_ADMIN": role == ROLE_ADMIN,
    }
