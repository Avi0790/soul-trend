from . import cart
from .models import Promotion


def cart_count(request):
    """Number of items in the cart, shown in the navigation bar on every page."""
    return {"cart_count": cart.count(request.session)}


def promotion(request):
    """The running sale (if any), for the announcement bar and the Sale link."""
    return {"promotion": Promotion.current()}
