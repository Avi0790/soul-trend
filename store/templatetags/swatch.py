"""{{ option.color|swatch }} -> "smoke": the CSS class of the colour dot, or "" for a colour we don't have."""
from django import template

register = template.Library()
KNOWN = ["smoke", "amber", "green", "black", "white", "brown", "blue", "grey", "red", "marigold"]


@register.filter
def swatch(color):
    words = (color or "").lower().split()
    return next((name for name in KNOWN if name in words), "")
