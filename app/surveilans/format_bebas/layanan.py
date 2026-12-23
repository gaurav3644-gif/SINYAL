"""Layanan unggahan format bebas: simpan file asli, analisis + sidik jari, konfirmasi -> validasi."""
import hashlib

from django.core.files.base import ContentFile
from django.db import transaction

from ..audit import catat
from ..models import AliasWilayah, BerkasAsli, PemetaanFormat
from ..validasi import buat_unggahan
from .harmonisasi import analisis, ke_csv
from .pembaca import baca_berkas
from .wilayah import norm_alias


def simpan_berkas(nama, isi: bytes, pengguna=None, sumber="otomatis", tahun_default=None, is_sintetis=False):
    sha = hashlib.sha256(isi).hexdigest()
    b = BerkasAsli(nama_file=nama[:255], sha256=sha, ukuran=len(isi), pengunggah=pengguna,
                   sumber_pilihan=sumber or "otomatis", tahun_default=tahun_default, is_sintetis=is_sintetis)
    ext = nama.rsplit(".", 1)[-1].lower() if "." in nama else "bin"
    b.berkas.save(f"{sha[:16]}.{ext}", ContentFile(isi), save=False)  # nama di disk = hash, bukan nama asli
    b.save()
    return b


def muat_alias():
    return dict(AliasWilayah.objects.values_list("alias", "kode"))


def baca_tabel(berkas: BerkasAsli):
    with berkas.berkas.open("rb") as f:
        isi = f.read()
    return baca_berkas(berkas.nama_file, isi)


def jalankan(berkas: BerkasAsli, tabel=None):
    """Analisis dengan opsi berkas; terapkan pemetaan tersimpan bila sidik jari dikenal
    dan analis belum mengoreksi pemetaan secara manual."""
    tabel = tabel or baca_tabel(berkas)
    alias = muat_alias()
    opsi = berkas.opsi or {}
    hasil = analisis(tabel, opsi, berkas.sumber_pilihan, alias, berkas.tahun_default)
    pf = PemetaanFormat.objects.filter(sidik=hasil["sidik"]).first()
    if pf and not opsi.get("pemetaan"):
        tersimpan = {"pemetaan": pf.pemetaan, "opsi": pf.opsi}
        opsi2 = dict(opsi)
        for k in ("format", "n_header"):
            if pf.opsi.get(k) and not opsi2.get(k):
                opsi2[k] = pf.opsi[k]
        sumber = berkas.sumber_pilihan if berkas.sumber_pilihan != "otomatis" else pf.sumber_id
        hasil = analisis(tabel, opsi2, sumber, alias, berkas.tahun_default, pemetaan_tersimpan=tersimpan)
    hasil["pemetaan_format"] = pf
    if berkas.sidik != hasil["sidik"] or berkas.pemetaan_format_id != (pf.pk if pf else None):
        berkas.sidik = hasil["sidik"]
        berkas.pemetaan_format = pf
        berkas.save(update_fields=["sidik", "pemetaan_format"])
    return hasil


@transaction.atomic
def konfirmasi(berkas: BerkasAsli, pengguna, request=None):
    hasil = jalankan(berkas)
    # 1) Alias wilayah dari pemetaan manual
    alias_baru = []
    for nama, kode in (berkas.opsi.get("wilayah_manual") or {}).items():
        if kode:
            a, dibuat = AliasWilayah.objects.update_or_create(
                alias=norm_alias(nama), defaults={"nama_asli": nama[:150], "kode": kode, "dibuat_oleh": pengguna})
            alias_baru.append({"nama": nama, "kode": kode, "baru": dibuat})
    if alias_baru:
        catat(request, "alias_wilayah_simpan", berkas.nama_file, {"alias": alias_baru}, pengguna=pengguna)
        hasil = jalankan(berkas)  # terapkan alias
    # 2) Simpan pemetaan per sidik jari
    pf, dibuat = PemetaanFormat.objects.get_or_create(sidik=hasil["sidik"], defaults={"sumber_id": hasil["sumber"]})
    pf.sumber_id = hasil["sumber"]
    pf.kolom = [k["nama"] for k in hasil["kolom"]]
    pf.pemetaan = hasil["pemetaan_kunci"]
    pf.opsi = {"format": hasil["format"], "ukuran_lebar": hasil["ukuran_lebar"], "n_header": hasil["n_header"]}
    pf.jumlah_pakai += 1
    if dibuat:
        pf.dibuat_oleh = pengguna
    pf.save()
    # 3) CSV kanonik -> validasi yang sama dengan unggahan template
    u = buat_unggahan(hasil["sumber"], f"{berkas.nama_file} [format bebas]", ke_csv(hasil), pengguna=pengguna,
                      is_sintetis=berkas.is_sintetis)
    u.berkas_asli = berkas
    u.save(update_fields=["berkas_asli"])
    proses_ulang = berkas.status == "dikonfirmasi"
    berkas.status = "dikonfirmasi"
    berkas.pemetaan_format = pf
    berkas.save(update_fields=["status", "pemetaan_format"])
    catat(request, "format_bebas_proses_ulang" if proses_ulang else "format_bebas_konfirmasi",
          f"Berkas #{berkas.pk} {berkas.nama_file}", {
              "sha256": berkas.sha256, "sidik": hasil["sidik"], "sumber": hasil["sumber"], "sheet": hasil["sheet"],
              "baris_header": hasil["baris_header"], "format": hasil["format"],
              "pemetaan": {k["nama"]: {"field": k["field"], "keyakinan": k["keyakinan"], "metode": k["metode"]}
                           for k in hasil["kolom"] if k["field"]},
              "pemetaan_format_baru": dibuat, "unggahan": u.pk, "baris_kanonik": len(hasil["kanonik"]),
          }, pengguna=pengguna)
    return u, hasil
