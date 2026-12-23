"""Kontrak data baku: bentuk tunggal yang dipahami SINYAL untuk data masuk dari SISTEM LAIN (DHIS2 dan sejenisnya).

Sumber apa pun cukup dipetakan ke baris kontrak:

    kode_wilayah (kode Kemendagri kab/kota, 4 digit), tahun, minggu (ISO), indikator (baku), nilai, [spesies]

Hanya data AGREGAT per kab/kota per minggu ISO. Tidak ada data kasus individual, dan tidak ada penulisan balik ke sistem sumber.
Kontrak ini sengaja kecil: menambah indikator berarti menambah satu baris di INDIKATOR (dan kolom modelnya harus sudah ada).
"""
from collections import defaultdict
from dataclasses import dataclass
from typing import Optional

from django.db import transaction

from ..models import DataHewan, DataLingkungan, DataManusia, SumberData
from ..sumber import SPESIES_ALIAS

LAPISAN_MODEL = {"manusia": DataManusia, "hewan": DataHewan, "lingkungan": DataLingkungan}
AGREGASI = ("jumlah", "rata-rata", "maks")
SPESIES_BAKU = sorted(set(SPESIES_ALIAS.values()))

# indikator baku -> (lapisan, kolom model, agregasi bawaan bila ada beberapa nilai pada sel yang sama, bilangan_bulat, label)
INDIKATOR = {
    "ili_kasus": ("manusia", "jumlah_ili", "jumlah", True, "Kasus ILI per minggu"),
    "sari_kasus": ("manusia", "jumlah_sari", "jumlah", True, "Kasus SARI per minggu"),
    "spesimen_diperiksa": ("manusia", "spesimen_diperiksa", "jumlah", True, "Spesimen influenza diperiksa"),
    "influenza_positif": ("manusia", "influenza_positif", "jumlah", True, "Spesimen influenza positif"),
    "hewan_sakit": ("hewan", "jumlah_sakit", "jumlah", True, "Hewan sakit"),
    "hewan_mati_mendadak": ("hewan", "jumlah_mati_mendadak", "jumlah", True, "Hewan mati mendadak"),
    "hewan_sampel_diperiksa": ("hewan", "sampel_diperiksa", "jumlah", True, "Sampel hewan diperiksa"),
    "hewan_lab_positif": ("hewan", "lab_positif", "jumlah", True, "Sampel hewan positif lab zoonosis"),
    "curah_hujan_mm": ("lingkungan", "curah_hujan_mm", "rata-rata", False, "Curah hujan mingguan (mm)"),
    "suhu_rata_c": ("lingkungan", "suhu_rata_c", "rata-rata", False, "Suhu rata-rata (°C)"),
    "kelembapan_rh": ("lingkungan", "kelembapan_rh", "rata-rata", False, "Kelembapan relatif rata-rata (%)"),
}
SUMBER_PER_LAPISAN = {"manusia": "dhis2_manusia", "hewan": "dhis2_hewan", "lingkungan": "dhis2_lingkungan"}


@dataclass(frozen=True)
class BarisKontrak:
    kode_wilayah: str
    tahun: int
    minggu: int
    indikator: str
    nilai: float
    spesies: Optional[str] = None


def periksa_indikator(indikator, spesies=None):
    """Daftar kesalahan definisi (kosong bila sah); dipakai untuk memeriksa berkas pemetaan."""
    if indikator not in INDIKATOR:
        return [f"indikator '{indikator}' tidak dikenal (pilihan: {', '.join(INDIKATOR)})"]
    lapisan = INDIKATOR[indikator][0]
    if lapisan == "hewan" and spesies not in SPESIES_BAKU:
        return [f"indikator hewan '{indikator}' wajib memuat spesies salah satu dari {', '.join(SPESIES_BAKU)}"]
    if lapisan != "hewan" and spesies:
        return [f"spesies hanya untuk indikator hewan (indikator '{indikator}')"]
    return []


def agregasikan(baris, agregasi=None):
    """Satukan baris yang sel dan indikatornya sama. `agregasi`: {indikator: jumlah|rata-rata|maks}; bawaan dari INDIKATOR."""
    agregasi = agregasi or {}
    kelompok = defaultdict(list)
    for b in baris:
        kelompok[(b.kode_wilayah, b.tahun, b.minggu, b.indikator, b.spesies)].append(b.nilai)
    hasil = []
    for (kode, t, m, ind, sp), nilai in kelompok.items():
        cara = agregasi.get(ind) or INDIKATOR[ind][2]
        v = sum(nilai) if cara == "jumlah" else max(nilai) if cara == "maks" else sum(nilai) / len(nilai)
        hasil.append(BarisKontrak(kode, t, m, ind, v, sp))
    return hasil


def ke_objek(baris, sumber_per_lapisan=None):
    """Baris kontrak -> {lapisan: [(objek model, {kolom diisi})]} (belum disimpan).

    Nilai bukan bilangan atau negatif ditolak sebelum sampai sini oleh pemanggil; di sini hanya bilangan bulat yang dipastikan
    untuk indikator cacah (selisih pembulatan > 1e-9 dicatat sebagai ditolak lewat ValueError)."""
    sumber_per_lapisan = sumber_per_lapisan or SUMBER_PER_LAPISAN
    sel = {}
    for b in baris:
        lapisan, kolom, _, bulat, _ = INDIKATOR[b.indikator]
        v = b.nilai
        if bulat:
            if abs(v - round(v)) > 1e-9:
                raise ValueError(f"{b.indikator} harus bilangan bulat: {v}")
            v = int(round(v))
        kunci = (lapisan, b.kode_wilayah, b.tahun, b.minggu, b.spesies if lapisan == "hewan" else None)
        sel.setdefault(kunci, {})[kolom] = v
    hasil = defaultdict(list)
    for (lapisan, kode, t, m, sp), isi in sel.items():
        model = LAPISAN_MODEL[lapisan]
        sumber = SumberData.objects.get(pk=sumber_per_lapisan[lapisan])
        extra = {"spesies": sp, "penyakit": ""} if lapisan == "hewan" else {}
        hasil[lapisan].append((model(wilayah_id=kode, tahun=t, minggu=m, sumber=sumber, is_sintetis=False, **extra, **isi), set(isi)))
    return hasil


def simpan(konektor, baris, sumber_per_lapisan=None):
    """Validasi (aturan yang sama dengan unggahan) lalu simpan dengan upsert. Hanya kolom yang diisi sumber yang diperbarui.
    Mengembalikan jumlah baris tersimpan. `konektor` dipakai untuk validasi dan pencatatan (Konektor.validasi/periode)."""
    n = 0
    for lapisan, pasangan in ke_objek(baris, sumber_per_lapisan).items():
        model = LAPISAN_MODEL[lapisan]
        kolom_per_objek = {id(o): k for o, k in pasangan}
        diterima = konektor.validasi([o for o, _ in pasangan])
        per_kolom = defaultdict(list)
        for o in diterima:
            per_kolom[frozenset(kolom_per_objek[id(o)])].append(o)
        unik = ["wilayah", "tahun", "minggu", "sumber", "is_sintetis"] + (["spesies", "penyakit"] if lapisan == "hewan" else [])
        with transaction.atomic():
            for kolom, objek in per_kolom.items():
                model.objects.bulk_create(objek, batch_size=2000, update_conflicts=True, unique_fields=unik,
                                          update_fields=sorted(kolom))
                n += len(objek)
        for o in diterima:
            konektor.periode(f"{o.tahun}-W{o.minggu:02d}")
    return n
