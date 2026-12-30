from datetime import timedelta
from decimal import Decimal
from types import SimpleNamespace
from unittest import mock

from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from .models import Category, DeliveryZone, Order, Product


class StoreTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.shoes = Category.objects.create(name="Shoes")
        cls.tees = Category.objects.create(name="T-shirt")
        cls.jordan = Product.objects.create(name="Jordan 1", description="Red and black", price=Decimal("199.99"), category=cls.shoes)
        cls.runner = Product.objects.create(name="Runner", description="Lightweight running shoes", price=Decimal("69.99"), category=cls.shoes)
        cls.tee = Product.objects.create(name="Logo Tee", description="White cotton shirt", price=Decimal("35.50"), category=cls.tees)
        cls.user = User.objects.create_user("buyer", password="Str0ng-pass-123")
        cls.other = User.objects.create_user("someone", password="Str0ng-pass-123")
        DeliveryZone.objects.all().delete()
        cls.inside = DeliveryZone.objects.create(name="Inside Kathmandu Valley", fee=Decimal("100"), position=0)
        cls.outside = DeliveryZone.objects.create(name="Outside Kathmandu Valley", fee=Decimal("200"), position=1)

    def add(self, product, quantity=1):
        return self.client.post(reverse("add_to_cart", args=[product.id]), {"quantity": quantity})

    def checkout(self, payment="cod", **overrides):
        data = {"full_name": "Test Buyer", "phone": "981-234-5678", "province": "Bagmati", "city": "Lalitpur",
                "address": "Jhamsikhel, House 12", "landmark": "", "delivery_zone": self.inside.id, "payment": payment}
        data.update(overrides)
        return self.client.post(reverse("checkout"), data)


class CatalogTests(StoreTestCase):
    def test_store_lists_filters_and_searches(self):
        self.assertEqual(len(self.client.get(reverse("store")).context["products"]), 3)
        by_cat = self.client.get(reverse("store"), {"category": self.shoes.id}).context["products"]
        self.assertEqual({p.name for p in by_cat}, {"Jordan 1", "Runner"})
        found = self.client.get(reverse("store"), {"q": "running"}).context["products"]
        self.assertEqual([p.name for p in found], ["Runner"])

    def test_product_page_shows_related_items(self):
        r = self.client.get(reverse("product_detail", args=[self.jordan.id]))
        self.assertContains(r, "Jordan 1")
        self.assertEqual(list(r.context["related"]), [self.runner])
        self.assertEqual(self.client.get(reverse("product_detail", args=[999])).status_code, 404)

    def test_home_page(self):
        self.assertContains(self.client.get(reverse("home")), "New arrivals")


class HomeAndMenuTests(StoreTestCase):
    def test_menu_lists_only_categories_with_products(self):
        Category.objects.create(name="Empty shelf")
        page = self.client.get(reverse("about"))
        full = Category.objects.filter(product__isnull=False).distinct()
        self.assertTrue(full)
        for category in full:
            self.assertContains(page, f"?category={category.id}")
        self.assertNotContains(page, "Empty shelf")

    def test_home_tiles_show_the_newest_picture_of_each_category(self):
        shoes = Category.objects.create(name="Shoes")
        for picture in ("old.webp", "new.webp"):
            Product.objects.create(name=picture, description="x", price=10, category=shoes, image=f"product_images/{picture}")
        Product.objects.create(name="No picture yet", description="x", price=10, category=shoes)
        tiles = self.client.get(reverse("home")).context["tiles"]
        self.assertEqual([(t["category"], t["image"].name) for t in tiles], [(shoes, "product_images/new.webp")])

    def test_home_works_with_an_empty_store(self):
        Product.objects.all().delete()
        self.assertContains(self.client.get(reverse("home")), "No products yet")


