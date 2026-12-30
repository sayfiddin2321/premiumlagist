from django.contrib import admin
from django.urls import include, path
from core.views import protected_media, set_language
from crm.webhooks import meta_webhook, yuboraman_webhook

admin.site.site_header = "Premium Logist LMS & CRM — Django Admin"
admin.site.site_title = "Premium Logist Admin"
admin.site.index_title = "Tizim ma'lumotlari va sozlamalari"

urlpatterns = [
    path("admin/", admin.site.urls),
    path("i18n/set-language/", set_language, name="set_language"),
    path("api/webhooks/meta/", meta_webhook, name="meta_webhook"),
    path("api/webhooks/yuboraman/", yuboraman_webhook, name="yuboraman_webhook"),
    path("", include("landing.urls")),
    path("", include("accounts.urls")),
    path("panel/", include("panel.urls")),
    path("student/", include("portal.urls")),
    path("media/<path:path>", protected_media, name="media"),
]
handler403 = "core.views.error_403"
handler404 = "core.views.error_404"
handler500 = "core.views.error_500"
