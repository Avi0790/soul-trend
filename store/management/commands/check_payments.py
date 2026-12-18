"""Confirm or release unpaid wallet orders. Run it every 15 minutes or so with a scheduled job.

Checkout does a little of this itself, but on a quiet day nobody may visit for hours.
"""
from django.core.management.base import BaseCommand

from store.models import Order


class Command(BaseCommand):
    help = "Ask Khalti and eSewa about unpaid orders, then mark them paid or put their stock back."

    def handle(self, *args, **options):
        waiting = Order.objects.filter(status=Order.AWAITING_PAYMENT).count()
        cancelled = Order.release_unpaid()
        left = Order.objects.filter(status=Order.AWAITING_PAYMENT).count()
        self.stdout.write(f"{waiting - cancelled - left} paid, {cancelled} cancelled, {left} still waiting.")
