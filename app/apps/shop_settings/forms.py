"""Shop settings form: inventory preferences only."""

from django import forms

from .models import ShopSettings

PAGE_SIZE_CHOICES = [("10", "10 rows per page"), ("25", "25 rows per page"), ("50", "50 rows per page")]


class ShopSettingsForm(forms.ModelForm):
    low_stock_threshold = forms.IntegerField(
        min_value=0, label="Default low-stock threshold", required=False,
        help_text="Used for products that do not have their own reorder level.",
    )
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
            "low_stock_threshold": instance.low_stock_threshold,
            "page_size": str(instance.page_size),
        }
        defaults.update(initial)
        super().__init__(*args, initial=defaults, **kwargs)
        self.instance_row = instance
        self.fields["low_stock_threshold"].widget.attrs.update(
            {"class": "form-input", "min": "0", "step": "1"}
        )
        self.fields["page_size"].widget = forms.Select(
            attrs={"class": "form-select"}, choices=PAGE_SIZE_CHOICES
        )

    def clean_low_stock_threshold(self):
        value = self.cleaned_data.get("low_stock_threshold")
        return 0 if value is None else value

    def save(self, commit=True):
        row = self.instance_row
        row.low_stock_threshold = self.cleaned_data["low_stock_threshold"]
        row.page_size = int(self.cleaned_data["page_size"])
        if commit:
            row.save()
        return row
