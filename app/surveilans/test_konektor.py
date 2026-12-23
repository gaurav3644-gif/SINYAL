"""Uji parser konektor data publik memakai fixture tersimpan (TANPA jaringan).

Fixture di surveilans/fixtures_publik/ adalah potongan berkas ASLI yang diunduh 21-10-2026
(WHO FluMart CSV beberapa minggu; halaman Sitrep PKH dengan skrip/grafik dibuang; 2 halaman PDF SKDR M41-2026;
respons NASA POWER satu titik).
"""
import csv
import io
from datetime import date
from pathlib import Path
from unittest import mock, skipUnless
import importlib.util

ADA_RASTER = all(importlib.util.find_spec(m) for m in ("numpy", "rasterio"))
ADA_PDF = all(importlib.util.find_spec(m) for m in ("pdfplumber", "pypdfium2"))
if ADA_RASTER:
    import numpy as np
from django.test import TestCase, override_settings

from . import triangulasi as T
from .konektor import chirps, nasa_power, pkh, skdr_pdf, who
from .konektor.dasar import GagalAmbil, Konektor, Pengambil
from .models import (AuditLog, KejadianHewanBulanan, PeriodeLaporan, SelSkor, SeriKonteks, SumberData, TarikanData,
                     Wilayah)
from .sumber import pastikan_sumber

FX = Path(__file__).parent / "fixtures_publik"
GEO = {"type": "Polygon", "coordinates": [[[106.0, -7.0], [107.0, -7.0], [107.0, -6.0], [106.0, -6.0], [106.0, -7.0]]]}


def baca(nama):
    return (FX / nama).read_bytes()


class WhoParserTest(TestCase):
    def test_fluid_pakai_baris_all_tanpa_hitung_ganda(self):
        data, catatan = who.parse_fluid(baca("who_fid_IDN_sampel.csv"))
        w = data[(2026, 39)]
        # Baris All = 276 ILI, 261 SARI; kelompok umur (0TO0..60TO) TIDAK ditambahkan lagi
        self.assertEqual(w["ili_kasus"], 276)
        self.assertEqual(w["sari_kasus"], 261)
        self.assertEqual(w["sari_rawat_inap"], 9884)
        self.assertEqual(w["ili_situs"], 39)

    def test_fluid_tanpa_all_jumlah_umur_satu_skema(self):
        teks = baca("who_fid_IDN_sampel.csv").decode("utf-8-sig")
        rows = [r for r in csv.DictReader(io.StringIO(teks)) if r["ISOYW"] == "202638" and r["AGEGROUP_CODE"] != "All"]
        buf = io.StringIO()
        wr = csv.DictWriter(buf, fieldnames=list(rows[0]))
        wr.writeheader()
        wr.writerows(rows)
        data, catatan = who.parse_fluid(buf.getvalue().encode())
        # ILI 2026-W38 per umur: 7 + 75 + 67 + 53 (15TO59) + 5 (60TO) = 207 (= All aslinya)
        self.assertEqual(data[(2026, 38)]["ili_kasus"], 207)
        # SARI memakai skema rinci 15TO49/50TO64/65TO: 21+57+44+53+49+39 = 263 (= All aslinya)
        self.assertEqual(data[(2026, 38)]["sari_kasus"], 263)
        self.assertTrue(any("tanpa baris All" in c for c in catatan[(2026, 38)]))

    def test_flunet_jumlah_dan_h5(self):
        data, _ = who.parse_flunet(baca("who_fnt_IDN_sampel.csv"))
        self.assertEqual(data[(2026, 41)]["flu_diperiksa"], 343)
        self.assertEqual(data[(2026, 41)]["flu_positif"], 180)
        self.assertEqual(data[(2026, 40)]["flu_h5"], 0)

    def test_konektor_who_simpan_seri_nasional_bukan_kab(self):
        pastikan_sumber()
        with mock.patch.object(Pengambil, "ambil", return_value=(baca("who_fid_IDN_sampel.csv"), None)):
            t = who.FluID().jalankan()
        self.assertEqual(t.status, "berhasil")
        self.assertTrue(SeriKonteks.objects.filter(tingkat="nasional", kode="IDN", indikator="ili_kasus").exists())
        self.assertFalse(SeriKonteks.objects.exclude(tingkat="nasional").exists())
        self.assertEqual(t.data_akhir, "2026-W39")
        self.assertTrue(AuditLog.objects.filter(aksi="tarik_data_publik").exists())


class PkhParserTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        pastikan_sumber()
        for kode, nama, jenis, prov in [("3210", "Kab. Majalengka", "Kabupaten", "Jawa Barat"),
                                        ("3328", "Kab. Tegal", "Kabupaten", "Jawa Tengah"),
                                        ("3376", "Kota Tegal", "Kota", "Jawa Tengah"),
                                        ("1872", "Kota Metro", "Kota", "Lampung"),
                                        ("3513", "Kab. Probolinggo", "Kabupaten", "Jawa Timur"),
                                        ("3574", "Kota Probolinggo", "Kota", "Jawa Timur"),
                                        ("3507", "Kab. Malang", "Kabupaten", "Jawa Timur")]:
            Wilayah.objects.create(kode=kode, nama=nama, jenis=jenis, provinsi=prov, geojson=GEO)

    def test_tabel_dibaca_berdasarkan_nama_header(self):
        d = pkh.parse_sitrep(baca("pkh_HPAI_202603.html"))
        self.assertEqual(len(d["wilayah"]), 3)
        maj = d["wilayah"][0]
        self.assertEqual((maj["provinsi"], maj["kab"], maj["kejadian"], maj["kasus"], maj["desa"]),
                         ("Jawa Barat", "Majalengka", 1, 90, 1))
        self.assertEqual(d["spesies"][0]["spesies"], "AYAM")
        # Juli 2025: urutan kolom berbeda (desa, kecamatan, kejadian, kasus)
        d7 = pkh.parse_sitrep(baca("pkh_HPAI_202507.html"))
        self.assertEqual(d7["wilayah"][0]["kab"], "Lampung Utara")
        self.assertEqual(d7["wilayah"][0]["kasus"], 108)
        self.assertEqual(d7["wilayah"][0]["kecamatan"], 2)

    def test_tabel_kosong_berarti_tanpa_kasus(self):
        d = pkh.parse_sitrep(baca("pkh_HPAI_202510.html"))
        self.assertTrue(d["ada_tabel"])
        self.assertEqual(d["wilayah"], [])

    def test_baris_multi_kab_dipisah_tanpa_membagi_angka(self):
        self.assertEqual(pkh.pisah_kab("Pacitan,Malang,Kota\n Probolinggo"), ["Pacitan", "Malang", "Kota Probolinggo"])
        d = pkh.parse_sitrep(baca("pkh_PMK_202506.html"))
        jatim = [r for r in d["wilayah"] if r["provinsi"] == "Jawa Timur"][0]
        self.assertGreater(len(pkh.pisah_kab(jatim["kab"])), 5)

    def test_cocok_kab_tanpa_awalan_kota_diasumsikan_kabupaten(self):
        from .format_bebas.wilayah import Pencocok
        p = Pencocok()
        self.assertEqual(pkh.cocokkan_kab(p, "Tegal", "Jawa Tengah")[0], "3328")
        self.assertEqual(pkh.cocokkan_kab(p, "Kota Tegal", "Jawa Tengah")[0], "3376")
        self.assertEqual(pkh.cocokkan_kab(p, "Lima Puluh Kota", "Sumatera Barat")[0], "1307")
        self.assertEqual(pkh.cocokkan_kab(p, "Kulon Progo", "Di Yogyakarta")[0], "3401")

    def test_minggu_bulan_dan_konektor_simpan(self):
        self.assertEqual(pkh.minggu_bulan(2026, 3)[0], (2026, 9))   # 1 Mar 2026 = Minggu -> W09
        self.assertEqual(pkh.minggu_bulan(2026, 3)[-1], (2026, 14))  # 31 Mar 2026 = Selasa -> W14

        def palsu(self_, url, **kw):
            if url.endswith("/HPAI/202603.html"):
                return baca("pkh_HPAI_202603.html"), None
            if url.endswith("/PMK/202506.html"):
                return baca("pkh_PMK_202506.html"), None
            from .konektor.dasar import TidakAda
            raise TidakAda(url)
        with mock.patch.object(Pengambil, "ambil", palsu):
            t = pkh.SitrepPKH(opsi={"penyakit": ["HPAI", "PMK"]}).jalankan()
        k = KejadianHewanBulanan.objects.get(penyakit="HPAI", wilayah_id="3210")
        self.assertEqual((k.tahun, k.bulan, k.kejadian, k.kasus, k.bersama), (2026, 3, 1, 90, False))
        g = KejadianHewanBulanan.objects.filter(penyakit="PMK", wilayah_id="3507").first()
        self.assertTrue(g.bersama)
        self.assertIsNone(g.kasus)                       # angka gabungan tidak dibagi
        self.assertIn("Baris gabungan", g.catatan)       # angka asli disimpan di catatan
        p = PeriodeLaporan.objects.get(penyakit="PMK", tahun=2025, bulan=6)
        self.assertTrue(p.tidak_cocok)                   # kab di luar master uji tercatat, bukan dibuang diam-diam
        self.assertEqual(t.status, "sebagian")

    @override_settings(PENYAKIT_HEWAN_RELEVAN=["HPAI"])
    def test_jendela_bulanan_menyalakan_hewan_hanya_penyakit_relevan(self):
        from .models import SumberData
        s = SumberData.objects.get(pk="pkh_sitrep")
        KejadianHewanBulanan.objects.create(sumber=s, wilayah_id="3210", tahun=2026, bulan=3, penyakit="HPAI",
                                            kejadian=1, kasus=90, teks_asli="x")
        KejadianHewanBulanan.objects.create(sumber=s, wilayah_id="3328", tahun=2026, bulan=3, penyakit="PMK",
                                            kejadian=5, kasus=9, teks_asli="y")
        PeriodeLaporan.objects.create(sumber=s, penyakit="HPAI", tahun=2026, bulan=3)
        T.hitung_ulang_semua(mode="publik")
        sel = lambda w, m: SelSkor.objects.get(mode="publik", wilayah_id=w, tahun=2026, minggu=m)  # noqa: E731
        self.assertTrue(sel("3210", 9).hewan_aktif)     # minggu yang beririsan dengan Maret
        self.assertTrue(sel("3210", 14).hewan_aktif)
        self.assertIn("resolusi bulanan", sel("3210", 11).alasan["hewan"][0])
        self.assertFalse(sel("3328", 11).hewan_aktif)   # PMK bukan penyakit relevan ILI/SARI
        self.assertTrue(sel("3328", 11).ada_data_hewan) # sitrep terbit -> wilayah berdata (nol kasus relevan)


