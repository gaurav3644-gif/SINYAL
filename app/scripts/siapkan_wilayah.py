"""Menyiapkan data/wilayah_contoh.geojson dari batas kab/kota GADM (versi lama)
yang dipublikasikan di github.com/rifani/geojson-political-indonesia.

Hanya dipakai saat persiapan (butuh shapely); aplikasi tidak butuh shapely.
Hasil: poligon disederhanakan + daftar tetangga (bersinggungan) per wilayah.
"""
import json, sys
from shapely.geometry import shape, mapping

SRC = sys.argv[1] if len(sys.argv) > 1 else "/tmp/gadm_kabkota_raw.json"
# (provinsi GADM, nama GADM) -> (kode Kemendagri, nama resmi, jenis)
PILIH = {
    ("Banten", "Pandeglang"): ("3601", "Kab. Pandeglang", "Kabupaten"),
    ("Banten", "Lebak"): ("3602", "Kab. Lebak", "Kabupaten"),
    ("Banten", "Tangerang"): ("3603", "Kab. Tangerang", "Kabupaten"),
    ("Banten", "Serang"): ("3604", "Kab. Serang", "Kabupaten"),
    ("Banten", "Kota Tangerang"): ("3671", "Kota Tangerang", "Kota"),
    ("Banten", "Cilegon"): ("3672", "Kota Cilegon", "Kota"),
    ("Jawa Barat", "Bogor"): ("3201", "Kab. Bogor", "Kabupaten"),
    ("Jawa Barat", "Sukabumi"): ("3202", "Kab. Sukabumi", "Kabupaten"),
    ("Jawa Barat", "Cianjur"): ("3203", "Kab. Cianjur", "Kabupaten"),
    ("Jawa Barat", "Bandung"): ("3204", "Kab. Bandung", "Kabupaten"),
    ("Jawa Barat", "Purwakarta"): ("3214", "Kab. Purwakarta", "Kabupaten"),
    ("Jawa Barat", "Karawang"): ("3215", "Kab. Karawang", "Kabupaten"),
    ("Jawa Barat", "Bekasi"): ("3216", "Kab. Bekasi", "Kabupaten"),
    ("Jawa Barat", "Kota Bogor"): ("3271", "Kota Bogor", "Kota"),
    ("Jawa Barat", "Kota Sukabumi"): ("3272", "Kota Sukabumi", "Kota"),
    ("Jawa Barat", "Kota Bandung"): ("3273", "Kota Bandung", "Kota"),
    ("Jawa Barat", "Kota Bekasi"): ("3275", "Kota Bekasi", "Kota"),
    ("Jawa Barat", "Depok"): ("3276", "Kota Depok", "Kota"),
    ("Jawa Barat", "Cimahi"): ("3277", "Kota Cimahi", "Kota"),
}
PROV = {"36": "Banten", "32": "Jawa Barat"}

d = json.load(open(SRC))
geoms = {}
for f in d["features"]:
    p = f["properties"]
    key = (p["NAME_1"], p["NAME_2"])
    if key in PILIH:
        geoms[PILIH[key][0]] = shape(f["geometry"]).buffer(0)
assert len(geoms) == len(PILIH), set(v[0] for v in PILIH.values()) - set(geoms)

meta = {v[0]: v for v in PILIH.values()}
out = []
for kode, g in sorted(geoms.items()):
    tetangga = sorted(k for k, h in geoms.items() if k != kode and g.buffer(0.005).intersects(h))
    simp = g.simplify(0.004, preserve_topology=True)
    gj = mapping(simp)
    gj = json.loads(json.dumps(gj), parse_float=lambda x: round(float(x), 4))
    out.append({
        "type": "Feature",
        "properties": {"kode": kode, "nama": meta[kode][1], "jenis": meta[kode][2],
                       "provinsi": PROV[kode[:2]], "tetangga": tetangga},
        "geometry": gj,
    })
fc = {"type": "FeatureCollection",
      "keterangan": "Batas wilayah disederhanakan dari GADM (versi lama, via github.com/rifani/geojson-political-indonesia). "
                    "Perkiraan, BUKAN batas resmi. Kab. Serang mencakup Kota Serang, Kab. Tangerang mencakup Kota Tangerang Selatan, "
                    "Kab. Bandung mencakup Kab. Bandung Barat (pemekaran belum tercermin).",
      "features": out}
json.dump(fc, open("data/wilayah_contoh.geojson", "w"), separators=(",", ":"))
for f in out:
    print(f["properties"]["kode"], f["properties"]["nama"], f["properties"]["tetangga"])
