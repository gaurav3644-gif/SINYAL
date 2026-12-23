"""Jelajahi isi instansi DHIS2 (hanya METADATA, baca saja) untuk membantu mengisi berkas pemetaan.

Menampilkan unit organisasi tingkat atas dan set data beserta jenis periodenya. Konektor SINYAL hanya memahami periode mingguan
(Weekly); set data lain ditandai. Dengan --set UID, daftar data element set itu ditampilkan beserta UID-nya.
Memakai DHIS2_URL dan DHIS2_TOKEN dari .env (token dikirim lewat header, tidak ditampilkan).
"""
import json

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from surveilans.konektor.dasar import GagalAmbil, Pengambil
from surveilans.konektor.dhis2 import GalatPemetaan, periksa_alamat


class Command(BaseCommand):
    help = "Daftar unit organisasi tingkat atas, set data, dan data element DHIS2 (metadata saja)."

    def add_arguments(self, p):
        p.add_argument("--set", dest="set_uid", help="UID set data: tampilkan data element-nya")
        p.add_argument("--semua", action="store_true", help="Tampilkan juga set data yang periodenya bukan mingguan")

    def handle(self, *a, **o):
        url = (settings.DHIS2_URL or "").strip().rstrip("/")
        token = settings.DHIS2_TOKEN or ""
        if not url or not token:
            raise CommandError("Isi DHIS2_URL dan DHIS2_TOKEN pada .env terlebih dahulu.")
        try:
            periksa_alamat(url, settings.DHIS2_IZINKAN_HTTP)
        except GalatPemetaan as e:
            raise CommandError(str(e)) from None
        ambil = Pengambil("dhis2", simpan_arsip=False)
        ambil.sesi.headers["Authorization"] = f"ApiToken {token}"
        try:
            isi, _ = ambil.ambil(f"{url}/api/organisationUnits.json",
                                 params={"level": "1", "fields": "id,displayName,code", "paging": "false"}, timeout=60, arsipkan=False)
            unit = json.loads(isi).get("organisationUnits", [])
            isi, _ = ambil.ambil(f"{url}/api/dataSets.json", timeout=120, arsipkan=False, params={
                "fields": "id,displayName,periodType,dataSetElements[dataElement[id,displayName,valueType]]", "paging": "false"})
            sets = json.loads(isi).get("dataSets", [])
        except GagalAmbil as e:
            raise CommandError(str(e)) from None
        w = self.stdout.write
        w("Unit organisasi tingkat atas (isi 'unit_organisasi_akar' dengan salah satu UID ini):")
        for u in unit:
            w(f"  {u['id']}  {u.get('displayName', '')}  (kode: {u.get('code') or '-'})")
        w("\nSet data (isi 'data_set'; hanya periode Weekly yang dipahami SINYAL):")
        for s in sorted(sets, key=lambda x: x.get("displayName", "")):
            mingguan = s.get("periodType") == "Weekly"
            if not mingguan and not o["semua"] and s["id"] != o["set_uid"]:
                continue
            w(f"  {s['id']}  {s.get('displayName', '')}  [{s.get('periodType')}]{'' if mingguan else '  <- bukan mingguan, tidak dipakai'}")
            if o["set_uid"] == s["id"]:
                for e in s.get("dataSetElements", []):
                    d = e["dataElement"]
                    w(f"      {d['id']}  {d.get('displayName', '')}  ({d.get('valueType')})")
        if o["set_uid"] and not any(s["id"] == o["set_uid"] for s in sets):
            raise CommandError(f"Set data {o['set_uid']} tidak ditemukan.")
        if not o["set_uid"]:
            w("\nLangkah berikut: jalankan lagi dengan --set <UID> untuk melihat data element, lalu isi data/dhis2_pemetaan.json.")
