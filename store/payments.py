"""Khalti and eSewa online payments.

Both work the same way from the shop's side:
1. We send the customer to the wallet's payment page.
2. The wallet sends them back to our return URL.
3. We ask the wallet's server directly whether the payment really went through.
   Nothing in the return URL is trusted on its own, since a customer could edit it.

Docs: https://docs.khalti.com/khalti-epayment/  and  https://developer.esewa.com.np/pages/Epay-V2
"""
import base64
import hashlib
import hmac
import json
from decimal import Decimal

import requests
from django.conf import settings

TIMEOUT = 8

# What settle() can answer
PAID, PENDING, UNPAID = "paid", "pending", "unpaid"


class PaymentError(Exception):
    """The wallet couldn't be reached or rejected the request."""


def khalti_enabled():
    endpoint = "https://khalti.com" if settings.LIVE_PAYMENTS else "https://dev.khalti.com"
    return bool(settings.KHALTI_SECRET_KEY) and settings.KHALTI_API_URL.rstrip("/") == endpoint + "/api/v2"


def esewa_enabled():
    live = settings.LIVE_PAYMENTS
    form = "epay" if live else "rc-epay"
    status = "epay" if live else "rc"
    return (bool(settings.ESEWA_SECRET_KEY and settings.ESEWA_PRODUCT_CODE)
            and (settings.ESEWA_PRODUCT_CODE != "EPAYTEST") == live
            and settings.ESEWA_FORM_URL == f"https://{form}.esewa.com.np/api/epay/main/v2/form"
            and settings.ESEWA_STATUS_URL.rstrip("/") == f"https://{status}.esewa.com.np/api/epay/transaction/status")


def paisa(amount):
    return int((Decimal(amount) * 100).quantize(Decimal("1")))


def plain_amount(amount):
    """eSewa compares amounts as text, so send 1500 rather than 1500.00."""
    amount = Decimal(amount).quantize(Decimal("0.01"))
    return str(amount.to_integral()) if amount == amount.to_integral() else str(amount)


# Khalti

def _khalti_post(path, payload):
    try:
        response = requests.post(
            settings.KHALTI_API_URL.rstrip("/") + "/" + path,
            json=payload,
            headers={"Authorization": f"Key {settings.KHALTI_SECRET_KEY}"},
            timeout=TIMEOUT,
        )
    except requests.RequestException as exc:
        raise PaymentError("Khalti could not be reached. Please try again.") from exc
    try:
        data = response.json()
    except ValueError:
        data = {}
    return response.status_code, data


def khalti_start(order, purchase_order_id, return_url, website_url):
    """Create a Khalti payment and return (pidx, payment_url)."""
    status, data = _khalti_post("epayment/initiate/", {
        "return_url": return_url,
        "website_url": website_url,
        "amount": paisa(order.total),
        "purchase_order_id": purchase_order_id,
        "purchase_order_name": f"Soul Trend order #{order.id}",
        "customer_info": {"name": order.full_name, "phone": order.phone[-10:]},
    })
    if (status != 200 or not isinstance(data, dict) or not data.get("pidx")
            or not str(data.get("payment_url")).startswith(("https://pay.khalti.com/", "https://test-pay.khalti.com/"))):
        raise PaymentError("Khalti didn't accept the payment request. Please try again or choose another way to pay.")
    return data["pidx"], data["payment_url"]


def khalti_check(pidx):
    """Return (status, transaction_id, total_paisa) straight from Khalti."""
    code, data = _khalti_post("epayment/lookup/", {"pidx": pidx})
    if (not isinstance(data, dict) or data.get("pidx", pidx) != pidx
            or (code != 200 and not (code == 400 and data.get("status") in ("Expired", "User canceled")))):
        raise PaymentError("Khalti could not confirm this transaction.")
    return data.get("status", ""), data.get("transaction_id") or "", data.get("total_amount")


# eSewa

