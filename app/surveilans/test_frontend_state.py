from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import reverse
from .models import (DataLingkungan, DataManusia, Notifikasi, PendudukWilayah,
                     PeriodeLaporan, SelSkor, Sinyal, SumberData,
                     TitikPanasMingguan, Wilayah)


class FrontendStateTests(TestCase):
    def test_homepage_auth_status_tracks_session(self):
        url = reverse("frontend_auth")
        response = self.client.get(url)
        self.assertEqual(response.json(), {"authenticated": False, "username": None, "csrf_token": None})
        self.assertEqual(response["Cache-Control"], "private, no-store")

        user = get_user_model().objects.create_user("homepage_user", password="example-password-468")
        self.client.force_login(user)
        auth = self.client.get(url).json()
        self.assertTrue(auth["authenticated"])
        self.assertEqual(auth["username"], user.username)
        self.assertTrue(auth["csrf_token"])
        self.client.logout()
        self.assertFalse(self.client.get(url).json()["authenticated"])

    def test_homepage_sign_out_uses_auth_token_and_returns_home(self):
        user = get_user_model().objects.create_user("homepage_logout", password="example-password-468")
        client = Client(enforce_csrf_checks=True)
        client.force_login(user)
        token = client.get(reverse("frontend_auth")).json()["csrf_token"]
        response = client.post(reverse("logout"), {"csrfmiddlewaretoken": token, "next": "/"})
        self.assertRedirects(response, "/", fetch_redirect_response=False)
        self.assertFalse(client.get(reverse("frontend_auth")).json()["authenticated"])

    def test_requires_active_account_and_keeps_language(self):
        url = reverse("frontend_state")
        self.assertEqual(self.client.get(url).status_code, 302)
        user = get_user_model().objects.create_user("pending_frontend", password="example-password-468", is_active=False)
        self.assertFalse(self.client.login(username=user.username, password="example-password-468"))
        self.assertEqual(self.client.get(url).status_code, 302)
        user.is_active = True
        user.save(update_fields=["is_active"])
        self.client.force_login(user)
        self.client.cookies["sinyal_language"] = "en"
        response = self.client.get(url, {"page": "map"})
        self.assertEqual(response.status_code, 200)
        state = response.json()
        self.assertEqual(state["language"], "en")
        self.assertEqual(state["username"], user.username)
        self.assertIn("weeks", state)
        self.assertIn("national", state)
        self.assertEqual(response["Cache-Control"], "private, no-store")
        forecast = self.client.get(url, {"page": "forecast"}).json()
        self.assertIn("provinces", forecast)
        self.assertIn("national", forecast)
        self.assertEqual(self.client.get(url, {"page": "invalid"}).status_code, 400)


class MapInsightsTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user("map_reader", password="example-password-468")
        self.region = Wilayah.objects.create(kode="1101", nama="Test District", jenis="Kabupaten",
                                             provinsi="Aceh", geojson={"type": "Polygon", "coordinates": []})
        self.source = SumberData.objects.create(kode="test_ili", nama="Test sentinel", lapisan="manusia")
        DataManusia.objects.create(wilayah=self.region, sumber=self.source, tahun=2026, minggu=46, jumlah_ili=5)
        DataManusia.objects.create(wilayah=self.region, sumber=self.source, tahun=2026, minggu=48, jumlah_ili=12)
        SelSkor.objects.create(mode="publik", wilayah=self.region, tahun=2026, minggu=48,
                               skor=1, manusia_aktif=True, ada_data_manusia=True,
                               alasan={"manusia": ["Test sentinel ILI 12 > ambang 8.5 (tren 4 minggu +50%) [M2]"],
                                       "hewan": [], "lingkungan": []})
        self.client.force_login(self.user)

    def test_map_counts_include_district_names_for_category_lists(self):
        response = self.client.get(reverse("api_peta"), {"tahun": 2026, "minggu": 48})
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["ringkas"]["1"], 1)
        self.assertEqual(data["props"][self.region.kode]["nama"], "Test District")
        self.assertEqual(data["props"][self.region.kode]["provinsi"], "Aceh")

    def test_requires_login_and_valid_week(self):
        url = reverse("frontend_map_insights")
        self.assertEqual(self.client.get(url).status_code, 400)
        self.assertEqual(self.client.get(url, {"tahun": 2026, "minggu": 54}).status_code, 400)
        self.client.logout()
        self.assertEqual(self.client.get(url, {"tahun": 2026, "minggu": 48}).status_code, 302)

    def test_selected_region_has_gaps_evidence_and_recorded_timeline(self):
        signal = Sinyal.objects.create(mode="publik", wilayah=self.region, tahun=2026, minggu=48,
                                       status="ditinjau")
        Notifikasi.objects.create(sinyal=signal, wilayah=self.region, ke_domain="hewan",
                                  pesan="Please review", dibuat_oleh=self.user)
        response = self.client.get(reverse("frontend_map_insights"),
                                   {"tahun": 2026, "minggu": 48, "kode": self.region.kode})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Cache-Control"], "private, no-store")
        region = response.json()["region"]
        dates = region["dates"]
        values = region["series"]["ili"][0]["values"]
        self.assertEqual(values[dates.index("2026-11-09")], 5)
        self.assertIsNone(values[dates.index("2026-11-16")])
        self.assertEqual(values[dates.index("2026-11-23")], 12)
        self.assertEqual(region["evidence"][0]["threshold"], 8.5)
        self.assertEqual(region["sources"][0]["reported_weeks_8"], 2)
        self.assertEqual(region["week_reports"], [
            {"sector": "manusia", "sources": ["Test sentinel"]},
            {"sector": "hewan", "sources": []},
            {"sector": "lingkungan", "sources": []},
        ])
        self.assertEqual(region["timeline"]["review_status"], "ditinjau")
        self.assertEqual(len(region["timeline"]["notifications"]), 1)

        earlier = self.client.get(reverse("frontend_map_insights"),
                                  {"tahun": 2026, "minggu": 47, "kode": self.region.kode}).json()["region"]
        self.assertTrue(earlier["sources"])
        self.assertEqual(earlier["week_reports"][0]["sources"], [])


