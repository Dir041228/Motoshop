"""Forms for product management and stock adjustments."""

from django import forms

from .models import Category, Product
from .services import create_category, generate_sku

ADD_NEW_CHOICE = "__new__"


class CategoryChoiceField(forms.ModelChoiceField):
    """Category select that also accepts the "Add new category" option."""

    def to_python(self, value):
        if value == ADD_NEW_CHOICE:
            return value
        return super().to_python(value)

    def validate(self, value):
        if value == ADD_NEW_CHOICE:
            return
        return super().validate(value)


class ProductForm(forms.ModelForm):
    category = CategoryChoiceField(
        queryset=Category.objects.none(),
        required=True,
        label="Category",
        empty_label="Select category",
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    new_category = forms.CharField(
        required=False,
        max_length=80,
        label="New category name",
        widget=forms.TextInput(
            attrs={
                "class": "form-input",
                "autocomplete": "off",
                "placeholder": "e.g. Helmet Locks",
            }
        ),
    )
    unit = forms.ChoiceField(
        required=True,
        label="Unit",
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    new_unit = forms.CharField(
        required=False,
        max_length=10,
        label="New unit name",
        widget=forms.TextInput(
            attrs={
                "class": "form-input",
                "autocomplete": "off",
                "placeholder": "e.g. boxes",
            }
        ),
    )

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
            "sku": "SKU",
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

        categories = Category.objects.filter(is_active=True)
        if self.instance.pk:
            # Keep the current category selectable even if it was archived.
            categories = categories | Category.objects.filter(pk=self.instance.category_id)
        categories = categories.distinct().order_by("name")
        self.fields["category"].queryset = categories
        self.fields["category"].widget.choices = [
            ("", "Select category"),
            *[(category.pk, category.name) for category in categories],
            (ADD_NEW_CHOICE, "Add new category"),
        ]

        unit_labels = dict(Product.Unit.choices)
        unit_values = [value for value, _ in Product.Unit.choices]
        used_units = set(
            Product.objects.exclude(unit="").values_list("unit", flat=True).distinct()
        )
        unit_choices = [(value, unit_labels[value]) for value in unit_values]
        for unit in sorted(used_units):
            if unit not in unit_labels:
                unit_choices.append((unit, unit))
        unit_choices.append((ADD_NEW_CHOICE, "Add new unit"))
        self.fields["unit"].choices = unit_choices

        self.fields["cost_price"].required = False
        self.fields["sku"].required = False

    def clean_sku(self):
        sku = (self.cleaned_data.get("sku") or "").strip().upper()
        if not sku:
            if self.instance.pk:
                return self.instance.sku
            return generate_sku()
        if len(sku) > 40:
            raise forms.ValidationError("SKU is too long (40 characters max).")
        existing = Product.objects.filter(sku__iexact=sku)
        if self.instance.pk:
            existing = existing.exclude(pk=self.instance.pk)
        if existing.exists():
            raise forms.ValidationError("This SKU is already used by another product.")
        return sku

    def clean_name(self):
        name = (self.cleaned_data.get("name") or "").strip()
        if not name:
            raise forms.ValidationError("Enter the product name.")
        if len(name) > 150:
            raise forms.ValidationError("Product name is too long (150 characters max).")
        return name

    def clean_brand(self):
        return (self.cleaned_data.get("brand") or "").strip()

    def clean_cost_price(self):
        return self.cleaned_data.get("cost_price") or 0

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("unit") == ADD_NEW_CHOICE:
            value = (cleaned.get("new_unit") or "").strip().lower()
            if not value:
                self.add_error("new_unit", "Enter the new unit name.")
                cleaned.pop("unit", None)
            elif len(value) > 10:
                self.add_error("new_unit", "Unit name is too long (10 characters max).")
                cleaned.pop("unit", None)
            else:
                cleaned["unit"] = value
        if cleaned.get("category") == ADD_NEW_CHOICE:
            name = (cleaned.get("new_category") or "").strip()
            if not name:
                self.add_error("new_category", "Enter a name for the new category.")
                cleaned.pop("category", None)
            elif len(name) > 80:
                self.add_error("new_category", "Category name is too long (80 characters max).")
                cleaned.pop("category", None)
            else:
                existing = Category.objects.filter(name__iexact=name).first()
                cleaned["category"] = existing or create_category(name)
        return cleaned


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