class CartTests(StoreTestCase):
    def cart(self):
        return self.client.session.get("cart", {})

    def test_add_change_remove_and_clear(self):
        self.add(self.jordan, 2)
        self.add(self.jordan)
        self.add(self.tee)
        self.assertEqual(self.cart(), {str(self.jordan.id): 3, str(self.tee.id): 1})
        r = self.client.get(reverse("view_cart"))
        self.assertEqual(r.context["total"], Decimal("199.99") * 3 + Decimal("35.50"))
        self.assertEqual(r.context["cart_count"], 4)

        self.client.post(reverse("decrease_quantity", args=[self.tee.id]))
        self.assertNotIn(str(self.tee.id), self.cart())
        self.client.post(reverse("increase_quantity", args=[self.jordan.id]))
        self.assertEqual(self.cart()[str(self.jordan.id)], 4)
        self.client.post(reverse("remove_from_cart", args=[self.jordan.id]))
        self.assertEqual(self.cart(), {})
        self.add(self.runner)
        self.client.post(reverse("clear_cart"))
        self.assertEqual(self.cart(), {})

    def test_cart_cannot_be_changed_with_a_get_request(self):
        self.assertEqual(self.client.get(reverse("add_to_cart", args=[self.jordan.id])).status_code, 405)
        self.assertEqual(self.cart(), {})

    def test_quantity_is_capped_and_bad_values_are_safe(self):
        self.add(self.jordan, 500)
        self.assertEqual(self.cart()[str(self.jordan.id)], 20)
        self.client.post(reverse("add_to_cart", args=[self.tee.id]), {"quantity": "abc"})
        self.assertEqual(self.cart()[str(self.tee.id)], 1)

    def test_deleted_products_drop_out_of_the_cart(self):
        gone = Product.objects.create(name="Gone", description="x", price=Decimal("5.00"))
        self.add(gone)
        self.add(self.tee)
        gone.delete()
        r = self.client.get(reverse("view_cart"))
        self.assertEqual([line["product"] for line in r.context["cart_items"]], [self.tee])
        self.assertEqual(self.cart(), {str(self.tee.id): 1})

    def test_redirect_after_add_only_goes_to_this_site(self):
        r = self.client.post(reverse("add_to_cart", args=[self.tee.id]), {"next": "https://evil.example.com"})
        self.assertEqual(r["Location"], reverse("store"))