class SkdrMingguEpiTest(TestCase):
    """SKDR memakai minggu epidemiologi (Minggu-Sabtu), bukan ISO: tahun 2025 punya M53, M41-2026 = ISO W42."""

    def test_konversi_ke_iso_lewat_senin_di_pekan_itu(self):
        self.assertEqual(skdr_pdf.minggu_epi_ke_iso(2026, 41), (2026, 42))   # Minggu 11 Okt - Sabtu 17 Okt 2026
        self.assertEqual(skdr_pdf.minggu_epi_ke_iso(2026, 1), (2026, 2))     # mulai Minggu 4 Jan 2026
        self.assertEqual(skdr_pdf.minggu_epi_ke_iso(2025, 53), (2026, 1))    # Minggu 28 Des 2025 - Sabtu 3 Jan 2026
        self.assertEqual(skdr_pdf.minggu_epi_ke_iso(2025, 1), (2025, 1))     # mulai Minggu 29 Des 2024
        self.assertEqual(skdr_pdf.minggu_epi_ke_iso(2024, 1), (2024, 1))     # mulai Minggu 31 Des 2023

    def test_jumlah_minggu_epi_per_tahun(self):
        self.assertEqual(skdr_pdf.jumlah_minggu_epi(2025), 53)
        self.assertEqual(skdr_pdf.jumlah_minggu_epi(2026), 52)
        self.assertEqual(skdr_pdf.jumlah_minggu_epi(2024), 52)

    def test_nomor_di_luar_tahun_ditolak(self):
        with self.assertRaises(ValueError):
            skdr_pdf.minggu_epi_ke_iso(2026, 53)      # 2026 hanya 52 minggu epidemiologi
        with self.assertRaises(ValueError):
            skdr_pdf.minggu_epi_ke_iso(2026, 0)

    def test_turunan_mingguan_tersimpan_dengan_minggu_iso_dan_data_lama_dibersihkan(self):
        from types import SimpleNamespace
        pastikan_sumber()
        sumber = SumberData.objects.get(pk="skdr_pdf")
        # kumulatif berpenomoran SKDR asli; reset di awal tahun SKDR (2026-M1)
        for (t, m), v in {(2025, 52): 100, (2025, 53): 130, (2026, 1): 20, (2026, 2): 50}.items():
            SeriKonteks.objects.create(sumber=sumber, tingkat="provinsi", kode="32", nama="Jawa Barat",
                                       indikator="skdr_ili_kumulatif", tahun=t, minggu=m, nilai=v)
        # baris turunan LAMA yang salah minggu (nomor SKDR dibaca sebagai ISO)
        SeriKonteks.objects.create(sumber=sumber, tingkat="provinsi", kode="32", nama="Jawa Barat",
                                   indikator="skdr_ili", tahun=2026, minggu=41, nilai=999)
        k = skdr_pdf.SkdrPdf()
        k._turunkan(sumber, SimpleNamespace(tarikan=None), 0, 0, 0)
        mingguan = {(r.tahun, r.minggu): r.nilai for r in
                    SeriKonteks.objects.filter(sumber=sumber, kode="32", indikator="skdr_ili")}
        self.assertEqual(mingguan, {(2025, 52): None,  # epi 2025-M52: tanpa laporan sebelumnya -> celah (kosong)
                                    (2026, 1): 30,     # selisih epi 2025-M53 - M52
                                    (2026, 2): 20,     # epi 2026-M1: kumulatif = mingguan
                                    (2026, 3): 30})    # epi 2026-M2 - M1
        self.assertNotIn((2026, 41), mingguan)         # baris lama salah-minggu terhapus
        self.assertFalse(SeriKonteks.objects.filter(sumber=sumber, indikator="skdr_ili", tahun=2025, minggu=53).exists())
        # kumulatif asli tidak diubah
        self.assertEqual(SeriKonteks.objects.filter(sumber=sumber, indikator="skdr_ili_kumulatif").count(), 4)
        # idempoten
        k._turunkan(sumber, SimpleNamespace(tarikan=None), 0, 0, 0)
        self.assertEqual(SeriKonteks.objects.filter(sumber=sumber, indikator="skdr_ili").count(), 4)   # tetap 4, tidak berlipat


