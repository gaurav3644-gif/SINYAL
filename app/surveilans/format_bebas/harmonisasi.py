"""Analisis file format bebas -> baris kanonik (kode_wilayah, tahun, minggu, [spesies], nilai...)."""
import csv
import hashlib
import io
import re
from collections import Counter, OrderedDict, defaultdict

from ..models import LAPISAN_HEWAN, LAPISAN_LINGKUNGAN, LAPISAN_MANUSIA
from ..sumber import SUMBER
from .kolom import (ABAIKAN, FIELD, baris_catatan, baris_total, deteksi_header, nama_kolom, skor_nama,
                    tebak_kolom)
from .normalisasi import (hasil_lab, kosong, ke_angka, ke_int, minggu_dari_tanggal, norm_spesies, norm_teks,
                          parse_minggu, parse_tanggal)
from .wilayah import Pencocok, nama_lengkap

FORMAT = [("otomatis", "Otomatis"), ("agregat", "Agregat (1 baris = 1 wilayah-minggu)"),
          ("panjang", "Per laporan/kasus (diagregasi per wilayah-minggu)"),
          ("lebar", "Lebar (minggu sebagai kolom)")]
MIN_KOLOM_MINGGU = 4
FIELD_NILAI = ["jumlah_ili", "jumlah_sari", "spesimen_diperiksa", "influenza_positif", "jumlah_sakit",
               "jumlah_mati_mendadak", "sampel_diperiksa", "lab_positif", "curah_hujan_mm", "suhu_rata_c"]


def field_sumber(kode):
    return [k for k, _, _ in SUMBER[kode]["kolom"] if k != "spesies"]


def _bagian_akhir(nama):
    return nama.split(" / ")[-1]


def kolom_minggu(nama_list):
    """{indeks_kolom: (tahun|None, minggu)} untuk header yang berupa minggu/tanggal."""
    hasil = {}
    for c, n in enumerate(nama_list):
        akhir = _bagian_akhir(n)
        pm = parse_minggu(akhir)
        if pm and not re.fullmatch(r"\d{1,2}", akhir.strip()) or (pm and _berurutan(nama_list, c)):
            hasil[c] = pm
            continue
        d = parse_tanggal(akhir, izinkan_serial=False)
        if d:
            hasil[c] = minggu_dari_tanggal(d)
    return hasil if len(hasil) >= MIN_KOLOM_MINGGU else {}


def _berurutan(nama_list, c):
    """Header angka polos (1, 2, 3, ...) hanya dianggap minggu bila ada >= 4 angka berurutan."""
    angka = [ke_int(_bagian_akhir(n)) for n in nama_list]
    for mulai in range(max(0, c - 3), c + 1):
        blok = angka[mulai:mulai + 4]
        if len(blok) == 4 and all(b is not None for b in blok) and all(blok[i + 1] == blok[i] + 1 for i in range(3)):
            return True
    return False


def sidik_format(nama_list, kol_minggu, sumber):
    """Sidik jari format = hash(sumber + himpunan nama kolom ternormalisasi; kolom minggu -> <minggu>)."""
    nn = sorted({("<minggu>" if c in kol_minggu else norm_teks(n)) for c, n in enumerate(nama_list)} - {""})
    return hashlib.sha256((sumber + "|" + "|".join(nn)).encode()).hexdigest()


def kunci_kolom(nama_list):
    """Kunci stabil per kolom: nama ternormalisasi (+#n bila nama sama berulang)."""
    hit, keluar = Counter(), []
    for n in nama_list:
        k = norm_teks(n) or "kolom"
        hit[k] += 1
        keluar.append(k if hit[k] == 1 else f"{k}#{hit[k]}")
    return keluar


def tahun_judul(rows, sampai):
    for r in rows[:sampai]:
        for v in r:
            if isinstance(v, str):
                m = re.search(r"\b(20[0-3]\d)\b", v)
                if m:
                    return int(m[1])
    return None


def _skor_sheet(rows, pencocok):
    if not rows:
        return -1
    h, n = deteksi_header(rows)
    nama = nama_kolom(rows, h, n)
    data = rows[h + n:h + n + 60]
    km = kolom_minggu(nama)
    tebak = tebak_kolom(nama, [[r[c] for r in data] for c in range(len(nama))], pencocok)
    f = {t["field"]: t["keyakinan"] for t in tebak if t["field"]}
    wil = max(f.get("nama_wilayah", 0), f.get("kode_wilayah", 0))
    waktu = max(f.get("tanggal", 0), f.get("minggu", 0), 1.0 if km else 0)
    nilai = max([f.get(k, 0) for k in FIELD_NILAI] + [0.8 if km else 0])
    return wil + waktu + nilai + min(len(data), 50) / 200


