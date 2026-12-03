from django.contrib import admin, messages
from django.db.models import Sum

from .models import Category, DeliveryZone, Order, OrderItem, Product, ProductVariant, Promotion


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    search_fields = ["name"]


CLOTHING_SIZES = ["XS", "S", "M", "L", "XL", "XXL"]


class ProductVariantInline(admin.TabularInline):
    model = ProductVariant
    extra = 0
    fields = ["size", "color", "stock", "sku", "position"]


class StockFilter(admin.SimpleListFilter):
    title = "stock"
    parameter_name = "stock"

    def lookups(self, request, model_admin):
        return [("out", "Sold out"), ("low", "Running low (3 or fewer)")]

    def queryset(self, request, queryset):
        ids = [p.id for p in queryset.prefetch_related("variants")
               if (self.value() == "out" and p.sold_out) or (self.value() == "low" and p.low_stock)]
        return queryset.filter(id__in=ids) if self.value() else queryset


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ["name", "category", "price", "compare_at_price", "final_sale", "in_stock"]
    list_editable = ["price", "compare_at_price", "final_sale"]
    list_filter = ["category", "final_sale", StockFilter]
    search_fields = ["name", "description", "variants__sku"]
    inlines = [ProductVariantInline]
    actions = ["add_clothing_sizes", "add_one_size"]

    def get_queryset(self, request):
        return super().get_queryset(request).prefetch_related("variants")

    @admin.display(description="In stock")
    def in_stock(self, product):
        available = product.available
        return "Not tracked" if available is None else available

    @admin.action(description="Add sizes XS to XXL (stock 0) to selected products")
    def add_clothing_sizes(self, request, queryset):
        added = 0
        for product in queryset:
            for position, size in enumerate(CLOTHING_SIZES):
                _, created = ProductVariant.objects.get_or_create(product=product, size=size, color="", defaults={"position": position})
                added += created
        self.message_user(request, f"Added {added} sizes. Now open each product and type in how many you have of each.")

    @admin.action(description="Add a single 'One size' option (for sunglasses, caps...)")
    def add_one_size(self, request, queryset):
        added = sum(ProductVariant.objects.get_or_create(product=p, size="One size", color="")[1] for p in queryset)
        self.message_user(request, f"Added {added} options. Set the stock on each, and add colors or lens types if you have them.")


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0
    readonly_fields = ["product", "option", "product_name", "unit_price", "quantity"]
    fields = readonly_fields
    can_delete = False


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ["id", "full_name", "phone", "city", "total", "payment_method", "status", "created_at"]
    list_filter = ["status", "payment_method", "province", "delivery_zone", "created_at"]
    search_fields = ["id", "full_name", "user__username", "phone", "city", "payment_transaction_id"]
    readonly_fields = ["user", "status", "delivery_fee", "total", "payment_method",
                       "payment_reference", "payment_transaction_id", "created_at"]
    fieldsets = [
        ("Customer", {"fields": ["user", "full_name", "phone"]}),
        ("Delivery", {"fields": ["province", "city", "address", "landmark", "delivery_zone", "delivery_fee", "tracking_note"]}),
        ("Payment", {"fields": ["status", "total", "payment_method", "payment_reference", "payment_transaction_id", "created_at"]}),
    ]
    inlines = [OrderItemInline]
    # Cash on delivery: Placed -> Out for delivery -> Delivered (cash collected).
    # Khalti / eSewa:   Paid   -> Out for delivery -> Delivered.
    actions = ["mark_shipped", "mark_delivered", "cancel_and_restock"]

    def _move(self, request, queryset, allowed_from, to, label):
        moved = queryset.filter(status__in=allowed_from).update(status=to)
        skipped = queryset.count() - moved
        self.message_user(request, f"{moved} order(s) marked {label}." + (f" {skipped} skipped (wrong status)." if skipped else ""),
                          messages.SUCCESS if moved else messages.WARNING)

    @admin.action(description="Mark out for delivery")
    def mark_shipped(self, request, queryset):
        self._move(request, queryset, [Order.PENDING, Order.PAID], Order.SHIPPED, "out for delivery")

    @admin.action(description="Mark delivered")
    def mark_delivered(self, request, queryset):
        self._move(request, queryset, [Order.SHIPPED], Order.DELIVERED, "delivered")

    @admin.action(description="Cancel and put items back in stock")
    def cancel_and_restock(self, request, queryset):
        cancelled = sum(1 for order in queryset if order.status != Order.CANCELLED and order.cancel())
        self.message_user(request, f"Cancelled {cancelled} order(s) and restocked their items.")


@admin.register(DeliveryZone)
class DeliveryZoneAdmin(admin.ModelAdmin):
    list_display = ["name", "fee", "estimate", "is_active", "position"]
    list_editable = ["fee", "estimate", "is_active", "position"]


@admin.register(Promotion)
class PromotionAdmin(admin.ModelAdmin):
    list_display = ["title", "subtitle", "starts_at", "ends_at", "is_active"]
    list_filter = ["is_active"]
