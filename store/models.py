from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import FileExtensionValidator
from django.db import models
from django.db.models import F
from django.utils import timezone


MAX_IMAGE_MB = 5


def check_image_size(image):
    if image.size > MAX_IMAGE_MB * 1024 * 1024:
        raise ValidationError(f"Use a photo under {MAX_IMAGE_MB} MB.")


class Category(models.Model):
    name = models.CharField(max_length=100)

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "categories"

    def __str__(self):
        return self.name


class Product(models.Model):
    category = models.ForeignKey(Category, on_delete=models.CASCADE, null=True, blank=True)
    name = models.CharField(max_length=200)
    description = models.TextField()
    price = models.DecimalField(max_digits=10, decimal_places=2)
    compare_at_price = models.DecimalField(
        "original price", max_digits=10, decimal_places=2, null=True, blank=True,
        help_text="Fill this in to put the product on sale. It is shown crossed out next to the price.",
    )
    final_sale = models.BooleanField(default=False, help_text="Show a 'Final sale' note on the product.")
    stock = models.PositiveIntegerField(
        null=True, blank=True,
        help_text="How many you have, for products without sizes or colors. Leave empty to not track stock. "
                  "Products with options (sizes, colors) use the stock on each option instead.",
    )
    image = models.ImageField(upload_to='product_images/', null=True, blank=True,
                              validators=[FileExtensionValidator(["jpg", "jpeg", "png", "webp"]), check_image_size])

    class Meta:
        ordering = ["-id"]

    def __str__(self):
        return self.name

    def clean(self):
        if self.compare_at_price is not None and self.price is not None and self.compare_at_price <= self.price:
            raise ValidationError({"compare_at_price": "The original price has to be higher than the sale price."})

    @property
    def on_sale(self):
        return self.compare_at_price is not None and self.compare_at_price > self.price

    @property
    def discount_percent(self):
        if not self.on_sale:
            return 0
        return int((self.compare_at_price - self.price) / self.compare_at_price * 100)

    @property
    def savings(self):
        return self.compare_at_price - self.price if self.on_sale else Decimal("0.00")

    # Stock. Use prefetch_related("variants") on lists so these don't query once per product.
    @property
    def option_list(self):
        return list(self.variants.all())

    @property
    def has_options(self):
        return bool(self.option_list)

    @property
    def available(self):
        """Units that can be sold, or None when stock isn't tracked."""
        if self.has_options:
            return sum(v.stock for v in self.option_list)
        return self.stock

    @property
    def sold_out(self):
        return self.available == 0

    @property
    def low_stock(self):
        return self.available is not None and 0 < self.available <= LOW_STOCK


LOW_STOCK = 3


class ProductVariant(models.Model):
    """One buyable option of a product: a size, a color, or both (M / Black)."""

    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="variants")
    size = models.CharField(max_length=20, blank=True, help_text="For example: S, M, L, XL, or One size")
    color = models.CharField(max_length=40, blank=True, help_text="For example: Black, or Smoke lens")
    sku = models.CharField("SKU", max_length=40, blank=True, help_text="Your own code for this item (optional)")
    stock = models.PositiveIntegerField(default=0)
    position = models.PositiveSmallIntegerField(default=0, help_text="Lower numbers show first")

    class Meta:
        ordering = ["position", "id"]
        constraints = [
            models.UniqueConstraint(fields=["product", "size", "color"], name="unique_variant_per_product"),
        ]

    def __str__(self):
        return f"{self.product.name} ({self.label})"

    def clean(self):
        if not self.size and not self.color:
            raise ValidationError("Give the option a size, a color, or both.")

    @property
    def label(self):
        return " / ".join(part for part in (self.size, self.color) if part) or "One size"

    @property
    def low_stock(self):
        return 0 < self.stock <= LOW_STOCK


