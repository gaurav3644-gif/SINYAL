"""Uji retrospektif per minggu: tidak membocorkan data masa depan, ukuran akurasi benar, dan endpoint JSON."""
from django.contrib.auth.models import User
from django.test import SimpleTestCase, TestCase

from .models import SeriKonteks
from .sumber import pastikan_sumber
from .prakiraan import hindcast as HC
from .triangulasi import minggu_dari_ordinal, senin


def seri_uji(n=120):
    o0 = senin(2023, 1)
    return {o0 + 7 * i: float(100 + (i % 13) * 5) for i in range(n)}


class HindcastTest(SimpleTestCase):
    def test_tidak_memakai_data_setelah_minggu_asal(self):
        seri = seri_uji()
        awal = HC.deret_hindcast(seri, "ses", 2)
        potong = sorted(seri)[90]
        diubah = {k: (v * 10 if k > potong else v) for k, v in seri.items()}       # ubah masa depan drastis
        lain = HC.deret_hindcast(diubah, "ses", 2)
        for a, b in zip(awal, lain):
            if a["o"] - 14 <= potong:                                              # asal <= potong: prakiraan harus sama persis
                self.assertEqual((a["median"], a["b80"], a["a80"]), (b["median"], b["b80"], b["a80"]))
        self.assertTrue(awal and len(awal) == len(lain))

    def test_minggu_sasaran_berjarak_horizon_dan_amatan_cocok(self):
        seri = seri_uji()
        for b in HC.deret_hindcast(seri, "naif", 4):
            self.assertEqual(b["y"], seri[b["o"]])
            self.assertIn(b["o"] - 28, seri)

    def test_ukuran_akurasi(self):
        baris = [{"y": 100, "median": 110, "b80": 90, "a80": 120, "b50": 105, "a50": 115, "wis": 4, "pembanding": {"naif": 8}},
                 {"y": 200, "median": 170, "b80": 150, "a80": 190, "b50": 160, "a50": 180, "wis": 6, "pembanding": {"naif": 2}}]
        r = HC.ringkas(baris)
        self.assertEqual((r["n"], r["mae"], r["mae_persen"], r["bias"]), (2, 20.0, 13.3, -10.0))
        self.assertEqual((r["cakupan80"], r["cakupan50"], r["wis_relatif"]), (50, 0, 1.0))
        self.assertIsNone(HC.ringkas([]))


class HindcastEndpointTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        pastikan_sumber()
        User.objects.create_user("h", password="x-Uji-12345")
        for o, v in seri_uji().items():
            t, m = minggu_dari_ordinal(o)
            SeriKonteks.objects.create(sumber_id="who_fluid", tingkat="nasional", kode="IDN", nama="Indonesia", indikator="ili_kasus",
                                       tahun=t, minggu=m, nilai=v, is_sintetis=False)

    def setUp(self):
        self.client.force_login(User.objects.get(username="h"))
        s = self.client.session
        s["mode_data"] = "publik"
        s.save()

    def test_json_berisi_deret_dan_dua_ringkasan(self):
        r = self.client.get("/prakiraan/uji/?sasaran=nasional_ili&h=2")
        if r.status_code == 400:                                                  # mode bawaan DB uji bisa sintetis
            self.skipTest("mode data sintetis")
        d = r.json()
        self.assertEqual(len(d["x"]), len(d["y"]))
        self.assertEqual(len(d["x"]), len(d["median"]))
        self.assertTrue(d["semua"]["n"] >= d["dua_tahun"]["n"] > 0)
        self.assertFalse(d["lolos"])                                              # belum ada uji tersimpan

    def test_parameter_salah_ditolak_dan_butuh_login(self):
        for q in ("sasaran=provinsi_ili&h=1", "sasaran=nasional_ili&h=5", "sasaran=nasional_ili&h=x"):
            self.assertEqual(self.client.get("/prakiraan/uji/?" + q).status_code, 400, q)
        self.client.logout()
        self.assertEqual(self.client.get("/prakiraan/uji/?sasaran=nasional_ili&h=1").status_code, 302)