class CheckoutTests(StoreTestCase):
    def test_checkout_requires_login(self):
        self.add(self.tee)
        r = self.client.get(reverse("checkout"))
        self.assertRedirects(r, reverse("login") + "?next=" + reverse("checkout"))

    def test_empty_cart_cannot_check_out(self):
        self.client.force_login(self.user)
        self.assertRedirects(self.client.get(reverse("checkout")), reverse("view_cart"))
        self.assertEqual(Order.objects.count(), 0)

    def test_cash_on_delivery_saves_order_with_delivery_fee(self):
        self.client.force_login(self.user)
        self.add(self.jordan, 2)
        self.add(self.tee)
        r = self.checkout(delivery_zone=self.outside.id)
        order = Order.objects.get()
        self.assertRedirects(r, reverse("order_confirmation", args=[order.id]))
        self.assertEqual(order.user, self.user)
        self.assertEqual(order.status, Order.PENDING)
        self.assertEqual(order.delivery_fee, Decimal("200"))
        self.assertEqual(order.total, Decimal("435.48") + Decimal("200"))
        self.assertEqual(order.phone, "9812345678")
        self.assertEqual(sorted((i.product_name, i.quantity) for i in order.items.all()), [("Jordan 1", 2), ("Logo Tee", 1)])
        self.assertEqual(self.client.session["cart"], {})
        page = self.client.get(reverse("order_confirmation", args=[order.id]))
        self.assertContains(page, "Rs. 635.48")
        self.assertContains(page, "Bagmati Province")

    def test_order_keeps_its_price_after_product_changes(self):
        self.client.force_login(self.user)
        self.add(self.tee)
        self.checkout()
        self.tee.price = Decimal("99.00")
        self.tee.save()
        self.tee.delete()
        item = Order.objects.get().items.get()
        self.assertEqual((item.product_name, item.unit_price, item.product), ("Logo Tee", Decimal("35.50"), None))

    def test_invalid_details_show_errors(self):
        self.client.force_login(self.user)
        self.add(self.tee)
        r = self.checkout(full_name="", phone="555-0100", province="")
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.context["form"].errors.keys() >= {"full_name", "phone", "province"})
        self.assertEqual(Order.objects.count(), 0)

    def test_nepali_phone_formats(self):
        from .forms import CheckoutForm
        for raw, clean in [("9812345678", "9812345678"), ("+977 981-234-5678", "9812345678"), ("9779761234567", "9761234567")]:
            form = CheckoutForm(data={"full_name": "A", "phone": raw, "province": "Bagmati", "city": "Lalitpur",
                                      "address": "Jhamsikhel", "delivery_zone": self.inside.id})
            self.assertTrue(form.is_valid(), form.errors)
            self.assertEqual(form.cleaned_data["phone"], clean)
        for bad in ["12345", "0123456789", "98123"]:
            form = CheckoutForm(data={"phone": bad})
            form.is_valid()
            self.assertIn("phone", form.errors)

    @override_settings(KHALTI_SECRET_KEY="", ESEWA_SECRET_KEY="")
    def test_wallets_hidden_without_keys(self):
        self.client.force_login(self.user)
        self.add(self.tee)
        page = self.client.get(reverse("checkout"))
        self.assertNotContains(page, 'value="khalti"')
        self.assertNotContains(page, 'value="esewa"')
        self.checkout(payment="khalti")
        self.assertEqual(Order.objects.count(), 0)


