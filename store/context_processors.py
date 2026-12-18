from django.conf import settings

from . import cart
from .models import Promotion


def cart_count(request):
    """Number of items in the cart, shown in the navigation bar on every page."""
    return {"cart_count": cart.count(request.session)}


def promotion(request):
    """The running sale (if any), for the announcement bar and the Sale link."""
    return {"promotion": Promotion.current()}


def store_details(request):
    return {"demo_store": settings.DEMO_STORE, "support_phone": settings.SUPPORT_PHONE, "support_email": settings.SUPPORT_EMAIL}
