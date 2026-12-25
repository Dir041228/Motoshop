"""Shop settings form: inventory preferences only."""

from django import forms

from .models import ShopSettings

PAGE_SIZE_CHOICES = [("10", "10 rows per page"), ("25", "25 rows per page"), ("50", "50 rows per page")]


class ShopSettingsForm(forms.ModelForm):
    page_size = forms.ChoiceField(
        choices=PAGE_SIZE_CHOICES, label="Rows per page", required=True,
        help_text="Applies to inventory, sales history and report tables.",
    )

    class Meta:
        model = ShopSettings
        fields = []

    def __init__(self, *args, instance=None, **kwargs):
        initial = kwargs.pop("initial", {}) or {}
        instance = instance or ShopSettings.load()
        defaults = {
            "page_size": str(instance.page_size),
        }
        defaults.update(initial)
        super().__init__(*args, initial=defaults, **kwargs)
        self.instance_row = instance
        self.fields["page_size"].widget = forms.Select(
            attrs={"class": "form-select"}, choices=PAGE_SIZE_CHOICES
        )

    def save(self, commit=True):
        row = self.instance_row
        row.page_size = int(self.cleaned_data["page_size"])
        if commit:
            row.save()
        return row
