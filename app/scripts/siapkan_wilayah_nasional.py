"""Siapkan master wilayah NASIONAL (514 kab/kota) untuk aplikasi.

Masukan (unduh sekali, lihat README bagian "Wilayah nasional"):
  1. Kode & nama Kemendagri : github.com/cahyadsn/wilayah  db/wilayah.sql
     (Kepmendagri No 300.2.2-2138 Tahun 2025; lisensi MIT)
  2. Batas kab/kota          : geoBoundaries gbOpen IDN ADM2 (simplified) + ADM1
     (sumber BPS / WFP / OCHA ROAP, tahun 2020; lisensi CC BY 3.0 IGO)

Batas geoBoundaries tidak membawa kode Kemendagri, jadi tiap poligon dicocokkan ke kode
Kemendagri lewat: provinsi (titik representatif poligon di dalam ADM1) + nama + jenis (Kab/Kota),
lalu daftar ganti nama resmi, lalu fuzzy (rapidfuzz >= 85) di provinsi yang sama.
Hasil:
  data/wilayah_nasional.geojson              poligon disederhanakan + tetangga (bersinggungan)
  data/referensi_kemendagri_nasional.json    514 kab/kota + 38 provinsi (dipakai pencocok nama)
  data/catatan_batas_wilayah.md              selisih/catatan pencocokan

Pakai: python scripts/siapkan_wilayah_nasional.py wilayah.sql gb_adm2.geojson gb_adm1.geojson
Butuh shapely + rapidfuzz (hanya saat persiapan).
"""
import json
import re
import sys
from pathlib import Path

from rapidfuzz import fuzz, process
from shapely.geometry import mapping, shape
from shapely.strtree import STRtree

BASE = Path(__file__).resolve().parent.parent
SQL, ADM2, ADM1 = sys.argv[1:4]

ADM1_KE_KODE = {
    "Aceh": ["11"], "North Sumatra": ["12"], "West Sumatra": ["13"], "Riau": ["14"], "Jambi": ["15"],
    "South Sumatra": ["16"], "Bengkulu": ["17"], "Lampung": ["18"], "Bangka-Belitung Islands": ["19"],
    "Riau Islands": ["21"], "Jakarta Special Capital Region": ["31"], "West Java": ["32"], "Central Java": ["33"],
    "Special Region of Yogyakarta": ["34"], "East Java": ["35"], "Banten": ["36"], "Bali": ["51"],
    "West Nusa Tenggara": ["52"], "East Nusa Tenggara": ["53"], "West Kalimantan": ["61"],
    "Central Kalimantan": ["62"], "South Kalimantan": ["63"], "East Kalimantan": ["64"],
    "North Kalimantan": ["65"], "North Sulawesi": ["71"], "Central Sulawesi": ["72"], "South Sulawesi": ["73"],
    "Southeast Sulawesi": ["74"], "Gorontalo": ["75"], "West Sulawesi": ["76"], "Maluku": ["81"],
    "North Maluku": ["82"],
    # Pemekaran 2022: Papua -> Papua, Papua Selatan, Papua Tengah, Papua Pegunungan; Papua Barat -> + Papua Barat Daya
    "Papua": ["91", "93", "94", "95"], "West Papua": ["92", "96"],
}
KAB_BERNAMA_KOTA = {"Kota Baru"}  # Kabupaten Kotabaru (Kalsel), bukan kota
BUKAN_WILAYAH = {"Danau", "Danau Toba", "Hutan", "Waduk Cirata", "Wadung Kedungombo"}  # badan air / kawasan
GANTI_NAMA = {  # nama geoBoundaries (2020) -> nama Kemendagri 2025
    "Toba Samosir": "Toba", "Mamuju Utara": "Pasangkayu", "Maluku Tenggara Barat": "Kepulauan Tanimbar",
    "Siau Tagulandang Biaro": "Kepulauan Siau Tagulandang Biaro", "Kota Baru": "Kotabaru",
    "Pangkajene Dan Kepulauan": "Pangkajene Kepulauan",
}


