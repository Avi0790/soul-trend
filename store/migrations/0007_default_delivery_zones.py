from decimal import Decimal

from django.db import migrations

# Starting values only. Change the fees in the admin (Delivery zones) to match your courier.
ZONES = [
    ("Inside Kathmandu Valley", Decimal("100"), "1 to 2 days"),
    ("Outside Kathmandu Valley", Decimal("200"), "3 to 5 days"),
]


def add_zones(apps, schema_editor):
    DeliveryZone = apps.get_model("store", "DeliveryZone")
    if not DeliveryZone.objects.exists():
        for position, (name, fee, estimate) in enumerate(ZONES):
            DeliveryZone.objects.create(name=name, fee=fee, estimate=estimate, position=position)


class Migration(migrations.Migration):
    dependencies = [("store", "0006_variants_delivery_nepal_payments")]
    operations = [migrations.RunPython(add_zones, migrations.RunPython.noop)]
