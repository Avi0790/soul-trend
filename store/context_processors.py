from django.conf import settings

from . import cart
from .models import Category, Promotion


def cart_count(request):
    """Number of items in the cart, shown in the navigation bar on every page."""
    return {"saved_products": request.session.get("saved_products", []), "cart_count": cart.count(request.session)}


def promotion(request):
    """The running sale (if any), for the announcement bar and the Sale link."""
    return {"promotion": Promotion.current()}


def nav_categories(request):
    """Categories that have products, for the menu. Only queried when a page shows the menu."""
    return {"nav_categories": Category.objects.filter(product__isnull=False).distinct()}


def store_details(request):
    from .views import _payment_options
    labels = ", ".join(label for _, label in _payment_options())
    return {"payment_labels": labels, "demo_store": settings.DEMO_STORE, "support_phone": settings.SUPPORT_PHONE, "support_email": settings.SUPPORT_EMAIL}
