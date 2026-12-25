"""Fixed local staff accounts and role checks.

Two accounts always exist in the local database:

    admin   / admin@motoshop   role: admin    (all pages)
    cashier / cashier          role: cashier  (Dashboard, Cashier / POS, Sales History)

The accounts are created and reset to these fixed credentials after every
``migrate`` run, so the shop always knows how to sign in.
"""

from functools import wraps

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import Group
from django.shortcuts import redirect

ROLE_ADMIN = "admin"
ROLE_CASHIER = "cashier"

ROLE_ADMIN_GROUP = "Admin"
ROLE_CASHIER_GROUP = "Cashier"

FIXED_USERS = {
    "admin": {"password": "admin@motoshop", "group": ROLE_ADMIN_GROUP},
    "cashier": {"password": "cashier", "group": ROLE_CASHIER_GROUP},
}

ROLE_LABELS = {
    ROLE_ADMIN: "Admin",
    ROLE_CASHIER: "Cashier",
}


def ensure_fixed_users(sender=None, **kwargs):
    """Create the default admin and cashier accounts when they are missing.

    Existing accounts are never reset, so credentials changed from User
    Management survive a ``migrate`` run. The default cashier is only seeded
    alongside a brand-new admin account, which means removing all cashiers
    stays permanent after a restart.

    Connected to ``post_migrate``. It is safe to call more than once.
    """
    user_model = get_user_model()

    admin_group, _ = Group.objects.get_or_create(name=ROLE_ADMIN_GROUP)
    admin, admin_created = user_model.objects.get_or_create(username="admin")
    if admin_created:
        admin.set_password(FIXED_USERS["admin"]["password"])
    admin.is_active = True
    admin.save()
    admin.groups.set([admin_group])

    if not admin_created:
        return

    cashier_group, _ = Group.objects.get_or_create(name=ROLE_CASHIER_GROUP)
    cashier, cashier_created = user_model.objects.get_or_create(username="cashier")
    if cashier_created:
        cashier.set_password(FIXED_USERS["cashier"]["password"])
        cashier.is_active = True
        cashier.save()
        cashier.groups.set([cashier_group])


def role_of(user):
    """Return ``"admin"``, ``"cashier"`` or ``""`` for this user."""
    if not getattr(user, "is_authenticated", False):
        return ""
    if user.is_superuser or user.groups.filter(name=ROLE_ADMIN_GROUP).exists():
        return ROLE_ADMIN
    if user.groups.filter(name=ROLE_CASHIER_GROUP).exists():
        return ROLE_CASHIER
    return ""


def is_admin(user):
    return role_of(user) == ROLE_ADMIN


def admin_required(view_func):
    """Allow only signed-in admin users. Other staff go back to the dashboard."""

    @login_required
    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        if not is_admin(request.user):
            messages.error(request, "You do not have access to that page.")
            return redirect("dashboard:index")
        return view_func(request, *args, **kwargs)

    return wrapper


def cashier_required(view_func):
    """Allow only signed-in cashier users. Others go back to the dashboard."""

    @login_required
    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        if role_of(request.user) != ROLE_CASHIER:
            messages.error(request, "Only the cashier can process refunds.")
            return redirect("dashboard:index")
        return view_func(request, *args, **kwargs)

    return wrapper
