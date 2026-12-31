from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import include, path

from surveilans import views_auth
from surveilans.language import switch_language

admin.site.site_header = "SINYAL — Admin"

urlpatterns = [
    path("language/", switch_language, name="switch_language"),
    path("admin/language/", switch_language, name="admin_language"),
    path("admin/", admin.site.urls),
    path("masuk/", views_auth.Masuk.as_view(), name="login"),
    path("profil/", views_auth.profile, name="profile"),
    path("daftar/", views_auth.Daftar.as_view(), name="daftar"),
    path("masuk/google/", views_auth.google_start, name="google_start"),
    path("masuk/google/callback/", views_auth.google_callback, name="google_callback"),
    path("keluar/", auth_views.LogoutView.as_view(), name="logout"),
    path("", include("surveilans.urls")),
]