class Promotion(models.Model):
    """A store-wide sale event (Cyber Monday, summer sale...). Only the newest active one is shown."""

    title = models.CharField(max_length=80, help_text="For example: Cyber Monday")
    subtitle = models.CharField(max_length=120, blank=True, help_text="For example: Up to 50% off sitewide")
    fine_print = models.CharField(max_length=120, blank=True, help_text="For example: Exclusions apply")
    announcements = models.TextField(
        blank=True, help_text="Messages for the bar at the top of every page, one per line.",
    )
    starts_at = models.DateTimeField(default=timezone.now)
    ends_at = models.DateTimeField(null=True, blank=True, help_text="Leave empty to run until you turn it off.")
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["-starts_at", "-id"]

    def __str__(self):
        return self.title

    def clean(self):
        if self.ends_at and self.ends_at <= self.starts_at:
            raise ValidationError({"ends_at": "The end time has to be after the start time."})

    @classmethod
    def current(cls):
        now = timezone.now()
        return (
            cls.objects.filter(is_active=True, starts_at__lte=now)
            .filter(models.Q(ends_at__isnull=True) | models.Q(ends_at__gt=now))
            .first()
        )

    @property
    def announcement_list(self):
        return [line.strip() for line in self.announcements.splitlines() if line.strip()]


class DeliveryZone(models.Model):
    """Where you deliver and what it costs, e.g. Inside Kathmandu Valley: Rs. 100."""

    name = models.CharField(max_length=80)
    fee = models.DecimalField(max_digits=10, decimal_places=2)
    estimate = models.CharField(max_length=60, blank=True, help_text="For example: 1 to 2 days")
    is_active = models.BooleanField(default=True)
    position = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["position", "id"]

    def __str__(self):
        return self.name


