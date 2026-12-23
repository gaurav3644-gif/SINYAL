"""Daftar aturan bersumber: setiap aturan punya status dan sumber; kodenya tampil di Metode dan di alasan sinyal."""
from django.contrib.auth.models import Group, User
from django.test import SimpleTestCase, TestCase, override_settings

from . import aturan as A
from . import triangulasi as T
from .peran import VIEWER


class DaftarAturanTest(TestCase):
    def test_setiap_aturan_punya_status_dan_sumber(self):
        kode = set()
        for a in A.aturan_terpakai(T):
            self.assertIn(a["status"], A.LABEL_STATUS, a["kode"])
            self.assertTrue(a["sumber"].strip() and a["definisi"].strip() and a["catatan"].strip(), a["kode"])
            self.assertNotIn(a["kode"], kode)
            kode.add(a["kode"])
        for r in A.rujukan_belum():
            self.assertTrue(r["sumber"].strip() and r["alasan"].strip(), r["kode"])
            self.assertEqual(r["status"], A.RESMI)

    def test_aturan_resmi_menyebut_dokumen_dan_rancangan_tidak_mengaku_resmi(self):
        for a in A.ATURAN:
            if a["status"] in (A.RESMI, A.ADAPTASI):
                self.assertTrue(any(k in a["sumber"] for k in ("Pedoman", "Permenkes", "Terrestrial")), a["kode"])
            else:
                self.assertNotIn("dikutip", a["sumber"].lower())

    def test_parameter_di_definisi_sama_dengan_perhitungan(self):
        m1 = next(a for a in A.aturan_terpakai(T) if a["kode"] == "M1")
        self.assertIn(f"{T.MIN_KASUS} kasus", m1["definisi"])
        self.assertIn(f"{T.Z_MANUSIA:g} SD", m1["definisi"])

    def test_kode_pada_alasan_ada_di_daftar(self):
        seri = {T.senin(2026, w): 10 for w in range(20, 30)}
        seri[T.senin(2026, 30)] = 40
        hsl = T.sinyal_manusia(seri, T.senin(2026, 30))
        self.assertTrue(hsl["aktif"])
        kode = "M1" if "historis" in hsl["metode"] else "M2"
        self.assertIn(kode, A.kode_terpakai())

    def test_halaman_metode_memuat_tabel_dan_rujukan(self):
        u = User.objects.create_user("ar", password="x-Uji-12345")
        u.groups.add(Group.objects.get_or_create(name=VIEWER)[0])
        self.client.force_login(u)
        r = self.client.get("/tentang/")
        for a in A.ATURAN:
            self.assertContains(r, f'id="aturan-{a["kode"]}"')
        self.assertContains(r, "Rancangan SINYAL")
        self.assertContains(r, "Pedoman SKDR Penyakit Potensial KLB")
        self.assertContains(r, 'id="aturan-R3"')


def seri(**per_minggu):
    return {T.senin(2026, int(k[1:])): v for k, v in per_minggu.items()}


class PemicuSkdrTest(SimpleTestCase):
    o = T.senin(2026, 30)

    def test_m3_sari_naik_dua_kali(self):
        h = T.sinyal_manusia(seri(m29=8, m30=16), self.o, indikator="jumlah_sari")
        self.assertIn("M3", [k for k, _ in h["pemicu"]])
        self.assertTrue(h["aktif"])

    def test_m3_hanya_sari_bukan_ili(self):
        h = T.sinyal_manusia(seri(m29=8, m30=16), self.o, indikator="jumlah_ili")
        self.assertNotIn("M3", [k for k, _ in h["pemicu"]])

    def test_m3_tidak_aktif_bila_minggu_lalu_kosong_atau_nol_atau_kasus_kecil(self):
        self.assertFalse(T.sinyal_manusia(seri(m30=16), self.o, indikator="jumlah_sari")["aktif"])           # minggu lalu tidak terlapor
        self.assertFalse(T.sinyal_manusia(seri(m29=0, m30=16), self.o, indikator="jumlah_sari")["aktif"])     # minggu lalu nol
        self.assertFalse(T.sinyal_manusia(seri(m29=2, m30=4), self.o, indikator="jumlah_sari")["aktif"])      # di bawah MIN_KASUS

    def test_m4_tiga_minggu_berturut_turut(self):
        h = T.sinyal_manusia(seri(m27=6, m28=7, m29=8, m30=9), self.o, indikator="jumlah_ili")
        self.assertEqual([k for k, _ in h["pemicu"]], ["M4"])
        self.assertFalse(T.sinyal_manusia(seri(m27=6, m28=7, m29=7, m30=9), self.o, indikator="jumlah_ili")["aktif"])   # tidak naik terus
        self.assertFalse(T.sinyal_manusia(seri(m28=7, m29=8, m30=9), self.o, indikator="jumlah_ili")["aktif"])          # minggu tidak lengkap

    @override_settings(ATURAN_TAMBAHAN_SKDR=False)
    def test_dapat_dimatikan(self):
        self.assertFalse(T.sinyal_manusia(seri(m29=8, m30=16), self.o, indikator="jumlah_sari")["aktif"])


class RujukanHewanLingkunganTest(SimpleTestCase):
    def test_aturan_hewan_bersumber_woah_dan_yang_tanpa_rujukan_hanya_statistik(self):
        a = {x["kode"]: x for x in A.ATURAN}
        for k in ("H2", "H3"):
            self.assertEqual(a[k]["jenis"], "indikasi_klb", k)
            self.assertIn("Terrestrial", a[k]["sumber"])
            self.assertIn("10.4.1", a[k]["sumber"])
        self.assertEqual(a["H1"]["jenis"], "statistik")            # kematian mendadak: tidak ada ambang rujukan
        self.assertNotIn("Terrestrial", a["H1"]["sumber"].split("Tidak ada ambang")[0])

    def test_lingkungan_tidak_pernah_disebut_alert(self):
        self.assertEqual({x["jenis"] for x in A.ATURAN if x["sektor"] == "lingkungan"}, {"penyerta"})

    def test_kesenjangan_rujukan_tercatat_per_sektor(self):
        self.assertEqual([k["sektor"] for k in A.KESENJANGAN], ["Manusia", "Hewan", "Lingkungan"])
        for k in A.KESENJANGAN:
            self.assertTrue(k["dokumen"].strip())
