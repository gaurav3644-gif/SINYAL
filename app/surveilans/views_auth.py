"""Login dan pendaftaran. Aktivasi akun baru dilakukan melalui admin Django."""
import secrets
import time
from urllib.parse import urlencode

from authlib.common.errors import AuthlibBaseError
from authlib.integrations.django_client import OAuth
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model, login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.views import LoginView, RedirectURLMixin
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import IntegrityError, transaction
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.decorators import method_decorator
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_GET, require_POST
from django.views.generic import FormView
from joserfc.errors import JoseError
from requests import RequestException

from .audit import catat
from .models import IdentitasGoogle

User = get_user_model()
PENDING = "Akun menunggu aktivasi. Hubungi administrator instansi Anda sebelum masuk."
GOOGLE_ERROR = "Tidak dapat masuk dengan Google. Silakan coba lagi atau gunakan nama pengguna."
PROVIDER_ERRORS = (AuthlibBaseError, JoseError, RequestException, ValueError, KeyError)


def google_enabled():
    return bool(settings.GOOGLE_CLIENT_ID and settings.GOOGLE_CLIENT_SECRET)


def google_client():
    return OAuth().register(
        name="google",
        client_id=settings.GOOGLE_CLIENT_ID,
        client_secret=settings.GOOGLE_CLIENT_SECRET,
        server_metadata_url="https://accounts.google.com/.well-known/openid-configuration",
        client_kwargs={"scope": "openid email", "code_challenge_method": "S256", "timeout": 10},
    )


def pending(request, target):
    messages.success(request, PENDING)
    return redirect(reverse("login") + ("?" + urlencode({"next": target}) if target else ""))


class AccountPage:
    template_name = "surveilans/login.html"
    signup = False

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            return redirect("/peta/")
        return super().dispatch(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        return super().get_context_data(
            aktif="akun", signup=self.signup, google_enabled=google_enabled(),
            next=self.get_redirect_url(), **kwargs,
        )


class Masuk(AccountPage, LoginView):
    pass


@login_required
def profile(request):
    return render(request, "surveilans/profile.html", {"aktif": "profil"})


@method_decorator([sensitive_post_parameters(), never_cache], name="dispatch")
class Daftar(AccountPage, RedirectURLMixin, FormView):
    signup = True
    form_class = UserCreationForm

    def form_valid(self, form):
        user = form.save(commit=False)
        user.is_active = False
        try:
            with transaction.atomic():
                user.save()
                catat(self.request, "daftar", user.username, pengguna=user)
        except IntegrityError:
            if not User.objects.filter(username=user.username).exists():
                raise
            form.add_error("username", "Nama pengguna sudah digunakan.")
            return self.form_invalid(form)
        return pending(self.request, self.get_redirect_url())


@require_POST
@never_cache
def google_start(request):
    if request.user.is_authenticated:
        return redirect("/peta/")
    if not google_enabled():
        messages.error(request, "Pendaftaran dan akses Google belum diaktifkan.")
        return redirect("login")
    target = request.POST.get("next", "")
    if not url_has_allowed_host_and_scheme(target, {request.get_host()}, require_https=request.is_secure()):
        target = ""
    state = secrets.token_urlsafe(32)
    try:
        response = google_client().authorize_redirect(
            request, request.build_absolute_uri(reverse("google_callback")), state=state,
        )
    except PROVIDER_ERRORS:
        messages.error(request, GOOGLE_ERROR)
        return redirect("login")
    request.session["google_flow"] = {"state": state, "next": target, "expires": time.time() + 600}
    return response


@transaction.atomic
def google_user(sub, email):
    identity = IdentitasGoogle.objects.select_related("user").filter(sub=sub).first()
    if identity:
        return identity.user
    # Akun lama tidak boleh diambil alih melalui kecocokan alamat email.
    if User.objects.filter(email__iexact=email).exists():
        return None
    user = User.objects.create_user(
        username="google_" + secrets.token_hex(10), email=email, password=None, is_active=False,
    )
    IdentitasGoogle.objects.create(user=user, sub=sub)
    return user


@require_GET
@never_cache
def google_callback(request):
    if request.user.is_authenticated:
        return redirect("/peta/")
    flow = request.session.get("google_flow")
    if (not google_enabled() or not flow or request.GET.get("state") != flow["state"]
            or flow["expires"] < time.time()):
        messages.error(request, "Sesi Google tidak valid atau kedaluwarsa. Silakan coba lagi.")
        return redirect("login")
    del request.session["google_flow"]
    if request.GET.get("error") or not request.GET.get("code"):
        messages.error(request, "Proses masuk dengan Google dibatalkan.")
        return redirect("login")
    try:
        token = google_client().authorize_access_token(request)
        # Authlib memvalidasi tanda tangan, issuer, audience dan nonce ID token.
        if not token.get("id_token"):
            raise ValueError
        claims = token["userinfo"]
        sub, email = claims["sub"], claims["email"]
        if (not isinstance(sub, str) or not 0 < len(sub) <= 255 or not isinstance(email, str)
                or len(email) > 254 or claims.get("email_verified") is not True):
            raise ValueError
        validate_email(email)
    except PROVIDER_ERRORS + (ValidationError, TypeError):
        messages.error(request, GOOGLE_ERROR)
        return redirect("login")
    try:
        user = google_user(sub, email)
    except IntegrityError:
        messages.error(request, GOOGLE_ERROR)
        return redirect("login")
    if user is None:
        messages.error(request, "Email ini sudah digunakan. Masuk dengan nama pengguna atau hubungi administrator.")
        return redirect("login")
    if not user.is_active:
        return pending(request, flow["next"])
    login(request, user)
    return redirect(flow["next"] or settings.LOGIN_REDIRECT_URL)
