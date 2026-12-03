from django.shortcuts import render

from store.models import Category, Product


def home(request):
    return render(request, 'main/home.html', {
        'products': Product.objects.select_related('category').prefetch_related('variants')[:4],
        'categories': Category.objects.filter(product__isnull=False).distinct(),
    })


def about(request):
    return render(request, 'main/about.html')
