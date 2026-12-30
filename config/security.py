"""Response headers, the visitor's address, and a small request limiter."""
from functools import wraps

from django.conf import settings
from django.core.cache import cache
from django.shortcuts import render

# Checkout posts to this site, which then sends the browser on to the wallet. Browsers check every step of that.
WALLET_PAGES = "https://checkout.stripe.com https://*.khalti.com https://*.esewa.com.np"

# Only files from this site may run or load, so injected markup can't run a script or send data away.
CONTENT_SECURITY_POLICY = "; ".join([
    "default-src 'self'",
    "img-src 'self' data:",
    "object-src 'none'",
    "base-uri 'self'",
    "frame-ancestors 'none'",
    f"form-action 'self' {WALLET_PAGES}",
])
PERMISSIONS_POLICY = "camera=(), microphone=(), geolocation=(), payment=(), usb=()"


class SecurityHeadersMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        response.headers.setdefault("Content-Security-Policy", CONTENT_SECURITY_POLICY)
        response.headers.setdefault("Permissions-Policy", PERMISSIONS_POLICY)
        return response


def client_ip(request):
    """The visitor's address. X-Forwarded-For can be faked, so only the part our own proxies added is used."""
    proxies = settings.TRUSTED_PROXIES
    if proxies:
        chain = [part.strip() for part in request.META.get("HTTP_X_FORWARDED_FOR", "").split(",") if part.strip()]
        if len(chain) >= proxies:
            return chain[-proxies]
    return request.META.get("REMOTE_ADDR", "")


def limit_posts(name, limit, seconds):
    """Allow `limit` form posts per address in each window, then answer 429.

    Counts live in Django's cache, which is per server process by default. That is enough to slow a script
    down; set up a shared cache if you run several servers.
    """
    def decorator(view):
        @wraps(view)
        def wrapped(request, *args, **kwargs):
            if request.method == "POST":
                key = f"limit:{name}:{client_ip(request)}"
                cache.add(key, 0, seconds)
                try:
                    count = cache.incr(key)
                except ValueError:  # expired between the two calls
                    count = 1
                if count > limit:
                    return render(request, "main/too_many.html", status=429)
            return view(request, *args, **kwargs)
        return wrapped
    return decorator
