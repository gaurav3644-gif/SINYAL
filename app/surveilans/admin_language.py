"""English display labels for SINYAL models."""
from django.utils import translation
from django.utils.functional import lazy


# Resolve once per display in the active language, never change labels per request.
def _label(original, english):
    return english if translation.get_language() == "en" else original


label = lazy(_label, str)

MODELS = {
    "Wilayah": ("region", "regions"),
    "SumberData": ("data source", "data sources"),
    "DataManusia": ("human health record", "human health data"),
    "DataHewan": ("animal health record", "animal health data"),
    "DataLingkungan": ("environmental record", "environmental data"),
    "Unggahan": ("upload", "uploads"),
    "Sinyal": ("signal", "signals"),
    "AuditLog": ("audit log", "audit logs"),
    "PemetaanFormat": ("format mapping", "format mappings"),
    "AliasWilayah": ("region alias", "region aliases"),
    "BerkasAsli": ("original file", "original files"),
    "TarikanData": ("public data import", "public data imports"),
    "ArsipSumber": ("source archive", "source archives"),
    "SeriKonteks": ("context series", "national and provincial context series"),
    "KejadianHewanBulanan": ("monthly animal event", "monthly animal events"),
    "PeriodeLaporan": ("reporting period", "reporting periods"),
    "ProfilKoordinasi": ("coordination profile", "coordination profiles"),
    "Notifikasi": ("notification", "cross-sector notifications"),
}

FIELDS = {
    "kode": "Code", "nama": "Name", "jenis": "Type", "provinsi": "Province",
    "geojson": "Simplified geometry (GeoJSON)", "titik_lon": "Representative longitude",
    "titik_lat": "Representative latitude", "tetangga": "Neighboring regions",
    "lapisan": "Sector", "pemilik": "Owning institution", "status_izin": "Data usage rights",
    "catatan_izin": "Permission notes", "wilayah": "Region", "tahun": "Year", "minggu": "Week",
    "sumber": "Source", "unggahan": "Upload", "is_sintetis": "Synthetic data",
    "diperbarui": "Updated", "jumlah_ili": "ILI cases", "jumlah_sari": "SARI cases",
    "spesimen_diperiksa": "Specimens tested", "influenza_positif": "Influenza positives",
    "spesies": "Species", "penyakit": "Disease", "jumlah_sakit": "Sick animals",
    "jumlah_mati_mendadak": "Sudden deaths", "sampel_diperiksa": "Samples tested",
    "lab_positif": "Positive zoonosis test", "curah_hujan_mm": "Weekly rainfall (mm)",
    "suhu_rata_c": "Mean temperature (°C)", "kelembapan_rh": "Mean relative humidity (%)",
    "hari_data": "Days with data this week", "nama_file": "File name", "sha256": "SHA-256",
    "pengunggah": "Uploaded by", "waktu": "Time", "jumlah_lolos": "Accepted rows",
    "jumlah_peringatan": "Warnings", "jumlah_ditolak": "Rejected rows", "laporan": "Report",
    "berkas_asli": "Original file", "jejak_impor": "Import history", "waktu_tarik": "Withdrawal time",
    "catatan": "Notes", "hasil_verifikasi": "Verification result",
    "upaya": "Actions taken and investigation results", "rencana_tindak_lanjut": "Follow-up plan",
    "waktu_verifikasi": "Verification time", "diperbarui_oleh": "Updated by", "pengguna": "User",
    "aksi": "Action", "objek": "Object", "alamat_ip": "IP address", "sidik": "Fingerprint",
    "kolom": "Columns", "pemetaan": "Mapping", "opsi": "Options", "dibuat_oleh": "Created by",
    "dibuat": "Created", "jumlah_pakai": "Times used", "nama_asli": "Original name",
    "berkas": "File", "ukuran": "Size", "sumber_pilihan": "Selected source",
    "tahun_default": "Default year", "pemetaan_format": "Format mapping", "konektor": "Connector",
    "mulai": "Started", "selesai": "Finished", "pemicu": "Triggered by", "sejak": "Since",
    "baris": "Rows saved", "unduhan": "Files downloaded", "dari_cache": "Cached files",
    "data_awal": "First data date", "data_akhir": "Last data date", "galat": "Error",
    "url": "URL", "tipe": "Type", "diambil": "Retrieved", "tarikan": "Import",
    "tingkat": "Level", "indikator": "Indicator", "nilai": "Value", "bulan": "Month",
    "kejadian": "Events", "kasus": "Cases", "desa": "Village",
    "bersama": "Source row covers multiple districts or cities with a shared total",
    "teks_asli": "Province and district or city as written in the source",
    "jumlah_baris": "Row count", "tidak_cocok": "Unmatched", "ringkasan": "Summary",
    "domain": "Sector", "provinsi_kode": "Province codes (two digits, comma-separated)",
    "sinyal": "Signal", "dari_domain": "From sector", "ke_domain": "To sector",
    "otomatis": "Generated automatically during signal calculation", "pesan": "Message",
    "tanggapan": "Response", "ditanggapi_oleh": "Responded by",
    "waktu_tanggapan": "Response time", "tenggat": "Response deadline",
}

CHOICES = {
    "manusia": "Human health", "hewan": "Animal health", "lingkungan": "Environment",
    "belum_jelas": "Unclear", "lisensi_terbuka": "Open license", "izin_tertulis": "Written permission",
    "perjanjian_diperlukan": "Agreement required", "unggas": "Poultry", "babi": "Pigs",
    "satwa_liar": "Wildlife", "lainnya": "Other", "divalidasi": "Validated (awaiting import)",
    "diimpor": "Imported", "dibatalkan": "Canceled", "ditarik": "Withdrawn",
    "publik": "Public data", "sintetis": "Synthetic", "gabungan": "Combined",
    "baru": "New", "ditinjau": "Reviewed", "diteruskan": "Forwarded", "diabaikan": "Ignored",
    "belum": "Unverified", "benar": "Confirmed (event or case found)",
    "tidak_benar": "Invalid data or false alarm", "pratinjau": "Mapping preview",
    "dikonfirmasi": "Confirmed", "berjalan": "In progress", "berhasil": "Successful",
    "sebagian": "Partially successful", "gagal": "Failed", "nasional": "National",
    "provinsi": "Provincial", "kabupaten": "District or city", "dibaca": "Read",
    "ditanggapi": "Responded", "selesai": "Completed",
}


def install_labels(models):
    """Use lazy metadata so Django forms, filters and list views share the same labels."""
    app = models.Wilayah._meta.app_config
    app.verbose_name = label(app.verbose_name, "One Health Surveillance")
    for name, (singular, plural) in MODELS.items():
        opts = getattr(models, name)._meta
        opts.verbose_name = label(opts.verbose_name, singular)
        opts.verbose_name_plural = label(opts.verbose_name_plural, plural)
        for field in (*opts.fields, *opts.many_to_many):
            if field.name in FIELDS:
                field.verbose_name = label(field.verbose_name, FIELDS[field.name])
            if field.choices:
                field.choices = [(key, label(text, CHOICES.get(key, text))) for key, text in field.choices]
    profile = models.ProfilKoordinasi._meta
    for name, text in {
        "wilayah": "Leave both regions and provinces blank to include all districts and cities.",
        "provinsi_kode": "Includes every district and city in the listed provinces. Example: 32 or 14,64.",
    }.items():
        field = profile.get_field(name)
        field.help_text = label(field.help_text, text)
