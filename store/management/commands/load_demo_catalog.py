"""Fill an empty store with sample clothing and sunglasses, so every page has something to show.

    python manage.py load_demo_catalog

Does nothing if there are already products. The pictures are drawn, not photos of real stock.
"""
from pathlib import Path

from django.core.files import File
from django.core.management.base import BaseCommand
from django.db import transaction

from store.models import Category, Product, ProductVariant

PICTURES = Path(__file__).resolve().parents[2] / "demo"
SIZES = ["S", "M", "L", "XL"]

# name, category, price in rupees, picture, options as {label: stock}, description
CATALOG = [
    ("Sweat Shorts", "Bottoms", 1299, "sweat-shorts", dict(zip(SIZES, [6, 9, 7, 0])),
     "Brushed cotton shorts with side pockets and a drawcord waist."),
    ("Daily Joggers", "Bottoms", 2299, "daily-joggers", dict(zip(SIZES, [4, 8, 8, 3])),
     "Mid-weight cotton joggers. Tapered leg, ribbed cuffs, deep side pockets."),
    ("Field Overshirt", "Outerwear", 3499, "field-overshirt", dict(zip(SIZES, [3, 5, 5, 2])),
     "Cotton twill overshirt with two chest pockets. Wear it buttoned, or open over a tee."),
    ("Flame Cap", "Accessories", 999, "flame-cap", {"One size": 12},
     "Six-panel cotton cap with the Soul Trend flame. Adjustable strap at the back."),
    ("Flame Tee, White", "T-shirts", 1199, "flame-tee-white", dict(zip(SIZES, [8, 12, 10, 5])),
     "Regular-fit cotton tee with the flame on the chest. Pre-washed, so it keeps its size."),
    ("Flame Hoodie", "Outerwear", 3299, "flame-hoodie", dict(zip(SIZES, [2, 6, 6, 4])),
     "Heavy cotton hoodie in marigold, brushed inside. Kangaroo pocket and flat drawcords."),
    ("Ring Road Slim Frame", "Sunglasses", 1899, "ring-road-slim-frame", {"Green lens": 5, "Smoke lens": 7},
     "Low, narrow frame in black acetate. Comes with a soft pouch."),
    ("Flame Tee, Black", "T-shirts", 1199, "flame-tee-black", dict(zip(SIZES, [7, 11, 9, 1])),
     "Regular-fit cotton tee with the flame on the chest. Pre-washed, so it keeps its size."),
    ("Patan Round Frame", "Sunglasses", 2199, "patan-round-frame", {"Amber lens": 6, "Smoke lens": 4},
     "Round frame in brown acetate. Comes with a soft pouch."),
    ("Durbar Square Frame", "Sunglasses", 2199, "durbar-square-frame", {"Smoke lens": 8, "Amber lens": 3, "Green lens": 0},
     "Square frame in black acetate with gold pins. Comes with a soft pouch."),
]


class Command(BaseCommand):
    help = "Add sample products with sizes, stock and pictures to an empty store."

    @transaction.atomic
    def handle(self, *args, **options):
        if Product.objects.exists():
            self.stdout.write("The store already has products, so nothing was added.")
            return
        for name, category, price, picture, stock, description in CATALOG:
            product = Product(
                name=name, description=description, price=price,
                category=Category.objects.get_or_create(name=category)[0],
            )
            with (PICTURES / f"{picture}.webp").open("rb") as file:
                product.image.save(f"{picture}.webp", File(file), save=True)
            ProductVariant.objects.bulk_create(
                ProductVariant(product=product, position=position, stock=count,
                               **({"color": label} if "lens" in label else {"size": label}))
                for position, (label, count) in enumerate(stock.items())
            )
        self.stdout.write(self.style.SUCCESS(f"Added {len(CATALOG)} sample products."))
