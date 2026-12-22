"""Shared money formatting helpers.

All money display and rounding goes through this module so the currency symbol
from Shop Settings is used everywhere and rounding is always ROUND_HALF_UP.
"""

from decimal import Decimal, ROUND_HALF_UP

MONEY_QUANTUM = Decimal("0.01")


def quantize_money(value) -> Decimal:
    """Round a value to two decimal places with ROUND_HALF_UP."""
    return Decimal(str(value)).quantize(MONEY_QUANTUM, rounding=ROUND_HALF_UP)


def format_money(amount, currency: str | None = None) -> str:
    """Format an amount with the shop currency, e.g. ``₱1,284.50``."""
    if currency is None:
        from apps.shop_settings.models import ShopSettings

        currency = ShopSettings.load().currency
    return f"{currency}{quantize_money(amount):,.2f}"
