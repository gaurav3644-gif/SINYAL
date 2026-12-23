"""Titik (lintang, bujur) -> kab/kota yang memuatnya, dari poligon GeoJSON di Wilayah. Tanpa dependensi (ray casting)."""


def _dalam_cincin(x, y, cincin):
    dalam = False
    n = len(cincin)
    j = n - 1
    for i in range(n):
        xi, yi = cincin[i][0], cincin[i][1]
        xj, yj = cincin[j][0], cincin[j][1]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            dalam = not dalam
        j = i
    return dalam


def _dalam_poligon(x, y, poligon):
    """poligon = [cincin_luar, lubang1, ...]; titik di dalam bila di luar-cincin dan tidak di lubang."""
    if not _dalam_cincin(x, y, poligon[0]):
        return False
    return not any(_dalam_cincin(x, y, lubang) for lubang in poligon[1:])


def _poligon_list(geom):
    if geom.get("type") == "Polygon":
        return [geom["coordinates"]]
    if geom.get("type") == "MultiPolygon":
        return geom["coordinates"]
    return []


def _kotak(polys):
    xs = [p[0] for poly in polys for cin in poly[:1] for p in cin]
    ys = [p[1] for poly in polys for cin in poly[:1] for p in cin]
    return (min(xs), min(ys), max(xs), max(ys)) if xs else None


def bangun_indeks(wilayah):
    """wilayah: iterable objek dengan .kode dan .geojson -> [(kode, kotak, poligon_list)] untuk dicari berulang."""
    out = []
    for w in wilayah:
        polys = _poligon_list(w.geojson or {})
        kotak = _kotak(polys)
        if kotak:
            out.append((w.kode, kotak, polys))
    return out


def kode_wilayah(lat, lon, indeks):
    """Kode kab/kota yang memuat titik, atau None (mis. di laut/di luar master). Bila tumpang tindih, yang pertama."""
    for kode, (x0, y0, x1, y1), polys in indeks:
        if not (x0 <= lon <= x1 and y0 <= lat <= y1):
            continue
        if any(_dalam_poligon(lon, lat, p) for p in polys):
            return kode
    return None
