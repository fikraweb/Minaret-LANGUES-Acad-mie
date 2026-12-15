from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import path

from school import views

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", views.index),
    path("<str:lang>/apply/", views.register),
    path("<str:lang>/programs/<int:pk>/", views.site),
    path("<str:lang>/", views.site),
    path("<str:lang>/<path:page>", views.site),
]
urlpatterns = (
    static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT) + urlpatterns
)
