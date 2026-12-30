import secrets

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import DecimalField, ExpressionWrapper, F, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST

from . import cards, cart, payments
from .forms import CheckoutForm
from .models import Category, DeliveryZone, Order, OrderItem, Product, ProductVariant


# Catalog

def store(request):
    products = Product.objects.select_related("category").prefetch_related("variants")
    query = request.GET.get("q", "").strip()
    category_id = request.GET.get("category", "")
    if query:
        products = products.filter(Q(name__icontains=query) | Q(description__icontains=query))
    if not category_id.isascii() or not category_id.isdigit() or len(category_id) > 9:
        category_id = ""
    size = request.GET.get("size", "").strip()
    if size:
        products = products.filter(variants__size=size, variants__stock__gt=0).distinct()
    if request.GET.get("saved"):
        products = products.filter(pk__in=request.session.get("saved_products", []))
    sort = request.GET.get("sort", "")
    products = products.order_by(*{
        "low": ("price", "-pk"), "high": ("-price", "-pk"),
    }.get(sort, ("-pk",)))
    if category_id.isdigit():
        products = products.filter(category_id=int(category_id))
    return render(request, "store/store.html", {
        "products": products,
        "categories": Category.objects.filter(product__isnull=False).distinct(),
        "sizes": ProductVariant.objects.filter(stock__gt=0).exclude(size="").values_list("size", flat=True).order_by("size").distinct(),
        "selected_size": size, "sort": sort,
        "query": query,
        "active_category": int(category_id) if category_id.isdigit() else None,
    })


SALE_SORTS = {
    "featured": ("Featured", ["-id"]),
    "discount": ("Biggest discount", ["-discount", "-id"]),
    "price_asc": ("Price: low to high", ["price", "-id"]),
    "price_desc": ("Price: high to low", ["-price", "-id"]),
}
PRICE_RANGES = {
    "under2000": ("Under Rs. 2,000", None, 2000),
    "2000to5000": ("Rs. 2,000 to 5,000", 2000, 5000),
    "5000to10000": ("Rs. 5,000 to 10,000", 5000, 10000),
    "over10000": ("Rs. 10,000 and up", 10000, None),
}
DISCOUNT_STEPS = [20, 30, 40, 50]


def sale(request):
    """Every discounted product, with category tiles, filters and sorting."""
    deals = (
        Product.objects.select_related("category").prefetch_related("variants")
        .filter(compare_at_price__isnull=False, compare_at_price__gt=F("price"))
        .annotate(discount=ExpressionWrapper(
            (F("compare_at_price") - F("price")) * 100 / F("compare_at_price"),
            output_field=DecimalField(max_digits=6, decimal_places=2),
        ))
    )
    all_deals = list(deals)

    # One link per category that has deals
    tiles, seen = [], set()
    for product in all_deals:
        if product.category_id and product.category_id not in seen:
            seen.add(product.category_id)
            tiles.append({"category": product.category})

    category_id = request.GET.get("category", "")
    price_range = request.GET.get("price", "")
    min_off = request.GET.get("off", "")
    sort = request.GET.get("sort", "featured")
    if sort not in SALE_SORTS:
        sort = "featured"

    if category_id.isdigit():
        deals = deals.filter(category_id=int(category_id))
    if price_range in PRICE_RANGES:
        _, low, high = PRICE_RANGES[price_range]
        if low is not None:
            deals = deals.filter(price__gte=low)
        if high is not None:
            deals = deals.filter(price__lt=high)
    if min_off.isdigit() and int(min_off) in DISCOUNT_STEPS:
        deals = deals.filter(discount__gte=int(min_off))
    deals = deals.order_by(*SALE_SORTS[sort][1])

    best = max((p.discount_percent for p in all_deals), default=0)
    filters_on = bool(category_id.isdigit() or price_range in PRICE_RANGES or min_off.isdigit())
    return render(request, "store/sale.html", {
        "products": deals,
        "tiles": tiles,
        "deal_total": len(all_deals),
        "best_discount": best,
        "sorts": [(key, label) for key, (label, _) in SALE_SORTS.items()],
        "price_ranges": [(key, label) for key, (label, _, _) in PRICE_RANGES.items()],
        "discount_steps": DISCOUNT_STEPS,
        "active_category": int(category_id) if category_id.isdigit() else None,
        "active_price": price_range if price_range in PRICE_RANGES else "",
        "active_off": int(min_off) if min_off.isdigit() and int(min_off) in DISCOUNT_STEPS else None,
        "active_sort": sort,
        "filters_on": filters_on,
    })


