"""A browser preference shared by the homepage, dashboard and Django admin."""
from django.conf import settings
from django.http import HttpResponseBadRequest, HttpResponseRedirect
from django.urls import reverse
from django.utils import translation
from django.utils.cache import patch_vary_headers
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

COOKIE = "sinyal_language"


class SiteLanguageMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        language = request.COOKIES.get(COOKIE)
        if language not in ("id", "en"):
            language = settings.LANGUAGE_CODE
        with translation.override(language):
            request.LANGUAGE_CODE = language
            response = self.get_response(request)
            response.headers.setdefault("Content-Language", language)
            patch_vary_headers(response, ["Cookie"])
            return response


@require_POST
def switch_language(request):
    language = request.POST.get("language")
    if language not in ("en", "id"):
        return HttpResponseBadRequest()
    admin = request.resolver_match.url_name == "admin_language"
    root = reverse("admin:index" if admin else "peta")
    target = request.POST.get("next", "")
    if not target.startswith(root) or not url_has_allowed_host_and_scheme(target, set()):
        target = root
    response = HttpResponseRedirect(target)
    response.set_cookie(COOKIE, language, path="/", max_age=365 * 86400,
                        secure=settings.SESSION_COOKIE_SECURE, httponly=True, samesite="Lax")
    return response