def tebak_sumber(pemetaan, nilai_spesies=(), nilai_sumber=()):
    f = set(pemetaan.values())
    for v in nilai_sumber:
        s = norm_teks(v)
        for kode in ("sehatsatli", "isikhnas", "sentinel", "skdr", "size", "chirps", "era5", "bmkg"):
            if kode in s:
                return "sentinel_ili_sari" if kode == "sentinel" else kode
    if f & {"spesies", "jumlah_sakit", "jumlah_mati_mendadak", "sampel_diperiksa", "lab_positif", "hasil_lab"}:
        sp = Counter(norm_spesies(v) for v in nilai_spesies if v)
        return "sehatsatli" if sp and sp.most_common(1)[0][0] == "satwa_liar" else "isikhnas"
    if f & {"spesimen_diperiksa", "influenza_positif"} or {"jumlah_ili", "jumlah_sari"} <= f:
        return "sentinel_ili_sari"
    if "jumlah_ili" in f:
        return "skdr"
    if "jumlah_sari" in f:
        return "size"
    if {"curah_hujan_mm", "suhu_rata_c"} <= f:
        return "bmkg"
    if "curah_hujan_mm" in f:
        return "chirps"
    if "suhu_rata_c" in f:
        return "era5"
    return "skdr"


def analisis(tabel, opsi=None, sumber="otomatis", alias=None, tahun_default=None, pemetaan_tersimpan=None):
    """tabel: {nama_sheet: rows}. opsi: sheet, baris_header (1-based), n_header, format, pemetaan
    ({kunci_kolom: field}), ukuran_lebar, wilayah_manual ({nama_asli: kode|''})."""
    opsi = dict(opsi or {})
    pencocok = Pencocok(alias=alias or {})
    peringatan = []

    # 1) Sheet
    sheets = [s for s, r in tabel.items() if r]
    if not sheets:
        raise ValueError("File tidak berisi data.")
    skor_sheet = {s: round(_skor_sheet(tabel[s], pencocok), 2) for s in sheets}
    sheet = opsi.get("sheet") if opsi.get("sheet") in sheets else max(sheets, key=lambda s: skor_sheet[s])
    rows = tabel[sheet]

    # 2) Header
    h_auto, n_auto = deteksi_header(rows)
    try:
        h = int(opsi["baris_header"]) - 1 if opsi.get("baris_header") else h_auto
        h = min(max(h, 0), len(rows) - 1)
    except (TypeError, ValueError):
        h = h_auto
    n_header = int(opsi.get("n_header") or (n_auto if h == h_auto else 1))
    n_header = 2 if n_header == 2 and h + 1 < len(rows) else 1
    nama = nama_kolom(rows, h, n_header)
    kunci = kunci_kolom(nama)
    header_norm = [norm_teks(v) for v in rows[h]]

    # 3) Baris data (lewati kosong, total, catatan, header berulang)
    data, lewat = [], Counter()
    for i, r in enumerate(rows[h + n_header:], start=h + n_header + 1):
        if all(kosong(v) for v in r):
            lewat["kosong"] += 1
        elif baris_total(r):
            lewat["total/subtotal"] += 1
        elif baris_catatan(r):
            lewat["catatan/judul"] += 1
        elif [norm_teks(v) for v in r] == header_norm:
            lewat["header berulang"] += 1
        else:
            data.append((i, r))
    kol_nilai = [[r[c] for _, r in data[:300]] for c in range(len(nama))]

    # 4) Kolom minggu (format lebar)
    km = kolom_minggu(nama)
    tebakan = tebak_kolom(nama, kol_nilai, pencocok)
    for c in km:
        tebakan[c].update(field=ABAIKAN, keyakinan=1.0, rendah=False, metode="kolom minggu")

    # 5) Pemetaan: koreksi manual > tersimpan (sidik jari) > aturan
    pemetaan, metode = {}, {}
    manual = opsi.get("pemetaan") or {}
    for c, t in enumerate(tebakan):
        k = kunci[c]
        if c in km:
            continue
        if k in manual:
            pemetaan[c] = manual[k]
            metode[c] = "manual" if manual[k] != t["field"] else t["metode"]
        elif pemetaan_tersimpan and k in pemetaan_tersimpan.get("pemetaan", {}):
            pemetaan[c] = pemetaan_tersimpan["pemetaan"][k]
            metode[c] = "tersimpan"
        else:
            pemetaan[c] = t["field"]
            metode[c] = "aturan"
    pemetaan = {c: f for c, f in pemetaan.items() if f in FIELD}
    kolom_dari = {f: c for c, f in pemetaan.items()}

    # 6) Sumber
    nilai_sp = [r[kolom_dari["spesies"]] for _, r in data[:300]] if "spesies" in kolom_dari else []
    nilai_sb = [r[kolom_dari["sumber"]] for _, r in data[:50]] if "sumber" in kolom_dari else []
    sumber_auto = tebak_sumber(pemetaan, nilai_sp, nilai_sb)
    sumber_dipakai = sumber if sumber in SUMBER else sumber_auto
    lapisan = SUMBER[sumber_dipakai]["lapisan"]
    f_sumber = field_sumber(sumber_dipakai)

    # 7) Format
    format_auto = "lebar" if km else "agregat"
    if not km:
        if "tanggal" in kolom_dari:
            format_auto = "panjang"
        elif not any(f in kolom_dari for f in FIELD_NILAI + ["hasil_lab"]):
            format_auto = "panjang"
    fmt = opsi.get("format") if opsi.get("format") in dict(FORMAT) and opsi.get("format") != "otomatis" else format_auto
    if fmt == "lebar" and not km:
        peringatan.append("Format lebar dipilih tetapi tidak ada kolom yang dikenali sebagai minggu; memakai format agregat.")
        fmt = "agregat"

    # Ukuran untuk format lebar
    ukuran = opsi.get("ukuran_lebar") if opsi.get("ukuran_lebar") in f_sumber else None
    if fmt == "lebar" and not ukuran:
        if pemetaan_tersimpan and pemetaan_tersimpan.get("opsi", {}).get("ukuran_lebar") in f_sumber:
            ukuran = pemetaan_tersimpan["opsi"]["ukuran_lebar"]
        else:
            teks = " ".join(str(v) for r in rows[:h + n_header] for v in r if isinstance(v, str))
            teks += " " + " ".join(nama[c].split(" / ")[0] for c in km)
            nn = norm_teks(teks)
            kand = [(max([skor_nama(w, f) for w in nn.split()] + [0]), f) for f in f_sumber]
            kand.sort(reverse=True)
            ukuran = kand[0][1] if kand and kand[0][0] >= 0.9 else f_sumber[0]

    tahun_file = tahun_judul(rows, h) or (int(tahun_default) if tahun_default else None)

    # 8) Wilayah
    manual_wil = opsi.get("wilayah_manual") or {}
    cache = {}
    prov_col = kolom_dari.get("provinsi")

    def wilayah_baris(r):
        if "kode_wilayah" in kolom_dari:
            k = pencocok.cocok_kode(r[kolom_dari["kode_wilayah"]])
            if k:
                return k, None
        if "nama_wilayah" not in kolom_dari:
            v = r[kolom_dari["kode_wilayah"]] if "kode_wilayah" in kolom_dari else None
            return None, (str(v).strip() if not kosong(v) else None)
        raw = r[kolom_dari["nama_wilayah"]]
        if kosong(raw):
            return None, None
        raw = str(raw).strip()
        if raw in manual_wil:
            return (manual_wil[raw] or None), raw
        prov = r[prov_col] if prov_col is not None else None
        kk = (raw, prov)
        if kk not in cache:
            cache[kk] = pencocok.cocokkan(raw, prov)
        return cache[kk]["kode"], raw

    # 9) Bangun rekaman per baris
    rekaman, belum = [], OrderedDict()
    tanpa_waktu = 0
    for no, r in data:
        if "sumber" in kolom_dari and sumber in SUMBER:
            sb = norm_teks(r[kolom_dari["sumber"]])
            kata = "sentinel" if sumber == "sentinel_ili_sari" else sumber
            if sb and any(x in sb for x in ("skdr", "sentinel", "size", "isikhnas", "sehatsatli", "chirps", "era5", "bmkg")) \
                    and kata not in sb:
                lewat["sumber lain"] += 1
                continue
        if "nama_wilayah" in kolom_dari and not kosong(r[kolom_dari["nama_wilayah"]]) \
                and manual_wil.get(str(r[kolom_dari["nama_wilayah"]]).strip(), None) == "":
            lewat["wilayah diabaikan analis"] += 1
            continue
        kode, raw = wilayah_baris(r)
        if kode is None and raw:
            info = belum.setdefault(raw, {"jumlah": 0, **(cache.get((raw, r[prov_col] if prov_col is not None else None))
                                                           or {"metode": "tidak cocok", "saran": []})})
            info["jumlah"] += 1
        sp = None
        if "spesies" in kolom_dari:
            v = r[kolom_dari["spesies"]]
            sp = norm_spesies(v) or (str(v).strip() if not kosong(v) else None)
        elif lapisan == LAPISAN_HEWAN:
            sp = "satwa_liar" if sumber_dipakai == "sehatsatli" else "unggas"
        tahun_baris = ke_int(r[kolom_dari["tahun"]]) if "tahun" in kolom_dari else None
        nilai = {}
        for f in FIELD_NILAI:
            if f in kolom_dari:
                nilai[f] = ke_angka(r[kolom_dari[f]])
        lab = hasil_lab(r[kolom_dari["hasil_lab"]]) if "hasil_lab" in kolom_dari else None
        dasar = {"kode": kode or (f"?{raw}" if raw else ""), "spesies": sp, "baris": no, "lab": lab}
        if fmt == "lebar":
            for c, (ty, wk) in km.items():
                v = ke_angka(r[c])
                if v is None and kosong(r[c]):
                    continue
                t = ty or tahun_baris or tahun_file
                rekaman.append({**dasar, "tahun": t, "minggu": wk, "nilai": {ukuran: v if v is not None else r[c]}})
            continue
        t = w = None
        if "tanggal" in kolom_dari:
            d = parse_tanggal(r[kolom_dari["tanggal"]], izinkan_serial=True)
            if d:
                t, w = minggu_dari_tanggal(d)
        if w is None and "minggu" in kolom_dari:
            pm = parse_minggu(r[kolom_dari["minggu"]])
            if pm:
                t, w = (pm[0] or tahun_baris or tahun_file), pm[1]
        if w is None:
            tanpa_waktu += 1
        rekaman.append({**dasar, "tahun": t, "minggu": w, "nilai": nilai})

    # 10) Agregasi
    hewan = lapisan == LAPISAN_HEWAN
    hitung_baris = None
    if fmt == "panjang":
        utama = [f for f in f_sumber if f in kolom_dari]
        if not utama and "hasil_lab" not in kolom_dari:
            hitung_baris = {LAPISAN_MANUSIA: f_sumber[0], LAPISAN_HEWAN: "jumlah_sakit"}.get(lapisan)
        grup = OrderedDict()
        for rk in rekaman:
            kk = (rk["kode"], rk["tahun"], rk["minggu"], rk["spesies"] if hewan else None)
            g = grup.setdefault(kk, {"n": 0, "jumlah": defaultdict(float), "isi": defaultdict(int), "suhu": [],
                                     "uji": 0, "pos": 0})
            g["n"] += 1
            for f, v in rk["nilai"].items():
                if isinstance(v, (int, float)):
                    if f == "suhu_rata_c":
                        g["suhu"].append(v)
                    else:
                        g["jumlah"][f] += v
                        g["isi"][f] += 1
            if rk["lab"]:
                g["uji"] += 1
                g["pos"] += rk["lab"] == "positif"
        keluaran = []
        for (kode, t, w, sp), g in grup.items():
            nilai = {f: _rapi(g["jumlah"][f]) for f in g["isi"]}
            if g["suhu"]:
                nilai["suhu_rata_c"] = round(sum(g["suhu"]) / len(g["suhu"]), 2)
            if hitung_baris:
                nilai[hitung_baris] = g["n"]
            if "hasil_lab" in kolom_dari:
                uji_f, pos_f = ("sampel_diperiksa", "lab_positif") if hewan else ("spesimen_diperiksa", "influenza_positif")
                if g["uji"]:
                    nilai.setdefault(uji_f, g["uji"])
                    nilai.setdefault(pos_f, g["pos"])
            keluaran.append({"kode": kode, "tahun": t, "minggu": w, "spesies": sp, "nilai": nilai, "n_baris": g["n"]})
    else:
        keluaran = []
        for rk in rekaman:
            nilai = dict(rk["nilai"])
            if "hasil_lab" in kolom_dari and rk["lab"]:
                uji_f, pos_f = ("sampel_diperiksa", "lab_positif") if hewan else ("spesimen_diperiksa", "influenza_positif")
                nilai.setdefault(uji_f, 1)
                nilai.setdefault(pos_f, int(rk["lab"] == "positif"))
            keluaran.append({**rk, "nilai": nilai, "n_baris": 1})

    # 11) Kanonik
    header = ["kode_wilayah", "tahun", "minggu"] + (["spesies"] if hewan else []) + f_sumber
    kanonik = []
    for k in keluaran:
        baris = {"kode_wilayah": k["kode"], "tahun": k["tahun"] or "", "minggu": k["minggu"] or ""}
        if hewan:
            baris["spesies"] = k["spesies"] or ""
        for f in f_sumber:
            v = k["nilai"].get(f)
            baris[f] = "" if v is None else _rapi(v)
        kanonik.append(baris)

    # 12) Peringatan
    if not ({"nama_wilayah", "kode_wilayah"} & set(kolom_dari)):
        peringatan.append("Tidak ada kolom wilayah (kode atau nama kab/kota) yang terpetakan.")
    if fmt != "lebar" and not ({"tanggal", "minggu"} & set(kolom_dari)):
        peringatan.append("Tidak ada kolom tanggal atau minggu yang terpetakan.")
    if tanpa_waktu:
        peringatan.append(f"{tanpa_waktu} baris tanpa tanggal/minggu yang dapat dibaca (akan ditolak saat validasi).")
    if any(k["tahun"] in (None, "") for k in keluaran) and not tahun_file:
        peringatan.append("Tahun tidak ditemukan untuk sebagian baris; isi 'Tahun bawaan' atau petakan kolom tahun.")
    pii = [tebakan[c]["nama"] for c in range(len(nama)) if tebakan[c]["pii"]]
    if pii:
        peringatan.append("Kolom yang tampak berisi data pribadi terdeteksi (" + ", ".join(pii) +
                          "). Kolom ini TIDAK diimpor; pertimbangkan meminta ekspor agregat dari sumber.")
    tak_terpakai = [FIELD[f][0] for f in kolom_dari if f in FIELD_NILAI and f not in f_sumber]
    if tak_terpakai:
        peringatan.append(f"Kolom terpetakan yang tidak dipakai untuk sumber {SUMBER[sumber_dipakai]['nama']}: "
                          + ", ".join(tak_terpakai) + ".")
    if hitung_baris:
        peringatan.append(f"Tidak ada kolom jumlah: setiap baris dihitung sebagai 1 ({FIELD[hitung_baris][0]}).")

    kolom = []
    for c, t in enumerate(tebakan):
        f = pemetaan.get(c, ABAIKAN) if c not in km else ABAIKAN
        kyk = t["skor"].get(f, 0) if f else (t["keyakinan"] if c in km else t["abaikan_skor"])
        kolom.append({
            "indeks": c, "kunci": kunci[c], "nama": t["nama"], "field": f, "tebakan": t["field"],
            "keyakinan": round(kyk, 2), "rendah": bool(f) and kyk < 0.7 and metode.get(c) == "aturan",
            "metode": "kolom minggu" if c in km else metode.get(c, "aturan"), "kandidat": t["kandidat"],
            "pii": t["pii"], "minggu": km.get(c), "sampel": [_tampil(r[c]) for _, r in data[:3]],
        })
    for raw, info in belum.items():
        info["saran"] = [(k, nama_lengkap(k)) for k in info.get("saran", [])]
    return {
        "sheets": [(s, skor_sheet[s], len(tabel[s])) for s in sheets], "sheet": sheet,
        "baris_header": h + 1, "n_header": n_header, "baris_header_auto": h_auto + 1,
        "kolom": kolom, "kolom_minggu": km, "format": fmt, "format_auto": format_auto,
        "sumber": sumber_dipakai, "sumber_auto": sumber_auto, "ukuran_lebar": ukuran, "tahun_file": tahun_file,
        "header_kanonik": header, "kanonik": kanonik, "jumlah_baris_data": len(data), "dilewati": dict(lewat),
        "belum_cocok": belum, "peringatan": peringatan,
        "sidik": sidik_format(nama, km, sumber_dipakai),
        "pemetaan_kunci": {kunci[c]: f for c, f in pemetaan.items()},
    }


def _rapi(v):
    if isinstance(v, float) and v.is_integer():
        return int(v)
    if isinstance(v, float):
        return round(v, 2)
    return v


def _tampil(v):
    if v is None:
        return ""
    if hasattr(v, "strftime"):
        return v.strftime("%Y-%m-%d")
    s = str(v)
    return s if len(s) <= 40 else s[:37] + "…"


def ke_csv(hasil):
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=hasil["header_kanonik"], lineterminator="\n")
    w.writeheader()
    w.writerows(hasil["kanonik"])
    return buf.getvalue().encode("utf-8")
