"""
CoinHub URL Configuration
"""
import re

from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path, re_path
from django.views.decorators.cache import cache_control
from django.views.static import serve


@cache_control(max_age=3600)   # icons rarely change; Django gives a replaced upload a new file name
def serve_media(request, path):
    """
    Serve files uploaded through the admin (coin icons) from MEDIA_ROOT.

    Django's static helper only works when DEBUG is on, and WhiteNoise only serves files that
    exist when the service starts, so without this route /media/... returns 404 in production.
    MEDIA_ROOT is read on every request. Files must live on a persistent disk to survive deploys.
    """
    return serve(request, path, document_root=settings.MEDIA_ROOT)


urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/", include("config.api_urls")),
    re_path(r"^%s(?P<path>.*)$" % re.escape(settings.MEDIA_URL.lstrip("/")), serve_media),
]

if settings.DEBUG:
    urlpatterns += static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)
