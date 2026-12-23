"""Gambar banner: memakai berkas khusus bila ada, selain itu pengganti dari halaman yang mirip."""
from unittest import mock

from django.test import SimpleTestCase

from .templatetags import aset


class GambarHeaderTest(SimpleTestCase):
    def test_pengganti_dipakai_bila_berkas_khusus_belum_ada(self):
        ada = lambda jalur: jalur.endswith("koordinasi-lintas-sektor.webp")          # noqa: E731
        with mock.patch.object(aset.finders, "find", side_effect=ada):
            self.assertTrue(aset.gambar_header("tinjauan").endswith("koordinasi-lintas-sektor.webp"))

    def test_berkas_khusus_didahulukan_bila_sudah_ada(self):
        with mock.patch.object(aset.finders, "find", return_value="/x"):
            self.assertTrue(aset.gambar_header("tinjauan").endswith("tinjauan-mingguan.webp"))
            self.assertTrue(aset.gambar_header("akses").endswith("hak-akses.webp"))

    def test_halaman_tanpa_pemetaan_atau_tanpa_berkas_tidak_menghasilkan_gambar(self):
        self.assertEqual(aset.gambar_header("tidak-ada"), "")
        with mock.patch.object(aset.finders, "find", return_value=None):
            self.assertEqual(aset.gambar_header("tinjauan"), "")

    def test_semua_halaman_punya_setidaknya_satu_gambar_pengganti_yang_ada_di_disk(self):
        for aktif, daftar in aset.GAMBAR_HEADER.items():
            self.assertTrue(aset.gambar_header(aktif), aktif)
