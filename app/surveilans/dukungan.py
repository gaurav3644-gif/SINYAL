"""Dukungan keputusan: (1) peringatan kualitas data per minggu, (2) saran tindak lanjut DRAF, (3) ringkasan mingguan.

Skor tetap alat PENAPISAN; modul ini membantu analis membaca skor dengan benar dan menindaklanjutinya, bukan memutuskan.

1. KUALITAS DATA. Minggu terbaru hampir selalu belum lengkap (laporan terlambat), jadi `MINGGU_SEMENTARA` minggu terakhir
   yang punya data manusia ditandai SEMENTARA. Untuk tiap sumber manusia kab/kota, cakupan = jumlah kab/kota yang melapor
   minggu itu dibanding median 4 minggu sebelumnya; di bawah `AMBANG_CAKUPAN` diberi peringatan (angka bisa tampak rendah
   atau skor berubah hanya karena sebagian pelapor belum masuk).
2. SARAN TINDAK LANJUT. Isinya dibaca dari berkas JSON (settings.SARAN_BERKAS, bawaan data/saran_tindak_lanjut.json).
   Bawaannya langkah PROSES umum yang DUMMY, bukan panduan klinis atau kesehatan masyarakat:
     * mode SINTETIS (data contoh): langkah ditampilkan, berlabel CONTOH, untuk latihan dan demo;
     * mode PUBLIK/GABUNGAN (data nyata): langkah HANYA tampil bila berkas ditandai "disahkan": true setelah isinya diganti
       dengan teks SOP resmi (Kemenkes/Kementan/daerah); sebelum itu hanya muncul catatan bahwa SOP belum dipasang.
3. RINGKASAN MINGGUAN. Daftar sinyal skor >= 2 per provinsi (agregat, tanpa data individu) untuk email atau cetak.
"""
import json
from collections import defaultdict
from datetime import date
from statistics import median

from django.conf import settings

from .models import DataManusia, SelSkor, SumberData

URUTAN_LAPISAN = ("manusia", "hewan", "lingkungan")


def _senin(t, m):
    return date.fromisocalendar(t, m, 1).toordinal()


def _dari_ordinal(o):
    t, m, _ = date.fromordinal(o).isocalendar()
    return t, m


def _filter(qs, mode):
    if mode == "publik":
        return qs.filter(is_sintetis=False)
    if mode == "sintetis":
        return qs.filter(is_sintetis=True)
    return qs


def _par(nama, bawaan):
    return getattr(settings, nama, bawaan)


# --------------------------------------------------------------------------- 1. kualitas data
def minggu_data_terakhir(mode):
    """(tahun, minggu) terbaru yang punya data manusia; bila tidak ada, minggu terbaru di SelSkor; else None."""
    r = _filter(DataManusia.objects, mode).order_by("-tahun", "-minggu").values_list("tahun", "minggu").first()
    if r:
        return tuple(r)
    r = SelSkor.objects.filter(mode=mode).order_by("-tahun", "-minggu").values_list("tahun", "minggu").first()
    return tuple(r) if r else None


def minggu_sementara(mode):
    """Himpunan (tahun, minggu): MINGGU_SEMENTARA minggu terakhir yang punya data manusia."""
    n = int(_par("MINGGU_SEMENTARA", 2))
    akhir = minggu_data_terakhir(mode)
    if not akhir or n <= 0:
        return set()
    o = _senin(*akhir)
    return {_dari_ordinal(o - 7 * k) for k in range(n)}


def cakupan_sumber(mode, tahun, minggu):
    """[{kode, nama, n, ref, pct, rendah}] untuk tiap sumber manusia kab/kota. ref = median kab/kota melapor pada
    4 minggu sebelumnya (hanya minggu yang punya laporan). Tanpa pembanding (ref None) -> tidak dinilai."""
    o = _senin(tahun, minggu)
    ambang = float(_par("AMBANG_CAKUPAN", 0.8))
    minggu_set = [(tahun, minggu)] + [_dari_ordinal(o - 7 * k) for k in range(1, 5)]
    baris = (_filter(DataManusia.objects, mode).filter(tahun__in={t for t, _ in minggu_set})
             .values_list("sumber_id", "tahun", "minggu", "wilayah_id").distinct())
    per = defaultdict(lambda: defaultdict(set))
    for s, t, m, w in baris:
        if (t, m) in minggu_set:
            per[s][(t, m)].add(w)
    nama = dict(SumberData.objects.filter(kode__in=list(per)).values_list("kode", "nama"))
    out = []
    for s in sorted(per):
        n = len(per[s].get((tahun, minggu), ()))
        sebelumnya = [len(per[s][k]) for k in minggu_set[1:] if per[s].get(k)]
        ref = median(sebelumnya) if sebelumnya else None
        # sumber yang memang jarang melapor (median < MIN_REF_CAKUPAN kab/kota) tidak dinilai: persentasenya tidak bermakna
        pct = (n / ref) if ref and ref >= int(_par("MIN_REF_CAKUPAN", 3)) else None
        out.append({"kode": s, "nama": nama.get(s, s), "n": n, "ref": ref, "pct": pct,
                    "rendah": bool(pct is not None and pct < ambang)})
    return out


