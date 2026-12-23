"""Observed district context for the React signal map.

Keep the source rows separate: two surveillance feeds must not be summed as if
they were two disjoint populations. Missing reports remain null, never zero.
"""
from collections import defaultdict
from datetime import date, timedelta
import re

from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import get_object_or_404

from . import dukungan as D
from . import koordinasi as KO
from .mode import filter_mode, mode_aktif
from .models import DataHewan, DataLingkungan, DataManusia, Notifikasi, SelSkor, Sinyal, Wilayah


METRICS = (
    (DataManusia, "manusia", (("jumlah_ili", "ili"), ("jumlah_sari", "sari"))),
    (DataHewan, "hewan", (("jumlah_mati_mendadak", "animal_deaths"), ("lab_positif", "animal_positive"))),
    (DataLingkungan, "lingkungan", (("curah_hujan_mm", "rainfall"), ("suhu_rata_c", "temperature"))),
)


def _week_key(t, m):
    return f"{t}-W{m:02d}"


@login_required
def map_insights(request):
    mode = mode_aktif(request)
    try:
        year, week = int(request.GET["tahun"]), int(request.GET["minggu"])
        focus = date.fromisocalendar(year, week, 1)
    except (KeyError, ValueError):
        return JsonResponse({"error": "Invalid ISO week"}, status=400)

    code = request.GET.get("kode", "")
    quality = D.kualitas_minggu(mode, year, week)
    result = {"week": _week_key(year, week), "coverage": quality["cakupan"], "region": None}
    if not code:
        return JsonResponse(result)

    region = get_object_or_404(Wilayah, kode=code)
    dates = [(focus - timedelta(weeks=51 - offset)) for offset in range(52)]
    date_keys = [d.isoformat() for d in dates]
    expected = {(d.isocalendar().year, d.isocalendar().week) for d in dates}
    first_year = dates[0].isocalendar().year
    metrics = defaultdict(lambda: defaultdict(dict))
    source_reports = defaultdict(set)
    source_updates = {}
    source_names = {}
    observed = defaultdict(list)

    for model, sector, fields in METRICS:
        rows = filter_mode(model.objects.filter(wilayah=region, tahun__gte=first_year, tahun__lte=year)
                           .select_related("sumber"), mode)
        for row in rows:
            row_date = date.fromisocalendar(row.tahun, row.minggu, 1)
            if row_date > focus:
                continue
            source_key = (sector, row.sumber_id, row.is_sintetis)
            source_names[source_key] = row.sumber.nama + (" [synthetic]" if row.is_sintetis and mode == "gabungan" else "")
            source_reports[source_key].add((row.tahun, row.minggu))
            if source_key not in source_updates or row.diperbarui > source_updates[source_key]:
                source_updates[source_key] = row.diperbarui
            for field, metric in fields:
                value = getattr(row, field)
                if value is None:
                    continue
                if (row.tahun, row.minggu) == (year, week):
                    observed[(sector, metric, source_names[source_key])].append(value)
                if (row.tahun, row.minggu) in expected:
                    key = source_names[source_key]
                    # Animal rows may split species within a source; aggregate those only.
                    if sector == "hewan":
                        metrics[metric][key][row_date.isoformat()] = metrics[metric][key].get(row_date.isoformat(), 0) + value
                    else:
                        metrics[metric][key][row_date.isoformat()] = value

    series = {metric: [{"source": source, "values": [values.get(d) for d in date_keys]}
                       for source, values in sorted(sources.items())]
              for metric, sources in metrics.items()}
    eight = {(focus - timedelta(weeks=i)).isocalendar()[:2] for i in range(8)}
    sources = []
    for key, reports in sorted(source_reports.items()):
        latest = max(reports)
        latest_date = date.fromisocalendar(*latest, 1)
        sources.append({"sector": key[0], "name": source_names[key], "last_week": _week_key(*latest),
                        "lag_weeks": (focus - latest_date).days // 7,
                        "reported_weeks_8": len(reports & eight),
                        "updated_at": source_updates[key].isoformat()})

    week_reports = []
    for sector in ("manusia", "hewan", "lingkungan"):
        names = sorted(source_names[key] for key, reports in source_reports.items()
                       if key[0] == sector and (year, week) in reports)
        week_reports.append({"sector": sector, "sources": names})

    cell = SelSkor.objects.filter(mode=mode, wilayah=region, tahun=year, minggu=week).first()
    signal = Sinyal.objects.filter(mode=mode, wilayah=region, tahun=year, minggu=week).first()
    reasons = (cell.alasan if cell else {}) or {}
    evidence = []
    for sector in ("manusia", "hewan", "lingkungan"):
        for reason in reasons.get(sector, []):
            match = re.search(r"(?P<observed>\d+(?:\.\d+)?) > ambang (?P<threshold>\d+(?:\.\d+)?)", reason)
            anomaly = re.search(r"(?:curah hujan|suhu) (?P<observed>-?\d+(?:\.\d+)?) \(z=(?P<z>-?\d+(?:\.\d+)?)", reason)
            rule = re.search(r"\[([MHL]\d+)\]$", reason)
            source = re.split(r"\s(?:ILI|SARI|curah hujan|suhu)\s", reason, maxsplit=1)[0] if sector != "hewan" else None
            evidence.append({"sector": sector, "reason": reason, "rule": rule.group(1) if rule else None,
                             "source": source if source != reason else None,
                             "observed": float(match.group("observed")) if match else float(anomaly.group("observed")) if anomaly else None,
                             "threshold": float(match.group("threshold")) if match else None,
                             "z": float(anomaly.group("z")) if anomaly else None})
    observed_rows = [{"sector": sector, "metric": metric, "source": source,
                      "value": round(sum(values), 2) if sector == "hewan" else values[0]}
                     for (sector, metric, source), values in sorted(observed.items())]

    visible = KO.qs_masuk(request.user) | KO.qs_keluar(request.user)
    notifications = list(visible.filter(sinyal=signal).distinct().order_by("dibuat")) if signal else []
    timeline = {"calculated_at": cell.dihitung.isoformat() if cell else None,
                "review_status": signal.status if signal else None,
                "verified_at": signal.waktu_verifikasi.isoformat() if signal and signal.waktu_verifikasi else None,
                "verification": signal.hasil_verifikasi if signal else None,
                "action_recorded": bool(signal and signal.upaya.strip()),
                "notifications": [{"sent_at": n.dibuat.isoformat(), "sector": n.ke_domain,
                                   "status": n.status, "due_at": n.tenggat.isoformat() if n.tenggat else None,
                                   "responded_at": n.waktu_tanggapan.isoformat() if n.waktu_tanggapan else None,
                                   "overdue": n.lewat_tenggat}
                                  for n in notifications]}
    result["region"] = {"code": code, "name": region.nama, "province": region.provinsi,
                        "dates": date_keys, "series": series, "sources": sources,
                        "week_reports": week_reports,
                        "observed": observed_rows, "evidence": evidence, "timeline": timeline,
                        "score": cell.skor if cell else None,
                        "data_present": [cell.ada_data_manusia, cell.ada_data_hewan, cell.ada_data_lingkungan] if cell else None}
    response = JsonResponse(result)
    response["Cache-Control"] = "private, no-store"
    return response