def norm(s):
    s = s.lower().replace("-", " ")
    s = re.sub(r"\b(kabupaten|kota|kab\.?|adm\.?|administrasi)\b", " ", s)
    return re.sub(r"[^a-z]", "", s)


teks = open(SQL, encoding="utf-8").read()
prov = {k: n for k, n in re.findall(r"\('(\d{2})','([^']+)'\)", teks)}
kab = []
for k, n in re.findall(r"\('(\d{2}\.\d{2})','([^']+)'\)", teks):
    jenis = "Kota" if n.lower().startswith("kota") else "Kabupaten"
    dasar = re.sub(r"^(Kabupaten|Kota)\s+(Adm\.\s*|Administrasi\s+)?", "", n).strip()
    kab.append({"kode": k.replace(".", ""), "nama_resmi": n, "nama": dasar, "jenis": jenis,
                "provinsi": prov[k[:2]], "kp": k[:2]})
print(len(prov), "provinsi;", len(kab), "kab/kota Kemendagri")

adm1 = [(f["properties"]["shapeName"], shape(f["geometry"]).buffer(0)) for f in json.load(open(ADM1))["features"]]
fit = [f for f in json.load(open(ADM2))["features"] if f["properties"]["shapeName"] not in BUKAN_WILAYAH]
tree1 = STRtree([g for _, g in adm1])

hasil, catatan, terpakai = {}, [], set()
belum = []
for f in fit:
    nm = f["properties"]["shapeName"]
    g = shape(f["geometry"]).buffer(0)
    pt = g.representative_point()
    pv = None
    for i in tree1.query(pt):
        if adm1[i][1].contains(pt):
            pv = adm1[i][0]
    if pv is None:  # titik di laut/garis pantai: pakai irisan terbesar
        pv = max(adm1, key=lambda a: a[1].intersection(g).area)[0]
    kodes = ADM1_KE_KODE[pv]
    jenis = "Kota" if nm.startswith("Kota ") and nm not in KAB_BERNAMA_KOTA else "Kabupaten"
    dasar = GANTI_NAMA.get(nm, nm)
    dasar = GANTI_NAMA.get(dasar, dasar)
    kand = [k for k in kab if k["kp"] in kodes and k["jenis"] == jenis and k["kode"] not in terpakai]
    cocok = [k for k in kand if norm(k["nama"]) == norm(dasar)]
    if len(cocok) == 1:
        k = cocok[0]
        if nm in GANTI_NAMA:
            catatan.append(f"- {nm} (geoBoundaries 2020) = {k['nama_resmi']} ({k['kode']}) — ganti nama resmi")
    else:
        belum.append((f, g, nm, kodes, jenis, dasar, pv))
        continue
    terpakai.add(k["kode"])
    hasil[k["kode"]] = (k, g, nm)

for f, g, nm, kodes, jenis, dasar, pv in belum:
    kand = [k for k in kab if k["kp"] in kodes and k["jenis"] == jenis and k["kode"] not in terpakai]
    persis = [k for k in kab if k["jenis"] == jenis and k["kode"] not in terpakai and norm(k["nama"]) == norm(dasar)]
    if len(persis) == 1:  # titik poligon pulau jatuh di luar ADM1 yang disederhanakan -> cari nasional
        k = persis[0]
        terpakai.add(k["kode"])
        hasil[k["kode"]] = (k, g, nm)
        catatan.append(f"- {nm} (geoBoundaries; provinsi terdeteksi {pv}) = {k['nama_resmi']} ({k['kode']}) — nama persis, provinsi dari Kemendagri")
        continue
    pil = {i: norm(k["nama"]) for i, k in enumerate(kand)}
    best = process.extractOne(norm(dasar), pil, scorer=fuzz.ratio)
    if best and best[1] >= 85:
        k = kand[best[2]]
        terpakai.add(k["kode"])
        hasil[k["kode"]] = (k, g, nm)
        catatan.append(f"- {nm} (geoBoundaries) ≈ {k['nama_resmi']} ({k['kode']}) — fuzzy {best[1]:.0f}")
    else:
        catatan.append(f"- TIDAK COCOK: poligon geoBoundaries '{nm}' ({pv}); kandidat terdekat: {best}")

