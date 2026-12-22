"""Forms for product management and stock adjustments."""

from django import forms

from .models import Category, Product


class ProductForm(forms.ModelForm):
    class Meta:
        model = Product
        fields = [
            "name",
            "sku",
            "brand",
            "category",
            "cost_price",
            "price",
            "reorder_level",
            "stock_quantity",
            "unit",
            "description",
        ]
        labels = {
            "name": "Product name",
            "sku": "SKU / Barcode",
            "brand": "Brand",
            "category": "Category",
            "cost_price": "Cost price",
            "price": "Selling price",
            "reorder_level": "Minimum stock level",
            "stock_quantity": "Available stock",
            "unit": "Unit",
            "description": "Description",
        }
        help_texts = {
            "sku": "Unique code used for searching and product labels.",
            "price": "Selling price must be greater than zero.",
            "reorder_level": "Flag as low stock at or below this quantity.",
        }
        widgets = {
            "name": forms.TextInput(attrs={"class": "form-input", "autocomplete": "off"}),
            "sku": forms.TextInput(
                attrs={"class": "form-input font-mono uppercase", "autocomplete": "off"}
            ),
            "brand": forms.TextInput(attrs={"class": "form-input", "autocomplete": "off"}),
            "category": forms.Select(attrs={"class": "form-select"}),
            "cost_price": forms.NumberInput(attrs={"class": "form-input", "step": "0.01", "min": "0"}),
            "price": forms.NumberInput(attrs={"class": "form-input", "step": "0.01", "min": "0"}),
            "reorder_level": forms.NumberInput(attrs={"class": "form-input", "step": "1", "min": "0"}),
            "stock_quantity": forms.NumberInput(attrs={"class": "form-input", "step": "1", "min": "0"}),
            "unit": forms.Select(attrs={"class": "form-select"}),
            "description": forms.Textarea(attrs={"class": "form-textarea", "rows": 3}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["category"].queryset = Category.objects.filter(is_active=True)
        self.fields["category"].empty_label = "Select category"
        self.fields["cost_price"].required = False
        if self.instance.pk:
            # Keep current category selectable even if it was archived.
            self.fields["category"].queryset = Category.objects.filter(is_active=True) | Category.objects.filter(
                pk=self.instance.category_id
            )

    def clean_name(self):
        name = (self.cleaned_data.get("name") or "").strip()
        if not name:
            raise forms.ValidationError("Enter the product name.")
        if len(name) > 150:
            raise forms.ValidationError("Product name is too long (150 characters max).")
        return name

    def clean_sku(self):
        sku = (self.cleaned_data.get("sku") or "").strip().upper()
        if not sku:
            raise forms.ValidationError("Enter a SKU.")
        if len(sku) > 40:
            raise forms.ValidationError("SKU is too long (40 characters max).")
        existing = Product.objects.filter(sku__iexact=sku)
        if self.instance.pk:
            existing = existing.exclude(pk=self.instance.pk)
        if existing.exists():
            raise forms.ValidationError("This SKU is already used by another product.")
        return sku

    def clean_brand(self):
        return (self.cleaned_data.get("brand") or "").strip()

    def clean_cost_price(self):
        return self.cleaned_data.get("cost_price") or 0


class StockAdjustmentForm(forms.Form):
    adjustment_type = forms.ChoiceField(
        choices=[
            ("in", "Stock in — received or added"),
            ("out", "Stock out — damaged, returned or correction"),
        ],
        label="Adjustment type",
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    quantity = forms.IntegerField(
        min_value=1,
        label="Quantity",
        help_text="Positive whole number.",
        widget=forms.NumberInput(attrs={"class": "form-input", "min": "1", "step": "1"}),
    )
    reason = forms.CharField(
        required=False,
        max_length=255,
        label="Reason or note",
        widget=forms.Textarea(
            attrs={
                "class": "form-textarea",
                "rows": 2,
                "placeholder": "e.g. Supplier delivery, damaged item, stock count correction",
            }
        ),
    )

    def clean_reason(self):
        return (self.cleaned_data.get("reason") or "").strip()

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("adjustment_type") == "out" and not cleaned.get("reason"):
            self.add_error("reason", "Give a reason for stock out.")
        return cleaned
