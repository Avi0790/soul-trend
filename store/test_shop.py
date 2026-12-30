import hashlib
import hmac
import json
import time
from unittest.mock import patch

from django.test import override_settings
from django.urls import reverse

from . import cards, payments
from .models import Order
from .tests import StoreTestCase


class ShopTests(StoreTestCase):
    def test_size_must_have_stock_and_sort_uses_price(self):
        self.tee.variants.create(size="M", stock=0)
        for product in [self.jordan, self.runner]:
            product.variants.create(size="M", stock=1)
        page = self.client.get(reverse("store"), {"size": "M", "sort": "low"})
        self.assertEqual(list(page.context["products"]), [self.runner, self.jordan])

    def test_save_is_session_scoped_and_post_only(self):
        url = reverse("save_product", args=[self.tee.pk])
        self.assertEqual(self.client.get(url).status_code, 405)
        self.client.post(url)
        self.assertEqual(list(self.client.get("/store/?saved=1").context["products"]), [self.tee])
        self.client.post(url)
        self.assertFalse(self.client.get("/store/?saved=1").context["products"])

    @override_settings(KHALTI_SECRET_KEY="testing")
    def test_pending_is_not_replaced_or_cancelled(self):
        self.client.force_login(self.user)
        self.add(self.tee)
        self.checkout(payment="khalti")
        order = Order.objects.get()
        order.payment_reference = "original"
        order.save()
        with patch("store.payments.khalti_check", return_value=("Initiated", "", None)), patch("store.payments.khalti_start") as start:
            self.client.get(reverse("pay_order", args=[order.pk]))
            self.client.post(reverse("cancel_order", args=[order.pk]))
            start.assert_not_called()
        order.refresh_from_db()
        self.assertEqual(order.status, Order.AWAITING_PAYMENT)
        self.assertEqual(order.payment_reference, "original")

    @patch("store.payments.requests.get")
    def test_wrong_wallet_amount(self, get):
        order = Order(total=100, payment_reference="ST-1")
        get.return_value.status_code = 200
        get.return_value.json.return_value = dict(status="COMPLETE", ref_id="R", product_code="EPAYTEST",
                                                  transaction_uuid="ST-1", total_amount="10")
        with self.assertRaises(payments.PaymentError):
            payments.esewa_check(order)


@override_settings(STRIPE_SECRET_KEY="sk_test_fixture", STRIPE_WEBHOOK_SECRET="whsec_fixture")
class CardTests(StoreTestCase):
    def setUp(self):
        self.client.force_login(self.user)
        self.add(self.jordan)
        self.checkout(payment="stripe")
        self.order = Order.objects.get()
        self.url = reverse("pay_order", args=[self.order.pk])
        self.session = dict(id="cs_1", amount_total=29999, currency="npr", mode="payment",
                            client_reference_id=str(self.order.pk), livemode=False, status="complete",
                            payment_status="paid", payment_intent="pi_1")

    def bind(self):
        self.order.payment_reference = "cs_1"
        self.order.save()

    @patch("store.cards._api")
    def test_resume_same_checkout(self, api):
        api.return_value = dict(self.session, url="https://checkout.stripe.com/test", status="open", payment_status="unpaid")
        for _ in range(2):
            self.assertEqual(self.client.get(self.url)["Location"], api.return_value["url"])
        calls = [call for call in api.call_args_list if call.args[0] == "POST"]
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0].kwargs["data"]["line_items[0][price_data][unit_amount]"], 29999)

    @patch("store.cards._api")
    def test_mismatch_keeps_order_unpaid(self, api):
        self.bind()
        for key, value in [("currency", "usd"), ("amount_total", 1), ("client_reference_id", "other"), ("livemode", True)]:
            api.return_value = dict(self.session, **{key: value})
            with self.assertRaises(payments.PaymentError):
                payments.settle(self.order)
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, Order.AWAITING_PAYMENT)

    def test_invalid_webhook(self):
        self.assertEqual(self.client.post(reverse("stripe_webhook"), "{}", content_type="application/json").status_code, 400)

    @patch("store.cards._api")
    def test_verified_webhook_can_repeat_without_browser(self, api):
        self.bind()
        api.return_value = self.session
        self.client.logout()
        payload = json.dumps({"object": "event", "id": "evt_1", "type": "checkout.session.completed",
                              "data": {"object": dict(self.session, object="checkout.session")}})
        now = int(time.time())
        signature = hmac.new(b"whsec_fixture", f"{now}.{payload}".encode(), hashlib.sha256).hexdigest()
        for _ in range(2):
            response = self.client.post(reverse("stripe_webhook"), payload, content_type="application/json",
                                        HTTP_STRIPE_SIGNATURE=f"t={now},v1={signature}")
            self.assertEqual(response.status_code, 204)
        self.order.refresh_from_db()
        self.assertEqual((self.order.status, self.order.payment_transaction_id), (Order.PAID, "pi_1"))

    @override_settings(STRIPE_SECRET_KEY="sk_live_fixture")
    def test_live_key_disabled_in_demo(self):
        self.assertFalse(cards.enabled())
