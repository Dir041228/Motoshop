"""User Management views: add, edit and remove cashier accounts."""

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from apps.core.roles import ROLE_ADMIN_GROUP, ROLE_CASHIER_GROUP, admin_required

from .forms import CashierForm

User = get_user_model()


def _cashiers():
    """Return every cashier account, never admins or superusers."""
    return (
        User.objects.filter(groups__name=ROLE_CASHIER_GROUP)
        .exclude(is_superuser=True)
        .exclude(groups__name=ROLE_ADMIN_GROUP)
        .distinct()
        .order_by("first_name", "username")
    )


def _display_name(user):
    return user.get_full_name() or user.first_name or user.username


def _initials(user, name):
    parts = [part for part in name.split() if part]
    if len(parts) >= 2:
        return (parts[0][0] + parts[-1][0]).upper()
    return (name or user.username)[:2].upper()


def _user_rows(users):
    rows = []
    for user in users:
        name = _display_name(user)
        rows.append(
            {
                "id": user.pk,
                "name": name,
                "username": user.username,
                "initials": _initials(user, name),
                "is_active": user.is_active,
                "edit_url": reverse("users:edit", args=[user.pk]),
                "delete_url": reverse("users:delete", args=[user.pk]),
            }
        )
    return rows


def _page_context(
    request,
    *,
    form=None,
    open_modal="",
    user_form_action="",
    modal_title="",
):
    users = list(_cashiers())
    return {
        "page_title": "User Management",
        "page_subtitle": "Add, edit and remove cashier accounts for the POS.",
        "cashiers": _user_rows(users),
        "cashier_count": len(users),
        "form": form if form is not None else CashierForm(),
        "open_modal": open_modal,
        "user_form_action": user_form_action or reverse("users:create"),
        "user_create_url": reverse("users:create"),
        "user_modal_title": modal_title or "Add Cashier",
    }


@admin_required
def index(request):
    return render(request, "user_management/index.html", _page_context(request))


@admin_required
@require_POST
def create(request):
    form = CashierForm(request.POST)
    if not form.is_valid():
        context = _page_context(
            request,
            form=form,
            open_modal="user-modal",
            user_form_action=reverse("users:create"),
            modal_title="Add Cashier",
        )
        return render(request, "user_management/index.html", context)

    user, _ = form.save()
    messages.success(request, f"Cashier “{user.first_name}” added.")
    return redirect("users:index")


@admin_required
@require_POST
def edit(request, pk):
    user = get_object_or_404(_cashiers(), pk=pk)
    form = CashierForm(request.POST, user=user)
    if not form.is_valid():
        context = _page_context(
            request,
            form=form,
            open_modal="user-modal",
            user_form_action=reverse("users:edit", args=[user.pk]),
            modal_title="Edit Cashier",
        )
        return render(request, "user_management/index.html", context)

    user, _ = form.save()
    messages.success(request, f"Cashier “{user.first_name}” updated.")
    return redirect("users:index")


@admin_required
@require_POST
def delete(request, pk):
    user = get_object_or_404(_cashiers(), pk=pk)
    if user.pk == request.user.pk:
        messages.error(request, "You cannot remove your own account.")
        return redirect("users:index")

    name = _display_name(user)
    user.delete()
    messages.success(request, f"Cashier “{name}” removed.")
    return redirect("users:index")
