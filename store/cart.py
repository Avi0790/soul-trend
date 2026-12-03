"""Shopping cart kept in the session as {line key: quantity}.

A line key is "<product id>" for a product without options, or "<product id>-<variant id>"
for a size/color, so the same shirt in M and L are two separate lines.
"""
from decimal import Decimal

from .models import Product, ProductVariant

SESSION_KEY = "cart"
MAX_QUANTITY = 20


def make_key(product_id, variant_id=None):
    return f"{product_id}-{variant_id}" if variant_id else str(product_id)


def parse_key(key):
    """'12-40' -> (12, 40), '12' -> (12, None), anything else -> (None, None)."""
    product_part, _, variant_part = str(key).partition("-")
    if not product_part.isdigit() or (variant_part and not variant_part.isdigit()):
        return None, None
    return int(product_part), int(variant_part) if variant_part else None


def get_cart(session):
    return session.get(SESSION_KEY, {})


def save_cart(session, cart):
    session[SESSION_KEY] = cart
    session.modified = True


def quantity_of(session, key):
    return get_cart(session).get(key, 0)


def limit_for(product, variant=None):
    """Most of this line one customer can have: the 20 cap or what's in stock."""
    stock = variant.stock if variant else product.stock
    return MAX_QUANTITY if stock is None else min(stock, MAX_QUANTITY)


def set_quantity(session, key, quantity):
    cart = get_cart(session)
    if quantity <= 0:
        cart.pop(key, None)
    else:
        cart[key] = quantity
    save_cart(session, cart)


def remove(session, key):
    set_quantity(session, key, 0)


def clear(session):
    save_cart(session, {})


def count(session):
    return sum(get_cart(session).values())


def items(session):
    """Cart lines with current product data, plus the items total.

    Lines whose product or option was deleted are dropped, and quantities are lowered
    to what is in stock, so the cart never asks for more than you have.
    """
    cart = get_cart(session)
    parsed = {key: parse_key(key) for key in cart}
    product_ids = {pid for pid, _ in parsed.values() if pid}
    variant_ids = {vid for _, vid in parsed.values() if vid}
    products = Product.objects.in_bulk(product_ids)
    variants = ProductVariant.objects.in_bulk(variant_ids)

    lines, total, cleaned, notes = [], Decimal("0.00"), {}, []
    for key, quantity in cart.items():
        product_id, variant_id = parsed[key]
        product = products.get(product_id)
        variant = variants.get(variant_id) if variant_id else None
        if product is None or (variant_id and (variant is None or variant.product_id != product.id)):
            continue
        if variant is None and product.variants.exists():
            continue  # options were added after this went in the cart; ask them to pick one
        limit = limit_for(product, variant)
        if limit == 0:
            notes.append(f"{product.name}{f' ({variant.label})' if variant else ''} sold out and was removed.")
            continue
        if quantity > limit:
            quantity = limit
            notes.append(f"Only {limit} of {product.name}{f' ({variant.label})' if variant else ''} left, so we lowered the amount.")
        subtotal = product.price * quantity
        lines.append({
            "key": key, "product": product, "variant": variant,
            "quantity": quantity, "subtotal": subtotal, "limit": limit,
        })
        cleaned[key] = quantity
        total += subtotal
    if cleaned != cart:
        save_cart(session, cleaned)
    return lines, total, notes