class MapLayersTests(TestCase):
    def setUp(self):
        user = get_user_model().objects.create_user("layer_reader", password="example-password-468")
        self.client.force_login(user)
        self.region = Wilayah.objects.create(kode="1101", nama="Test District", jenis="Kabupaten",
                                             provinsi="Aceh", geojson={"type": "Polygon", "coordinates": []})
        self.fire = SumberData.objects.create(kode="firms_viirs", nama="NASA FIRMS VIIRS", lapisan="lingkungan")
        self.chirps = SumberData.objects.create(kode="chirps_v3", nama="CHIRPS", lapisan="lingkungan")
        self.era5 = SumberData.objects.create(kode="open_meteo_era5", nama="ERA5", lapisan="lingkungan")
        self.bps = SumberData.objects.create(kode="bps_penduduk", nama="BPS", lapisan="manusia")
        self.worldpop = SumberData.objects.create(kode="worldpop_ppp", nama="WorldPop", lapisan="manusia")

    def test_context_layers_use_logged_week_and_preferred_sources(self):
        url = reverse("frontend_map_layers")
        self.assertEqual(self.client.get(url).status_code, 400)
        self.assertEqual(self.client.get(url, {"tahun": 2026, "minggu": 54}).status_code, 400)
        TitikPanasMingguan.objects.create(wilayah=self.region, sumber=self.fire, tahun=2026, minggu=46, jumlah=3)
        DataLingkungan.objects.create(wilayah=self.region, sumber=self.era5, tahun=2026, minggu=46,
                                      curah_hujan_mm=54)
        DataLingkungan.objects.create(wilayah=self.region, sumber=self.chirps, tahun=2026, minggu=46,
                                      curah_hujan_mm=61)
        PendudukWilayah.objects.create(wilayah=self.region, sumber=self.worldpop, tahun=2025, jumlah=10000)
        PendudukWilayah.objects.create(wilayah=self.region, sumber=self.bps, tahun=2024, jumlah=9000)
        layers = self.client.get(url, {"tahun": 2026, "minggu": 46}).json()["layers"]
        self.assertFalse(layers["fire"]["available"])
        self.assertEqual(layers["rainfall"]["points"]["1101"]["value"], 61)
        self.assertEqual(layers["population"]["points"]["1101"]["value"], 9000)
        PeriodeLaporan.objects.create(sumber=self.fire, tahun=2026, minggu=46)
        response = self.client.get(url, {"tahun": 2026, "minggu": 46})
        self.assertEqual(response["Cache-Control"], "private, no-store")
        self.assertEqual(response.json()["layers"]["fire"]["points"]["1101"]["value"], 3)
        self.client.logout()
        self.assertEqual(self.client.get(url, {"tahun": 2026, "minggu": 46}).status_code, 302)
