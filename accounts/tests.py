from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse


class AccountTests(TestCase):
    def test_register_logs_in_and_follows_next(self):
        r = self.client.post(reverse("register") + "?next=/store/checkout/", {
            "username": "newbie", "password1": "Str0ng-pass-123", "password2": "Str0ng-pass-123",
            "next": "/store/checkout/",
        })
        self.assertEqual(r["Location"], "/store/checkout/")
        self.assertTrue(User.objects.filter(username="newbie").exists())
        self.assertEqual(int(self.client.session["_auth_user_id"]), User.objects.get(username="newbie").id)

    def test_register_rejects_weak_or_mismatched_passwords(self):
        for p1, p2 in [("123", "123"), ("password", "password"), ("Str0ng-pass-123", "different-123")]:
            r = self.client.post(reverse("register"), {"username": "x", "password1": p1, "password2": p2})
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
