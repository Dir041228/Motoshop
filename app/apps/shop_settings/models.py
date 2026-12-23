"""Shop settings: a single row that holds shop profile and preferences."""

from decimal import Decimal

from django.db import models


class ShopSettings(models.Model):
    """Singleton settings row. Always stored with primary key 1."""

    SINGLETON_PK = 1

    name = models.CharField(max_length=120, default="MotoShop Motorcycle Supply")
    phone = models.CharField(max_length=40, blank=True)
    email = models.EmailField(blank=True)
    address = models.TextField(blank=True)
    currency = models.CharField(max_length=3, default="₱")
    receipt_footer = models.CharField(
        max_length=120, default="Thank you for your purchase. Ride safe!"
    )
    low_stock_threshold = models.PositiveIntegerField(default=5)
    page_size = models.PositiveSmallIntegerField(default=10)
    tax_rate = models.DecimalField(
        max_digits=5, decimal_places=4, default=Decimal("0.0500")
    )
    last_backup_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Shop settings"
        verbose_name_plural = "Shop settings"

    def save(self, *args, **kwargs):
        self.pk = self.SINGLETON_PK
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return self.name

    @classmethod
    def load(cls) -> "ShopSettings":
        """Return the settings row, creating it with defaults if missing."""
        instance, _ = cls.objects.get_or_create(pk=cls.SINGLETON_PK)
        return instance
