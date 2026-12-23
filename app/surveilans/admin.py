from django.contrib import admin

from . import models
from .admin_language import install_labels

install_labels(models)


@admin.register(models.Wilayah)
class WilayahAdmin(admin.ModelAdmin):
    list_display = ["kode", "nama", "jenis", "provinsi"]
    exclude = ["geojson"]


@admin.register(models.SumberData)
class SumberAdmin(admin.ModelAdmin):
    list_display = ["kode", "nama", "lapisan", "pemilik"]


for m in (models.DataManusia, models.DataHewan, models.DataLingkungan):
    admin.site.register(m, list_display=["wilayah", "tahun", "minggu", "sumber", "is_sintetis"],
                        list_filter=["sumber", "tahun", "is_sintetis"])


@admin.register(models.Unggahan)
class UnggahanAdmin(admin.ModelAdmin):
    list_display = ["id", "sumber", "nama_file", "pengunggah", "waktu", "status",
                    "jumlah_lolos", "jumlah_peringatan", "jumlah_ditolak"]
    exclude = ["laporan"]


@admin.register(models.Sinyal)
class SinyalAdmin(admin.ModelAdmin):
    list_display = ["wilayah", "tahun", "minggu", "status", "diperbarui_oleh", "diperbarui"]
    list_filter = ["status", "tahun"]


@admin.register(models.AuditLog)
class AuditAdmin(admin.ModelAdmin):
    list_display = ["waktu", "pengguna", "aksi", "objek", "alamat_ip"]
    list_filter = ["aksi"]

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def has_add_permission(self, request):
        return False


@admin.register(models.PemetaanFormat)
class PemetaanFormatAdmin(admin.ModelAdmin):
    list_display = ["sidik", "sumber", "jumlah_pakai", "dibuat_oleh", "diperbarui"]


@admin.register(models.AliasWilayah)
class AliasWilayahAdmin(admin.ModelAdmin):
    list_display = ["nama_asli", "alias", "kode", "dibuat_oleh", "dibuat"]
    search_fields = ["nama_asli", "alias", "kode"]


@admin.register(models.BerkasAsli)
class BerkasAsliAdmin(admin.ModelAdmin):
    list_display = ["id", "nama_file", "pengunggah", "waktu", "status", "sha256"]
    exclude = ["opsi"]


# --- Data publik (konektor) — hanya baca dari admin: diisi oleh konektor, jejak audit tidak diubah manual ---
class _HanyaBaca(admin.ModelAdmin):
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(models.TarikanData)
class TarikanDataAdmin(_HanyaBaca):
    list_display = ["id", "konektor", "status", "pemicu", "mulai", "selesai", "baris", "unduhan", "dari_cache", "data_awal"]
    list_filter = ["konektor", "status"]


@admin.register(models.ArsipSumber)
class ArsipSumberAdmin(_HanyaBaca):
    list_display = ["konektor", "url", "sha256", "ukuran", "diambil"]
    list_filter = ["konektor"]
    search_fields = ["url", "sha256"]


@admin.register(models.SeriKonteks)
class SeriKonteksAdmin(_HanyaBaca):
    list_display = ["sumber", "tingkat", "kode", "indikator", "tahun", "minggu", "nilai", "is_sintetis"]
    list_filter = ["sumber", "tingkat", "indikator", "is_sintetis"]


@admin.register(models.KejadianHewanBulanan)
class KejadianHewanBulananAdmin(_HanyaBaca):
    list_display = ["wilayah", "tahun", "bulan", "penyakit", "kejadian", "kasus", "bersama", "is_sintetis"]
    list_filter = ["penyakit", "tahun", "is_sintetis"]
    search_fields = ["wilayah__nama", "teks_asli"]


@admin.register(models.PeriodeLaporan)
class PeriodeLaporanAdmin(_HanyaBaca):
    list_display = ["sumber", "penyakit", "tahun", "bulan", "minggu", "jumlah_baris"]
    list_filter = ["sumber", "penyakit"]


@admin.register(models.ProfilKoordinasi)
class ProfilKoordinasiAdmin(admin.ModelAdmin):
    list_display = ["pengguna", "domain"]
    list_filter = ["domain"]
    filter_horizontal = ["wilayah"]


@admin.register(models.Notifikasi)
class NotifikasiAdmin(admin.ModelAdmin):
    list_display = ["dibuat", "wilayah", "dari_domain", "ke_domain", "status", "dibuat_oleh"]
    list_filter = ["dari_domain", "ke_domain", "status"]
