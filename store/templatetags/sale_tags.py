from django import template

register = template.Library()


@register.simple_tag(takes_context=True)
def query_with(context, key, value=""):
    """The current query string with one parameter changed (or removed when value is empty)."""
    params = context["request"].GET.copy()
    if value in ("", None):
        params.pop(key, None)
    else:
        params[key] = value
    encoded = params.urlencode()
    return f"?{encoded}" if encoded else "?"
