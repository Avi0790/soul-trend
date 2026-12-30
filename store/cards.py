"""Hosted card checkout. The browser never supplies the price or payment state."""
from urllib.parse import urlparse

import requests
import stripe
from django.conf import settings
from django.http import HttpResponse
from django.urls import reverse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from . import payments
from .models import Order

SESSIONS = "https://api.stripe.com/v1/checkout/sessions"


def enabled():
    prefix = "sk_live_" if settings.LIVE_PAYMENTS else "sk_test_"
    return (settings.STRIPE_SECRET_KEY.startswith(prefix)
            and settings.STRIPE_WEBHOOK_SECRET.startswith("whsec_")
            and (settings.LIVE_PAYMENTS or settings.DEMO_STORE))


def _api(method, path="", **kwargs):
    if not enabled():
        raise payments.PaymentError("Card payments are unavailable.")
    try:
        response = requests.request(method, SESSIONS + path, timeout=payments.TIMEOUT,
                                    auth=(settings.STRIPE_SECRET_KEY, ""), **kwargs)
        response.raise_for_status()
        data = response.json()
        if not isinstance(data, dict) or not data.get("id"):
            raise ValueError
        return data
    except (requests.RequestException, ValueError) as exc:
        raise payments.PaymentError("Could not confirm card checkout. Check My orders before trying again.") from exc


def start(request, order):
    if order.payment_reference:
        session = lookup(order)
    else:
        session = _api("POST", headers={"Idempotency-Key": f"soul-trend-order-{order.pk}"}, data={
            "mode": "payment",
            "payment_method_types[0]": "card",
            "client_reference_id": str(order.pk),
            "line_items[0][price_data][currency]": "npr",
            "line_items[0][price_data][unit_amount]": payments.paisa(order.total),
            "line_items[0][price_data][product_data][name]": f"Soul Trend order #{order.pk} including delivery",
            "line_items[0][quantity]": 1,
            "success_url": request.build_absolute_uri(reverse("stripe_return", args=[order.pk])),
            "cancel_url": request.build_absolute_uri(reverse("order_confirmation", args=[order.pk])),
            "expires_at": int(order.created_at.timestamp()) + 3600,
        })
    url = session.get("url") or ""
    if session.get("status") != "open" or urlparse(url).netloc != "checkout.stripe.com" or not url.startswith("https://"):
        raise payments.PaymentError("This checkout is no longer open. Check My orders.")
    order.payment_reference = session["id"]
    order.save(update_fields=["payment_reference"])
    return url


def lookup(order):
    data = _api("GET", "/" + order.payment_reference)
    if (data["id"] != order.payment_reference or data.get("client_reference_id") != str(order.pk)
            or data.get("currency") != "npr" or data.get("amount_total") != payments.paisa(order.total)
            or data.get("livemode") is not settings.LIVE_PAYMENTS or data.get("mode") != "payment"):
        raise payments.PaymentError("Card payment details don't match this order. Contact the shop.")
    return data


def settle(order):
    session = lookup(order)
    if session.get("payment_status") == "paid" and session.get("payment_intent"):
        order.mark_paid(session["payment_intent"])
        return payments.PAID
    if session.get("status") == "expired" and session.get("payment_status") == "unpaid":
        return payments.UNPAID
    return payments.PENDING


@csrf_exempt
@require_POST
def webhook(request):
    if not enabled():
        return HttpResponse(status=404)
    try:
        event = stripe.Webhook.construct_event(request.body, request.headers.get("Stripe-Signature", ""),
                                               settings.STRIPE_WEBHOOK_SECRET)
    except (ValueError, stripe.SignatureVerificationError):
        return HttpResponse(status=400)
    if event.type not in ("checkout.session.completed", "checkout.session.expired"):
        return HttpResponse(status=204)
    session = event.data.object
    if not getattr(session, "client_reference_id", None) or not getattr(session, "id", None):
        return HttpResponse(status=204)
    order = Order.objects.filter(payment_method=Order.STRIPE, payment_reference=session.id).first()
    if order is None:
        return HttpResponse(status=503)
    try:
        state = settle(order)
        if state == payments.UNPAID:
            order.cancel()
    except payments.PaymentError:
        return HttpResponse(status=503)
    return HttpResponse(status=204)
