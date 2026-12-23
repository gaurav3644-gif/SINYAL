"""Tinjauan temuan: menyusun tinjauan temuan lintas sektor yang dapat DITINDAKLANJUTI pada satu minggu ISO.

Prinsip: data menjadi tindakan lewat tiga hal yang jujur, bukan resep medis.
  1. bukti yang terbaca (sektor bersinyal, alasan dengan kode aturan, sektor yang TIDAK ADA DATA),
  2. pertanyaan verifikasi per aturan (draf, bukan SOP; langkah SOP hanya tampil bila berkas SOP disahkan),
  3. keadaan tindak lanjut (status, notifikasi yang belum ditanggapi atau lewat tenggat) dan keputusan yang diminta rapat.
Istilah: "skor" diganti "jumlah sektor bersinyal" (lihat kamus.py).
"""
import re
from collections import defaultdict

from django.db.models import Q
from django.utils import timezone

from . import aturan as AT
from . import dukungan as D

from .models import DataManusia, KomentarTemuan, Notifikasi, SelSkor, Sinyal, TinjauanMingguan
from .triangulasi import minggu_dari_ordinal, senin

NAMA_SEKTOR = {"manusia": "Manusia", "hewan": "Hewan", "lingkungan": "Lingkungan"}
KODE_AKHIR = re.compile(r"\s*\[([A-Z]\d)\]\s*$")

# Pertanyaan verifikasi per aturan: DRAF untuk memandu pemeriksaan, bukan SOP dan bukan diagnosis.
PERTANYAAN = {
    "M1": "Apakah jumlah lokasi sentinel yang melapor atau cara pengisiannya berubah dibanding minggu-minggu sebelumnya?",
    "M2": "Riwayat wilayah ini masih pendek: apakah kenaikan ini juga tampak di tren beberapa minggu terakhir?",
    "M3": "Apakah kenaikan SARI berasal dari satu rumah sakit atau satu kelompok? Apakah angka minggu lalu terlalu rendah karena laporan terlambat?",
    "M4": "Apakah kenaikan berlanjut pada data minggu berikutnya?",
    "H1": "Apakah kematian atau hasil lab positif ada di wilayah sendiri atau di tetangga, dan sudah dikonfirmasi dinas peternakan?",
    "H2": "Kejadian ini bulanan dan tanggal pastinya tidak diketahui: apakah sudah ditangani, dan adakah laporan lebih baru?",
    "H3": "Apakah hasil lab positif sudah dikonfirmasi laboratorium rujukan dan dilaporkan ke otoritas veteriner? Apakah ada kontak manusia dengan unggas di lokasi itu?",
    "L1": "Apakah anomali muncul pada kedua sumber (CHIRPS dan NASA POWER)? Penyakit apa yang masuk akal dikaitkan dengannya?",
}


def pisah_kode(teks):
    m = KODE_AKHIR.search(teks)
    return (KODE_AKHIR.sub("", teks), m.group(1)) if m else (teks, None)


def daftar_minggu(mode, batas=26):
    """[(tahun, minggu, sementara)] yang punya hasil, terbaru dulu."""
    sem = D.minggu_sementara(mode)
    w = (SelSkor.objects.filter(mode=mode).values_list("tahun", "minggu").distinct().order_by("-tahun", "-minggu")[:batas])
    return [(t, m, (t, m) in sem) for t, m in w]


def minggu_bawaan(mode):
    """Minggu terbaru yang TIDAK sementara; bila semuanya sementara, yang terbaru."""
    w = daftar_minggu(mode, 8)
    stabil = [x for x in w if not x[2]]
    return (stabil or w or [(None, None, False)])[0][:2]