def product_detail(request, product_id):
    product = get_object_or_404(Product.objects.select_related("category").prefetch_related("variants"), id=product_id)
    related = (
        Product.objects.filter(category=product.category).exclude(id=product.id).prefetch_related("variants")[:4]
        if product.category else []
    )
    options = product.option_list
    first_in_stock = next((v for v in options if v.stock > 0), None)
    return render(request, "store/product.html", {
        "product": product, "related": related, "options": options,
        "selected_option": first_in_stock, "zones": DeliveryZone.objects.filter(is_active=True), "max_quantity": cart.limit_for(product) if not options else cart.MAX_QUANTITY,
    })


# Cart (changes are POST-only so a link or crawler can't modify someone's cart)

def _back(request, fallback):
    target = request.POST.get("next", "")
    return redirect(target if target.startswith("/") and not target.startswith("//") else fallback)


@require_POST
def save_product(request, product_id):
    get_object_or_404(Product, pk=product_id)
    saved = request.session.get("saved_products", [])
    if product_id in saved:
        saved.remove(product_id)
    else:
        saved.append(product_id)
    request.session["saved_products"] = saved[-100:]
    return _back(request, "store")


@require_POST
def add_to_cart(request, product_id):
    product = get_object_or_404(Product, id=product_id)
    variant = None
    if product.variants.exists():
        variant_id = request.POST.get("variant", "")
        variant = product.variants.filter(id=variant_id).first() if variant_id.isdigit() else None
        if variant is None:
            messages.error(request, f"Choose a size or color for {product.name} first.")
            return redirect("product_detail", product_id=product.id)
    try:
        wanted = max(1, int(request.POST.get("quantity", 1)))
    except ValueError:
        wanted = 1

    key = cart.make_key(product.id, variant.id if variant else None)
    name = f"{product.name} ({variant.label})" if variant else product.name
    limit = cart.limit_for(product, variant)
    already = cart.quantity_of(request.session, key)
    if limit == 0:
        messages.error(request, f"Sorry, {name} is sold out.")
        return _back(request, "store")
    new_total = min(already + wanted, limit)
    cart.set_quantity(request.session, key, new_total)
    if new_total < already + wanted:
        messages.info(request, f"Only {limit} of {name} can be ordered, so your cart has {new_total}.")
    else:
        messages.success(request, f"{name} added to your cart.")
    return _back(request, "store")


def view_cart(request):
    lines, total, notes = cart.items(request.session)
    for note in notes:
        messages.info(request, note)
    return render(request, "store/cart.html", {"cart_items": lines, "total": total})


def _change(request, key, delta):
    lines = {line["key"]: line for line in cart.items(request.session)[0]}
    line = lines.get(key)
    if line:
        new = min(line["quantity"] + delta, line["limit"])
        cart.set_quantity(request.session, key, new)
        if delta > 0 and new == line["quantity"]:
            messages.info(request, f"That's all we have of {line['product'].name} right now.")
    return redirect("view_cart")


@require_POST
def increase_quantity(request, key):
    return _change(request, key, +1)


@require_POST
def decrease_quantity(request, key):
    return _change(request, key, -1)


@require_POST
def remove_from_cart(request, key):
    cart.remove(request.session, key)
    return redirect("view_cart")


@require_POST
def clear_cart(request):
    cart.clear(request.session)
    return redirect("view_cart")


# Checkout and orders

class OutOfStock(Exception):
    pass


def _create_order(request, form, lines, payment_method):
    """Save the order and take the items out of stock in one step, so two customers
    can never buy the last shirt at the same time."""
    with transaction.atomic():
        variant_ids = [line["variant"].id for line in lines if line["variant"]]
        product_ids = [line["product"].id for line in lines if not line["variant"]]
        variants = ProductVariant.objects.select_for_update().in_bulk(variant_ids)
        products = Product.objects.select_for_update().in_bulk(product_ids)

        items, items_total = [], 0
        for line in lines:
            product, variant, quantity = line["product"], line["variant"], line["quantity"]
            if variant:
                locked = variants[variant.id]
                if locked.stock < quantity:
                    raise OutOfStock(f"{product.name} ({variant.label})", locked.stock)
                locked.stock -= quantity
                locked.save(update_fields=["stock"])
            else:
                locked = products[product.id]
                if locked.stock is not None:
                    if locked.stock < quantity:
                        raise OutOfStock(product.name, locked.stock)
                    locked.stock -= quantity
                    locked.save(update_fields=["stock"])
            items.append(OrderItem(
                product=product, variant=variant, product_name=product.name,
                option=variant.label if variant else "", unit_price=product.price, quantity=quantity,
            ))
            items_total += product.price * quantity

        order = form.save(commit=False)
        order.user = request.user
        order.delivery_fee = order.delivery_zone.fee
        order.total = items_total + order.delivery_fee
        order.payment_method = payment_method
        order.status = Order.PENDING if payment_method == Order.PAY_ON_DELIVERY else Order.AWAITING_PAYMENT
        order.save()
        for item in items:
            item.order = order
        OrderItem.objects.bulk_create(items)
    return order


