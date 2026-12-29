"""Current Google Weather forecast for a signed-in user's selected district."""

import logging
import os

import requests
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import get_object_or_404

from .models import Wilayah


log = logging.getLogger(__name__)
GOOGLE_DAILY_FORECAST = "https://weather.googleapis.com/v1/forecast/days:lookup"


@login_required
def district_weather_forecast(request):
    code = request.GET.get("kode", "")
    if not code or len(code) > 4:
        return JsonResponse({"error": "invalid_district"}, status=400)

    district = get_object_or_404(Wilayah, kode=code)
    if district.titik_lat is None or district.titik_lon is None:
        return JsonResponse({"error": "missing_coordinates"}, status=404)

    key = os.environ.get("GOOGLE_WEATHER_API_KEY", "").strip()
    if not key:
        return JsonResponse({"error": "not_configured"}, status=503)

    language = "en" if request.GET.get("language") == "en" else "id"
    try:
        response = requests.get(
            GOOGLE_DAILY_FORECAST,
            params={
                "location.latitude": district.titik_lat,
                "location.longitude": district.titik_lon,
                "days": 7,
                "pageSize": 7,
                "unitsSystem": "METRIC",
                "languageCode": language,
            },
            headers={"X-Goog-Api-Key": key},
            timeout=10,
        )
        response.raise_for_status()
        payload = response.json()
        days = []
        for day in payload.get("forecastDays", []):
            local_date = day.get("displayDate") or {}
            if not all(local_date.get(part) for part in ("year", "month", "day")):
                continue
            daytime = day.get("daytimeForecast") or day.get("fullDayForecast") or {}
            condition = daytime.get("weatherCondition") or {}
            days.append({
                "date": f"{local_date['year']:04d}-{local_date['month']:02d}-{local_date['day']:02d}",
                "condition": (condition.get("description") or {}).get("text"),
                "high_c": (day.get("maxTemperature") or {}).get("degrees"),
                "low_c": (day.get("minTemperature") or {}).get("degrees"),
                "rain_chance_pct": ((daytime.get("precipitation") or {}).get("probability") or {}).get("percent"),
            })
        if not days:
            return JsonResponse({"error": "unavailable"}, status=502)
    except (requests.RequestException, ValueError, KeyError, TypeError) as exc:
        log.warning("Google Weather forecast unavailable for district %s: %s", code, type(exc).__name__)
        return JsonResponse({"error": "unavailable"}, status=502)

    result = JsonResponse({"district": district.nama, "days": days[:7]})
    result["Cache-Control"] = "private, no-store"
    return result
