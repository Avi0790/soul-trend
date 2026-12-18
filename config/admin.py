"""Which admin site to use. With ADMIN_REQUIRE_2FA on, signing in also needs a code from an authenticator app."""
from django.contrib.admin import AdminSite
from django_otp.admin import OTPAdminSite


class StoreAdminSite(AdminSite):
    site_header = site_title = "Soul Trend admin"


class TwoStepAdminSite(OTPAdminSite):
    site_header = site_title = "Soul Trend admin"

    def __init__(self, name="admin"):
        super().__init__(name)
