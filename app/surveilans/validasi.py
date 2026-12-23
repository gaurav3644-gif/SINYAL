"""Validasi & impor CSV per sumber.

Status per baris:
  - lolos      : siap diimpor
  - peringatan : diimpor, tetapi perlu dicek analis (mis. lonjakan >=10x, menimpa data lama)
  - ditolak    : TIDAK diimpor (kode wilayah tidak dikenal, minggu di luar rentang,
                 duplikat dalam file, angka negatif/bukan angka, positif > diperiksa, dst.)
"""
import csv
import hashlib
import io
from datetime import date

from django.db import transaction

from .models import DataHewan, DataLingkungan, DataManusia, SumberData, Unggahan, Wilayah
from .models import LAPISAN_HEWAN, LAPISAN_LINGKUNGAN, LAPISAN_MANUSIA
from .sumber import FLOAT_FIELDS, KUNCI, SPESIES_ALIAS, SUMBER

LOLOS, PERINGATAN, DITOLAK = "lolos", "peringatan", "ditolak"
MAKS_BARIS = 50000
TAHUN_MIN = 2010
FAKTOR_LONJAKAN = 10
SELISIH_LONJAKAN_MIN = 10

MODEL_LAPISAN = {LAPISAN_MANUSIA: DataManusia, LAPISAN_HEWAN: DataHewan, LAPISAN_LINGKUNGAN: DataLingkungan}
KOLOM_HITUNG = {  # kolom yang dicek lonjakan 10x
    LAPISAN_MANUSIA: ["jumlah_ili", "jumlah_sari"],
    LAPISAN_HEWAN: ["jumlah_sakit", "jumlah_mati_mendadak"],
    LAPISAN_LINGKUNGAN: [],
}


class KesalahanFile(Exception):
    pass


def _norm(h):
    return (h or "").strip().lower().replace(" ", "_")


def _baca_csv(isi: bytes):
    for enc in ("utf-8-sig", "latin-1"):
        try:
            teks = isi.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    contoh = teks[:2048]
    delim = ";" if contoh.count(";") > contoh.count(",") else ","
    reader = csv.reader(io.StringIO(teks), delimiter=delim)
    try:
        header = next(reader)
    except StopIteration:
        raise KesalahanFile("File kosong.")
    return [_norm(h) for h in header], reader


def _peta_kolom(header, kode_sumber):
    """Kembalikan {kanonik: indeks_kolom}; error bila kolom wajib tidak ada."""
    spec = SUMBER[kode_sumber]
    peta, hilang = {}, []
    semua = [(k, a, True) for k, a in KUNCI] + spec["kolom"]
    for kanonik, alias, wajib in semua:
        idx = next((header.index(a) for a in alias if a in header), None)
        if idx is None:
            if wajib:
                hilang.append(f"{kanonik} (alias: {', '.join(alias)})")
        else:
            peta[kanonik] = idx
    if hilang:
        raise KesalahanFile("Kolom wajib tidak ditemukan: " + "; ".join(hilang))
    nilai = [k for k, _, _ in spec["kolom"] if k != "spesies"]
    if not any(k in peta for k in nilai):
        raise KesalahanFile("Tidak ada satu pun kolom nilai yang dikenali untuk sumber ini.")
    return peta


def minggu_valid(tahun, minggu):
    try:
        date.fromisocalendar(tahun, minggu, 1)
        return True
    except ValueError:
        return False


# ---------------------------------------------------------------------------------------------------------
# Aturan nilai BERSAMA: dipakai unggahan CSV (validasi_csv) DAN konektor data publik (saring_konektor),
# sehingga data yang ditarik otomatis melewati pemeriksaan yang sama dengan unggahan manual (ide versi A).
# ---------------------------------------------------------------------------------------------------------
TAHUN_MIN_KONEKTOR = 2000   # seri resmi WHO FluNet dimulai 2004; batas unggahan manual tetap TAHUN_MIN


def cek_minggu(tahun, minggu, hari_ini=None, tahun_min=TAHUN_MIN):
    hari_ini = hari_ini or date.today()
    if tahun < tahun_min or not minggu_valid(tahun, minggu):
        return [f"Minggu {tahun}-W{minggu:02d} di luar rentang (tahun >= {tahun_min}, minggu ISO 1-52/53)."]
    if date.fromisocalendar(tahun, minggu, 1) > hari_ini:
        return [f"Minggu {tahun}-W{minggu:02d} berada di masa depan."]
    return []


