from django.conf import settings
from django.contrib import admin
from django.urls import include, path, re_path
from django.views.static import serve

urlpatterns = [
    path('admin/', admin.site.urls),
    path('', include('main.urls')),
    path('accounts/', include('accounts.urls')),
    path('store/', include('store.urls')),
]

# Product images uploaded through the admin. Django only serves these itself in development,
# so SERVE_MEDIA lets a small deployment (like Render's free tier) serve them too.
if settings.DEBUG or settings.SERVE_MEDIA:
    urlpatterns += [re_path(r'^media/(?P<path>.*)$', serve, {'document_root': settings.MEDIA_ROOT})]
