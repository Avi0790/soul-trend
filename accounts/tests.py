from django.contrib.auth.models import User
from django.core import mail
from django.core.cache import cache
from django.core.management import CommandError, call_command
from django.test import RequestFactory, TestCase, override_settings
from django.urls import reverse

from config.security import client_ip


class AccountTests(TestCase):
    def setUp(self):
        cache.clear()  # request limits are counted in the cache

    def test_register_logs_in_and_follows_next(self):
        r = self.client.post(reverse("register") + "?next=/store/checkout/", {
            "username": "newbie", "email": "newbie@example.com", "password1": "Str0ng-pass-123", "password2": "Str0ng-pass-123",
            "next": "/store/checkout/",
        })
        self.assertEqual(r["Location"], "/store/checkout/")
        self.assertTrue(User.objects.filter(username="newbie").exists())
        self.assertEqual(int(self.client.session["_auth_user_id"]), User.objects.get(username="newbie").id)

    def test_register_rejects_weak_or_mismatched_passwords(self):
        for p1, p2 in [("123", "123"), ("password", "password"), ("Str0ng-pass-123", "different-123")]:
            r = self.client.post(reverse("register"), {"username": "x", "email": "x@example.com", "password1": p1, "password2": p2})
            self.assertEqual(r.status_code, 200)
        self.assertFalse(User.objects.filter(username="x").exists())

    def test_login_logout(self):
        User.objects.create_user("buyer", password="Str0ng-pass-123")
        bad = self.client.post(reverse("login"), {"username": "buyer", "password": "wrong"})
        self.assertEqual(bad.status_code, 200)
        r = self.client.post(reverse("login"), {"username": "buyer", "password": "Str0ng-pass-123"})
        self.assertRedirects(r, reverse("home"))
        self.assertEqual(self.client.get(reverse("logout")).status_code, 405)  # logout is POST-only
        self.client.post(reverse("logout"))
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_login_ignores_redirects_to_other_sites(self):
        User.objects.create_user("buyer", password="Str0ng-pass-123")
        r = self.client.post(reverse("login"), {"username": "buyer", "password": "Str0ng-pass-123",
                                                 "next": "https://evil.example.com/"})
        self.assertRedirects(r, reverse("home"))


class SecurityTests(TestCase):
    PASSWORD = "Str0ng-pass-123"

    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user("buyer", email="buyer@example.com", password=self.PASSWORD)

    def sign_in(self, password, username="buyer", url=None):
        return self.client.post(url or reverse("login"), {"username": username, "password": password})

    def test_five_wrong_passwords_lock_the_account_for_that_address(self):
        for _ in range(5):
            response = self.sign_in("wrong")
        self.assertContains(response, "Sign-in paused", status_code=429)
        self.assertEqual(self.sign_in(self.PASSWORD).status_code, 429)  # the right password doesn't get in either
        self.assertNotIn("_auth_user_id", self.client.session)
        other = self.client.post(reverse("login"), {"username": "buyer", "password": self.PASSWORD}, REMOTE_ADDR="10.9.8.7")
        self.assertEqual(other.status_code, 302)  # a stranger can't lock the customer out everywhere

    def test_admin_login_locks_too(self):
        User.objects.create_superuser("boss", "boss@example.com", self.PASSWORD)
        for _ in range(5):
            response = self.sign_in("wrong", "boss", reverse("admin:login"))
        self.assertEqual(response.status_code, 429)

    def test_every_page_sends_the_security_headers(self):
        for url in (reverse("home"), reverse("login"), reverse("admin:login")):
            response = self.client.get(url)
            policy = response["Content-Security-Policy"]
            self.assertIn("default-src 'self'", policy)
            self.assertNotIn("unsafe-inline", policy)
            self.assertIn("frame-ancestors 'none'", policy)
            self.assertEqual(response["X-Frame-Options"], "DENY")
            self.assertEqual(response["X-Content-Type-Options"], "nosniff")
            self.assertIn("camera=()", response["Permissions-Policy"])

    def test_pages_have_no_inline_code_for_the_policy_to_block(self):
        for url in (reverse("home"), reverse("store"), reverse("sale"), reverse("login"), reverse("register"), reverse("view_cart")):
            page = self.client.get(url).content.decode()
            self.assertNotIn("style=", page, url)
            self.assertNotRegex(page, r"<script(?![^>]*src=)", url)

    def test_password_reset(self):
        known = self.client.post(reverse("password_reset"), {"email": "buyer@example.com"})
        unknown = self.client.post(reverse("password_reset"), {"email": "nobody@example.com"})
        self.assertEqual(known["Location"], unknown["Location"])  # doesn't reveal who has an account
        self.assertEqual(len(mail.outbox), 1)
        link = next(line for line in mail.outbox[0].body.splitlines() if line.startswith("http"))
        form = self.client.get(link, follow=True)
        new = "An0ther-pass-456"
        self.client.post(form.redirect_chain[-1][0], {"new_password1": new, "new_password2": new})
        self.assertTrue(User.objects.get().check_password(new))
        self.assertContains(self.client.get(link, follow=True), "This link has expired")

    def test_sign_up_needs_an_unused_email(self):
        data = {"username": "second", "password1": self.PASSWORD, "password2": self.PASSWORD}
        for email in ("", "not-an-email", "BUYER@example.com"):
            self.client.post(reverse("register"), {**data, "email": email})
        self.assertFalse(User.objects.filter(username="second").exists())

    def test_sign_ups_are_limited_per_address(self):
        codes = [self.client.post(reverse("register"), {}).status_code for _ in range(11)]
        self.assertEqual(codes, [200] * 10 + [429])

    def test_forwarded_address_is_only_trusted_behind_a_proxy(self):
        request = RequestFactory().get("/", REMOTE_ADDR="10.0.0.1", HTTP_X_FORWARDED_FOR="1.1.1.1, 2.2.2.2")
        self.assertEqual(client_ip(request), "10.0.0.1")
        with override_settings(TRUSTED_PROXIES=1):
            self.assertEqual(client_ip(request), "2.2.2.2")  # 1.1.1.1 is whatever the visitor typed

    def test_admin_two_step_setup(self):
        with self.assertRaises(CommandError):
            call_command("admin_2fa", "buyer")  # not an admin
        boss = User.objects.create_superuser("boss", "boss@example.com", self.PASSWORD)
        from io import StringIO
        out = StringIO()
        call_command("admin_2fa", "boss", stdout=out)
        self.assertIn("otpauth://totp/", out.getvalue())
        device = boss.totpdevice_set.get()

        # The site is picked at start-up, so check the two-step version directly
        from django_otp.oath import TOTP
        from config.admin import TwoStepAdminSite
        site = TwoStepAdminSite()
        form = {"username": "boss", "password": self.PASSWORD, "otp_device": device.persistent_id}
        request = RequestFactory().post("/admin/login/")
        self.assertFalse(site.login_form(request, {**form, "otp_token": ""}).is_valid())
        self.assertFalse(site.login_form(request, {**form, "otp_token": "000000"}).is_valid())
        device.refresh_from_db()
        device.throttle_reset()
        self.assertTrue(site.login_form(request, {**form, "otp_token": f"{TOTP(device.bin_key).token():06d}"}).is_valid())
        request.user = boss
        boss.is_verified = lambda: False
        self.assertFalse(site.has_permission(request))  # a password alone isn't enough
