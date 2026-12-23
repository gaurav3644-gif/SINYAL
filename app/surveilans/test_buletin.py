"""Buletin surveilans mingguan (.docx): isi, cakupan wilayah, akses, dan grafik."""
from io import BytesIO

from django.contrib.auth.models import Group, User
from django.test import TestCase

from . import buletin as BL
from .models import KomentarTemuan, ProfilKoordinasi, SelSkor, Sinyal, TinjauanMingguan, Wilayah
from .peran import ADMIN_ANALIS, VIEWER

GEO = {"type": "Polygon", "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 0]]]}


def teks_dokumen(isi):
    from docx import Document
    d = Document(BytesIO(isi))
    bagian = [p.text for p in d.paragraphs]
    for t in d.tables:
        for r in t.rows:
            bagian += [c.text for c in r.cells]
    return "\n".join(bagian), d


class BuletinTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        for g in (ADMIN_ANALIS, VIEWER):
            Group.objects.get_or_create(name=g)
        for k, n, p in (("3471", "Kota Yogyakarta", "DI Yogyakarta"), ("3273", "Kota Bandung", "Jawa Barat")):
            w = Wilayah.objects.create(kode=k, nama=n, jenis="Kota", provinsi=p, geojson=GEO)
            SelSkor.objects.create(mode="publik", wilayah=w, tahun=2026, minggu=40, manusia_aktif=True, lingkungan_aktif=True,
                                   ada_data_manusia=True, ada_data_lingkungan=True, skor=2,
                                   alasan={"manusia": ["Sentinel SARI 16 naik 2.0x dari minggu sebelumnya (8 menjadi 16) [M3]"], "hewan": [],
                                           "lingkungan": ["Curah hujan 98.0 (z=2.1, di atas normal) [L1]"]})
            Sinyal.objects.create(mode="publik", wilayah=w, tahun=2026, minggu=40, upaya="Penyelidikan awal selesai" if k == "3471" else "")
        TinjauanMingguan.objects.create(mode="publik", tahun=2026, minggu=40, peserta="Dinkes, Disnak", keputusan="Verifikasi ulang Yogya")
        cls.analis = User.objects.create_user("an_b", password="x-Uji-12345")
        cls.analis.groups.add(Group.objects.get(name=ADMIN_ANALIS))

    def test_dokumen_memuat_bagian_utama_dan_label_hati_hati(self):
        isi = BL.bangun("publik", 2026, 40, None, "Semua kab/kota", "analis", "Publik asli")
        teks, d = teks_dokumen(isi)
        for s in ("BULETIN SURVEILANS SINYAL", "Edisi minggu 2026-W40", "1. Ringkasan minggu ini", "2. Situasi nasional", "3. Temuan lintas sektor",
                  "4. Verifikasi dan tindak lanjut", "5. Catatan dan keputusan rapat", "6. Kualitas data", "7. Metode dan definisi",
                  "Kota Yogyakarta", "Kota Bandung", "Penyelidikan awal selesai", "Verifikasi ulang Yogya", "DRAF otomatis",
                  "Sinyal belum berarti KLB", "BUKAN berarti aman"):
            self.assertIn(s, teks, s)
        self.assertNotIn("skor", teks.lower().replace("sektor bersinyal", ""))      # istilah baku: jumlah sektor bersinyal, bukan skor

    def test_cakupan_wilayah_membatasi_isi(self):
        isi = BL.bangun("publik", 2026, 40, {"3471"}, "Cakupan saya (1 kab/kota)")
        teks, _ = teks_dokumen(isi)
        self.assertIn("Kota Yogyakarta", teks)
        self.assertNotIn("Kota Bandung", teks)
        self.assertIn("Cakupan saya", teks)

    def test_unduh_lewat_url_untuk_analis_dan_koordinator_bercakupan(self):
        self.client.force_login(self.analis)
        r = self.client.get("/buletin/?tahun=2026&minggu=40&lingkup=semua")
        self.assertEqual(r.status_code, 200)
        self.assertIn("wordprocessingml", r["Content-Type"])
        self.assertIn("buletin_sinyal_2026-W40.docx", r["Content-Disposition"])
        self.assertTrue(r.content[:2] == b"PK")                                     # berkas docx adalah zip
        u = User.objects.create_user("kd_b", password="x-Uji-12345")
        u.groups.add(Group.objects.get(name=VIEWER))
        ProfilKoordinasi.objects.create(pengguna=u, domain="manusia").wilayah.add(Wilayah.objects.get(kode="3471"))
        self.client.force_login(u)
        teks, _ = teks_dokumen(self.client.get("/buletin/?tahun=2026&minggu=40").content)
        self.assertIn("Kota Yogyakarta", teks)
        self.assertNotIn("Kota Bandung", teks)

    def test_butuh_login_dan_tercatat_di_audit(self):
        self.assertEqual(self.client.get("/buletin/").status_code, 302)
        self.client.force_login(self.analis)
        self.client.get("/buletin/?tahun=2026&minggu=40")
        from .models import AuditLog
        self.assertTrue(AuditLog.objects.filter(aksi="unduh_buletin").exists())

    def test_tautan_ada_di_tinjauan_dan_ekspor(self):
        self.client.force_login(self.analis)
        self.assertContains(self.client.get("/tinjauan/?tahun=2026&minggu=40"), "Unduh buletin (Word)")
        self.assertContains(self.client.get("/ekspor/"), "Unduh buletin minggu terbaru")

    def test_grafik_png_dari_panel(self):
        from datetime import date, timedelta
        x = [(date(2026, 1, 5) + timedelta(weeks=i)).isoformat() for i in range(30)]
        panel = {"x": x, "ili": [100 + i for i in range(30)], "sari": [80 + i for i in range(30)],
                 "prakiraan_ili": {"target": "ILI", "x": [(date(2026, 8, 3) + timedelta(weeks=h)).isoformat() for h in (1, 12)], "median": [135, 150],
                                   "b80": [120, 100], "a80": [150, 200], "horizon": [1, 12]},
                 "prakiraan": None}
        png = BL.grafik_nasional(panel)
        self.assertTrue(png.startswith(b"\x89PNG"))
        self.assertIsNone(BL.grafik_nasional(None))
