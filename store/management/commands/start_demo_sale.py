"""Put some products on sale and start a promotion so the sale page has something to show.

    python manage.py start_demo_sale          # start the demo sale
    python manage.py start_demo_sale --undo   # put prices back and turn the promotion off
"""
from datetime import timedelta
from decimal import ROUND_DOWN, Decimal

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from store.models import Product, Promotion

DEMO_TITLE = "Cyber Monday"
DISCOUNTS = [Decimal("0.50"), Decimal("0.30"), Decimal("0.40"), Decimal("0.20"), Decimal("0.60")]


def sale_price(original, discount):
    """Discounted price in whole rupees, rounded down to the nearest 10 (never below Rs. 1)."""
    target = (original * (1 - discount) / 10).quantize(Decimal("1"), rounding=ROUND_DOWN) * 10
    return max(target, Decimal("1"))


class Command(BaseCommand):
    help = "Start (or undo) a demo Cyber Monday sale."

    def add_arguments(self, parser):
        parser.add_argument("--undo", action="store_true", help="Restore original prices and end the demo promotion.")

    @transaction.atomic
    def handle(self, *args, undo=False, **options):
        if undo:
            restored = 0
            for product in Product.objects.filter(compare_at_price__isnull=False):
                product.price = product.compare_at_price
                product.compare_at_price = None
                product.final_sale = False
                product.save(update_fields=["price", "compare_at_price", "final_sale"])
                restored += 1
            Promotion.objects.filter(title=DEMO_TITLE).update(is_active=False)
            self.stdout.write(self.style.SUCCESS(f"Restored {restored} prices and ended the demo sale."))
            return

        # Every other product goes on sale, so the store still has full-price items too
        products = list(Product.objects.filter(compare_at_price__isnull=True).order_by("id"))
        marked = 0
        for index, product in enumerate(products[::2]):
            discount = DISCOUNTS[index % len(DISCOUNTS)]
            product.compare_at_price = product.price
            product.price = sale_price(product.price, discount)
            product.final_sale = discount >= Decimal("0.50")
            product.save(update_fields=["price", "compare_at_price", "final_sale"])
            marked += 1

        now = timezone.now()
        Promotion.objects.update_or_create(
            title=DEMO_TITLE,
            defaults={
                "subtitle": "Up to 60% off sitewide",
                "fine_print": "Exclusions apply. Sale prices end when the timer runs out.",
                "announcements": "Cyber Monday: up to 60% off sitewide\nCash on delivery, Khalti or eSewa\nHurry, the sale ends when the timer runs out",
                "starts_at": now,
                "ends_at": now + timedelta(days=2),
                "is_active": True,
            },
        )
        self.stdout.write(self.style.SUCCESS(f"Put {marked} products on sale and started the {DEMO_TITLE} promotion."))