def _bukti(sel):
    hasil = {}
    for sek in ("manusia", "hewan", "lingkungan"):
        aktif = getattr(sel, f"{sek}_aktif")
        ada = getattr(sel, f"ada_data_{sek}")
        item = []
        for a in sel.alasan.get(sek, []):
            teks, kode = pisah_kode(a)
            jenis = AT.jenis_kode(kode) if kode else None
            item.append({"teks": teks, "kode": kode, "jenis": jenis, "label_jenis": AT.JENIS_SINYAL[jenis][0] if jenis in AT.JENIS_SINYAL else ""})
        hasil[sek] = {"nama": NAMA_SEKTOR[sek], "status": "bersinyal" if aktif else ("tidak bersinyal" if ada else "tidak ada data"), "bukti": item}
    return hasil


def susun(mode, tahun, minggu, kode_wilayah=None):
    """kode_wilayah: himpunan kode kab/kota yang ditinjau (hierarki daerah); None = nasional (semua)."""
    o = senin(tahun, minggu)
    kualitas = D.kualitas_minggu(mode, tahun, minggu)
    sekarang = timezone.now()
    minggu_lalu = minggu_dari_ordinal(o - 7)
    # sel temuan (>= 2 sektor bersinyal) pada 8 minggu terakhir, untuk menghitung 'berlanjut'
    ordinals = [o - 7 * k for k in range(0, 9)]
    pasangan = {minggu_dari_ordinal(x) for x in ordinals}
    riwayat = defaultdict(set)
    for w, t, m in SelSkor.objects.filter(mode=mode, skor__gte=2, tahun__in={t for t, _ in pasangan}).values_list("wilayah_id", "tahun", "minggu"):
        if (t, m) in pasangan:
            riwayat[w].add((t, m))
    sel = list(SelSkor.objects.filter(mode=mode, tahun=tahun, minggu=minggu, skor__gte=2).select_related("wilayah")
               .order_by("-skor", "wilayah__provinsi", "wilayah__nama"))
    if kode_wilayah is not None:
        sel = [x for x in sel if x.wilayah_id in kode_wilayah]
    sinyal = {s.wilayah_id: s for s in Sinyal.objects.filter(mode=mode, tahun=tahun, minggu=minggu)}
    notif = defaultdict(list)
    for n in Notifikasi.objects.filter(sinyal__in=sinyal.values()):
        notif[n.wilayah_id].append(n)
    sentinel = set(DataManusia.objects.filter(sumber_id__in=("sentinel_pkm", "sentinel_rs"), is_sintetis=False)
                   .values_list("wilayah_id", flat=True).distinct())
    komentar = defaultdict(list)
    for k in KomentarTemuan.objects.filter(sinyal__in=sinyal.values()).select_related("pengguna"):
        komentar[k.sinyal_id].append(k)
    baris = []
    for s in sel:
        berturut = 1
        while minggu_dari_ordinal(o - 7 * berturut) in riwayat[s.wilayah_id]:
            berturut += 1
        sebelumnya = (SelSkor.objects.filter(mode=mode, wilayah=s.wilayah, tahun=minggu_lalu[0], minggu=minggu_lalu[1]).values_list("skor", flat=True).first() or 0)
        tren = "baru" if berturut == 1 else f"berlanjut {berturut} minggu"
        if sebelumnya and s.skor > sebelumnya:
            tren += f", naik dari {sebelumnya} sektor"
        bukti = _bukti(s)
        kode = [b["kode"] for v in bukti.values() for b in v["bukti"] if b["kode"]]
        saran = D.saran_sel(s)
        sy = sinyal.get(s.wilayah_id)
        ns = notif.get(s.wilayah_id, [])
        catatan_bukti = []
        if kualitas["sementara"]:
            catatan_bukti.append("minggu masih sementara: laporan terlambat dapat mengubah angka")
        if bukti["manusia"]["status"] == "bersinyal" and s.wilayah_id in sentinel:
            catatan_bukti.append("sektor manusia hanya dari lokasi sentinel, bukan seluruh kab/kota")
        for sek, v in bukti.items():
            if v["status"] == "tidak ada data":
                catatan_bukti.append(f"sektor {v['nama'].lower()}: tidak ada data minggu ini (bukan berarti aman)")
        daftar_bukti = [(v["nama"], b) for v in bukti.values() for b in v["bukti"]]
        daftar_bukti.sort(key=lambda x: 0 if x[1]["jenis"] in ("kewaspadaan", "indikasi_klb") else 1)
        inti = daftar_bukti[0] if daftar_bukti else None
        baris.append({
            "inti": (inti[1]["teks"] if inti else ""), "inti_kode": (inti[1]["kode"] if inti else None), "inti_jenis": (inti[1]["jenis"] if inti else None),
            "inti_sektor": (inti[0] if inti else ""), "n_bukti_lain": max(0, len(daftar_bukti) - 1),
            "chip": {"m": getattr(s, "manusia_aktif"), "h": getattr(s, "hewan_aktif"), "e": getattr(s, "lingkungan_aktif")},
            "kode": s.wilayah_id, "nama": s.wilayah.nama, "provinsi": s.wilayah.provinsi, "jumlah": s.skor,
            "sektor": [NAMA_SEKTOR[k] for k in ("manusia", "hewan", "lingkungan") if getattr(s, f"{k}_aktif")],
            "bukti": bukti, "tren": tren, "berturut": berturut, "baru": berturut == 1,
            "pertanyaan": [(k, PERTANYAAN[k]) for k in dict.fromkeys(kode) if k in PERTANYAAN],
            "langkah_sop": saran["langkah"] if saran else [], "catatan_sop": (saran or {}).get("catatan", ""),
            "catatan_bukti": catatan_bukti, "konteks": [dict(zip(("teks", "kode"), pisah_kode(x))) for x in s.alasan.get("konteks", [])],
            "status": sy.get_status_display() if sy else "Baru", "status_kode": sy.status if sy else "baru", "catatan_analis": sy.catatan if sy else "",
            "verifikasi": sy.get_hasil_verifikasi_display() if sy else "Belum diverifikasi", "verifikasi_kode": sy.hasil_verifikasi if sy else "belum",
            "upaya": sy.upaya if sy else "", "rencana": sy.rencana_tindak_lanjut if sy else "", "sinyal_pk": sy.pk if sy else None,
            "komentar": komentar.get(sy.pk, []) if sy else [],
            "ada_kewaspadaan": any(b["jenis"] in ("kewaspadaan", "indikasi_klb") for v in bukti.values() for b in v["bukti"]),
            "notif": {"total": len(ns), "ditanggapi": sum(1 for n in ns if n.status in ("ditanggapi", "selesai")),
                      "lewat": sum(1 for n in ns if n.lewat_tenggat)},
        })
    selesai_lalu = [w for w in riwayat if minggu_lalu in riwayat[w] and (tahun, minggu) not in riwayat[w]]
    if kode_wilayah is not None:
        selesai_lalu = [w for w in selesai_lalu if w in kode_wilayah]
    # tindak lanjut tertunda
    lewat_qs = Notifikasi.objects.filter(Q(sinyal__mode=mode) | Q(sinyal__isnull=True),
                                        status__in=("baru", "dibaca"), tenggat__lt=sekarang)
    belum_qs = Sinyal.objects.filter(mode=mode, status="baru").exclude(tahun=tahun, minggu=minggu)
    if kode_wilayah is not None:
        lewat_qs = lewat_qs.filter(wilayah_id__in=kode_wilayah)
        belum_qs = belum_qs.filter(wilayah_id__in=kode_wilayah)
    lewat = list(lewat_qs.select_related("wilayah", "sinyal").order_by("tenggat", "pk")[:30])
    belum_ditinjau = list(belum_qs.select_related("wilayah").order_by("-tahun", "-minggu", "pk")[:40])
    sel_baru = [b for b in baris if b["baru"]]
    resmi = [b for b in baris if b["ada_kewaspadaan"]]
    ringkas = {
        "n": len(baris), "n_tiga": sum(1 for b in baris if b["jumlah"] >= 3), "n_baru": len(sel_baru),
        "n_berlanjut": len(baris) - len(sel_baru), "n_selesai": len(selesai_lalu),
        "n_belum_ditinjau": sum(1 for b in baris if b["status_kode"] == "baru"), "n_lewat": len(lewat),
        "n_resmi": len(resmi), "n_eksperimental": len(baris) - len(resmi),
        "n_belum_diverifikasi": sum(1 for b in baris if b["verifikasi_kode"] == "belum"),
        "n_kewaspadaan": sum(1 for b in baris if b["ada_kewaspadaan"]),
    }
    keputusan = []
    if ringkas["n_belum_diverifikasi"]:
        keputusan.append(f"Tetapkan siapa yang memverifikasi {ringkas['n_belum_diverifikasi']} temuan yang belum diverifikasi, dan kapan.")
    if lewat:
        keputusan.append(f"Putuskan eskalasi atau penutupan {len(lewat)} notifikasi yang lewat tenggat tanpa tanggapan.")
    if selesai_lalu:
        keputusan.append(f"Pastikan {len(selesai_lalu)} kab/kota yang tidak lagi bersinyal memang membaik, bukan datanya belum masuk.")
    if kualitas["sementara"] or kualitas["pesan"][1:] if kualitas["sementara"] else kualitas["pesan"]:
        keputusan.append("Perhatikan kualitas data minggu ini sebelum menyimpulkan (minggu sementara atau pelapor rendah).")
    catatan = TinjauanMingguan.objects.filter(mode=mode, tahun=tahun, minggu=minggu).select_related("diperbarui_oleh").first()
    return {"mode": mode, "tahun": tahun, "minggu": minggu, "label": f"{tahun}-W{minggu:02d}", "kualitas": kualitas, "baris": baris,
            "baris_resmi": resmi, "baris_eksperimental": [b for b in baris if not b["ada_kewaspadaan"]],
            "ringkas": ringkas, "keputusan": keputusan, "n_tertunda": len(lewat) + len(belum_ditinjau), "narasi": narasi(ringkas, f"{tahun}-W{minggu:02d}", kualitas), "lewat": lewat, "belum_ditinjau": belum_ditinjau,
            "catatan_rapat": catatan, "tanggal_awal": o}