def cek_nilai(data):
    """-> (pesan_tolak, pesan_peringatan) untuk dict kolom kanonik (angka sudah diparse)."""
    tolak, warn = [], []
    for k, v in data.items():
        if isinstance(v, (int, float)) and not isinstance(v, bool) and v < 0 and k != "suhu_rata_c":
            tolak.append(f"{k} bernilai negatif ({v}).")
    for pos, uji in (("influenza_positif", "spesimen_diperiksa"), ("lab_positif", "sampel_diperiksa"),
                     ("flu_positif", "flu_diperiksa")):
        if isinstance(data.get(pos), (int, float)) and isinstance(data.get(uji), (int, float)) and data[pos] > data[uji]:
            tolak.append(f"{pos} ({data[pos]:g}) lebih besar dari {uji} ({data[uji]:g}).")
    if data.get("suhu_rata_c") is not None and not (10 <= data["suhu_rata_c"] <= 40):
        warn.append(f"Suhu rata-rata {data['suhu_rata_c']} °C tidak lazim untuk Indonesia.")
    if data.get("curah_hujan_mm") is not None and data["curah_hujan_mm"] > 700:
        warn.append(f"Curah hujan {data['curah_hujan_mm']} mm/minggu sangat tinggi.")
    return tolak, warn


def saring_konektor(objek, hari_ini=None):
    """Gerbang validasi untuk baris hasil konektor (instance model belum disimpan).

    DataLingkungan/DataManusia/DataHewan: aturan minggu + nilai yang sama dengan unggahan.
    SeriKonteks: minggu + nilai >= 0 (+ positif <= diperiksa per minggu bila keduanya ada).
    KejadianHewanBulanan: bulan valid & tidak di masa depan, hitungan >= 0.
    -> (diterima, {"ditolak": n, "peringatan": n, "contoh": [pesan,...]})
    """
    from .models import KejadianHewanBulanan, SeriKonteks
    hari_ini = hari_ini or date.today()
    ok, ringkas = [], {"ditolak": 0, "peringatan": 0, "contoh": []}
    # positif <= diperiksa untuk SeriKonteks dicek per (sumber, tingkat, kode, tahun, minggu)
    seri = {}
    for o in objek:
        if isinstance(o, SeriKonteks):
            seri.setdefault((o.sumber_id, o.tingkat, o.kode, o.tahun, o.minggu), {})[o.indikator] = o.nilai
    for o in objek:
        if isinstance(o, KejadianHewanBulanan):
            tolak = [] if 1 <= o.bulan <= 12 and TAHUN_MIN_KONEKTOR <= o.tahun and date(o.tahun, o.bulan, 1) <= hari_ini \
                else [f"Bulan {o.tahun}-{o.bulan:02d} tidak valid / di masa depan."]
            tolak += cek_nilai({"kejadian": o.kejadian, "kasus": o.kasus, "desa": o.desa})[0]
            warn = []
        elif isinstance(o, SeriKonteks):
            tolak = cek_minggu(o.tahun, o.minggu, hari_ini, TAHUN_MIN_KONEKTOR) + cek_nilai({o.indikator: o.nilai})[0]
            # positif > diperiksa di data resmi WHO: hanya PERINGATAN (bisa koinfeksi/revisi), tidak dibuang
            warn = cek_nilai(seri[(o.sumber_id, o.tingkat, o.kode, o.tahun, o.minggu)])[0] \
                if o.indikator == "flu_positif" else []
        else:
            data = {f: getattr(o, f) for f in ("curah_hujan_mm", "suhu_rata_c", "kelembapan_rh", "jumlah_ili",
                                               "jumlah_sari", "spesimen_diperiksa", "influenza_positif",
                                               "jumlah_sakit", "jumlah_mati_mendadak", "sampel_diperiksa",
                                               "lab_positif") if hasattr(o, f)}
            tolak = cek_minggu(o.tahun, o.minggu, hari_ini, TAHUN_MIN_KONEKTOR)
            t2, warn = cek_nilai(data)
            tolak += t2
        if tolak:
            ringkas["ditolak"] += 1
            if len(ringkas["contoh"]) < 20:
                ringkas["contoh"].append(f"DITOLAK {getattr(o, 'wilayah_id', getattr(o, 'kode', ''))} "
                                         f"{o.tahun}-{getattr(o, 'minggu', getattr(o, 'bulan', 0)):02d}: {'; '.join(tolak)}")
            continue
        if warn:
            ringkas["peringatan"] += 1
            if len(ringkas["contoh"]) < 20:
                ringkas["contoh"].append(f"peringatan {getattr(o, 'wilayah_id', getattr(o, 'kode', ''))} {o.tahun}-W{o.minggu:02d}: "
                                         f"{'; '.join(warn)}")
        ok.append(o)
    return ok, ringkas


