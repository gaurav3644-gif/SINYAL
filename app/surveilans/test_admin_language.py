from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import reverse
from django.utils.translation import get_language


class AdminLanguageTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = get_user_model().objects.create_superuser(username="admin-test")

    def switch(self, language, path="/admin/"):
        return self.client.post(reverse("admin_language"), {"language": language, "next": path})

    def test_login_and_dashboard_share_language(self):
        page = "/admin/login/?next=/admin/"
        self.assertContains(self.client.get(page), "English")
        self.assertRedirects(self.switch("en", page), page)
        response = self.client.get(page)
        self.assertContains(response, "Bahasa Indonesia")
        self.assertContains(response, "Username")
        self.assertEqual(response["Content-Language"], "en")
        self.assertContains(self.client.get("/masuk/"), "Username")
        self.assertContains(Client().get(page), "English")
        self.assertEqual(get_language(), "id")

    def test_account_approval_filters_and_model_labels(self):
        self.client.force_login(self.admin)
        page = "/admin/auth/user/?is_active__exact=0"
        self.assertRedirects(self.switch("en", page), page)
        self.assertContains(self.client.get(page), "By active")
        index = self.client.get("/admin/")
        for text in ("One Health Surveillance", "Environmental data", "Users", "Coordination profiles"):
            self.assertContains(index, text)
        signals = self.client.get("/admin/surveilans/sinyal/add/")
        self.assertContains(signals, "Verification result")
        self.assertContains(signals, "Unverified")
        self.assertContains(self.client.get("/admin/surveilans/profilkoordinasi/add/"), "Leave both regions")
        self.assertRedirects(self.switch("id"), "/admin/")
        self.assertContains(self.client.get("/admin/"), "Surveilans One Health")
        self.assertContains(self.client.get("/admin/surveilans/sinyal/add/"), "Belum diverifikasi")

    def test_only_local_admin_redirects_and_valid_languages(self):
        self.assertEqual(self.switch("fr").status_code, 400)
        self.assertEqual(self.client.get(reverse("admin_language")).status_code, 405)
        for target in ("https://example.com", "//example.com", "/beranda/"):
            self.assertRedirects(self.switch("en", target), "/admin/", fetch_redirect_response=False)
