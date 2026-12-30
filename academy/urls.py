from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import path
from django.views.i18n import set_language

from school import booking, pupil_office, seo, views
from school.compose import compose
from school.security import GuardedAdminLogin

admin.site.login_form = GuardedAdminLogin

urlpatterns = [
    path("robots.txt", seo.robots),
    path("sitemap.xml", seo.sitemap),
    path("admin/language/", set_language, name="set_language"),
    path("admin/compose/", admin.site.admin_view(compose), name="compose"),
    path("admin/pupils/book/<int:pk>/", admin.site.admin_view(booking.book), name="pupil_book"),
    path("admin/pupils/retry/<int:pk>/", admin.site.admin_view(booking.retry), name="pupil_retry"),
    path("admin/pupils/file/<int:pk>/", admin.site.admin_view(pupil_office.profile), name="pupil_profile"),
    path("admin/pupils/remove/<int:pk>/", admin.site.admin_view(pupil_office.remove_new), name="pupil_remove"),
    path("admin/pupils/refuse/<int:pk>/", admin.site.admin_view(pupil_office.refuse), name="pupil_refuse"),
    path("admin/pupils/<str:stage>/", admin.site.admin_view(pupil_office.listing), name="pupil_queue"),
    path("admin/", admin.site.urls),
    path("", views.index),
    path("<str:lang>/careers/", views.careers),
    path("<str:lang>/feedback/", views.feedback),
    path("<str:lang>/apply/", views.register),
    path("<str:lang>/programs/<int:pk>/", views.site),
    path("<str:lang>/", views.site),
    path("<str:lang>/<path:page>", views.site),
]
urlpatterns = (
    static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT) + urlpatterns
)