def validasi_csv(kode_sumber, isi: bytes, hari_ini=None):
    """Validasi file; kembalikan list dict per baris (tidak menulis ke DB)."""
    hari_ini = hari_ini or date.today()
    spec = SUMBER[kode_sumber]
    lapisan = spec["lapisan"]
    header, reader = _baca_csv(isi)
    peta = _peta_kolom(header, kode_sumber)
    kode_dikenal = set(Wilayah.objects.values_list("kode", flat=True))
    kolom_nilai = [k for k, _, _ in spec["kolom"] if k != "spesies"]

    hasil, kunci_terlihat = [], {}
    for no, row in enumerate(reader, start=2):  # baris 1 = header
        if not any(c.strip() for c in row):
            continue
        if len(hasil) >= MAKS_BARIS:
            raise KesalahanFile(f"File melebihi {MAKS_BARIS} baris.")
        pesan_tolak, pesan_warn, data = [], [], {}

        def ambil(k):
            i = peta.get(k)
            return row[i].strip() if i is not None and i < len(row) else ""

        kode = ambil("kode_wilayah").replace(".", "")
        data["kode_wilayah"] = kode
        if kode not in kode_dikenal:
            pesan_tolak.append(f"Kode kab/kota '{kode}' tidak dikenal (bukan kode Kemendagri di master wilayah).")
        try:
            tahun, minggu = int(ambil("tahun")), int(ambil("minggu"))
            data["tahun"], data["minggu"] = tahun, minggu
            pesan_tolak += cek_minggu(tahun, minggu, hari_ini)
        except ValueError:
            pesan_tolak.append("Tahun/minggu bukan bilangan bulat.")

        if "spesies" in peta:
            sp = SPESIES_ALIAS.get(ambil("spesies").lower())
            if sp is None:
                pesan_tolak.append(f"Spesies '{ambil('spesies')}' tidak dikenal (unggas/babi/satwa_liar/lainnya).")
            data["spesies"] = sp

        ada_nilai = False
        for k in kolom_nilai:
            mentah = ambil(k)
            if mentah == "":
                data[k] = None
                continue
            try:
                v = float(mentah.replace(",", ".")) if k in FLOAT_FIELDS else int(mentah)
            except ValueError:
                pesan_tolak.append(f"{k}='{mentah}' bukan angka{' bulat' if k not in FLOAT_FIELDS else ''}.")
                continue
            data[k] = v
            ada_nilai = True
        if not ada_nilai and not pesan_tolak:
            pesan_tolak.append("Semua kolom nilai kosong.")

        tolak, warn = cek_nilai(data)
        pesan_tolak += tolak
        pesan_warn += warn

        # Duplikat dalam file
        kunci = (kode, data.get("tahun"), data.get("minggu"), data.get("spesies"))
        if not pesan_tolak:
            if kunci in kunci_terlihat:
                pesan_tolak.append(f"Duplikat dengan baris {kunci_terlihat[kunci]} (wilayah-minggu{'-spesies' if 'spesies' in peta else ''} sama).")
            else:
                kunci_terlihat[kunci] = no

        status = DITOLAK if pesan_tolak else LOLOS
        hasil.append({"baris": no, "status": status, "pesan": pesan_tolak + pesan_warn, "data": data})

    _cek_db_dan_lonjakan(kode_sumber, lapisan, hasil)
    for h in hasil:
        if h["status"] == LOLOS and h["pesan"]:
            h["status"] = PERINGATAN
    return hasil


