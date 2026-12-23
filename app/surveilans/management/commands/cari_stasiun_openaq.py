import json
import os
import urllib.error
import urllib.request

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from surveilans.geotitik import bangun_indeks, kode_wilayah
from surveilans.models import StasiunUdara, SumberData, Wilayah
from surveilans.sumber import pastikan_sumber

API = "https://api.openaq.org/v3/locations"


def minta(url, kunci, timeout=60):
    req = urllib.request.Request(url, headers={"X-API-Key": kunci, "User-Agent": settings.KONEKTOR_USER_AGENT, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def stasiun_dari_respons(d):
    """Respons /v3/locations -> [{'id','nama','lat','lon','penyedia','pm25'}]. Dibaca defensif (format v3 belum diuji pada API
    sungguhan di sini: butuh kunci)."""
    out = []
    for x in d.get("results", []):
        k = x.get("coordinates") or {}
        if k.get("latitude") is None or k.get("longitude") is None:
            continue
        sensor = [s for s in x.get("sensors", []) if ((s.get("parameter") or {}).get("name") or "").lower() == "pm25"]
        out.append({"id": str(x.get("id")), "nama": x.get("name") or f"lokasi {x.get('id')}", "lat": float(k["latitude"]),
                    "lon": float(k["longitude"]), "penyedia": (x.get("provider") or {}).get("name", ""),
                    "pm25": bool(sensor)})
    return out


class Command(BaseCommand):
    help = ("Isi daftar stasiun PM2.5 OpenAQ untuk Indonesia. Dua cara: (1) --kunci / OPENAQ_API_KEY (kunci gratis dari "
            "https://explore.openaq.org/register) memanggil API v3 /locations?iso=ID; (2) --dari-berkas daftar.json berisi "
            "[{\"id\": 123, \"nama\": \"...\", \"lat\": -6.2, \"lon\": 106.8}] (ID dari OpenAQ Explorer). Titik dipetakan ke kab/kota.")

    def add_arguments(self, parser):
        parser.add_argument("--kunci", default=os.environ.get("OPENAQ_API_KEY", ""))
        parser.add_argument("--dari-berkas")
        parser.add_argument("--negara", default="ID", help="Kode ISO negara (bawaan ID).")
        parser.add_argument("--semua-parameter", action="store_true", help="Sertakan lokasi tanpa sensor PM2.5.")

    def handle(self, *args, **o):
        pastikan_sumber()
        sumber = SumberData.objects.get(pk="openaq_pm25")
        if o["dari_berkas"]:
            try:
                data = json.load(open(o["dari_berkas"], encoding="utf-8"))
            except (OSError, ValueError) as e:
                raise CommandError(f"Gagal membaca {o['dari_berkas']}: {e}") from e
            daftar = [{"id": str(d["id"]), "nama": d.get("nama") or f"lokasi {d['id']}", "lat": float(d["lat"]),
                       "lon": float(d["lon"]), "penyedia": d.get("penyedia", ""), "pm25": True} for d in data]
        elif o["kunci"]:
            daftar, halaman = [], 1
            while True:
                try:
                    d = minta(f"{API}?iso={o['negara']}&limit=1000&page={halaman}", o["kunci"])
                except urllib.error.HTTPError as e:
                    raise CommandError(f"OpenAQ menolak permintaan: HTTP {e.code} (kunci salah/kedaluwarsa atau batas laju).") from e
                except (urllib.error.URLError, TimeoutError, ValueError) as e:
                    raise CommandError(f"Gagal menghubungi OpenAQ: {e}") from e
                bagian = stasiun_dari_respons(d)
                daftar += bagian
                if len(d.get("results", [])) < 1000 or halaman >= 20:
                    break
                halaman += 1
        else:
            raise CommandError(
                "Tidak ada kunci atau berkas. Daftar gratis di https://explore.openaq.org/register lalu jalankan:\n"
                "  set OPENAQ_API_KEY=kunci-anda   (PowerShell: $env:OPENAQ_API_KEY='kunci-anda')\n"
                "  python manage.py cari_stasiun_openaq\n"
                "atau berikan --dari-berkas daftar.json. Arsip S3 OpenAQ tidak menyediakan daftar lokasi per negara tanpa kunci.")
        if not o["semua_parameter"]:
            daftar = [x for x in daftar if x["pm25"]]
        indeks = bangun_indeks(Wilayah.objects.all())
        baru = diperbarui = tanpa_wilayah = 0
        for x in daftar:
            kode = kode_wilayah(x["lat"], x["lon"], indeks)
            tanpa_wilayah += kode is None
            _, dibuat = StasiunUdara.objects.update_or_create(
                sumber=sumber, id_sumber=x["id"],
                defaults={"nama": x["nama"][:150], "penyedia": x["penyedia"][:100], "lat": x["lat"], "lon": x["lon"],
                          "wilayah_id": kode})
            baru += dibuat
            diperbarui += not dibuat
        self.stdout.write(self.style.SUCCESS(
            f"{len(daftar)} stasiun diproses: {baru} baru, {diperbarui} diperbarui, {tanpa_wilayah} di luar poligon kab/kota master."))
        self.stdout.write("Langkah berikut: python manage.py tarik_data_publik --sumber openaq_pm25")
