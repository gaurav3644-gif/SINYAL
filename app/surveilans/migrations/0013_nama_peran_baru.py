"""Ganti nama grup peran ke nama yang lazim: Analis, Pembaca, Petugas input. Anggota dan izin tidak berubah.

Bila grup bernama baru sudah ada (mis. dibuat lebih dulu oleh perintah demo), anggotanya digabung lalu grup lama dihapus.
"""
from django.db import migrations

PETA = {"Admin/Analis": "Analis", "Viewer lintas sektor": "Pembaca", "Input data": "Petugas input"}


def _ganti(apps, peta):
    Group = apps.get_model("auth", "Group")
    for lama, baru in peta.items():
        g_lama = Group.objects.filter(name=lama).first()
        if g_lama is None:
            continue
        g_baru = Group.objects.filter(name=baru).first()
        if g_baru is None:
            g_lama.name = baru
            g_lama.save(update_fields=["name"])
        else:
            for u in g_lama.user_set.all():
                u.groups.add(g_baru)
            g_lama.delete()


def maju(apps, schema_editor):
    _ganti(apps, PETA)


def mundur(apps, schema_editor):
    _ganti(apps, {baru: lama for lama, baru in PETA.items()})


class Migration(migrations.Migration):
    dependencies = [("surveilans", "0012_prakiraan_pembanding"), ("auth", "0001_initial")]
    operations = [migrations.RunPython(maju, mundur)]