class SkdrPdfTest(TestCase):
    @skipUnless(ADA_PDF, "pdfplumber/pypdfium2 tidak terpasang (requirements-konektor.txt)")
    def test_parse_halaman_provinsi_dan_minggu(self):
        hasil = skdr_pdf.parse_pdf(baca("skdr_m41_2026_hal46-47.pdf"))
        per = {ind: (t, m, n) for ind, t, m, n in hasil}
        t, m, ili = per["skdr_ili"]
        self.assertEqual((t, m), (2026, 40))
        self.assertEqual(len(ili), 38)
        self.assertEqual(ili["35"], 327085)   # JAWA TIMUR
        self.assertEqual(ili["31"], 14843)    # 'JAKARTA'
        self.assertEqual(ili["34"], 2681)     # 'DI YOGYAKARTA'
        self.assertEqual(per["skdr_pneumonia"][2]["32"], 152902)

    def test_selisih_mingguan_flag_negatif_dan_celah(self):
        kum = {(2026, 1): 10, (2026, 2): 25, (2026, 3): 24, (2026, 5): 40}
        h = skdr_pdf.selisih_mingguan(kum)
        self.assertEqual(h[(2026, 1)][0], 10)
        self.assertEqual(h[(2026, 2)][0], 15)
        self.assertIsNone(h[(2026, 3)][0])
        self.assertIn("negatif", h[(2026, 3)][1])
        self.assertIsNone(h[(2026, 5)][0])
        self.assertIn("celah", h[(2026, 5)][1])

    @skipUnless(ADA_PDF, "pdfplumber/pypdfium2 tidak terpasang")
    def test_kegagalan_tidak_menghentikan_konektor_lain(self):
        pastikan_sumber()
        with mock.patch.object(Pengambil, "ambil", side_effect=GagalAmbil("koneksi ditolak")):
            t = skdr_pdf.SkdrPdf(sejak=(2026, 40)).jalankan()
        self.assertIn(t.status, ("sebagian", "berhasil"))
        self.assertTrue(t.galat)
        with mock.patch.object(skdr_pdf.SkdrPdf, "tarik", side_effect=RuntimeError("tata letak berubah")):
            t2 = skdr_pdf.SkdrPdf().jalankan()
        self.assertEqual(t2.status, "gagal")
        self.assertEqual(TarikanData.objects.filter(konektor="skdr_pdf").count(), 2)


