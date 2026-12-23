"""Forms for creating and editing cashier accounts."""

import re

from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group

from apps.core.roles import ROLE_CASHIER_GROUP

User = get_user_model()

USERNAME_PATTERN = re.compile(r"^[\w.@+-]+$")


class CashierForm(forms.Form):
    name = forms.CharField(
        max_length=150,
        label="Full name",
        widget=forms.TextInput(
            attrs={
                "class": "form-input",
                "autocomplete": "off",
                "placeholder": "e.g. Juan Dela Cruz",
            }
        ),
    )
    username = forms.CharField(
        max_length=150,
        label="Username",
        help_text="Used to sign in to the Cashier / POS.",
        widget=forms.TextInput(
            attrs={
                "class": "form-input",
                "autocomplete": "off",
                "placeholder": "e.g. juan",
            }
        ),
    )
    password = forms.CharField(
        required=False,
        max_length=128,
        label="Password",
        help_text="At least 4 characters. Leave blank when editing to keep the current password.",
        widget=forms.PasswordInput(
            attrs={
                "class": "form-input",
                "autocomplete": "new-password",
                "placeholder": "Enter a password",
            }
        ),
    )

    def __init__(self, *args, user=None, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)
        if user is not None:
            self.fields["name"].initial = user.get_full_name() or user.first_name
            self.fields["username"].initial = user.username
            self.fields["password"].required = False
        else:
            self.fields["password"].required = True

    def clean_name(self):
        name = " ".join((self.cleaned_data.get("name") or "").split())
        if not name:
            raise forms.ValidationError("Enter the cashier's full name.")
        if len(name) > 150:
            raise forms.ValidationError("Name is too long (150 characters max).")
        return name

    def clean_username(self):
        username = (self.cleaned_data.get("username") or "").strip()
        if not username:
            raise forms.ValidationError("Enter a username.")
        if len(username) > 150:
            raise forms.ValidationError("Username is too long (150 characters max).")
        if not USERNAME_PATTERN.fullmatch(username):
            raise forms.ValidationError(
                "Use only letters, numbers and @/./+/-/_ characters."
            )
        existing = User.objects.filter(username__iexact=username)
        if self.user is not None:
            existing = existing.exclude(pk=self.user.pk)
        if existing.exists():
            raise forms.ValidationError("That username is already taken.")
        return username

    def clean_password(self):
        password = self.cleaned_data.get("password") or ""
        if not password and self.user is None:
            raise forms.ValidationError("Enter a password for the new cashier.")
        if password and len(password) < 4:
            raise forms.ValidationError("Password must be at least 4 characters long.")
        return password

    def save(self):
        group, _ = Group.objects.get_or_create(name=ROLE_CASHIER_GROUP)
        name = self.cleaned_data["name"]
        username = self.cleaned_data["username"]
        password = self.cleaned_data["password"]

        if self.user is None:
            user = User.objects.create_user(username=username, password=password)
            created = True
        else:
            user = self.user
            user.username = username
            if password:
                user.set_password(password)
            created = False

        user.first_name = name
        user.last_name = ""
        user.is_active = True
        user.is_staff = False
        user.is_superuser = False
        user.save()
        user.groups.set([group])
        return user, created
