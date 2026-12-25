"""Session helpers for logging out after MotoShop is restarted."""

from django.contrib.sessions.models import Session


def clear_all_sessions():
    """Delete every stored session so all browsers must log in again."""
    deleted, _ = Session.objects.all().delete()
    return deleted
