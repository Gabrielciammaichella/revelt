from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

admin.site.site_header = "Revelt · Administración"
admin.site.site_title = "Revelt"
admin.site.index_title = "Panel de control"
admin.site.index_template = "admin/revelt_index.html"

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", include("wallet.urls")),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