def kualitas_minggu(mode, tahun, minggu):
    """{'sementara': bool, 'cakupan': [...], 'pesan': [str]} untuk satu minggu."""
    sementara = (tahun, minggu) in minggu_sementara(mode)
    cakupan = cakupan_sumber(mode, tahun, minggu)
    pesan = []
    if sementara:
        pesan.append(f"Minggu {tahun}-W{minggu:02d} masih SEMENTARA: laporan terlambat dapat menaikkan angka dan mengubah sinyal "
                     "pada perhitungan berikutnya.")
    for c in cakupan:
        if c["rendah"]:
            pesan.append(f"{c['nama']}: baru {c['n']} kab/kota melapor ({c['pct']:.0%} dari median {c['ref']:g} pada 4 minggu "
                         "sebelumnya); angka dan sinyal minggu ini bisa tampak lebih rendah dari kenyataan.")
    return {"sementara": sementara, "cakupan": cakupan, "pesan": pesan}


# --------------------------------------------------------------------------- 2. saran tindak lanjut (DRAF)
SARAN_BAWAAN = {
    "status": "DRAF - langkah proses umum, BELUM divalidasi SOP resmi. Ganti dengan teks SOP Kemenkes/Kementan/daerah.",
    "umum": [
        "Periksa kualitas data sumber: apakah minggu ini masih sementara, berapa kab/kota yang sudah melapor, adakah baris ditolak.",
        "Buka detail wilayah untuk melihat tren beberapa minggu terakhir, bukan hanya satu minggu.",
        "Catat keputusan dan alasannya pada kolom catatan analis agar dapat ditelusuri.",
    ],
    "lapisan": {
        "manusia": ["Konfirmasi ke fasilitas sentinel/dinas kesehatan setempat bahwa lonjakan nyata (bukan salah isi atau perubahan jumlah lokasi pelapor)."],
        "hewan": ["Konfirmasi laporan ke dinas yang membidangi kesehatan hewan setempat; perhatikan bahwa kejadian bulanan tidak punya tanggal pasti."],
        "lingkungan": ["Anomali iklim bersifat penyerta: bandingkan dengan sumber hujan/suhu kedua (CHIRPS vs NASA POWER) sebelum menafsirkan."],
    },
    "kombinasi": {
        "manusia+hewan": ["Dua sektor aktif bersamaan: pertimbangkan koordinasi lintas sektor kesehatan-peternakan sesuai prosedur yang berlaku di daerah."],
        "manusia+hewan+lingkungan": ["Tiga lapisan aktif: tinjau segera dan teruskan sesuai jalur eskalasi resmi; keputusan akhir ada pada pihak berwenang."],
    },
}


def muat_saran():
    """Isi saran: dari berkas settings.SARAN_BERKAS bila ada dan sah, selain itu SARAN_BAWAAN."""
    from pathlib import Path
    p = Path(_par("SARAN_BERKAS", settings.BASE_DIR / "data" / "saran_tindak_lanjut.json"))
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
        if isinstance(d, dict) and d.get("status"):
            return d
    except (OSError, ValueError):
        pass
    return SARAN_BAWAAN


CATATAN_BELUM_SOP = ("Saran tindak lanjut belum tersedia: belum ada SOP tervalidasi yang dipasang. Isi berkas "
                     "data/saran_tindak_lanjut.json dengan teks SOP resmi lalu set \"disahkan\": true.")


def saran(manusia, hewan, lingkungan, mode="publik"):
    """Saran untuk kombinasi lapisan aktif -> {'status': str, 'langkah': [str], 'catatan': str} atau None bila tak ada
    lapisan aktif atau SARAN_AKTIF = False. Mode sintetis: langkah dummy berlabel CONTOH. Mode lain: langkah hanya bila
    berkas disahkan; selain itu 'langkah' kosong dengan catatan."""
    if not _par("SARAN_AKTIF", True) or not (manusia or hewan or lingkungan):
        return None
    d = muat_saran()
    if mode != "sintetis" and d.get("disahkan") is not True:
        return {"status": "BELUM TERSEDIA", "langkah": [], "catatan": CATATAN_BELUM_SOP}
    aktif = [n for n, a in zip(URUTAN_LAPISAN, (manusia, hewan, lingkungan)) if a]
    langkah = list(d.get("umum", []))
    for n in aktif:
        langkah += d.get("lapisan", {}).get(n, [])
    kunci = "+".join(aktif)
    if len(aktif) > 1:
        langkah += d.get("kombinasi", {}).get(kunci, [])
    status = d["status"] if mode != "sintetis" else "CONTOH untuk data sintetis: " + d["status"]
    return {"status": status, "langkah": langkah, "catatan": ""}


