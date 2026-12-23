"""Small helpers shared by the view and role tests."""

from django.contrib.auth import get_user_model

from .roles import ensure_fixed_users


def login_as(client, username="admin"):
    """Sign the test client in as one of the fixed accounts."""
    ensure_fixed_users()
    user = get_user_model().objects.get(username=username)
    client.force_login(user)
    return user