tanpa_poligon = [k for k in kab if k["kode"] not in hasil]
for k in tanpa_poligon:
    catatan.append(f"- Tanpa poligon: {k['nama_resmi']} ({k['kode']}, {k['provinsi']})")
print(len(hasil), "dicocokkan;", len(tanpa_poligon), "tanpa poligon")

kode_urut = sorted(hasil)
geoms = [hasil[k][1] for k in kode_urut]
tree = STRtree(geoms)
out = []
for i, kode in enumerate(kode_urut):
    k, g, nm = hasil[kode]
    gb = g.buffer(0.01)
    tet = sorted(kode_urut[j] for j in tree.query(gb) if j != i and gb.intersects(geoms[j]))
    simp = g.simplify(0.01, preserve_topology=True)
    gj = json.loads(json.dumps(mapping(simp)), parse_float=lambda x: round(float(x), 3))
    c = g.representative_point()
    out.append({"type": "Feature", "properties": {
        "kode": kode, "nama": ("Kab. " if k["jenis"] == "Kabupaten" else "Kota ") + k["nama"],
        "jenis": k["jenis"], "provinsi": k["provinsi"], "tetangga": tet,
        "titik": [round(c.x, 4), round(c.y, 4)], "nama_geoboundaries": nm}, "geometry": gj})

fc = {"type": "FeatureCollection",
      "keterangan": "Batas kab/kota: geoBoundaries gbOpen IDN ADM2 (BPS/WFP/OCHA ROAP, 2020), CC BY 3.0 IGO, "
                    "disederhanakan (toleransi 0,01°). Kode & nama: Kemendagri (Kepmendagri 300.2.2-2138/2025, "
                    "via github.com/cahyadsn/wilayah, MIT). Perkiraan, BUKAN batas resmi Kemendagri/BIG.",
      "features": out}
(BASE / "data" / "wilayah_nasional.geojson").write_text(json.dumps(fc, separators=(",", ":")), encoding="utf-8")
ref = {"keterangan": "Referensi kode & nama kab/kota (514) dan provinsi (38) Kemendagri, Kepmendagri No 300.2.2-2138 "
                     "Tahun 2025 (via github.com/cahyadsn/wilayah, lisensi MIT). Dipakai pencocok nama wilayah.",
       "provinsi": [[k, n] for k, n in sorted(prov.items())],
       "wilayah": [[k["kode"], k["nama"], k["jenis"], k["provinsi"]] for k in kab]}
(BASE / "data" / "referensi_kemendagri_nasional.json").write_text(json.dumps(ref, ensure_ascii=False, indent=0),
                                                                    encoding="utf-8")
(BASE / "data" / "catatan_batas_wilayah.md").write_text(
    "# Catatan pencocokan batas wilayah (geoBoundaries 2020 → kode Kemendagri 2025)\n\n"
    f"- Kab/kota Kemendagri: {len(kab)}; poligon geoBoundaries (tanpa badan air): {len(fit)}; dicocokkan: {len(hasil)}\n"
    f"- Poligon non-administratif dibuang: {', '.join(sorted(BUKAN_WILAYAH))}\n"
    "- Provinsi pemekaran 2022 (Papua Selatan/Tengah/Pegunungan, Papua Barat Daya) tidak ada di ADM1 2020; "
    "kab di sana dicocokkan dengan nama ke provinsi Kemendagri yang baru.\n"
    "- Batas 2020 disederhanakan; garis batas dapat berbeda dari batas resmi Kemendagri/BIG terbaru "
    "(sengketa batas, perubahan pasca-2020). Jangan dipakai untuk keperluan hukum/administratif.\n\n"
    "## Rincian\n" + "\n".join(catatan) + "\n", encoding="utf-8")
print("selesai")
