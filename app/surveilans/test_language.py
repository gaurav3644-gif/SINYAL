from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import reverse

from .language import COOKIE


class LanguageTests(TestCase):
    def choose(self, language, target="/beranda/"):
        return self.client.post(reverse("switch_language"), {"language": language, "next": target})

    def test_language_follows_navigation_and_sign_out(self):
        self.assertContains(self.client.get("/"), "Deteksi dini.")
        r = self.choose("en", "/masuk/?next=/ekspor/")
        self.assertRedirects(r, "/masuk/?next=/ekspor/")
        self.assertEqual(r.cookies[COOKIE]["path"], "/")
        self.assertGreater(r.cookies[COOKIE]["max-age"], 0)
        for path, label in [("/", "Early detection."), ("/beranda/", "Sign in to dashboard"),
                            ("/masuk/", "Welcome back"), ("/daftar/", "Confirm password"),
                            ("/admin/login/", "Username")]:
            response = self.client.get(path)
            self.assertContains(response, label)
            self.assertEqual(response["Content-Language"], "en")
        get_user_model().objects.create_user("language_test", password="test-password")
        self.client.post("/masuk/", {"username":"language_test", "password":"test-password"})
        for path, label in [("/", "Signal map"), ("/prakiraan/", "Forecast"),
                            ("/ekspor/", "Download Excel"), ("/sinyal/", "Review findings"),
                            ("/tentang/", "Triangulation methods")]:
            response = self.client.get(path)
            self.assertContains(response, label)
            self.assertContains(response, '<html lang="en" translate="no">')
        self.assertContains(self.client.post("/keluar/", follow=True), "Welcome back")
        self.assertContains(Client().get("/"), "Deteksi dini.")
        self.choose("id")
        self.assertContains(self.client.get("/masuk/"), "Nama pengguna")
        self.assertContains(self.client.get("/admin/login/"), "Sandi")

    def test_language_post_validates_target_and_preference(self):
        self.assertEqual(self.choose("de").status_code, 400)
        self.assertEqual(self.client.get(reverse("switch_language")).status_code, 405)
        for path in ("https://example.org/", "//example.org/", "/\\example.org"):
            self.assertEqual(self.choose("en", path).url, "/")
        self.assertEqual(self.choose("id", "/?tahun=2026&minggu=1#konteks-nasional").url,
                         "/?tahun=2026&minggu=1#konteks-nasional")
