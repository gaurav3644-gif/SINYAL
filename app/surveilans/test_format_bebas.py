"""Uji unggahan format bebas: tebakan kolom, pencocokan wilayah, tanggal->minggu, format panjang/lebar,
header bertingkat & sel gabungan, sidik jari format, dan alur view."""
import io
import shutil
import tempfile
from datetime import date, datetime

from django.contrib.auth.models import Group, User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings

from .format_bebas.harmonisasi import analisis, kolom_minggu, sidik_format
from .format_bebas.kolom import deteksi_header, tebak_kolom
from .format_bebas.layanan import jalankan, konfirmasi, simpan_berkas
from .format_bebas.normalisasi import ke_angka, minggu_dari_tanggal, norm_spesies, parse_minggu, parse_tanggal
from .format_bebas.pembaca import baca_csv, baca_xls, baca_xlsx
from .format_bebas.wilayah import Pencocok, pisah_jenis
from .models import AliasWilayah, AuditLog, DataHewan, DataManusia, PemetaanFormat, Unggahan, Wilayah
from .peran import INPUT_DATA
from .sumber import pastikan_sumber

GEO = {"type": "Polygon", "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 0]]]}
MEDIA = tempfile.mkdtemp(prefix="oh_media_uji_")


def csv_bytes(teks):
    return teks.encode("utf-8")


class NormalisasiTest(TestCase):
    def test_tanggal_berbagai_format_ke_minggu_iso(self):
        target = date(2026, 8, 14)
        for v in ["14 Agustus 2026", "14 agu 2026", "14-Agt-26", "14/08/2026", "14.08.2026", "2026-08-14",
                  "Jumat, 14 Agustus 2026", datetime(2026, 8, 14, 9, 30), 46248, "46248"]:
            self.assertEqual(parse_tanggal(v), target, v)
        self.assertEqual(minggu_dari_tanggal(target), (2026, 33))
        self.assertEqual(minggu_dari_tanggal(date(2027, 1, 1)), (2026, 53))  # ISO: 1 Jan 2027 masuk 2026-W53
        self.assertEqual(minggu_dari_tanggal(date(2026, 1, 1)), (2026, 1))
        self.assertIsNone(parse_tanggal("31 Februari 2026"))
        self.assertIsNone(parse_tanggal(12))           # angka kecil bukan serial Excel
        self.assertIsNone(parse_tanggal("Kab. Bogor"))

    def test_minggu_dan_angka(self):
        self.assertEqual(parse_minggu(12), (None, 12))
        self.assertEqual(parse_minggu("W07"), (None, 7))
        self.assertEqual(parse_minggu("M38"), (None, 38))
        self.assertEqual(parse_minggu("Minggu ke-5"), (None, 5))
        self.assertEqual(parse_minggu("2026-W41"), (2026, 41))
        self.assertIsNone(parse_minggu(54))
        self.assertIsNone(parse_minggu("Tahun"))
        self.assertEqual(ke_angka("1.234"), 1234)
        self.assertEqual(ke_angka("12,5"), 12.5)
        self.assertEqual(ke_angka("1.234,5"), 1234.5)
        self.assertIsNone(ke_angka("dua"))
        self.assertEqual(norm_spesies("Ayam buras"), "unggas")
        self.assertEqual(norm_spesies("Kelelawar buah"), "satwa_liar")
        self.assertEqual(norm_spesies("BABI"), "babi")


class WilayahTest(TestCase):
    def setUp(self):
        self.p = Pencocok()

    def test_jenis_dan_nama_dasar(self):
        self.assertEqual(pisah_jenis("KABUPATEN BOGOR"), ("Kabupaten", "bogor"))
        self.assertEqual(pisah_jenis("Bogor (Kota)"), ("Kota", "bogor"))
        self.assertEqual(pisah_jenis("Kab. Tangerang"), ("Kabupaten", "tangerang"))
        self.assertEqual(pisah_jenis("Kota Adm. Tangerang Selatan"), ("Kota", "tangerang selatan"))

    def test_pencocokan(self):
        c = lambda n, **kw: self.p.cocokkan(n, **kw)["kode"]  # noqa: E731
        self.assertEqual(c("KABUPATEN BOGOR"), "3201")
        self.assertEqual(c("Bogor (Kab)"), "3201")
        self.assertEqual(c("BOGOR (KOTA)"), "3271")
        self.assertEqual(c("SUKABUMI KAB."), "3202")
        self.assertEqual(c("Kota Depok"), "3276")
        self.assertEqual(c("Depok"), "3276")                 # nama unik tanpa jenis
        self.assertEqual(c("Tangerang Selatan"), "3674")     # tidak tertukar dengan Tangerang
        self.assertEqual(c("32.01"), "3201")
        self.assertEqual(c("3273"), "3273")
        h = self.p.cocokkan("Kab. Tanggerang")              # salah eja -> fuzzy
        self.assertEqual((h["kode"], h["metode"]), ("3603", "fuzzy"))
        h = self.p.cocokkan("Bekasi")                       # ambigu Kab/Kota
        self.assertIsNone(h["kode"])
        self.assertEqual(h["metode"], "ambigu")
        self.assertEqual(set(h["saran"]), {"3216", "3275"})
        h = self.p.cocokkan("Cianjoer")                     # ejaan lama: di bawah ambang -> manual, ada saran
        self.assertIsNone(h["kode"])
        self.assertIn("3203", h["saran"])
        self.assertIsNone(self.p.cocokkan("Cibinong")["kode"])  # kecamatan, bukan kab/kota

    def test_konteks_provinsi_dan_alias(self):
        self.assertEqual(self.p.cocokkan("Serang", provinsi="Banten")["metode"], "ambigu")  # Kab & Kota Serang
        self.assertEqual(self.p.cocokkan("Kab Serang", provinsi="Banten")["kode"], "3604")
        p2 = Pencocok(alias={"cianjoer": "3203", "bekasi": "3216"})
        self.assertEqual(p2.cocokkan("CIANJOER")["kode"], "3203")
        self.assertEqual(p2.cocokkan("Bekasi")["metode"], "alias")


class TebakKolomTest(TestCase):
    def test_nama_dan_isi(self):
        nama = ["Kab/Kota", "Tgl Kunjungan", "Kasus ILI", "Jumlah SARI", "Kecamatan", "Nama Pasien", "kolom_7", "Ket"]
        data = [["Kab. Bogor", "14/08/2026", 3, 1, "Cibinong", "X", "Kota Depok", ""],
                ["KOTA DEPOK", "15 Agustus 2026", 2, 0, "Beji", "Y", "Kab. Bogor", ""],
                ["Lebak", "2026-08-16", 5, 2, "Rangkasbitung", "Z", "Lebak", "catatan"]]
        hasil = tebak_kolom(nama, [[r[c] for r in data] for c in range(len(nama))], Pencocok())
        f = {h["nama"]: h["field"] for h in hasil}
        self.assertEqual(f["Kab/Kota"], "nama_wilayah")
        self.assertEqual(f["Tgl Kunjungan"], "tanggal")
        self.assertEqual(f["Kasus ILI"], "jumlah_ili")
        self.assertEqual(f["Jumlah SARI"], "jumlah_sari")   # 'jumlah' umum tidak mengecoh
        self.assertEqual(f["Kecamatan"], "")                # bukan kab/kota
        self.assertEqual(f["Nama Pasien"], "")
        self.assertTrue(next(h for h in hasil if h["nama"] == "Nama Pasien")["pii"])

    def test_isi_tanpa_nama_kolom(self):
        nama = ["kolom_1", "kolom_2", "Jumlah"]
        data = [["Kab. Bogor", date(2026, 8, 14), 3], ["Kota Bandung", date(2026, 8, 21), 4],
                ["Kab. Lebak", date(2026, 8, 28), 1]]
        hasil = tebak_kolom(nama, [[r[c] for r in data] for c in range(3)], Pencocok())
        self.assertEqual(hasil[0]["field"], "nama_wilayah")
        self.assertEqual(hasil[1]["field"], "tanggal")
        self.assertTrue(hasil[0]["rendah"] or hasil[0]["keyakinan"] >= 0.5)

    def test_deteksi_header_lewati_judul(self):
        rows = [["LAPORAN MINGGUAN", "LAPORAN MINGGUAN", "LAPORAN MINGGUAN"], [None, None, None],
                ["Kabupaten", "Minggu", "ILI"], ["Kab. Bogor", 1, 10], ["Kab. Lebak", 1, 5]]
        self.assertEqual(deteksi_header(rows), (2, 1))


def _xlsx_skdr(judul_tahun=2026, kab=("Kab. Bogor", "KOTA DEPOK", "Bekasi"), minggu=(38, 39)):
    from openpyxl import Workbook

    wb = Workbook()
    wb.active.title = "Petunjuk"
    wb.active["A1"] = "Isi sesuai petunjuk"
    ws = wb.create_sheet("Rekap")
    ws.merge_cells("A1:F1")
    ws["A1"] = f"REKAP SKDR TAHUN {judul_tahun}"
    for r in ("A3:A4", "B3:B4", "C3:C4"):
        ws.merge_cells(r)
    ws.merge_cells("D3:F3")
    ws["A3"], ws["B3"], ws["C3"], ws["D3"] = "No", "Kabupaten/Kota", "Minggu Ke-", "Jumlah Kasus"
    ws["D4"], ws["E4"], ws["F4"] = "ILI", "Pneumonia", "Diare"
    r = 5
    for i, k in enumerate(kab, 1):
        r0 = r
        for m in minggu:
            ws.cell(r, 3, m)
            ws.cell(r, 4, 10 * i + m)
            ws.cell(r, 5, 1)
            ws.cell(r, 6, 2)
            r += 1
        ws.cell(r0, 1, i)
        ws.cell(r0, 2, k)
        ws.merge_cells(start_row=r0, start_column=2, end_row=r - 1, end_column=2)
    ws.cell(r, 2, "TOTAL")
    ws.cell(r, 4, 999)
    ws.cell(r + 2, 1, "Sumber: data contoh untuk pengujian otomatis")
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


class HarmonisasiTest(TestCase):
    def test_excel_judul_header_gabungan_sel_gabungan_total(self):
        h = analisis(baca_xlsx(_xlsx_skdr()))
        self.assertEqual(h["sheet"], "Rekap")                 # sheet terbaik dipilih otomatis
        self.assertEqual(h["sumber"], "skdr")
        f = {k["nama"]: k["field"] for k in h["kolom"]}
        self.assertEqual(f.get("Jumlah Kasus / ILI", f.get("ILI")), "jumlah_ili")
        self.assertEqual(f["Kabupaten/Kota"], "nama_wilayah")
        self.assertEqual(f.get("Minggu Ke-"), "minggu")
        self.assertEqual(h["tahun_file"], 2026)                # tahun dari baris judul
        self.assertEqual(h["dilewati"].get("total/subtotal"), 1)
        self.assertEqual(len(h["kanonik"]), 6)                 # 3 wilayah x 2 minggu, sel gabungan terisi
        self.assertIn({"kode_wilayah": "3276", "tahun": 2026, "minggu": 39, "jumlah_ili": 59}, h["kanonik"])
        self.assertIn("Bekasi", h["belum_cocok"])              # ambigu -> daftar manual
        self.assertTrue(all(r["jumlah_ili"] != 999 for r in h["kanonik"]))

    def test_format_panjang_agregasi_dan_hitung_baris(self):
        teks = ("Tanggal Laporan,Kabupaten,Jenis Hewan,Jml Sakit,Jml Mati,Hasil Lab\n"
                "14 September 2026,KABUPATEN BOGOR,Ayam buras,10,5,Positif H5\n"
                "15/09/2026,Bogor (Kab),Itik,4,2,Negatif\n"
                "2026-09-16,Kab. Bogor,Ayam,1,0,\n"
                "21 September 2026,Kab. Bogor,Ayam,3,0,\n"
                "15/09/2026,Kota Bogor,Ayam,2,1,Belum ada\n")
        h = analisis(baca_csv(csv_bytes(teks)), sumber="isikhnas")
        self.assertEqual(h["format"], "panjang")
        g = {(r["kode_wilayah"], r["minggu"]): r for r in h["kanonik"]}
        self.assertEqual(g[("3201", 38)]["jumlah_sakit"], 15)
        self.assertEqual(g[("3201", 38)]["jumlah_mati_mendadak"], 7)
        self.assertEqual((g[("3201", 38)]["sampel_diperiksa"], g[("3201", 38)]["lab_positif"]), (2, 1))
        self.assertEqual(g[("3201", 39)]["jumlah_sakit"], 3)
        self.assertEqual(g[("3201", 39)]["sampel_diperiksa"], "")  # tidak ada uji lab -> kosong, bukan 0
        self.assertEqual(g[("3271", 38)]["spesies"], "unggas")

    def test_format_panjang_tanpa_kolom_jumlah_menghitung_baris(self):
        teks = "tgl onset,kabupaten\n14/09/2026,Kab. Lebak\n15/09/2026,Kab. Lebak\n16/09/2026,Kab. Lebak\n22/09/2026,Kab. Lebak\n"
        h = analisis(baca_csv(csv_bytes(teks)), sumber="skdr")
        self.assertEqual(h["format"], "panjang")
        self.assertEqual({(r["minggu"], r["jumlah_ili"]) for r in h["kanonik"]}, {(38, 3), (39, 1)})
        self.assertTrue(any("dihitung sebagai 1" in p for p in h["peringatan"]))

    def test_format_lebar_melt(self):
        teks = ("Rekap ILI mingguan Tahun 2026\n\n"
                "Kabupaten/Kota;M38;M39;M40;M41;Total\n"
                "Kab. Bogor;10;12;;15;37\nKota Depok;5;6;7;8;26\nJumlah;15;18;7;23;63\n")
        h = analisis(baca_csv(csv_bytes(teks)), sumber="skdr")
        self.assertEqual(h["format"], "lebar")
        self.assertEqual(h["ukuran_lebar"], "jumlah_ili")
        self.assertEqual(len(h["kanonik"]), 7)          # sel kosong (Bogor M40) = tidak melapor, dilewati
        self.assertIn({"kode_wilayah": "3201", "tahun": 2026, "minggu": 41, "jumlah_ili": 15}, h["kanonik"])
        self.assertNotIn(("3201", 40), {(r["kode_wilayah"], r["minggu"]) for r in h["kanonik"]})
        self.assertEqual(h["dilewati"].get("total/subtotal"), 1)

    def test_kolom_minggu_angka_hanya_bila_berurutan(self):
        self.assertEqual(len(kolom_minggu(["Kab", "1", "2", "3", "4"])), 4)
        self.assertEqual(kolom_minggu(["Kab", "1", "5", "Tahun", "ILI"]), {})

    def test_xls_dengan_sel_gabungan(self):
        try:
            import xlwt   # dependensi dev opsional (pip install -r requirements-dev.txt), hanya untuk membuat .xls uji
        except ImportError:
            self.skipTest("xlwt tidak terpasang (opsional, requirements-dev.txt)")
        wb = xlwt.Workbook()
        ws = wb.add_sheet("Data")
        ws.write_merge(0, 0, 0, 2, "Laporan curah hujan 2026")
        for c, t in enumerate(["Kabupaten", "Minggu", "Curah Hujan (mm)"]):
            ws.write(2, c, t)
        ws.write_merge(3, 4, 0, 0, "Kab. Bogor")
        ws.write(3, 1, 30)
        ws.write(3, 2, 120.5)
        ws.write(4, 1, 31)
        ws.write(4, 2, 80.0)
        buf = io.BytesIO()
        wb.save(buf)
        h = analisis(baca_xls(buf.getvalue()), sumber="chirps")
        self.assertEqual([(r["kode_wilayah"], r["minggu"], r["curah_hujan_mm"]) for r in h["kanonik"]],
                         [("3201", 30, 120.5), ("3201", 31, 80)])


@override_settings(MEDIA_ROOT=MEDIA)
class SidikJariDanAlurTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        pastikan_sumber()
        for k, n in [("3201", "Kab. Bogor"), ("3276", "Kota Depok"), ("3216", "Kab. Bekasi")]:
            Wilayah.objects.create(kode=k, nama=n, jenis="x", provinsi="Jawa Barat", geojson=GEO)

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA, ignore_errors=True)

    def test_sidik_stabil_untuk_kolom_minggu_bergeser(self):
        a = sidik_format(["Kab", "M30", "M31", "M32", "M33"], {1: 0, 2: 0, 3: 0, 4: 0}, "skdr")
        b = sidik_format(["kab", "M31", "M32", "M33", "M34"], {1: 0, 2: 0, 3: 0, 4: 0}, "skdr")
        c = sidik_format(["Kab", "M30", "M31", "M32", "M33"], {1: 0, 2: 0, 3: 0, 4: 0}, "chirps")
        self.assertEqual(a, b)
        self.assertNotEqual(a, c)

    def test_pemetaan_tersimpan_dipakai_ulang(self):
        user = User.objects.create_user("an", password="x-Uji-12345")
        teks = "Daerah,Periode,Angka\nKab. Bogor,2026-W30,12\nKota Depok,2026-W30,7\n"
        b1 = simpan_berkas("rekap.csv", csv_bytes(teks), user, "skdr")
        h1 = jalankan(b1)
        self.assertIsNone(h1["pemetaan_format"])
        # koreksi manual: 'Angka' -> jumlah_ili, 'Periode' -> minggu
        b1.opsi = {"pemetaan": {**h1["pemetaan_kunci"], "angka": "jumlah_ili", "periode": "minggu",
                                "daerah": "nama_wilayah"}}
        b1.save()
        u, h = konfirmasi(b1, user)
        self.assertEqual(u.jumlah_lolos, 2)
        pf = PemetaanFormat.objects.get()
        self.assertEqual(pf.pemetaan["angka"], "jumlah_ili")
        # file kedua dengan format sama (nilai berbeda, urutan kolom berbeda) -> pemetaan otomatis
        teks2 = "Periode,Angka,Daerah\n2026-W31,15,Kab. Bogor\n"
        b2 = simpan_berkas("rekap_minggu_depan.csv", csv_bytes(teks2), user, "skdr")
        h2 = jalankan(b2)
        self.assertEqual(h2["pemetaan_format"], pf)
        k = {x["nama"]: x for x in h2["kolom"]}
        self.assertEqual((k["Angka"]["field"], k["Angka"]["metode"]), ("jumlah_ili", "tersimpan"))
        self.assertEqual(h2["kanonik"], [{"kode_wilayah": "3201", "tahun": 2026, "minggu": 31, "jumlah_ili": 15}])
        konfirmasi(b2, user)
        pf.refresh_from_db()
        self.assertEqual(pf.jumlah_pakai, 2)

    def test_alur_view_unggah_koreksi_alias_validasi_impor(self):
        g, _ = Group.objects.get_or_create(name=INPUT_DATA)
        u = User.objects.create_user("pe", password="x-Uji-12345")
        u.groups.add(g)
        self.client.force_login(u)
        f = SimpleUploadedFile("skdr_rekap.xlsx", _xlsx_skdr())
        r = self.client.post("/unggah/bebas/", {"file": f, "sumber": "otomatis"})
        self.assertEqual(r.status_code, 302)
        url = r["Location"]
        hal = self.client.get(url)
        self.assertContains(hal, "Pratinjau pemetaan kolom")
        self.assertContains(hal, "Bekasi")                     # wilayah belum cocok tampil
        # Petakan 'Bekasi' -> Kab. Bekasi, lalu konfirmasi
        r = self.client.post(url, {"aksi": "konfirmasi", "wil_nama__0": "Bekasi", "wil_kode__0": "3216"})
        self.assertEqual(r.status_code, 302)
        self.assertTrue(AliasWilayah.objects.filter(alias="bekasi", kode="3216").exists())
        ung = Unggahan.objects.get()
        self.assertEqual((ung.jumlah_lolos, ung.jumlah_ditolak), (6, 0))
        self.assertIsNotNone(ung.berkas_asli)
        self.client.post(f"/unggah/{ung.pk}/impor/", {"aksi": "impor"})
        self.assertEqual(DataManusia.objects.filter(wilayah_id="3216").count(), 2)
        aksi = set(AuditLog.objects.values_list("aksi", flat=True))
        self.assertTrue({"format_bebas_unggah", "format_bebas_koreksi", "alias_wilayah_simpan",
                         "format_bebas_konfirmasi", "unggah_impor"} <= aksi)
        # Unggahan kedua format sama -> dikenali, alias dipakai, konfirmasi singkat
        f2 = SimpleUploadedFile("skdr_rekap_2.xlsx", _xlsx_skdr(minggu=(40, 41)))
        r = self.client.post("/unggah/bebas/", {"file": f2, "sumber": "otomatis"})
        hal = self.client.get(r["Location"])
        self.assertContains(hal, "Format dikenali")
        self.assertNotContains(hal, "nama wilayah belum cocok")
        # Proses ulang berkas pertama dengan pemetaan lain tetap bisa
        r = self.client.post(url, {"aksi": "konfirmasi"})
        self.assertEqual(Unggahan.objects.count(), 2)
        self.assertIn("format_bebas_proses_ulang", set(AuditLog.objects.values_list("aksi", flat=True)))

    def test_format_tidak_didukung_dan_hewan_panjang(self):
        g, _ = Group.objects.get_or_create(name=INPUT_DATA)
        u = User.objects.create_user("pe2", password="x-Uji-12345")
        u.groups.add(g)
        self.client.force_login(u)
        r = self.client.post("/unggah/bebas/", {"file": SimpleUploadedFile("x.pdf", b"%PDF"), "sumber": "otomatis"})
        self.assertEqual(r.status_code, 200)
        teks = "Tgl Laporan,Kabupaten,Jenis Hewan,Jml Sakit,Jml Mati\n14/09/2026,KABUPATEN BOGOR,Ayam,5,3\n"
        r = self.client.post("/unggah/bebas/", {"file": SimpleUploadedFile("lap.csv", csv_bytes(teks)), "sumber": "otomatis"})
        r = self.client.post(r["Location"], {"aksi": "konfirmasi"})
        ung = Unggahan.objects.get()
        self.assertEqual(ung.sumber_id, "isikhnas")
        self.client.post(f"/unggah/{ung.pk}/impor/", {"aksi": "impor"})
        self.assertEqual(DataHewan.objects.get().jumlah_mati_mendadak, 3)