def _payment_options():
    options = [(Order.PAY_ON_DELIVERY, "Cash on delivery")]
    if payments.khalti_enabled():
        options.append((Order.KHALTI, "Khalti"))
    if payments.esewa_enabled():
        options.append((Order.ESEWA, "eSewa"))
    if cards.enabled():
        options.append((Order.STRIPE, "Card via Stripe"))
    return options


@never_cache
@login_required
def checkout(request):
    Order.release_unpaid(limit=3)
    lines, items_total, notes = cart.items(request.session)
    for note in notes:
        messages.info(request, note)
    if not lines:
        messages.error(request, "Your cart is empty.")
        return redirect("view_cart")
    if notes and request.method == "POST":
        # Stock changed since they looked at the cart: show them before taking the order.
        return redirect("view_cart")

    options = _payment_options()
    form = CheckoutForm(request.POST or None)
    chosen = request.POST.get("payment", Order.PAY_ON_DELIVERY)
    if request.method == "POST" and form.is_valid():
        if chosen not in dict(options):
            messages.error(request, "Choose a way to pay.")
        elif not Order.has_room(request.user):
            messages.error(request, f"You have {Order.MAX_OPEN} open orders. Cancel one or wait for a delivery before placing another.")
        else:
            try:
                order = _create_order(request, form, lines, chosen)
            except OutOfStock as exc:
                name, left = exc.args
                messages.error(request, f"Sorry, only {left} of {name} left. We updated your cart.")
                return redirect("view_cart")
            if chosen == Order.PAY_ON_DELIVERY:
                cart.clear(request.session)
                return redirect("order_confirmation", order_id=order.id)
            return redirect("pay_order", order_id=order.id)

    zones = list(form.fields["delivery_zone"].queryset)
    return render(request, "store/checkout.html", {
        "form": form, "cart_items": lines, "items_total": items_total,
        "zones": zones, "payment_options": options, "chosen_payment": chosen,
    })


@never_cache
@login_required
@transaction.atomic
def pay_order(request, order_id):
    """Send the customer to Khalti or eSewa for an order that is waiting for payment."""
    order = get_object_or_404(Order.objects.select_for_update(), id=order_id, user=request.user)
    if order.status != Order.AWAITING_PAYMENT or order.payment_method not in Order.ONLINE:
        return redirect("order_confirmation", order_id=order.id)

    if order.payment_reference:
        # They may have already paid in another tab
        try:
            state = payments.settle(order)
            if state == payments.PENDING:
                if order.payment_method == Order.STRIPE:
                    return redirect(cards.start(request, order))
                messages.info(request, "Payment is still open. Finish it in your wallet or check My orders later.")
                return redirect("order_confirmation", order_id=order.pk)
            if state == payments.PAID:
                cart.clear(request.session)
                return redirect("payment_done", order_id=order.id)
        except payments.PaymentError as exc:
            messages.error(request, str(exc))
            return redirect("order_confirmation", order_id=order.id)

    reference = f"ST-{order.id}-{secrets.token_hex(4)}"
    try:
        if order.payment_method == Order.STRIPE:
            return redirect(cards.start(request, order))
        if order.payment_method == Order.KHALTI:
            if not payments.khalti_enabled():
                raise payments.PaymentError("Khalti is not set up on this site.")
            pidx, url = payments.khalti_start(
                order, reference,
                return_url=request.build_absolute_uri(reverse("khalti_return")),
                website_url=request.build_absolute_uri("/"),
            )
            order.payment_reference = pidx
            order.save(update_fields=["payment_reference"])
            return redirect(url)

        if not payments.esewa_enabled():
            raise payments.PaymentError("eSewa is not set up on this site.")
        order.payment_reference = reference
        order.save(update_fields=["payment_reference"])
        action, fields = payments.esewa_form(
            order,
            success_url=request.build_absolute_uri(reverse("esewa_return")),
            failure_url=request.build_absolute_uri(reverse("payment_failed", args=[order.id])),
        )
        return render(request, "store/esewa_redirect.html", {"action": action, "fields": fields, "order": order})
    except payments.PaymentError as exc:
        messages.error(request, str(exc))
        return redirect("order_confirmation", order_id=order.id)


