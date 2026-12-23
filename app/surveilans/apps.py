from django.apps import AppConfig


class SurveilansConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "surveilans"
    verbose_name = "Surveilans One Health"

    def ready(self):
        from django.contrib.auth.signals import user_logged_in, user_login_failed
        from .audit import catat

        def masuk(sender, request, user, **kw):
            catat(request, "login", user.username, pengguna=user)

        def gagal(sender, credentials, request=None, **kw):
            catat(request, "login_gagal", credentials.get("username", ""))

        user_logged_in.connect(masuk, weak=False)
        user_login_failed.connect(gagal, weak=False)
