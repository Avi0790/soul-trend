"""Set up an authenticator app for an admin account.

    python manage.py admin_2fa <username>

Scan the QR code, then set ADMIN_REQUIRE_2FA=True and restart. Running it again replaces the old code.
"""
import qrcode
from django.contrib.auth.models import User
from django.core.management.base import BaseCommand, CommandError
from django_otp.plugins.otp_totp.models import TOTPDevice


class Command(BaseCommand):
    help = "Create an authenticator-app code for an admin account and show it as a QR code."

    def add_arguments(self, parser):
        parser.add_argument("username")

    def handle(self, *args, username, **options):
        user = User.objects.filter(username=username, is_staff=True).first()
        if user is None:
            raise CommandError(f"There is no admin account called {username}.")
        TOTPDevice.objects.filter(user=user).delete()
        device = TOTPDevice.objects.create(user=user, name="Authenticator app", confirmed=True)
        qr = qrcode.QRCode(border=2)
        qr.add_data(device.config_url)
        qr.print_ascii(out=self.stdout)
        self.stdout.write(f"Can't scan it? Add this address by hand: {device.config_url}")
        self.stdout.write(self.style.SUCCESS("Now set ADMIN_REQUIRE_2FA=True and restart the site."))