class Order(models.Model):
    """A placed order. Items copy the product name and price so old orders don't change
    when a product is edited or deleted."""

    PAY_ON_DELIVERY = "cod"
    KHALTI = "khalti"
    ESEWA = "esewa"
    STRIPE = "stripe"
    PAYMENT_CHOICES = [(PAY_ON_DELIVERY, "Cash on delivery"), (KHALTI, "Khalti"), (ESEWA, "eSewa"), (STRIPE, "Card via Stripe")]
    ONLINE = (KHALTI, ESEWA, STRIPE)

    PENDING = "pending"
    AWAITING_PAYMENT = "awaiting_payment"
    PAID = "paid"
    SHIPPED = "shipped"
    DELIVERED = "delivered"
    CANCELLED = "cancelled"
    STATUS_CHOICES = [
        (PENDING, "Placed"),
        (AWAITING_PAYMENT, "Awaiting payment"),
        (PAID, "Paid"),
        (SHIPPED, "Out for delivery"),
        (DELIVERED, "Delivered"),
        (CANCELLED, "Cancelled"),
    ]

    PROVINCES = [
        ("Koshi", "Koshi"),
        ("Madhesh", "Madhesh"),
        ("Bagmati", "Bagmati"),
        ("Gandaki", "Gandaki"),
        ("Lumbini", "Lumbini"),
        ("Karnali", "Karnali"),
        ("Sudurpashchim", "Sudurpashchim"),
    ]

    # Unpaid online orders give their stock back after this many minutes
    PAYMENT_WINDOW_MINUTES = 60
    # Orders one customer can have open at once, so a fake account can't empty the shelves
    MAX_OPEN = 5

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="orders")
    full_name = models.CharField(max_length=120)
    phone = models.CharField(max_length=30)
    province = models.CharField(max_length=20, choices=PROVINCES, blank=True)
    city = models.CharField("city / municipality", max_length=80, blank=True)
    address = models.CharField("street, tole, house", max_length=255)
    landmark = models.CharField(max_length=120, blank=True)
    delivery_zone = models.ForeignKey(DeliveryZone, on_delete=models.PROTECT, null=True, blank=True)
    delivery_fee = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0.00"))
    payment_method = models.CharField(max_length=10, choices=PAYMENT_CHOICES, default=PAY_ON_DELIVERY)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=PENDING)
    total = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0.00"))
    payment_reference = models.CharField(max_length=255, blank=True, help_text="Provider checkout reference")
    payment_transaction_id = models.CharField(max_length=255, blank=True, help_text="Transaction code from the wallet")
    tracking_note = models.CharField(max_length=200, blank=True, help_text="Courier name and tracking number, shown to the customer")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self):
        return f"Order #{self.pk} by {self.user}"

    @property
    def can_cancel(self):
        return self.status in (self.PENDING, self.AWAITING_PAYMENT)

    @property
    def items_total(self):
        return self.total - self.delivery_fee

    @property
    def full_address(self):
        parts = [self.address, self.landmark and f"near {self.landmark}", self.city, self.province and f"{self.province} Province"]
        return ", ".join(p for p in parts if p)

    def cancel(self):
        """Cancel and put the items back in stock. Safe to call twice."""
        from django.db import transaction

        with transaction.atomic():
            order = Order.objects.select_for_update().get(pk=self.pk)
            if order.status != self.status or order.payment_reference != self.payment_reference or order.status == self.CANCELLED:
                self.status = order.status
                return False
            for item in order.items.select_related("variant", "product"):
                item.restock()
            order.status = self.CANCELLED
            order.save(update_fields=["status"])
        self.status = self.CANCELLED
        return True

    def mark_paid(self, transaction_id):
        """Record a payment the wallet confirmed. Returns False if the order had already been cancelled:
        the transaction code is kept, so the shop can refund the customer or send the items."""
        from django.db import transaction

        with transaction.atomic():
            order = Order.objects.select_for_update().get(pk=self.pk)
            if order.status in (self.AWAITING_PAYMENT, self.CANCELLED):
                order.payment_transaction_id = transaction_id
                if order.status == self.AWAITING_PAYMENT:
                    order.status = self.PAID
                order.save(update_fields=["status", "payment_transaction_id"])
        self.status, self.payment_transaction_id = order.status, order.payment_transaction_id
        return order.status != self.CANCELLED

    @classmethod
    def has_room(cls, user):
        return cls.objects.filter(user=user, status__in=(cls.PENDING, cls.AWAITING_PAYMENT)).count() < cls.MAX_OPEN

    @classmethod
    def release_unpaid(cls, limit=None):
        """Cancel online orders that were never paid, so their stock goes back on sale.

        The wallet is asked first: a customer may have paid and then closed the tab. Orders it can't
        answer for are left for the next run. Returns how many were cancelled.
        """
        from . import payments

        cutoff = timezone.now() - timedelta(minutes=cls.PAYMENT_WINDOW_MINUTES)
        stale = cls.objects.filter(status=cls.AWAITING_PAYMENT, created_at__lt=cutoff).order_by("created_at")
        cancelled = 0
        for order in stale[:limit]:
            try:
                if payments.settle(order) == payments.UNPAID:
                    cancelled += order.cancel()
            except payments.PaymentError:
                continue
        return cancelled


class OrderItem(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="items")
    product = models.ForeignKey(Product, on_delete=models.SET_NULL, null=True, blank=True)
    variant = models.ForeignKey(ProductVariant, on_delete=models.SET_NULL, null=True, blank=True)
    product_name = models.CharField(max_length=200)
    option = models.CharField(max_length=80, blank=True)
    unit_price = models.DecimalField(max_digits=10, decimal_places=2)
    quantity = models.PositiveIntegerField()

    def __str__(self):
        label = f"{self.product_name} ({self.option})" if self.option else self.product_name
        return f"{self.quantity} x {label}"

    def restock(self):
        if self.variant_id:
            ProductVariant.objects.filter(pk=self.variant_id).update(stock=F("stock") + self.quantity)
        elif self.product_id:
            Product.objects.filter(pk=self.product_id, stock__isnull=False).update(stock=F("stock") + self.quantity)

    @property
    def subtotal(self):
        return self.unit_price * self.quantity
