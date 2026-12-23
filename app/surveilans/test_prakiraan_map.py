from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .models import SeriKonteks, SumberData, Wilayah


class ForecastMapTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_user("forecast_map", password="test-password")
        Wilayah.objects.create(
            kode="3201", nama="Kab. Uji", jenis="Kabupaten", provinsi="Jawa Barat",
            geojson={"type": "Polygon", "coordinates": [[[106, -6], [107, -6], [107, -7], [106, -6]]]},
        )
        source = SumberData.objects.create(kode="skdr_pdf", nama="SKDR", lapisan="manusia")
        SeriKonteks.objects.create(
            sumber=source, tingkat="provinsi", kode="32", nama="Jawa Barat",
            indikator="skdr_ili", tahun=2026, minggu=48, nilai=42,
        )

    def test_region_selection_uses_province_data_and_labels_missing_forecast(self):
        self.client.force_login(self.user)
        page = self.client.get(reverse("prakiraan"))
        self.assertContains(page, 'id="regional-map"')
        self.assertContains(page, '<option value="32">Jawa Barat</option>')
        self.assertContains(page, "No regional forecast has passed evaluation")
        response = self.client.get(reverse("prakiraan_provinsi", args=["32"]))
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["tren"]["seri"]["skdr_ili"], [42])
        self.assertEqual(data["prakiraan"], {})
        self.assertEqual(self.client.get(reverse("prakiraan_provinsi", args=["99"])).status_code, 404)
