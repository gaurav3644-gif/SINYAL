"""Context-only overlays for the signal map. None of these values alter SelSkor."""
from datetime import date

from django.contrib.auth.decorators import login_required
from django.http import JsonResponse

from .mode import mode_aktif
from .models import DataLingkungan, PendudukWilayah, PeriodeLaporan, TitikPanasMingguan


@login_required
def map_layers(request):
    try:
        year, week = int(request.GET["tahun"]), int(request.GET["minggu"])
        date.fromisocalendar(year, week, 1)
    except (KeyError, ValueError):
        return JsonResponse({"error": "Invalid ISO week"}, status=400)

    mode = mode_aktif(request)
    result = {"week": f"{year}-W{week:02d}", "mode": mode, "layers": {
        "fire": {"available": False, "points": {}, "source": "NASA FIRMS VIIRS", "period": f"{year}-W{week:02d}"},
        "rainfall": {"available": False, "points": {}, "source": "CHIRPS / Open-Meteo", "period": f"{year}-W{week:02d}"},
        "population": {"available": False, "points": {}, "source": "BPS / WorldPop", "period": str(year)},
    }}
    layers = result["layers"]

    # FIRMS records only districts with detections. A missing record is zero only
    # when the source-period log confirms that the week was fetched.
    if mode != "sintetis" and PeriodeLaporan.objects.filter(sumber_id="firms_viirs", tahun=year, minggu=week).exists():
        fire = layers["fire"]
        fire["available"] = True
        fire["points"] = {r.wilayah_id: {"value": r.jumlah, "source": "NASA FIRMS VIIRS", "period": fire["period"]}
                          for r in TitikPanasMingguan.objects.filter(sumber_id="firms_viirs", tahun=year, minggu=week)}

    if mode != "sintetis":
        # Compare like with like: one rainfall feed per district, with a stable
        # preference for CHIRPS and an explicit fallback to ERA5.
        priority = {"chirps_v3": 0, "chirps": 1, "open_meteo_era5": 2}
        rows = (DataLingkungan.objects.filter(tahun=year, minggu=week, is_sintetis=False,
                                              sumber_id__in=priority, curah_hujan_mm__isnull=False)
                .select_related("sumber"))
        chosen = {}
        for row in rows:
            current = chosen.get(row.wilayah_id)
            if current is None or priority[row.sumber_id] < priority[current.sumber_id]:
                chosen[row.wilayah_id] = row
        if chosen:
            rain = layers["rainfall"]
            rain["available"] = True
            rain["points"] = {code: {"value": round(row.curah_hujan_mm, 1), "source": row.sumber.nama,
                                     "period": rain["period"]} for code, row in chosen.items()}

        # BPS is preferred where available; WorldPop is an estimate fallback.
        # Restrict to the selected year or earlier for historical map weeks.
        population = layers["population"]
        rows = (PendudukWilayah.objects.filter(tahun__lte=year, sumber_id__in=("bps_penduduk", "worldpop_ppp"))
                .select_related("sumber").order_by("wilayah_id", "-tahun"))
        chosen = {}
        for row in rows:
            previous = chosen.get(row.wilayah_id)
            if previous is None or (row.sumber_id == "bps_penduduk" and previous.sumber_id != "bps_penduduk"):
                chosen[row.wilayah_id] = row
        if chosen:
            population["available"] = True
            population["points"] = {code: {"value": row.jumlah, "source": row.sumber.nama,
                                           "period": str(row.tahun), "estimate": row.sumber_id != "bps_penduduk"}
                                    for code, row in chosen.items()}

    response = JsonResponse(result)
    response["Cache-Control"] = "private, no-store"
    return response
