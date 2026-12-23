"""Shop settings form (field names match the existing template)."""

from django import forms

from .models import ShopSettings

PAGE_SIZE_CHOICES = [("10", "10 rows per page"), ("25", "25 rows per page"), ("50", "50 rows per page")]


class ShopSettingsForm(forms.ModelForm):
    shop_name = forms.CharField(max_length=120, label="Shop name", required=True)
    shop_phone = forms.CharField(max_length=40, label="Phone number", required=False)
    shop_email = forms.EmailField(label="Email address", required=False)
    shop_address = forms.CharField(
        max_length=255, label="Shop address", required=False,
        widget=forms.Textarea(attrs={"class": "form-textarea", "rows": 2}),
    )
    currency = forms.CharField(
        max_length=3, label="Currency symbol", required=True,
        help_text="Shown before every price and total, e.g. ₱ or $.",
    )
    receipt_footer = forms.CharField(
        max_length=120, label="Receipt footer message", required=False,
        widget=forms.TextInput(
            attrs={"class": "form-input", "placeholder": "Thank you for your purchase. Ride safe!"}
        ),
    )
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
            "shop_name": instance.name,
            "shop_phone": instance.phone,
            "shop_email": instance.email,
            "shop_address": instance.address,
            "currency": instance.currency,
            "receipt_footer": instance.receipt_footer,
            "low_stock_threshold": instance.low_stock_threshold,
            "page_size": str(instance.page_size),
        }
        defaults.update(initial)
        super().__init__(*args, initial=defaults, **kwargs)
        self.instance_row = instance
        self.fields["shop_name"].widget.attrs.update({"class": "form-input", "autocomplete": "organization"})
        self.fields["shop_phone"].widget.attrs.update({"class": "form-input", "autocomplete": "tel"})
        self.fields["shop_email"].widget.attrs.update({"class": "form-input", "autocomplete": "email"})
        self.fields["shop_address"].widget.attrs.update({"class": "form-textarea"})
        self.fields["currency"].widget.attrs.update({"class": "form-input", "maxlength": "3"})
        self.fields["low_stock_threshold"].widget.attrs.update(
            {"class": "form-input", "min": "0", "step": "1"}
        )
        self.fields["page_size"].widget = forms.Select(
            attrs={"class": "form-select"}, choices=PAGE_SIZE_CHOICES
        )

    def clean_shop_name(self):
        value = (self.cleaned_data.get("shop_name") or "").strip()
        if not value:
            raise forms.ValidationError("Enter the shop name.")
        return value

    def clean_currency(self):
        value = (self.cleaned_data.get("currency") or "").strip()
        if not value:
            raise forms.ValidationError("Enter a currency symbol.")
        if len(value) > 3:
            raise forms.ValidationError("Use 1 to 3 characters for the currency symbol.")
        return value

    def clean_shop_address(self):
        return (self.cleaned_data.get("shop_address") or "").strip()

    def clean_low_stock_threshold(self):
        value = self.cleaned_data.get("low_stock_threshold")
        return 0 if value is None else value

    def save(self, commit=True):
        row = self.instance_row
        row.name = self.cleaned_data["shop_name"]
        row.phone = (self.cleaned_data.get("shop_phone") or "").strip()
        row.email = self.cleaned_data.get("shop_email") or ""
        row.address = self.cleaned_data.get("shop_address") or ""
        row.currency = self.cleaned_data["currency"]
        row.receipt_footer = (self.cleaned_data.get("receipt_footer") or "").strip()
        row.low_stock_threshold = self.cleaned_data["low_stock_threshold"]
        row.page_size = int(self.cleaned_data["page_size"])
        if commit:
            row.save()
        return row
