from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from django.contrib.auth import get_user_model
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from .models import IdentitasGoogle
from .views_auth import google_client

User = get_user_model()


@override_settings(GOOGLE_CLIENT_ID="", GOOGLE_CLIENT_SECRET="")
class AccountTests(TestCase):
    username = "contoh"
    password = "Contoh!68487-lokal"

    def test_profile_shows_only_signed_in_account(self):
        url = reverse("profile")
        self.assertRedirects(self.client.get(url), f"{reverse('login')}?next={url}", fetch_redirect_response=False)
        user = User.objects.create_user(username="profile_user", email="profile@example.org")
        User.objects.create_user(username="another_user", email="other@example.org")
        self.client.force_login(user)
        response = self.client.get(url)
        self.assertContains(response, "profile_user")
        self.assertContains(response, "profile@example.org")
        self.assertNotContains(response, "other@example.org")

    def test_public_pages_and_disabled_google(self):
        for page in ("login", "daftar"):
            response = self.client.get(reverse(page))
            self.assertContains(response, 'href="/"')
            self.assertContains(response, 'disabled aria-describedby="google-info"')
        self.assertRedirects(self.client.post(reverse("google_start")), reverse("login"))
        self.assertEqual(self.client.get(reverse("google_start")).status_code, 405)
        for page in ("daftar", "google_start", "login"):
            self.assertEqual(Client(enforce_csrf_checks=True).post(reverse(page)).status_code, 403)

    def signup(self, password):
        return self.client.post(reverse("daftar"), {
            "username": self.username, "password1": password, "password2": password,
            "is_active": "1", "is_staff": "1", "is_superuser": "1",
        })

    def test_activation_required(self):
        response = self.signup(self.password)
        self.assertRedirects(response, reverse("login"))
        user = User.objects.get(username=self.username)
        self.assertTrue(user.check_password(self.password))
        self.assertFalse(user.is_active or user.is_staff or user.is_superuser or user.groups.exists())
        credentials = {"username": self.username, "password": self.password}
        self.assertContains(self.client.post(reverse("login"), credentials), "belum aktif")
        self.assertNotIn("_auth_user_id", self.client.session)
        self.assertEqual(self.client.get("/peta/data/").status_code, 302)
        user.is_active = True
        user.save()
        self.assertRedirects(self.client.post(reverse("login"), {**credentials, "next": "https://external.invalid/"}),
                             reverse("setelah_masuk"), fetch_redirect_response=False)
        self.assertEqual(self.client.session["_auth_user_id"], str(user.pk))
        self.assertRedirects(self.client.get(reverse("daftar")), "/peta/", fetch_redirect_response=False)

    def test_validation(self):
        self.assertEqual(self.signup("short").status_code, 200)
        self.assertFalse(User.objects.exists())
        self.signup(self.password)
        self.assertEqual(self.signup(self.password).status_code, 200)
        self.assertEqual(User.objects.count(), 1)


@override_settings(GOOGLE_CLIENT_ID="test-id", GOOGLE_CLIENT_SECRET="test-secret")
class GoogleTests(TestCase):
    claims = {"sub": "google-01", "email": "pemantau@example.com", "email_verified": True}

    def start(self, target="/peta/"):
        client = google_client()
        with patch("surveilans.views_auth.google_client", return_value=client), patch.object(
            client, "load_server_metadata", return_value={"authorization_endpoint": "https://example.com/oauth"}
        ):
            response = self.client.post(reverse("google_start"), {"next": target})
        params = parse_qs(urlsplit(response.url).query)
        self.assertIn("nonce", params)
        self.assertEqual(params["code_challenge_method"], ["S256"])
        self.assertEqual(params["redirect_uri"], ["http://testserver/masuk/google/callback/"])
        return params["state"][0]

    def callback(self, state, claims):
        with patch("surveilans.views_auth.google_client") as mock:
            mock.return_value.authorize_access_token.return_value = {"id_token": "test", "userinfo": claims}
            return self.client.get(reverse("google_callback"), {"state": state, "code": "test"})

    def test_google_signup_approval_login_and_revocation(self):
        state = self.start()
        self.assertRedirects(self.callback(state, self.claims), "/masuk/?next=%2Fpeta%2F")
        user = IdentitasGoogle.objects.get(sub=self.claims["sub"]).user
        self.assertFalse(user.has_usable_password() or user.is_active or user.is_staff)
        self.assertNotIn("_auth_user_id", self.client.session)
        user.is_active = True
        user.save()
        self.callback(state, self.claims)
        self.assertNotIn("_auth_user_id", self.client.session)
        self.assertRedirects(self.callback(self.start(), self.claims), "/peta/", fetch_redirect_response=False)
        self.assertEqual(self.client.session["_auth_user_id"], str(user.pk))
        self.client.logout()
        user.is_active = False
        user.save()
        self.callback(self.start(), self.claims)
        self.assertNotIn("_auth_user_id", self.client.session)
        self.assertEqual(User.objects.count(), 1)

    def test_reject_unverified_and_matching_email(self):
        self.callback(self.start(), dict(self.claims, email_verified=False))
        self.assertFalse(User.objects.exists())
        User.objects.create_user("existing", email=self.claims["email"])
        self.callback(self.start(), self.claims)
        self.assertFalse(IdentitasGoogle.objects.exists())
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_state_cancellation_and_redirect(self):
        state = self.start("//external.invalid/")
        self.assertEqual(self.client.session["google_flow"]["next"], "")
        self.callback("wrong", self.claims)
        self.client.get(reverse("google_callback"), {"error": "access_denied", "state": state})
        self.assertNotIn("google_flow", self.client.session)
        self.assertFalse(User.objects.exists())