def narasi(r, label, kualitas):
    """Ringkasan kalimat berbasis aturan (bukan model bahasa), untuk dibacakan di rapat."""
    k = []
    if r["n"] == 0:
        k.append(f"Pada minggu {label} tidak ada kab/kota dengan dua sektor bersinyal atau lebih.")
    else:
        k.append(f"Pada minggu {label} ada {r['n']} kab/kota dengan dua sektor bersinyal atau lebih"
                 + (f", {r['n_tiga']} di antaranya dengan ketiga sektor bersinyal" if r["n_tiga"] else "") + ".")
        k.append(f"{r['n_baru']} baru muncul minggu ini dan {r['n_berlanjut']} berlanjut dari minggu sebelumnya.")
    if r["n"]:
        k.append(f"{r['n_belum_diverifikasi']} dari {r['n']} temuan belum diverifikasi. Menurut Pedoman SKDR, sinyal wajib diverifikasi sebelum dinyatakan benar; "
                 f"{r['n_kewaspadaan']} temuan memuat sinyal kewaspadaan atau indikasi kriteria KLB dari aturan bersumber rujukan.")
    if r["n_selesai"]:
        k.append(f"{r['n_selesai']} kab/kota yang bersinyal lintas sektor minggu lalu tidak lagi bersinyal minggu ini; pastikan itu perbaikan nyata, bukan data yang belum masuk.")
    if r["n_lewat"]:
        k.append(f"{r['n_lewat']} notifikasi koordinasi sudah lewat tenggat tanpa tanggapan dan memerlukan keputusan.")
    if kualitas["sementara"]:
        k.append("Minggu ini masih sementara: angka dapat berubah setelah laporan terlambat masuk.")
    for p in kualitas["pesan"][1:] if kualitas["sementara"] else kualitas["pesan"]:
        k.append(p)
    return k
