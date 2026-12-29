"""Dashboard weather uses the selected stored district point and keeps the key server-side."""

from unittest.mock import Mock, patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .models import Wilayah


class DistrictWeatherTest(TestCase):
    def setUp(self):
        self.url = reverse("frontend_weather_forecast")
        self.district = Wilayah.objects.create(
            kode="3273", nama="Bandung", jenis="Kota", provinsi="Jawa Barat",
            geojson={"type": "Polygon", "coordinates": []}, titik_lat=-6.91, titik_lon=107.61,
        )

    def test_requires_sign_in(self):
        response = self.client.get(self.url, {"kode": self.district.kode})
        self.assertEqual(response.status_code, 302)

    @patch.dict("os.environ", {"GOOGLE_WEATHER_API_KEY": "test-key"})
    @patch("surveilans.views_weather.requests.get")
    def test_returns_seven_day_weather_for_stored_point(self, get):
        self.client.force_login(get_user_model().objects.create_user(username="viewer"))
        get.return_value = Mock(status_code=200)
        get.return_value.json.return_value = {"forecastDays": [{
            "displayDate": {"year": 2026, "month": 12, "day": day},
            "maxTemperature": {"degrees": 29.2}, "minTemperature": {"degrees": 23.1},
            "daytimeForecast": {"weatherCondition": {"description": {"text": "Cloudy"}},
                                "precipitation": {"probability": {"percent": 40}}},
        } for day in range(1, 8)]}

        response = self.client.get(self.url, {"kode": "3273", "language": "en"})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json()["days"]), 7)
        self.assertEqual(response.json()["days"][0]["rain_chance_pct"], 40)
        self.assertEqual(response["Cache-Control"], "private, no-store")
        self.assertNotIn("test-key", response.content.decode())
        self.assertEqual(get.call_args.kwargs["params"]["location.latitude"], -6.91)
        self.assertEqual(get.call_args.kwargs["headers"]["X-Goog-Api-Key"], "test-key")

    @patch.dict("os.environ", {"GOOGLE_WEATHER_API_KEY": ""})
    def test_missing_key_is_explicit(self):
        self.client.force_login(get_user_model().objects.create_user(username="viewer"))
        response = self.client.get(self.url, {"kode": "3273"})
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()["error"], "not_configured")