class LingkunganParserTest(TestCase):
    def test_power_mingguan(self):
        harian = nasa_power.parse_power(baca("power_titik_sampel.json"))
        self.assertIn(date(2026, 9, 1), harian)
        mg = nasa_power.mingguan(harian)
        self.assertEqual(mg[(2026, 36)]["hari"], 7)          # 31 Agu - 6 Sep 2026
        self.assertAlmostEqual(mg[(2026, 36)]["suhu"],
                               round(sum(harian[date(2026, 8, 31 if i == 0 else 1) if False else date.fromordinal(date(2026, 8, 31).toordinal() + i)]["T2M"] for i in range(7)) / 7, 2))
        self.assertNotIn((2026, 39), mg)                      # hanya 0-1 hari -> dibuang

    @skipUnless(ADA_RASTER, "numpy/rasterio tidak terpasang (requirements-konektor.txt)")
    def test_chirps_rata_poligon_dan_mingguan_lengkap(self):
        from rasterio.transform import from_origin
        tr = from_origin(106.0, -6.0, 0.05, 0.05)
        shape = (20, 20)
        w = mock.Mock(kode="3201", geojson={"type": "Polygon", "coordinates": [[[106.0, -6.5], [106.5, -6.5], [106.5, -6.0],
                                                                               [106.0, -6.0], [106.0, -6.5]]]},
                      titik_lon=106.25, titik_lat=-6.25)
        kecil = mock.Mock(kode="3271", geojson={"type": "Polygon", "coordinates": [[[106.71, -6.71], [106.72, -6.71],
                                                                                 [106.72, -6.72], [106.71, -6.72],
                                                                                 [106.71, -6.71]]]},
                          titik_lon=106.715, titik_lat=-6.715)
        idx = chirps.indeks_wilayah([w, kecil], tr, shape)
        self.assertEqual(idx["3201"].size, 100)            # 10 x 10 piksel
        self.assertEqual(idx["3271"].size, 1)              # lebih kecil dari 1 piksel -> piksel tersentuh
        arr = np.full(shape, 2.0, dtype="float32")
        arr[0, 0] = -9999                                  # nodata diabaikan
        r = chirps.rata_wilayah(arr, idx)
        self.assertAlmostEqual(r["3201"], 2.0)
        harian = {date(2026, 9, 21) + __import__("datetime").timedelta(days=i): {"3201": 1.5} for i in range(7)}
        harian[date(2026, 9, 28)] = {"3201": 9.0}          # minggu berikutnya tidak lengkap
        mg = chirps.jumlah_mingguan(harian)
        self.assertEqual(mg[(2026, 39, "3201")], (10.5, 7))
        self.assertNotIn((2026, 40, "3201"), mg)


class KonteksTest(TestCase):
    def test_konteks_nasional_tidak_masuk_skor_bawaan(self):
        pastikan_sumber()
        from .models import DataLingkungan, SumberData
        Wilayah.objects.create(kode="3201", nama="Kab. A", jenis="Kabupaten", provinsi="Jawa Barat", geojson=GEO)
        s = SumberData.objects.get(pk="who_flunet")
        for y in (2023, 2024, 2025):
            for m in range(36, 41):
                SeriKonteks.objects.create(sumber=s, tingkat="nasional", kode="IDN", nama="Indonesia",
                                           indikator="flu_diperiksa", tahun=y, minggu=m, nilai=100)
                SeriKonteks.objects.create(sumber=s, tingkat="nasional", kode="IDN", nama="Indonesia",
                                           indikator="flu_positif", tahun=y, minggu=m, nilai=10 + m % 2)
        SeriKonteks.objects.create(sumber=s, tingkat="nasional", kode="IDN", nama="Indonesia",
                                   indikator="flu_diperiksa", tahun=2026, minggu=38, nilai=100)
        SeriKonteks.objects.create(sumber=s, tingkat="nasional", kode="IDN", nama="Indonesia",
                                   indikator="flu_positif", tahun=2026, minggu=38, nilai=60)
        for m in range(30, 41):
            DataLingkungan.objects.create(wilayah_id="3201", tahun=2026, minggu=m, sumber_id="chirps", curah_hujan_mm=10)
        T.hitung_ulang_semua(mode="publik")
        c = SelSkor.objects.get(mode="publik", wilayah_id="3201", tahun=2026, minggu=38)
        self.assertTrue(c.konteks_aktif)
        self.assertEqual(c.skor, 0)                         # konteks tidak menambah skor (bawaan)
        self.assertIn("tidak dihitung sebagai sektor bersinyal", c.alasan["konteks"][0])
        self.assertFalse(DataLingkungan.objects.filter(wilayah_id="3201", is_sintetis=True).exists())
        with override_settings(KONTEKS_MASUK_SKOR=True):
            T.hitung_ulang_semua(mode="publik")
        self.assertEqual(SelSkor.objects.get(mode="publik", wilayah_id="3201", tahun=2026, minggu=38).skor, 1)