def _cek_db_dan_lonjakan(kode_sumber, lapisan, hasil):
    model = MODEL_LAPISAN[lapisan]
    ok = [h for h in hasil if h["status"] != DITOLAK]
    if not ok:
        return
    kodes = {h["data"]["kode_wilayah"] for h in ok}
    tahun = {h["data"]["tahun"] for h in ok}
    tahun |= {t - 1 for t in tahun}
    qs = model.objects.filter(sumber_id=kode_sumber, wilayah_id__in=kodes, tahun__in=tahun)
    kolom = KOLOM_HITUNG[lapisan]
    ada = {}
    for r in qs.values(*(["wilayah_id", "tahun", "minggu"] + (["spesies"] if lapisan == LAPISAN_HEWAN else []) + kolom)):
        ada[(r["wilayah_id"], r["tahun"], r["minggu"], r.get("spesies"))] = r
    dalam_file = {
        (h["data"]["kode_wilayah"], h["data"]["tahun"], h["data"]["minggu"], h["data"].get("spesies")): h["data"]
        for h in ok
    }
    for h in ok:
        d = h["data"]
        k = (d["kode_wilayah"], d["tahun"], d["minggu"], d.get("spesies"))
        if k in ada:
            h["pesan"].append("Data untuk wilayah-minggu ini sudah ada; akan ditimpa.")
        senin = date.fromisocalendar(d["tahun"], d["minggu"], 1)
        prev = senin.toordinal() - 7
        pt, pm, _ = date.fromordinal(prev).isocalendar()
        kp = (d["kode_wilayah"], pt, pm, d.get("spesies"))
        sebelum = dalam_file.get(kp) or ada.get(kp)
        if not sebelum:
            continue
        for c in kolom:
            a, b = sebelum.get(c), d.get(c)
            if a and b is not None and a > 0 and b >= FAKTOR_LONJAKAN * a and b - a >= SELISIH_LONJAKAN_MIN:
                h["pesan"].append(f"Lonjakan tidak wajar: {c} {a} -> {b} (>= {FAKTOR_LONJAKAN}x minggu sebelumnya). Mohon verifikasi ke sumber.")


def ringkas(hasil):
    return {s: sum(1 for h in hasil if h["status"] == s) for s in (LOLOS, PERINGATAN, DITOLAK)}


def buat_unggahan(kode_sumber, nama_file, isi: bytes, pengguna=None, is_sintetis=False, hari_ini=None):
    hasil = validasi_csv(kode_sumber, isi, hari_ini=hari_ini)
    r = ringkas(hasil)
    return Unggahan.objects.create(
        sumber_id=kode_sumber, nama_file=nama_file[:255], sha256=hashlib.sha256(isi).hexdigest(),
        pengunggah=pengguna, jumlah_lolos=r[LOLOS], jumlah_peringatan=r[PERINGATAN], jumlah_ditolak=r[DITOLAK],
        laporan=hasil, is_sintetis=is_sintetis,
    )