def _after_payment(request, order):
    """Where to send the customer once the wallet has answered. Raises PaymentError if it can't be reached."""
    state = payments.settle(order)
    if state == payments.PAID:
        cart.clear(request.session)
        if order.status == Order.CANCELLED:
            messages.warning(request, "Your payment arrived after the order expired. We'll contact you about it.")
        return redirect("payment_done", order_id=order.id)
    if state == payments.PENDING:
        messages.info(request, f"{order.get_payment_method_display()} hasn't confirmed this payment yet. We'll update the order when it does.")
        return redirect("order_confirmation", order_id=order.id)
    return None


@never_cache
@login_required
def stripe_return(request, order_id):
    order = get_object_or_404(Order, pk=order_id, user=request.user, payment_method=Order.STRIPE)
    try:
        return _after_payment(request, order) or redirect("order_confirmation", order_id=order.pk)
    except payments.PaymentError as exc:
        messages.error(request, str(exc))
        return redirect("order_confirmation", order_id=order.pk)


@never_cache
@login_required
def khalti_return(request):
    pidx = request.GET.get("pidx", "")
    order = Order.objects.filter(user=request.user, payment_method=Order.KHALTI, payment_reference=pidx).first() if pidx else None
    if order is None:
        messages.error(request, "We couldn't find that payment.")
        return redirect("my_orders")
    try:
        return _after_payment(request, order) or redirect("payment_failed", order_id=order.id)
    except payments.PaymentError as exc:
        messages.error(request, str(exc))
        return redirect("order_confirmation", order_id=order.id)


@never_cache
@login_required
def esewa_return(request):
    payload = payments.esewa_read_return(request.GET.get("data", ""))
    order = None
    if payload:
        order = Order.objects.filter(
            user=request.user, payment_method=Order.ESEWA, payment_reference=payload.get("transaction_uuid", ""),
        ).first()
    if order is None:
        messages.error(request, "We couldn't confirm that eSewa payment.")
        return redirect("my_orders")
    try:
        return _after_payment(request, order) or redirect("payment_failed", order_id=order.id)
    except payments.PaymentError as exc:
        messages.error(request, str(exc))
        return redirect("order_confirmation", order_id=order.id)


@never_cache
@login_required
def payment_done(request, order_id):
    order = get_object_or_404(Order.objects.prefetch_related("items"), id=order_id, user=request.user)
    return render(request, "store/success.html", {"order": order})


@never_cache
@login_required
def payment_failed(request, order_id):
    """The customer cancelled or the wallet declined. Give the stock back; the cart is still there."""
    order = get_object_or_404(Order, id=order_id, user=request.user)
    if order.status == Order.AWAITING_PAYMENT:
        # Anyone can open this address, so check with the wallet before giving up the order
        try:
            response = _after_payment(request, order)
        except payments.PaymentError as exc:
            messages.error(request, str(exc))
            response = redirect("order_confirmation", order_id=order.id)
        if response:
            return response
        order.cancel()
    return render(request, "store/cancel.html", {"order": order})


@never_cache
@login_required
def order_confirmation(request, order_id):
    order = get_object_or_404(Order.objects.prefetch_related("items"), id=order_id, user=request.user)
    return render(request, "store/thank_you.html", {"order": order})


@never_cache
@login_required
def my_orders(request):
    Order.release_unpaid(limit=3)
    orders = Order.objects.filter(user=request.user).prefetch_related("items__product")
    return render(request, "store/my_orders.html", {"orders": orders})


@login_required
@require_POST
def cancel_order(request, order_id):
    order = get_object_or_404(Order, id=order_id, user=request.user)
    if order.status == Order.AWAITING_PAYMENT:
        try:
            state = payments.settle(order)
            if state == payments.PENDING:
                messages.info(request, "The payment is still open. Wait for confirmation before cancelling.")
                return redirect("my_orders")
            if state == payments.PAID:
                messages.info(request, f"Order #{order.id} is already paid, so it can't be cancelled here. Contact us for a refund.")
                return redirect("my_orders")
        except payments.PaymentError as exc:
            messages.error(request, str(exc))
            return redirect("my_orders")
    if order.can_cancel:
        order.cancel()
        messages.success(request, f"Order #{order.id} was cancelled.")
    else:
        messages.error(request, f"Order #{order.id} can't be cancelled.")
    return redirect("my_orders")
