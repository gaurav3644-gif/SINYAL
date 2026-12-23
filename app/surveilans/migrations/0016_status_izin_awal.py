"""Status izin awal per sumber: hanya yang lisensinya jelas-jelas terbuka ditandai; sisanya 'belum jelas' sampai dikonfirmasi pemiliknya."""
from django.db import migrations

TERBUKA = {"worldpop_ppp": "CC BY 4.0", "open_meteo_era5": "CC BY 4.0", "open_meteo_cams": "CC BY 4.0", "nasa_power": "data NASA terbuka",
           "chirps_v3": "data terbuka UCSB CHC", "firms_viirs": "data terbuka NASA FIRMS (wajib pengakuan)"}
PERJANJIAN = {"dhis2_manusia", "dhis2_hewan", "dhis2_lingkungan"}


def isi(apps, schema_editor):
    S = apps.get_model("surveilans", "SumberData")
    for k, c in TERBUKA.items():
        S.objects.filter(kode=k, status_izin="belum_jelas").update(status_izin="lisensi_terbuka", catatan_izin=c)
    S.objects.filter(kode__in=PERJANJIAN, status_izin="belum_jelas").update(status_izin="perjanjian_diperlukan",
                                                                           catatan_izin="data milik pengelola instansi DHIS2")
    S.objects.filter(kode__in=("sentinel_pkm", "sentinel_rs"), status_izin="belum_jelas").update(
        catatan_izin="halaman sumber tidak mencantumkan syarat pakai; mohon izin tertulis pengelola")


class Migration(migrations.Migration):
    dependencies = [("surveilans", "0015_status_izin_sumber")]
    operations = [migrations.RunPython(isi, migrations.RunPython.noop)]
