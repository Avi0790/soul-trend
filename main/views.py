from django.shortcuts import render

from store.models import Category, Product


def category_tiles(limit=4):
    """The categories with the newest products, each with the picture of its newest product."""
    newest = {}
    for product in Product.objects.select_related('category').exclude(image='').exclude(image=None):
        if product.category_id:
            newest.setdefault(product.category_id, product)
    return [{'category': p.category, 'image': p.image} for p in list(newest.values())[:limit]]


def home(request):
    return render(request, 'main/home.html', {
        'products': Product.objects.select_related('category').prefetch_related('variants')[:8],
        'tiles': category_tiles(),
        'sunglasses': Category.objects.filter(name__iexact='sunglasses', product__isnull=False).first(),
    })


def about(request):
    return render(request, 'main/about.html')
