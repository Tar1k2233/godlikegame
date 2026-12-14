from django.contrib import admin
from django.contrib.auth.views import redirect_to_login
from django.urls import include, path

admin.site.site_header = "Квести: адмінка"
admin.site.site_title = "Квести"
admin.site.index_title = "Керування"
# Вхід в адмінку — через ту саму сторінку з номером і PIN, де діє захист від підбору.
admin.site.login = lambda request, extra_context=None: redirect_to_login(request.GET.get("next", "/admin/"))

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", include("quests.urls")),
]