def esewa_signature(fields, names):
    message = ",".join(f"{name}={fields[name]}" for name in names)
    digest = hmac.new(settings.ESEWA_SECRET_KEY.encode(), message.encode(), hashlib.sha256).digest()
    return base64.b64encode(digest).decode()


def esewa_form(order, success_url, failure_url):
    """Fields for the auto-submitting form that sends the customer to eSewa."""
    fields = {
        "amount": plain_amount(order.items_total),
        "tax_amount": "0",
        "product_service_charge": "0",
        "product_delivery_charge": plain_amount(order.delivery_fee),
        "total_amount": plain_amount(order.total),
        "transaction_uuid": order.payment_reference,
        "product_code": settings.ESEWA_PRODUCT_CODE,
        "success_url": success_url,
        "failure_url": failure_url,
        "signed_field_names": "total_amount,transaction_uuid,product_code",
    }
    fields["signature"] = esewa_signature(fields, fields["signed_field_names"].split(","))
    return settings.ESEWA_FORM_URL, fields


def esewa_read_return(data_param):
    """Decode the `data` eSewa sends back and check its signature. Returns the dict or None."""
    try:
        payload = json.loads(base64.b64decode(data_param))
        names = payload["signed_field_names"].split(",")
        if not {"status", "transaction_uuid", "product_code", "total_amount"}.issubset(names):
            return None
        if payload["product_code"] != settings.ESEWA_PRODUCT_CODE or not payload["transaction_uuid"]:
            return None
        expected = esewa_signature(payload, names)
    except (ValueError, KeyError, TypeError, AttributeError):
        return None
    if not hmac.compare_digest(expected, str(payload.get("signature", ""))):
        return None
    return payload


def esewa_check(order):
    """Ask eSewa for the real status of this order's payment. Returns (status, ref_id)."""
    try:
        response = requests.get(settings.ESEWA_STATUS_URL, params={
            "product_code": settings.ESEWA_PRODUCT_CODE,
            "total_amount": plain_amount(order.total),
            "transaction_uuid": order.payment_reference,
        }, timeout=TIMEOUT)
        data = response.json()
    except (requests.RequestException, ValueError) as exc:
        raise PaymentError("eSewa could not be reached to confirm the payment.") from exc
    try:
        if (getattr(response, "status_code", 200) != 200 or not isinstance(data, dict)
                or data.get("transaction_uuid") != order.payment_reference
                or data.get("product_code") != settings.ESEWA_PRODUCT_CODE
                or Decimal(str(data.get("total_amount"))) != order.total):
            raise PaymentError("eSewa details do not match the order.")
    except ArithmeticError as exc:
        raise PaymentError("Invalid eSewa amount.") from exc
    return data.get("status", ""), data.get("ref_id") or ""


def settle(order):
    """Ask the wallet about this order and save the answer if it was paid. Returns PAID, PENDING or UNPAID.

    Raises PaymentError when the wallet can't be reached, so nobody's order is cancelled on a guess.
    """
    if not order.payment_reference:
        return UNPAID  # never got as far as the wallet
    if order.payment_method == order.STRIPE:
        from . import cards
        return cards.settle(order)
    if order.payment_method == order.KHALTI:
        if not khalti_enabled():
            raise PaymentError('Khalti is unavailable.')
        status, transaction_id, paid_paisa = khalti_check(order.payment_reference)
        if not status:
            raise PaymentError("Khalti did not give a clear answer.")
        paid = status == "Completed" and paid_paisa == paisa(order.total)
        pending = status not in ("Expired", "User canceled", "Failed")
    else:
        if order.payment_method != order.ESEWA or not esewa_enabled():
            raise PaymentError('Wallet unavailable.')
        status, transaction_id = esewa_check(order)  # asks about this exact amount
        if not status:
            raise PaymentError("eSewa did not give a clear answer.")
        paid = status == "COMPLETE"
        pending = status not in ("CANCELED", "FAILED")
    if paid and transaction_id:
        order.mark_paid(transaction_id)
        return PAID
    return PENDING if pending else UNPAID
