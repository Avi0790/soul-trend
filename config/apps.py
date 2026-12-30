from django.conf import settings
from django.contrib.admin.apps import AdminConfig


class StoreAdminConfig(AdminConfig):
    default_site = "config.admin.TwoStepAdminSite" if settings.ADMIN_REQUIRE_2FA else "config.admin.StoreAdminSite"