class KonektorDasarTest(TestCase):
    def test_arsip_sha256_dan_offline(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d, override_settings(MEDIA_ROOT=d, KONEKTOR_JEDA_DETIK=0):
            p = Pengambil("uji")
            resp = mock.Mock(status_code=200, content=b"a,b\n1,2\n", headers={"Content-Type": "text/csv"})
            with mock.patch.object(p.sesi, "get", return_value=resp) as g:
                isi, a = p.ambil("https://contoh.invalid/x.csv")
                self.assertEqual(g.call_args.kwargs.get("timeout"), 60)
            import hashlib
            self.assertEqual(a.sha256, hashlib.sha256(b"a,b\n1,2\n").hexdigest())
            self.assertTrue(Path(a.path).exists())
            off = Pengambil("uji", offline=True)
            isi2, _ = off.ambil("https://contoh.invalid/x.csv")
            self.assertEqual(isi2, isi)
            with self.assertRaises(GagalAmbil):
                off.ambil("https://contoh.invalid/belum.csv")
        self.assertIn("OneHealthTriangulasi", p.sesi.headers["User-Agent"])


class SumberPublikViewTest(TestCase):
    def setUp(self):
        from django.contrib.auth.models import Group, User
        from .peran import ADMIN_ANALIS, VIEWER
        for g in (ADMIN_ANALIS, VIEWER):
            Group.objects.get_or_create(name=g)
        self.analis = User.objects.create_user("an", password="x-Uji-12345")
        self.analis.groups.add(Group.objects.get(name=ADMIN_ANALIS))
        self.viewer = User.objects.create_user("vi", password="x-Uji-12345")
        self.viewer.groups.add(Group.objects.get(name=VIEWER))
        pastikan_sumber()

    def test_viewer_lihat_tanpa_tombol_dan_tidak_bisa_menarik(self):
        self.client.force_login(self.viewer)
        r = self.client.get("/sumber-publik/")
        self.assertContains(r, "WHO FluID")
        self.assertContains(r, "EKSPERIMENTAL")
        self.assertNotContains(r, "Ambil sekarang")
        self.assertEqual(self.client.post("/sumber-publik/tarik/", {"konektor": "who_fluid"}).status_code, 403)

    def test_analis_tarik_sekarang_memulai_proses_dan_audit(self):
        self.client.force_login(self.analis)
        self.assertContains(self.client.get("/sumber-publik/"), "Ambil sekarang")
        with mock.patch("subprocess.Popen") as popen:
            r = self.client.post("/sumber-publik/tarik/", {"konektor": "who_fluid"})
        self.assertEqual(r.status_code, 302)
        self.assertTrue(popen.called)
        self.assertIn("tarik_data_publik", popen.call_args.args[0])
        t = TarikanData.objects.get(konektor="who_fluid")
        self.assertEqual((t.status, t.pemicu), ("berjalan", "pengguna:an"))
        self.assertTrue(AuditLog.objects.filter(aksi="tarik_data_publik_diminta").exists())
        with mock.patch("subprocess.Popen") as popen:      # tidak dobel bila masih berjalan
            self.client.post("/sumber-publik/tarik/", {"konektor": "who_fluid"})
        self.assertFalse(popen.called)


class TarikanBasiTest(TestCase):
    def test_tarikan_terhenti_ditandai_gagal_dan_bisa_diulang(self):
        import socket
        from .konektor.dasar import bersihkan_tarikan_basi
        mati = TarikanData.objects.create(konektor="chirps", detail={"pid": 2 ** 22 + 12345, "host": socket.gethostname()})
        hidup = TarikanData.objects.create(konektor="nasa_power", detail={"pid": __import__("os").getpid(),
                                                                          "host": socket.gethostname()})
        self.assertEqual(bersihkan_tarikan_basi(), 1)
        mati.refresh_from_db()
        hidup.refresh_from_db()
        self.assertEqual((mati.status, hidup.status), ("gagal", "berjalan"))
        self.assertIn("Jalankan ulang", mati.galat[-1])