@transaction.atomic
def impor_unggahan(unggahan: Unggahan):
    """Impor baris lolos + peringatan (upsert). Baris ditolak dilewati."""
    if unggahan.status != "divalidasi":
        raise ValueError("Unggahan ini sudah diproses.")
    sumber = SumberData.objects.get(pk=unggahan.sumber_id)
    model = MODEL_LAPISAN[sumber.lapisan]
    kolom_nilai = [k for k, _, _ in SUMBER[sumber.kode]["kolom"] if k != "spesies"]
    baris = [h["data"] for h in unggahan.laporan if h["status"] in (LOLOS, PERINGATAN)]

    def kunci(d):
        k = {"wilayah_id": d["kode_wilayah"], "tahun": d["tahun"], "minggu": d["minggu"], "sumber_id": sumber.kode}
        if sumber.lapisan == LAPISAN_HEWAN:
            k["spesies"] = d["spesies"]
        return k

    ada = {}
    if baris:
        qs = model.objects.filter(sumber=sumber, wilayah_id__in={d["kode_wilayah"] for d in baris},
                                  tahun__in={d["tahun"] for d in baris}, is_sintetis=unggahan.is_sintetis)
        if sumber.lapisan == LAPISAN_HEWAN:
            qs = qs.filter(penyakit="")
        for obj in qs:
            d = {"kode_wilayah": obj.wilayah_id, "tahun": obj.tahun, "minggu": obj.minggu,
                 "spesies": getattr(obj, "spesies", None)}
            ada[tuple(sorted(kunci(d).items()))] = obj
    baru, ubah, jejak = [], [], []
    for d in baris:
        k = kunci(d)
        nilai = {c: d.get(c) for c in kolom_nilai}
        if sumber.lapisan == LAPISAN_HEWAN:
            nilai = {c: (0 if v is None and c in ("jumlah_sakit", "jumlah_mati_mendadak") else v) for c, v in nilai.items()}
        kk = tuple(sorted(k.items()))
        if kk in ada:
            obj = ada[kk]
            jejak.append({"id": obj.pk, "lama": {c: getattr(obj, c) for c in kolom_nilai} | {"unggahan_id": obj.unggahan_id}})
            for c, v in nilai.items():
                setattr(obj, c, v)
            obj.unggahan = unggahan
            ubah.append(obj)
        else:
            baru.append(model(**k, **nilai, unggahan=unggahan, is_sintetis=unggahan.is_sintetis))
    model.objects.bulk_create(baru, batch_size=2000)
    if ubah:
        model.objects.bulk_update(ubah, kolom_nilai + ["unggahan"], batch_size=2000)
    unggahan.status = "diimpor"
    unggahan.jejak_impor = {"ubah": jejak}
    unggahan.save(update_fields=["status", "jejak_impor"])
    return {"baru": len(baru), "diperbarui": len(ubah)}


def _baris_unggahan(u):
    """(model, baris yang kini masih berasal dari unggahan ini, id baris yang dulu ditimpa, riwayat nilai lama)."""
    model = MODEL_LAPISAN[SumberData.objects.get(pk=u.sumber_id).lapisan]
    sekarang = list(model.objects.filter(unggahan=u))
    jejak = (u.jejak_impor or {}).get("ubah") if u.jejak_impor is not None else None
    lama = {j["id"]: j["lama"] for j in jejak or []}
    return model, sekarang, lama, jejak is None


def ringkasan_tarik(u):
    """Dampak menarik kembali unggahan yang sudah diimpor, untuk teks konfirmasi."""
    _, sekarang, lama, tanpa_jejak = _baris_unggahan(u)
    pulih = [o for o in sekarang if o.pk in lama]
    return {"dihapus": len(sekarang) - len(pulih), "dipulihkan": len(pulih), "tanpa_jejak": tanpa_jejak}


@transaction.atomic
def tarik_kembali(u: Unggahan):
    """Batalkan impor: hapus baris yang dibuat unggahan ini dan kembalikan nilai lama baris yang ditimpanya.

    Baris yang sudah ditimpa unggahan LAIN setelahnya tidak disentuh (pemiliknya sudah unggahan itu).
    Unggahan lama tanpa jejak nilai: semua baris yang masih menunjuk unggahan ini dihapus (nilai lama tidak tersimpan).
    """
    from django.utils import timezone
    if u.status != "diimpor":
        raise ValueError("Hanya unggahan berstatus Diimpor yang dapat ditarik kembali.")
    model, sekarang, lama, tanpa_jejak = _baris_unggahan(u)
    pulih = [o for o in sekarang if o.pk in lama]
    hapus = [o.pk for o in sekarang if o.pk not in lama]
    kolom = list(next(iter(lama.values())).keys()) if lama else []
    for o in pulih:
        for c, v in lama[o.pk].items():
            setattr(o, c, v)
    if pulih:
        model.objects.bulk_update(pulih, kolom, batch_size=2000)
    for i in range(0, len(hapus), 500):
        model.objects.filter(pk__in=hapus[i:i + 500]).delete()
    u.status = "ditarik"
    u.waktu_tarik = timezone.now()
    u.save(update_fields=["status", "waktu_tarik"])
    return {"dihapus": len(hapus), "dipulihkan": len(pulih), "tanpa_jejak": tanpa_jejak}
