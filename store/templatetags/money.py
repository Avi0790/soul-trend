"""Prices in Nepali rupees: {{ product.price|npr }} -> "Rs. 1,24,999".

Loaded for every template through TEMPLATES["OPTIONS"]["builtins"] in settings.
"""
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from django import template

register = template.Library()


def group_nepali(digits):
    """1234567 -> 12,34,567 (last three digits, then groups of two)."""
    if len(digits) <= 3:
        return digits
    head, tail = digits[:-3], digits[-3:]
    groups = []
    while len(head) > 2:
        groups.insert(0, head[-2:])
        head = head[:-2]
    if head:
        groups.insert(0, head)
    return ",".join(groups) + "," + tail


@register.filter
def npr(value):
    if value in (None, ""):
        return ""
    try:
        amount = Decimal(value).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    except (InvalidOperation, TypeError, ValueError):
        return value
    sign = "-" if amount < 0 else ""
    rupees, paisa = f"{abs(amount):.2f}".split(".")
    text = group_nepali(rupees)
    if paisa != "00":
        text += "." + paisa
    return f"{sign}Rs. {text}"
