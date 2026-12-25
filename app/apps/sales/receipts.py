"""Receipt and display helpers for sales history."""

from decimal import Decimal

from django.utils import timezone

from apps.core.formatting import format_money

PAYMENT_LABELS = {
    "cash": "Cash",
    "card": "Card",
    "transfer": "Mobile Transfer",
}
PAYMENT_ICONS = {
    "cash": "banknote",
    "card": "credit-card",
    "transfer": "wallet",
}
STATUS_DISPLAY = {
    "paid": ("Paid", "success"),
    "pending": ("Pending", "warning"),
    "refunded": ("Refunded", "danger"),
}
PERIOD_FILTER_OPTIONS = [
    {"value": "today", "label": "Today"},
    {"value": "7d", "label": "Last 7 days"},
    {"value": "30d", "label": "Last 30 days"},
    {"value": "all", "label": "All time"},
]
STATUS_FILTER_OPTIONS = [
    {"value": "", "label": "All statuses"},
    {"value": "paid", "label": "Paid"},
    {"value": "pending", "label": "Pending"},
    {"value": "refunded", "label": "Refunded"},
]


def format_clock(dt) -> str:
    return timezone.localtime(dt).strftime("%I:%M %p").lstrip("0")


def format_datetime(dt) -> str:
    local = timezone.localtime(dt)
    today = timezone.localdate()
    if local.date() == today:
        return f"Today, {format_clock(dt)}"
    return f"{local:%b} {local.day}, {local.year} · {format_clock(dt)}"


def format_short_datetime(dt) -> str:
    local = timezone.localtime(dt)
    return f"{local:%b} {local.day}, {local.year} · {format_clock(dt)}"


def payment_display(transaction):
    label = PAYMENT_LABELS.get(transaction.payment_method, transaction.payment_method)
    icon = PAYMENT_ICONS.get(transaction.payment_method, "banknote")
    return label, icon


def status_display(transaction):
    return STATUS_DISPLAY.get(transaction.status, (transaction.status, "neutral"))


def customer_display(transaction, walk_in="Walk-in Customer"):
    return transaction.customer_name.strip() or walk_in


def discount_display(amount, currency: str) -> str:
    if amount and amount > 0:
        return f"-{format_money(amount, currency)}"
    return format_money(Decimal("0.00"), currency)


def tax_percent_display(rate) -> str:
    return format((Decimal(rate) * Decimal("100")).normalize(), "f")


def _user_display(user) -> str:
    if not user:
        return ""
    return user.get_full_name() or user.get_username()


def build_receipt_context(transaction, settings_row) -> dict:
    currency = settings_row.currency
    items = [
        {
            "name": item.product_name,
            "qty": item.quantity,
            "unit_price": format_money(item.unit_price, currency),
            "line_total": format_money(item.line_total, currency),
        }
        for item in transaction.items.all()
    ]
    cashier_name = "Shop Staff"
    if transaction.cashier:
        cashier_name = (
            transaction.cashier.get_full_name()
            or transaction.cashier.get_username()
        )
    payment_label, _ = payment_display(transaction)
    return {
        "number": transaction.receipt_number,
        "datetime": format_datetime(transaction.created_at),
        "cashier": cashier_name,
        "customer": customer_display(transaction),
        "shop_name": settings_row.name,
        "shop_address": settings_row.address.replace("\n", ", "),
        "shop_phone": settings_row.phone,
        "items": items,
        "subtotal": format_money(transaction.subtotal, currency),
        "discount": discount_display(transaction.discount, currency),
        "tax": format_money(transaction.tax, currency),
        "tax_percent": tax_percent_display(transaction.tax_rate),
        "total": format_money(transaction.total, currency),
        "payment_method": payment_label,
        "amount_tendered": format_money(transaction.amount_tendered, currency),
        "change": format_money(transaction.change, currency),
        "footer": settings_row.receipt_footer,
        "is_refunded": transaction.status == "refunded",
        "refund_reason": transaction.refund_reason,
        "refunded_at": (
            format_datetime(transaction.refunded_at) if transaction.refunded_at else ""
        ),
        "refunded_by": _user_display(transaction.refunded_by),
    }