def saran_sel(sel):
    """Saran untuk objek SelSkor (hanya skor >= 2)."""
    if sel.skor < 2:
        return None
    return saran(sel.manusia_aktif, sel.hewan_aktif, sel.lingkungan_aktif, mode=sel.mode)


# --------------------------------------------------------------------------- 3. ringkasan mingguan
def ringkasan_mingguan(mode, tahun, minggu, kode_wilayah=None):
    """{'minggu', 'mode', 'kualitas', 'provinsi': {nama: [sinyal,...]}} dengan sinyal skor >= 2 (agregat)."""
    sel = (SelSkor.objects.filter(mode=mode, tahun=tahun, minggu=minggu, skor__gte=2)
           .select_related("wilayah").order_by("-skor", "wilayah__provinsi", "wilayah__nama"))
    if kode_wilayah is not None:
        sel = sel.filter(wilayah_id__in=kode_wilayah)
    prov = defaultdict(list)
    for s in sel:
        alasan = {k: v[:2] for k, v in s.alasan.items() if v and k != "konteks"}
        prov[s.wilayah.provinsi].append({
            "kode": s.wilayah_id, "nama": s.wilayah.nama, "provinsi_kode": s.wilayah_id[:2], "skor": s.skor,
            "lapisan": [n for n, a in zip(URUTAN_LAPISAN, (s.manusia_aktif, s.hewan_aktif, s.lingkungan_aktif)) if a],
            "alasan": alasan, "saran": saran_sel(s)})
    return {"minggu": f"{tahun}-W{minggu:02d}", "mode": mode, "kualitas": kualitas_minggu(mode, tahun, minggu),
            "provinsi": dict(sorted(prov.items()))}


def susun_teks(r, url_dasar="", *, lingkup=None):
    """Ringkasan -> teks email biasa."""
    url_dasar = url_dasar.rstrip("/")
    n = sum(len(v) for v in r["provinsi"].values())
    prioritas = sum(1 for v in r["provinsi"].values() for s in v if s["skor"] >= 3)
    baris = [f"SINYAL ILI/SARI - ringkasan minggu {r['minggu']} (mode data: {r['mode']})"]
    if lingkup:
        baris.append(f"Wilayah: {lingkup}")
    baris += ["",
             f"Temuan lintas sektor (dua sektor bersinyal atau lebih): {n} kab/kota ({prioritas} prioritas).",
             "Sinyal adalah alat PENAPISAN, bukan diagnosis atau bukti sebab-akibat; keputusan ada pada analis dan pihak berwenang.", ""]
    q = r["kualitas"]
    if q["pesan"]:
        baris += ["PERINGATAN KUALITAS DATA:"] + [f"  ! {p}" for p in q["pesan"]] + [""]
    if not n:
        baris.append("Tidak ada temuan lintas sektor pada minggu ini.")
    saran_status, saran_catatan = None, None
    for prov, daftar in r["provinsi"].items():
        baris.append(f"== {prov} ({len(daftar)}) ==")
        for s in daftar:
            baris.append(f"* {s['nama']} - {s['skor']} sektor bersinyal ({'+'.join(s['lapisan'])})"
                         + (f"  {url_dasar}/wilayah/{s['kode']}/" if url_dasar else ""))
            for lap, alasan in s["alasan"].items():
                for a in alasan:
                    baris.append(f"    [{lap}] {a}")
            if s["saran"]:
                saran_status = s["saran"]["status"] if s["saran"]["langkah"] else None
                saran_catatan = s["saran"]["catatan"] or saran_catatan
        baris.append("")
    if saran_status:
        baris += ["SARAN TINDAK LANJUT (" + saran_status + ")", "  Lihat langkahnya di dashboard (halaman Tinjauan temuan / peta).", ""]
    elif saran_catatan:
        baris += ["Saran tindak lanjut belum tersedia." if lingkup else saran_catatan, ""]
    baris.append("Data agregat per kab/kota per minggu, tanpa data individu."
                 + ("" if lingkup else " Surel ini dibuat otomatis."))
    return "\n".join(baris)
