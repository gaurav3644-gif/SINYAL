"""Kerangka prakiraan eksperimental: skor, tanpa kebocoran data, protokol, penyimpanan, dan halaman Metode."""
import math
from datetime import date

from django.contrib.auth.models import Group, User
from django.test import SimpleTestCase, TestCase

from . import triangulasi as T
from .models import Prakiraan, SeriKonteks, UjiPrakiraan
from .peran import VIEWER
from .prakiraan import data as D
from .prakiraan import metode as M
from .prakiraan import rujukan as R
from .prakiraan.evaluasi import backtest, putusan, wis
from .prakiraan.model import Peramal
from .sumber import pastikan_sumber


def seri_musiman(tahun_awal=2016, n_minggu=8 * 52, skala=(1.0, 1.7, 0.6, 1.5, 0.8, 1.3, 0.7, 1.6)):
    """Musiman 52 minggu dengan tinggi berubah antartahun (deret yang murni periodik membuat naif musiman nyaris sempurna)."""
    o0 = T.senin(tahun_awal, 1)
    return {o0 + 7 * i: skala[(i // 52) % len(skala)] * (100.0 + 60.0 * math.sin(2 * math.pi * i / 52) + (i * 7919 % 13))
            for i in range(n_minggu)}


class SkorTest(SimpleTestCase):
    def test_wis_sempurna_dan_nilai_hitungan_tangan(self):
        q = {0.1: 10, 0.25: 10, 0.5: 10, 0.75: 10, 0.9: 10}
        self.assertEqual(wis(q, 10), 0)
        q = {0.1: 8, 0.25: 9, 0.5: 10, 0.75: 11, 0.9: 12}
        self.assertAlmostEqual(wis(q, 10), (0.1 * 4 + 0.25 * 2) / 2.5)         # IS80=4, IS50=2, galat median 0
        # amatan di luar interval dihukum
        self.assertGreater(wis(q, 20), wis(q, 10))


class ModelTest(SimpleTestCase):
    def test_tidak_ada_kebocoran_data_masa_depan(self):
        seri = seri_musiman()
        o = sorted(seri)[-60]
        a = {m: Peramal(seri, o).kuantil(m, 2) for m in ("naif", "rata4", "musiman_naif", "ses", "ses_musiman", "reg_harmonik")}
        ubah = {k: (v * 10 if k > o else v) for k, v in seri.items()}         # masa depan diganti sembarang
        b = {m: Peramal(ubah, o).kuantil(m, 2) for m in a}
        self.assertEqual(a, b)

    def test_naif_sama_dengan_nilai_terakhir(self):
        seri = seri_musiman()
        o = max(seri)
        q = Peramal(seri, o).kuantil("naif", 1)
        self.assertIsNotNone(q)
        self.assertAlmostEqual(math.log1p(q[0.5]), math.log1p(seri[o]), delta=0.2)

    def test_data_tidak_cukup_mengembalikan_none(self):
        pendek = {T.senin(2026, w): 10.0 for w in range(1, 12)}
        self.assertIsNone(Peramal(pendek, max(pendek)).kuantil("ses", 1))

    def test_model_musiman_menang_pada_deret_yang_jelas_musiman(self):
        hasil = backtest(seri_musiman())
        self.assertLess(hasil["ses_musiman"]["wis_relatif"], 1.0)
        self.assertTrue(putusan(hasil["ses_musiman"], "ses_musiman")[0])

    def test_pembanding_tidak_pernah_lolos_dan_data_kurang_ditolak(self):
        hasil = backtest(seri_musiman())
        self.assertFalse(putusan(hasil["naif"], "naif")[0])
        lolos, alasan = putusan({"n": 5}, "ses")
        self.assertFalse(lolos)
        self.assertIn("tidak cukup", alasan)


class RegresiHarmonikTest(SimpleTestCase):
    def test_eliminasi_gauss(self):
        from .prakiraan.model import _selesaikan
        x = _selesaikan([[2.0, 1.0], [1.0, 3.0]], [5.0, 10.0])
        self.assertAlmostEqual(x[0], 1.0)
        self.assertAlmostEqual(x[1], 3.0)

    def test_menangkap_pola_tahunan_dengan_akurat(self):
        seri = seri_musiman(n_minggu=10 * 52, skala=(1.0,))
        o = sorted(seri)[-60]
        q = Peramal(seri, o).kuantil("reg_harmonik", 2)
        benar = seri[o + 14]
        self.assertIsNotNone(q)
        self.assertLess(abs(q[0.5] - benar) / benar, 0.12)

    def test_masa_pandemi_tidak_dipakai_mencocokkan(self):
        seri = seri_musiman()                                           # 2016 sampai 2023
        asal = T.senin(2020, 52)                                        # jendela latih mencakup sebagian masa pandemi, titik latih masih cukup
        awal = date.fromisoformat("2020-03-02").toordinal()
        a = Peramal(seri, asal).titik("reg_harmonik", asal, 2)
        self.assertIsNotNone(a)
        ubah = {k: (v * 20 if awal <= k <= asal - 7 else v) for k, v in seri.items()}   # amatan pandemi sebelum asal diubah drastis
        self.assertAlmostEqual(a, Peramal(ubah, asal).titik("reg_harmonik", asal, 2), places=9)

    def test_titik_kurang_mengembalikan_none(self):
        pendek = {T.senin(2025, w): 50.0 + w for w in range(1, 50)}
        self.assertIsNone(Peramal(pendek, max(pendek)).titik("reg_harmonik", max(pendek), 1))


class ProtokolTest(SimpleTestCase):
    def test_setiap_metode_punya_rujukan_yang_terdaftar(self):
        for m in M.METODE:
            self.assertTrue(m["rujukan"], m["kode"])
            for k in m["rujukan"]:
                self.assertIn(k, R.RUJUKAN)
            self.assertIn(m["peran"], ("pembanding", "kandidat"))
        self.assertTrue(M.kandidat())

    def test_rujukan_terverifikasi_wajib_punya_doi_dan_tanggal(self):
        for k, r in R.RUJUKAN.items():
            if r["terverifikasi"] is not None:
                self.assertTrue(r["doi"], k)          # bila diklaim terverifikasi, DOI/URL wajib ada
                date.fromisoformat(r["terverifikasi"])
            else:
                self.assertEqual(r["doi"], "", k)

    def test_riwayat_protokol_memuat_versi_berjalan(self):
        self.assertEqual(M.RIWAYAT_PROTOKOL[-1][0], M.VERSI_PROTOKOL)


class PenyimpananTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        pastikan_sumber()
        u = User.objects.create_user("pk", password="x-Uji-12345")
        u.groups.add(Group.objects.get_or_create(name=VIEWER)[0])
        cls.user = u
        seri = seri_musiman()
        for o, v in seri.items():
            t, m, _ = date.fromordinal(o).isocalendar()
            SeriKonteks.objects.get_or_create(sumber_id="who_fluid", tingkat="nasional", kode="IDN", nama="Indonesia",
                                              indikator="sari_kasus", tahun=t, minggu=m, defaults={"nilai": v})

    def test_uji_menyimpan_dan_prakiraan_hanya_untuk_model_lolos(self):
        n, lolos = D.jalankan("nasional_sari", simpan=True, cetak=lambda *_: None)
        self.assertEqual(n, len(M.METODE))
        self.assertEqual(UjiPrakiraan.objects.filter(sasaran="nasional_sari").count(), len(M.METODE))
        modelp = set(Prakiraan.objects.values_list("model", flat=True))
        modell = set(UjiPrakiraan.objects.filter(lolos=True).values_list("model", flat=True))
        self.assertEqual(modelp, modell)                          # tidak ada prakiraan dari model yang tidak lolos
        self.assertTrue(modelp)
        self.assertFalse(modelp & {m["kode"] for m in M.METODE if m["peran"] == "pembanding"})
        p = Prakiraan.objects.first()
        self.assertLessEqual(p.bawah80, p.median)
        self.assertLessEqual(p.median, p.atas80)
        self.assertEqual(p.versi_protokol, M.VERSI_PROTOKOL)

    def test_dijalankan_ulang_tidak_menggandakan(self):
        D.jalankan("nasional_sari", simpan=True, cetak=lambda *_: None)
        n1 = (UjiPrakiraan.objects.count(), Prakiraan.objects.count())
        D.jalankan("nasional_sari", simpan=True, cetak=lambda *_: None)
        self.assertEqual(n1, (UjiPrakiraan.objects.count(), Prakiraan.objects.count()))

    def test_halaman_metode_memuat_prakiraan_dan_status_rujukan(self):
        D.jalankan("nasional_sari", simpan=True, cetak=lambda *_: None)
        self.client.force_login(self.user)
        r = self.client.get("/prakiraan/")
        self.assertContains(r, 'id="isi-prakiraan"')
        self.assertContains(r, "tidak memengaruhi sektor bersinyal")
        self.assertContains(r, "Metadata terverifikasi")
        self.assertContains(r, "doi.org/10.1198/016214506000001437")
        self.assertContains(r, "ses_musiman")


class TampilGrafikTest(PenyimpananTest):
    """Prakiraan SARI nasional tampil di grafik konteks hanya bila model lolos dan prakiraannya tidak basi."""

    def _siap(self):
        D.jalankan("nasional_sari", simpan=True, cetak=lambda *_: None)

    def test_panel_memuat_prakiraan_dari_model_lolos(self):
        from . import konteks as K
        self._siap()
        f = K.panel_nasional()["prakiraan"]
        self.assertIsNotNone(f)
        self.assertEqual(len(f["x"]), len(M.HORIZON))
        self.assertEqual(f["target"], "SARI")
        self.assertEqual([x["target"] for x in K.panel_nasional()["prakiraan_list"]], ["SARI"])
        self.assertTrue(all(b <= m <= a for b, m, a in zip(f["b80"], f["median"], f["a80"])))
        self.assertTrue(UjiPrakiraan.objects.filter(sasaran="nasional_sari", model=f["model"], lolos=True).exists())

    def test_prakiraan_basi_disembunyikan(self):
        from . import konteks as K
        self._siap()
        terakhir = Prakiraan.objects.order_by("-batas_tahun", "-batas_minggu").first()
        o = T.senin(terakhir.batas_tahun, terakhir.batas_minggu) + 7
        t, m = T.minggu_dari_ordinal(o)
        SeriKonteks.objects.create(sumber_id="who_fluid", tingkat="nasional", kode="IDN", nama="Indonesia", indikator="sari_kasus",
                                   tahun=t, minggu=m, nilai=100.0)
        self.assertIsNone(K.panel_nasional()["prakiraan"])         # data maju satu minggu; prakiraan lama tidak ditampilkan

    def test_tanpa_model_lolos_tidak_ada_prakiraan(self):
        from . import konteks as K
        self._siap()
        UjiPrakiraan.objects.update(lolos=False)
        self.assertIsNone(K.panel_nasional()["prakiraan"])

    def test_prakiraan_hanya_digambar_di_halaman_prakiraan(self):
        self._siap()
        self.client.force_login(self.user)
        peta = self.client.get("/")
        self.assertContains(peta, "SinyalCharts.national('grafik-nasional',P,undefined,false)")
        self.assertNotContains(peta, "Garis putus-putus dan pita")
        self.assertContains(peta, "Lihat prakiraan pada halaman Prakiraan")
        prakiraan = self.client.get("/prakiraan/")
        self.assertContains(prakiraan, "SinyalCharts.national('grafik-prakiraan',P)")
        self.assertContains(prakiraan, "Eksperimental")


class HorizonPanjangTest(SimpleTestCase):
    def _r(self, **per):
        dasar = {h: {"n": 40, "wis": 10.0, "wis_relatif": 1.2, "cakupan80": 0.8} for h in (1, 2, 3, 4, 8, 12, 26)}
        for h, v in per.items():
            dasar[int(h[1:])].update(v)
        return {"n": 300, "cakupan80": 0.8, "pembanding_terberat": "musiman_naif", "per_horizon": dasar}

    def test_horizon_panjang_dinilai_sendiri_dengan_margin_ketat(self):
        from .prakiraan.evaluasi import horizon_lolos, putusan
        r = self._r(h12={"wis_relatif": 0.90}, h26={"wis_relatif": 0.97}, h8={"wis_relatif": 0.8, "n": 10})
        self.assertEqual(horizon_lolos(r, "reg_harmonik"), [12])         # 26: rel 0,97 belum cukup ketat; 8: pasangan uji kurang dari 15
        lolos, alasan = putusan(r, "reg_harmonik")
        self.assertTrue(lolos)
        self.assertIn("12", alasan)

    def test_kelompok_pendek_lolos_bersama_dan_pembanding_tidak_pernah(self):
        from .prakiraan.evaluasi import horizon_lolos
        pendek = self._r(h1={"wis_relatif": 0.9}, h4={"wis_relatif": 0.9})
        self.assertEqual(horizon_lolos(pendek, "ses"), [1, 2, 3, 4])
        self.assertEqual(horizon_lolos(pendek, "naif"), [])

    def test_cakupan_horizon_panjang_di_luar_rentang_menggagalkan(self):
        from .prakiraan.evaluasi import horizon_lolos
        self.assertEqual(horizon_lolos(self._r(h26={"wis_relatif": 0.8, "cakupan80": 0.4}), "reg_harmonik"), [])

    def test_protokol_mencatat_perubahan_horizon(self):
        self.assertEqual(M.RIWAYAT_PROTOKOL[-1][0], M.VERSI_PROTOKOL)
        self.assertEqual(M.HORIZON_PENDEK + M.HORIZON_PANJANG, M.HORIZON)
        self.assertLess(M.SYARAT["wis_relatif_maks_panjang"], M.SYARAT["wis_relatif_maks"])
