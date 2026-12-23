"""Uji pembaca tabel penduduk BPS dan perintah muat_penduduk_bps dengan Excel buatan sendiri (tanpa jaringan)."""
import io
import tempfile
from pathlib import Path

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase, TestCase

from . import penduduk_bps as B
from .format_bebas.wilayah import Pencocok
from .models import PendudukWilayah, Wilayah
from .sumber import pastikan_sumber

GEO = {"type": "Polygon", "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 0]]]}

# tabel gaya BPS: judul, header bertingkat, blok provinsi, baris total Indonesia
BARIS = [
    ["Tabel 1. Jumlah Penduduk Menurut Kabupaten/Kota, 2020"],
    [],
    ["Kabupaten/Kota", "Penduduk (jiwa)", None, None, "Kepadatan (jiwa/km2)"],
    [None, "Laki-laki", "Perempuan", "Jumlah", None],
    ["JAWA BARAT", 24_000_000, 24_274_162, 48_274_162, 1366],
    ["Kab. Bogor", 2_778_145, 2_648_923, 5_427_068, 1812],
    ["Kota Bandung", 1_230_000, 1_214_160, "2.444.160", 14609],
    ["Kota Bekasi", 1_290_000, 1_253_676, 2_543_676, 12000],
    ["Kab. Bekasi", 1_600_000, 1_523_000, 3_123_000, 1500],
    ["Kab. Bandung", 1_850_000, 1_773_790, 3_623_790, 2000],
    ["JAWA TENGAH", 18_000_000, 18_200_000, 36_516_035, 1100],
    ["Kota Semarang", 830_000, 823_524, 1_653_524, 4300],
    ["Kab. Salah Ketik", 6_000, 6_345, 12_345, 1200],
    ["INDONESIA", 135_000_000, 135_203_917, 270_203_917, 141],
]


def buat_xlsx(baris=BARIS, nama_lembar="Tabel 1"):
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    ws.title = nama_lembar
    for r in baris:
        ws.append(r)
    ws.merge_cells("B3:D3")
    ws2 = wb.create_sheet("Catatan")
    ws2.append(["Sumber: BPS", None])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


class ParseTest(SimpleTestCase):
    def test_parse_jumlah(self):
        cocok = {5427068: ["5427068", "5.427.068", "5,427,068", 5427068.0, "5 427 068", " 5.427.068 "],
                 1234: ["1234,0", 1234.4], None: [None, "", "-", "abc", True]}
        for hasil, masukan in cocok.items():
            for m in masukan:
                self.assertEqual(B.parse_jumlah(m), hasil, repr(m))


class EkstrakTest(SimpleTestCase):
    def setUp(self):
        self.lap = B.baca_dan_ekstrak("tabel.xlsx", buat_xlsx(), tahun=2020)
        self.kode = lambda nama: Pencocok().cocokkan(nama)["kode"]

    def test_kolom_jumlah_dipilih_bukan_laki_laki_atau_kepadatan(self):
        self.assertIn("Jumlah", self.lap["judul_jumlah"])
        d = {c["kode"]: c["jumlah"] for c in self.lap["cocok"]}
        self.assertEqual(d[self.kode("Kab. Bogor")], 5_427_068)
        self.assertEqual(d[self.kode("Kota Bandung")], 2_444_160)         # teks '2.444.160' terbaca

    def test_provinsi_dan_total_indonesia_dilewati(self):
        nama = {c["nama"] for c in self.lap["cocok"]} | {b["nama"] for b in self.lap["belum_cocok"]}
        self.assertFalse({"JAWA BARAT", "JAWA TENGAH", "INDONESIA"} & nama)
        self.assertEqual(self.lap["dilewati"], 3)

    def test_nama_tidak_dikenal_dilaporkan_bukan_ditebak(self):
        self.assertEqual([b["nama"] for b in self.lap["belum_cocok"]], ["Kab. Salah Ketik"])
        self.assertEqual(len(self.lap["cocok"]), 6)

    def test_lembar_terbaik_dipilih_otomatis(self):
        self.assertEqual(self.lap["lembar"], "Tabel 1")
        self.assertEqual(self.lap["lembar_tersedia"], ["Tabel 1", "Catatan"])

    def test_pengali_satuan_ribu_jiwa(self):
        lap = B.baca_dan_ekstrak("t.xlsx", buat_xlsx(), tahun=2020, satuan=1000)
        self.assertEqual(lap["total"], self.lap["total"] * 1000)

    def test_alias_menyelesaikan_nama_yang_tidak_cocok(self):
        alias = {"kab salah ketik": self.kode("Kab. Bogor")}
        lap = B.baca_dan_ekstrak("t.xlsx", buat_xlsx(), alias=alias, tahun=2020)
        self.assertEqual(len(lap["ganda"]), 1)                    # sekarang bentrok dengan Kab. Bogor: dilaporkan

    def test_csv_dengan_pemisah_titik_koma(self):
        teks = "\n".join(";".join("" if v is None else str(v) for v in r) for r in BARIS).encode("utf-8")
        lap = B.baca_dan_ekstrak("tabel.csv", teks, tahun=2020)
        self.assertEqual(len(lap["cocok"]), 6)


class PerintahTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        pastikan_sumber()
        p = Pencocok()
        kode = [p.cocokkan(n)["kode"] for n in ("Kab. Bogor", "Kota Bandung", "Kota Bekasi", "Kab. Bekasi", "Kab. Bandung", "Kota Semarang")]
        for k in kode:
            Wilayah.objects.create(kode=k, nama=f"W{k}", jenis="Kabupaten", provinsi="Uji", geojson=GEO)
        for i in range(24):          # wilayah lain: cakupan tabel contoh = 6 dari 30
            Wilayah.objects.create(kode=f"99{i:02d}", nama=f"X{i}", jenis="Kabupaten", provinsi="Uji", geojson=GEO)
        cls.kode = kode

    def jalankan(self, *arg, **kw):
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / "bps.xlsx"
            f.write_bytes(buat_xlsx())
            out = io.StringIO()
            call_command("muat_penduduk_bps", str(f), *arg, stdout=out, **kw)
        return out.getvalue()

    def test_periksa_tidak_menyimpan(self):
        out = self.jalankan(tahun=2020)
        self.assertIn("PERIKSA SAJA", out)
        self.assertIn("Kab. Salah Ketik", out)
        self.assertEqual(PendudukWilayah.objects.count(), 0)

    def test_simpan_ditolak_bila_cakupan_rendah_tanpa_sebagian(self):
        with self.assertRaises(CommandError):
            self.jalankan(tahun=2020, simpan=True)
        self.assertEqual(PendudukWilayah.objects.count(), 0)

    def test_simpan_sebagian_dan_ganti_saat_diulang(self):
        self.jalankan(tahun=2020, simpan=True, sebagian=True)
        self.assertEqual(PendudukWilayah.objects.filter(sumber_id="bps_penduduk", tahun=2020).count(), 6)
        PendudukWilayah.objects.update(jumlah=1)
        self.jalankan(tahun=2020, simpan=True, sebagian=True)
        self.assertEqual(PendudukWilayah.objects.get(wilayah_id=self.kode[0]).jumlah, 5_427_068)
        self.assertEqual(PendudukWilayah.objects.count(), 6)

    def test_alias_dari_baris_perintah(self):
        out = self.jalankan(tahun=2020, alias=[f"Kab. Salah Ketik={self.kode[5]}"])
        self.assertNotIn("BELUM COCOK", out)
        with self.assertRaises(CommandError):
            self.jalankan(tahun=2020, alias=["Nama=0000"])


class KebiasaanBpsTest(SimpleTestCase):
    """Berkas BPS menulis kabupaten tanpa awalan, dan blok provinsi lama (Papua) masih memuat kab/kota yang kini di provinsi baru."""

    def _csv(self, baris):
        pengisi = [("Kota Bandung", 2_500_000), ("Kota Bekasi", 2_600_000), ("Kab. Sleman", 1_200_000),
                   ("Kota Semarang", 1_700_000), ("Kota Surabaya", 2_900_000)]   # agar kolom nama terdeteksi
        isi = "Provinsi/Kabupaten/Kota/Indonesia,\n,TOTAL\n,2026\n" + "\n".join(f"{n},{j}" for n, j in pengisi + list(baris)) + "\n"
        return B.baca_dan_ekstrak("t.csv", isi.encode("utf-8"), tahun=2026)

    def test_nama_tanpa_awalan_yang_kembar_dengan_kota_adalah_kabupaten(self):
        lap = self._csv([("JAWA BARAT", 50_000_000), ("Bogor", 5_760_944), ("Kota Bogor", 1_100_000)])
        d = {c["kode"]: c["jumlah"] for c in lap["cocok"]}
        k = Pencocok()
        self.assertEqual(d[k.cocokkan("Kab. Bogor")["kode"]], 5_760_944)
        self.assertEqual(d[k.cocokkan("Kota Bogor")["kode"]], 1_100_000)
        self.assertEqual(lap["belum_cocok"], [])

    def test_blok_provinsi_lama_tetap_cocok_dan_duplikat_dilaporkan(self):
        lap = self._csv([("PAPUA", 4_000_000), ("Merauke", 243_628), ("PAPUA SELATAN", 557_203), ("Merauke", 243_628)])
        kode = Pencocok().cocokkan("Kab. Merauke")["kode"]
        self.assertEqual([c["kode"] for c in lap["cocok"]].count(kode), 1)
        self.assertEqual(len(lap["ganda"]), 1)