class StockTests(StoreTestCase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        from .models import ProductVariant
        cls.hoodie = Product.objects.create(name="Soul Hoodie", description="Heavy cotton", price=Decimal("2500"))
        cls.m = ProductVariant.objects.create(product=cls.hoodie, size="M", stock=2, position=1)
        cls.l = ProductVariant.objects.create(product=cls.hoodie, size="L", stock=0, position=2)
        cls.shades = Product.objects.create(name="Aviators", description="Polarized", price=Decimal("1800"), stock=1)

    def add_option(self, variant, quantity=1):
        return self.client.post(reverse("add_to_cart", args=[variant.product_id]), {"variant": variant.id, "quantity": quantity})

    def test_product_with_sizes_needs_a_size(self):
        r = self.add(self.hoodie)
        self.assertRedirects(r, reverse("product_detail", args=[self.hoodie.id]))
        self.assertEqual(self.client.session.get("cart", {}), {})
        page = self.client.get(reverse("product_detail", args=[self.hoodie.id]))
        self.assertContains(page, 'value="%d"' % self.m.id)
        self.assertContains(page, "Only 2 left")

    def test_another_products_size_is_rejected(self):
        self.client.post(reverse("add_to_cart", args=[self.jordan.id]), {"variant": self.m.id})
        self.assertEqual(self.client.session.get("cart", {}), {str(self.jordan.id): 1})

    def test_cart_never_goes_over_stock(self):
        self.add_option(self.m, 5)
        self.assertEqual(self.client.session["cart"], {f"{self.hoodie.id}-{self.m.id}": 2})
        self.add_option(self.l)
        self.assertNotIn(f"{self.hoodie.id}-{self.l.id}", self.client.session["cart"])
        self.add(self.shades, 3)
        self.assertEqual(self.client.session["cart"][str(self.shades.id)], 1)
        self.client.post(reverse("increase_quantity", args=[f"{self.hoodie.id}-{self.m.id}"]))
        self.assertEqual(self.client.session["cart"][f"{self.hoodie.id}-{self.m.id}"], 2)

    def test_sizes_are_separate_cart_lines(self):
        from .models import ProductVariant
        s = ProductVariant.objects.create(product=self.hoodie, size="S", stock=4)
        self.add_option(self.m)
        self.add_option(s, 2)
        lines = self.client.get(reverse("view_cart")).context["cart_items"]
        self.assertEqual(sorted((l["variant"].size, l["quantity"]) for l in lines), [("M", 1), ("S", 2)])

    def test_ordering_takes_stock_and_cancelling_puts_it_back(self):
        self.client.force_login(self.user)
        self.add_option(self.m, 2)
        self.add(self.shades)
        self.checkout()
        order = Order.objects.get()
        self.m.refresh_from_db(); self.shades.refresh_from_db()
        self.assertEqual((self.m.stock, self.shades.stock), (0, 0))
        self.assertEqual(order.items.get(variant=self.m).option, "M")
        self.assertTrue(Product.objects.prefetch_related("variants").get(id=self.hoodie.id).sold_out)
        self.client.post(reverse("cancel_order", args=[order.id]))
        self.m.refresh_from_db(); self.shades.refresh_from_db()
        self.assertEqual((self.m.stock, self.shades.stock), (2, 1))
        order.refresh_from_db()
        self.assertFalse(order.cancel())  # second cancel does nothing
        self.m.refresh_from_db()
        self.assertEqual(self.m.stock, 2)

    def test_stock_sold_elsewhere_blocks_checkout(self):
        self.client.force_login(self.user)
        self.add_option(self.m, 2)
        type(self.m).objects.filter(id=self.m.id).update(stock=1)  # someone else bought one
        self.checkout()
        self.assertEqual(Order.objects.count(), 0)
        self.assertEqual(self.client.session["cart"][f"{self.hoodie.id}-{self.m.id}"], 1)

    def test_sold_out_card_and_page(self):
        self.m.stock = 0
        self.m.save()
        self.assertContains(self.client.get(reverse("store")), "Sold out")
        self.assertContains(self.client.get(reverse("product_detail", args=[self.hoodie.id])), "Sold out")

    def test_unpaid_online_orders_release_their_stock(self):
        from datetime import timedelta
        from django.utils import timezone
        self.client.force_login(self.user)
        self.add_option(self.m)
        with override_settings(KHALTI_SECRET_KEY="test"):
            with mock.patch("store.views.payments.khalti_start", return_value=("pidx1", "https://pay.khalti.com/x")):
                self.checkout(payment="khalti")
        order = Order.objects.get()
        self.m.refresh_from_db()
        self.assertEqual(self.m.stock, 1)
        Order.objects.filter(id=order.id).update(created_at=timezone.now() - timedelta(hours=2))
        self.assertEqual(Order.release_unpaid(), 1)
        self.m.refresh_from_db()
        self.assertEqual(self.m.stock, 2)


class MoneyTests(TestCase):
    def test_rupees_with_nepali_grouping(self):
        from .templatetags.money import npr
        self.assertEqual(npr(Decimal("999")), "Rs. 999")
        self.assertEqual(npr(Decimal("1500.00")), "Rs. 1,500")
        self.assertEqual(npr(Decimal("125000")), "Rs. 1,25,000")
        self.assertEqual(npr(Decimal("12345678.5")), "Rs. 1,23,45,678.50")
        self.assertEqual(npr(None), "")


@override_settings(KHALTI_SECRET_KEY="test_secret", ESEWA_SECRET_KEY="8gBm/:&EnhH.1/q(", ESEWA_PRODUCT_CODE="EPAYTEST")
class WalletTests(StoreTestCase):
    def start(self, method):
        self.client.force_login(self.user)
        self.add(self.jordan)
        return self.checkout(payment=method)

    def start_khalti(self):
        with mock.patch("store.payments.requests.post") as post:
            post.return_value = SimpleNamespace(status_code=200, json=lambda: {"pidx": "PIDX1", "payment_url": "https://test-pay.khalti.com/?pidx=PIDX1"})
            r = self.client.get(self.start("khalti")["Location"])
        return r, post

    def lookup(self, status, total):
        return mock.patch("store.payments.requests.post", return_value=SimpleNamespace(
            status_code=200, json=lambda: {"status": status, "transaction_id": "TXN9", "total_amount": total}))

    def test_khalti_sends_amount_in_paisa_and_redirects(self):
        r, post = self.start_khalti()
        self.assertEqual(r["Location"], "https://test-pay.khalti.com/?pidx=PIDX1")
        payload = post.call_args.kwargs["json"]
        self.assertEqual(payload["amount"], 19999 + 10000)  # Rs. 199.99 + Rs. 100 delivery
        self.assertEqual(post.call_args.kwargs["headers"]["Authorization"], "Key test_secret")
        self.assertTrue(payload["return_url"].endswith(reverse("khalti_return")))
        order = Order.objects.get()
        self.assertEqual((order.status, order.payment_reference), (Order.AWAITING_PAYMENT, "PIDX1"))
        self.assertEqual(self.client.session["cart"], {str(self.jordan.id): 1})  # kept until paid

    def test_khalti_paid_only_after_lookup_confirms_full_amount(self):
        self.start_khalti()
        with self.lookup("Completed", 100):  # wrong amount
            self.client.get(reverse("khalti_return"), {"pidx": "PIDX1", "status": "Completed"})
        self.assertEqual(Order.objects.get().status, Order.AWAITING_PAYMENT)
        with self.lookup("Pending", 29999):
            self.client.get(reverse("khalti_return"), {"pidx": "PIDX1", "status": "Completed"})
        self.assertEqual(Order.objects.get().status, Order.AWAITING_PAYMENT)
        with self.lookup("Completed", 29999):
            r = self.client.get(reverse("khalti_return"), {"pidx": "PIDX1"})
        order = Order.objects.get()
        self.assertRedirects(r, reverse("payment_done", args=[order.id]))
        self.assertEqual((order.status, order.payment_transaction_id), (Order.PAID, "TXN9"))
        self.assertEqual(self.client.session["cart"], {})

    def test_khalti_cancel_cancels_order(self):
        self.start_khalti()
        order = Order.objects.get()
        with self.lookup("User canceled", 29999):
            r = self.client.get(reverse("khalti_return"), {"pidx": "PIDX1"})
        self.assertRedirects(r, reverse("payment_failed", args=[order.id]), fetch_redirect_response=False)
        with self.lookup("User canceled", 29999):
            self.client.get(r["Location"])
        self.assertEqual(Order.objects.get().status, Order.CANCELLED)

    def make_old(self):
        Order.objects.update(created_at=timezone.now() - timedelta(minutes=61))

    def test_paid_order_survives_when_the_customer_never_comes_back(self):
        self.start_khalti()
        self.make_old()
        with self.lookup("Completed", 29999):
            self.assertEqual(Order.release_unpaid(), 0)
        order = Order.objects.get()
        self.assertEqual((order.status, order.payment_transaction_id), (Order.PAID, "TXN9"))

    def test_old_order_waits_when_the_wallet_cannot_answer(self):
        import requests
        self.start_khalti()
        self.make_old()
        with mock.patch("store.payments.requests.post", side_effect=requests.ConnectionError):
            self.assertEqual(Order.release_unpaid(), 0)
        with self.lookup("Pending", 29999):
            self.assertEqual(Order.release_unpaid(), 0)
        self.assertEqual(Order.objects.get().status, Order.AWAITING_PAYMENT)
        with self.lookup("Expired", 29999):
            self.assertEqual(Order.release_unpaid(), 1)

    def test_opening_the_failed_page_cannot_cancel_a_paid_order(self):
        self.start_khalti()
        with self.lookup("Completed", 29999):
            self.client.get(reverse("payment_failed", args=[Order.objects.get().id]))
            self.assertEqual(Order.objects.get().status, Order.PAID)

    def test_paying_twice_is_stopped(self):
        self.start_khalti()
        order = Order.objects.get()
        with self.lookup("Completed", 29999):
            r = self.client.get(reverse("pay_order", args=[order.id]))
        self.assertRedirects(r, reverse("payment_done", args=[order.id]))

    def test_other_user_cannot_use_the_return_link(self):
        self.start_khalti()
        self.client.force_login(self.other)
        with self.lookup("Completed", 29999):
            self.client.get(reverse("khalti_return"), {"pidx": "PIDX1"})
        self.assertEqual(Order.objects.get().status, Order.AWAITING_PAYMENT)

    def esewa_return_data(self, order, signature=None):
        import base64, json
        from . import payments
        payload = {"transaction_code": "000ABC", "status": "COMPLETE", "total_amount": "299.99",
                   "transaction_uuid": order.payment_reference, "product_code": "EPAYTEST",
                   "signed_field_names": "transaction_code,status,total_amount,transaction_uuid,product_code,signed_field_names"}
        payload["signature"] = signature or payments.esewa_signature(payload, payload["signed_field_names"].split(","))
        return base64.b64encode(json.dumps(payload).encode()).decode()

    def test_esewa_form_is_signed(self):
        from . import payments
        page = self.client.get(self.start("esewa")["Location"])
        order = Order.objects.get()
        fields = page.context["fields"]
        self.assertEqual(page.context["action"], "https://rc-epay.esewa.com.np/api/epay/main/v2/form")
        self.assertEqual((fields["amount"], fields["product_delivery_charge"], fields["total_amount"]), ("199.99", "100", "299.99"))
        self.assertEqual(fields["transaction_uuid"], order.payment_reference)
        self.assertEqual(fields["signature"], payments.esewa_signature(fields, ["total_amount", "transaction_uuid", "product_code"]))

    def test_esewa_needs_valid_signature_and_status_check(self):
        self.client.get(self.start("esewa")["Location"])
        order = Order.objects.get()
        complete = mock.patch("store.payments.requests.get", return_value=SimpleNamespace(json=lambda: {"transaction_uuid": order.payment_reference, "product_code": "EPAYTEST", "total_amount": 299.99, "status": "COMPLETE", "ref_id": "REF1"}))
        with complete:
            self.client.get(reverse("esewa_return"), {"data": self.esewa_return_data(order, signature="forged")})
        self.assertEqual(Order.objects.get().status, Order.AWAITING_PAYMENT)
        with mock.patch("store.payments.requests.get", return_value=SimpleNamespace(json=lambda: {"transaction_uuid": order.payment_reference, "product_code": "EPAYTEST", "total_amount": 299.99, "status": "PENDING"})):
            self.client.get(reverse("esewa_return"), {"data": self.esewa_return_data(order)})
        self.assertEqual(Order.objects.get().status, Order.AWAITING_PAYMENT)
        with complete as get:
            r = self.client.get(reverse("esewa_return"), {"data": self.esewa_return_data(order)})
        self.assertRedirects(r, reverse("payment_done", args=[order.id]))
        self.assertEqual(get.call_args.kwargs["params"]["total_amount"], "299.99")
        self.assertEqual(Order.objects.get().payment_transaction_id, "REF1")

    def test_wallet_down_does_not_crash(self):
        import requests
        self.client.force_login(self.user)
        self.add(self.jordan)
        with mock.patch("store.payments.requests.post", side_effect=requests.ConnectionError):
            r = self.client.get(self.checkout(payment="khalti")["Location"], follow=True)
        self.assertContains(r, "Khalti could not be reached")


class OrderLimitTests(StoreTestCase):
    def test_one_customer_cannot_hold_all_the_stock(self):
        self.client.force_login(self.user)
        for _ in range(Order.MAX_OPEN + 1):
            self.add(self.tee)
            response = self.checkout()
        self.assertEqual(Order.objects.count(), Order.MAX_OPEN)
        self.assertContains(response, "open orders")

    def test_order_pages_are_not_cached(self):
        self.client.force_login(self.user)
        self.assertIn("no-store", self.client.get(reverse("my_orders"))["Cache-Control"])


class ImageRuleTests(TestCase):
    def test_only_real_photos_of_a_sensible_size(self):
        from django.core.exceptions import ValidationError
        from django.core.files.uploadedfile import SimpleUploadedFile
        for name, content in [("page.svg", b"<svg onload=alert(1)>"), ("big.jpg", b"0" * (5 * 1024 * 1024 + 1))]:
            product = Product(name="Tee", description="x", price=1, image=SimpleUploadedFile(name, content))
            with self.assertRaises(ValidationError):
                product.full_clean()


class DemoCatalogTests(TestCase):
    def test_loads_once_with_pictures_and_stock(self):
        import tempfile
        from django.core.management import call_command
        from io import StringIO
        with tempfile.TemporaryDirectory() as folder, override_settings(MEDIA_ROOT=folder):
            for _ in range(2):
                call_command("load_demo_catalog", stdout=StringIO())
            self.assertEqual(Product.objects.count(), 10)
            self.assertTrue(all(p.image and p.has_options for p in Product.objects.all()))
            home = self.client.get(reverse("home"))
            self.assertContains(home, "Shop sunglasses")
            page = self.client.get(reverse("product_detail", args=[Product.objects.get(name="Durbar Square Frame").id]))
            self.assertContains(page, "<title>Durbar Square Frame | Soul Trend</title>", html=True)


class MyOrdersTests(StoreTestCase):
    def place_order(self, user):
        self.client.force_login(user)
        self.add(self.tee)
        self.checkout()
        return Order.objects.filter(user=user).latest("id")

    def test_users_only_see_their_own_orders(self):
        mine = self.place_order(self.user)
        theirs = self.place_order(self.other)
        self.client.force_login(self.user)
        self.assertEqual(list(self.client.get(reverse("my_orders")).context["orders"]), [mine])
        self.assertEqual(self.client.get(reverse("order_confirmation", args=[theirs.id])).status_code, 404)

    def test_cancel_own_pending_order_only(self):
        mine = self.place_order(self.user)
        theirs = self.place_order(self.other)
        self.client.force_login(self.user)
        self.assertEqual(self.client.post(reverse("cancel_order", args=[theirs.id])).status_code, 404)
        self.client.post(reverse("cancel_order", args=[mine.id]))
        mine.refresh_from_db()
        self.assertEqual(mine.status, Order.CANCELLED)
        Order.objects.filter(id=theirs.id).update(status=Order.PAID)
        self.client.force_login(self.other)
        self.client.post(reverse("cancel_order", args=[theirs.id]))
        self.assertEqual(Order.objects.get(id=theirs.id).status, Order.PAID)


class SaleTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.shoes = Category.objects.create(name="Shoes")
        cls.tees = Category.objects.create(name="T-shirt")
        cls.jordan = Product.objects.create(name="Jordan 1", description="x", category=cls.shoes,
                                            price=Decimal("99.99"), compare_at_price=Decimal("199.99"), final_sale=True)
        cls.tee = Product.objects.create(name="Logo Tee", description="x", category=cls.tees,
                                         price=Decimal("28.00"), compare_at_price=Decimal("35.00"))
        cls.hoodie = Product.objects.create(name="Hoodie", description="x", price=Decimal("60.00"))

    def test_discount_math(self):
        self.assertTrue(self.jordan.on_sale)
        self.assertEqual(self.jordan.discount_percent, 50)
        self.assertEqual(self.jordan.savings, Decimal("100.00"))
        self.assertFalse(self.hoodie.on_sale)
        self.assertEqual(self.hoodie.discount_percent, 0)

    def test_original_price_must_be_higher(self):
        from django.core.exceptions import ValidationError
        product = Product(name="Bad", description="x", price=Decimal("50"), compare_at_price=Decimal("40"))
        with self.assertRaises(ValidationError):
            product.full_clean()

    def test_sale_page_lists_only_discounted_products(self):
        response = self.client.get(reverse("sale"))
        self.assertEqual(list(response.context["products"]), [self.tee, self.jordan])
        self.assertContains(response, "50% off")
        self.assertContains(response, "Final sale")
        self.assertContains(response, "Up to 50% off")
        self.assertNotContains(response, "Hoodie")

    def test_sort_filters_and_bad_input(self):
        url = reverse("sale")
        ranked = self.client.get(url, {"sort": "discount"}).context["products"]
        self.assertEqual(list(ranked), [self.jordan, self.tee])
        cheap_first = self.client.get(url, {"sort": "price_asc"}).context["products"]
        self.assertEqual(list(cheap_first), [self.tee, self.jordan])
        self.assertEqual(list(self.client.get(url, {"category": self.tees.id}).context["products"]), [self.tee])
        self.assertEqual(list(self.client.get(url, {"price": "under2000"}).context["products"]), [self.tee, self.jordan])
        self.assertEqual(list(self.client.get(url, {"off": "40"}).context["products"]), [self.jordan])
        weird = self.client.get(url, {"sort": "drop table", "price": "free", "off": "99"})
        self.assertEqual(weird.status_code, 200)
        self.assertEqual(len(weird.context["products"]), 2)

    def test_price_filter_is_in_rupees(self):
        Product.objects.filter(id=self.jordan.id).update(price=Decimal("5000.00"), compare_at_price=Decimal("9000.00"))
        url = reverse("sale")
        self.assertNotContains(self.client.get(url), "$")
        self.assertContains(self.client.get(url), "Under Rs. 2,000")
        for key, expected in {"under2000": [self.tee], "2000to5000": [], "5000to10000": [self.jordan]}.items():
            self.assertEqual(list(self.client.get(url, {"price": key}).context["products"]), expected, key)

    def test_promotion_shows_and_expires(self):
        from datetime import timedelta
        from django.utils import timezone
        from .models import Promotion
        promo = Promotion.objects.create(title="Cyber Monday", subtitle="Up to 60% off",
                                         announcements="First line\n\nSecond line",
                                         ends_at=timezone.now() + timedelta(days=1))
        self.assertEqual(promo.announcement_list, ["First line", "Second line"])
        home = self.client.get(reverse("home"))
        self.assertContains(home, "Second line")
        self.assertContains(home, "Shop the sale")
        promo.ends_at = timezone.now() - timedelta(minutes=1)
        promo.save()
        self.assertIsNone(Promotion.current())
        self.assertNotContains(self.client.get(reverse("home")), "Shop the sale")

    def test_cart_charges_the_sale_price(self):
        self.client.post(reverse("add_to_cart", args=[self.jordan.id]))
        self.assertEqual(self.client.get(reverse("view_cart")).context["total"], Decimal("99.99"))

    def test_demo_sale_command_round_trip(self):
        from django.core.management import call_command
        from io import StringIO
        call_command("start_demo_sale", stdout=StringIO())
        self.hoodie.refresh_from_db()
        self.assertTrue(self.hoodie.on_sale)
        self.assertEqual(self.hoodie.compare_at_price, Decimal("60.00"))
        call_command("start_demo_sale", "--undo", stdout=StringIO())
        self.hoodie.refresh_from_db()
        self.jordan.refresh_from_db()
        self.assertEqual(self.hoodie.price, Decimal("60.00"))
        self.assertEqual(self.jordan.price, Decimal("199.99"))
