"""Fungsi normalisasi teks, angka, tanggal, minggu, dan spesies."""
import re
import unicodedata
from datetime import date, datetime, timedelta

BULAN = {
    "januari": 1, "jan": 1, "january": 1,
    "februari": 2, "feb": 2, "pebruari": 2, "peb": 2, "february": 2,
    "maret": 3, "mar": 3, "march": 3,
    "april": 4, "apr": 4,
    "mei": 5, "may": 5,
    "juni": 6, "jun": 6, "june": 6,
    "juli": 7, "jul": 7, "july": 7,
    "agustus": 8, "agu": 8, "agt": 8, "ags": 8, "agus": 8, "aug": 8, "august": 8,
    "september": 9, "sep": 9, "sept": 9,
    "oktober": 10, "okt": 10, "oct": 10, "october": 10,
    "november": 11, "nov": 11, "nop": 11, "nopember": 11,
    "desember": 12, "des": 12, "dec": 12, "december": 12,
}
EXCEL_EPOCH = date(1899, 12, 30)
SERIAL_MIN, SERIAL_MAX = 36526, 51136  # 2000-01-01 .. 2039-12-31


def norm_teks(s):
    """huruf kecil, tanpa aksen/tanda baca, spasi tunggal."""
    if s is None:
        return ""
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode()
    s = re.sub(r"[^0-9a-zA-Z]+", " ", s.lower())
    return re.sub(r"\s+", " ", s).strip()


def kosong(v):
    return v is None or (isinstance(v, str) and v.strip() in ("", "-", "--", "n/a", "NA", "#N/A"))


def ke_angka(v):
    """Angka dari sel; dukung '1.234' (ribuan), '12,5' (desimal koma). None bila bukan angka."""
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return v
    if isinstance(v, (date, datetime)):
        return None
    s = str(v).strip().replace(" ", "").replace("\u00a0", "")
    if s in ("", "-"):
        return None
    if re.fullmatch(r"-?\d{1,3}(\.\d{3})+", s):          # 1.234 / 12.345.678
        s = s.replace(".", "")
    elif re.fullmatch(r"-?\d{1,3}(\.\d{3})+,\d+", s):    # 1.234,5
        s = s.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"-?\d{1,3}(,\d{3})+\.\d+", s):    # 1,234.5
        s = s.replace(",", "")
    elif re.fullmatch(r"-?\d+,\d+", s):                  # 12,5
        s = s.replace(",", ".")
    try:
        f = float(s)
    except ValueError:
        return None
    return int(f) if f.is_integer() and "." not in s else f


def ke_int(v):
    a = ke_angka(v)
    if a is None:
        return None
    if isinstance(a, float) and not a.is_integer():
        return None
    return int(a)


def parse_tanggal(v, izinkan_serial=True):
    """Kembalikan date atau None. Dukung datetime, serial Excel, '14 September 2026',
    '14-Sep-26', '14/09/2026' (D/M/Y), '2026-09-14'."""
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    if isinstance(v, (int, float)):
        if izinkan_serial and SERIAL_MIN <= v <= SERIAL_MAX:
            return EXCEL_EPOCH + timedelta(days=int(v))
        return None
    s = str(v).strip().lower()
    if not s:
        return None
    m = re.fullmatch(r"(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})(?:[ t].*)?", s)
    if m:
        return _aman(int(m[1]), int(m[2]), int(m[3]))
    m = re.fullmatch(r"(\d{1,2})[-/.](\d{1,2})[-/.](\d{2,4})(?: .*)?", s)
    if m:
        y = int(m[3])
        y = y + 2000 if y < 100 else y
        return _aman(y, int(m[2]), int(m[1]))
    m = re.fullmatch(r"(?:[a-z]+,?\s+)?(\d{1,2})[\s\-/.]+([a-z]+)\.?[\s\-/.]+(\d{2,4})", s)
    if m and m[2] in BULAN:
        y = int(m[3])
        y = y + 2000 if y < 100 else y
        return _aman(y, BULAN[m[2]], int(m[1]))
    if re.fullmatch(r"\d{5}(\.0)?", s) and izinkan_serial:
        return parse_tanggal(float(s), True)
    return None


def _aman(y, m, d):
    try:
        if 2000 <= y <= 2039:
            return date(y, m, d)
    except ValueError:
        pass
    return None


def parse_minggu(v):
    """Kembalikan (tahun|None, minggu) atau None. Dukung 12, 'W12', 'M12', 'Minggu ke-12', 'Mg 12', '2026-W12'."""
    if v is None or isinstance(v, bool) or isinstance(v, (date, datetime)):
        return None
    if isinstance(v, (int, float)):
        if float(v).is_integer() and 1 <= v <= 53:
            return (None, int(v))
        return None
    s = norm_teks(v)
    m = re.fullmatch(r"(20\d\d) ?w ?(\d{1,2})", s) or re.fullmatch(r"(20\d\d) (?:minggu|mg|m|week|w) ?(?:ke )?(\d{1,2})", s)
    if m and 1 <= int(m[2]) <= 53:
        return (int(m[1]), int(m[2]))
    m = re.fullmatch(r"(?:minggu|mgg|mg|m|week|wk|w|epi week|minggu epid|me)? ?(?:ke )?(\d{1,2})(?: (20\d\d))?", s)
    if m and 1 <= int(m[1]) <= 53:
        return (int(m[2]) if m[2] else None, int(m[1]))
    return None


def minggu_dari_tanggal(d):
    t, m, _ = d.isocalendar()
    return t, m


SPESIES_KATA = [
    ("satwa_liar", ["kelelawar", "codot", "kalong", "primata", "monyet", "kera", "satwa liar", "satwa", "burung liar",
                    "musang", "trenggiling", "wildlife", "bat"]),
    ("unggas", ["unggas", "ayam", "itik", "bebek", "entok", "mentok", "puyuh", "angsa", "burung", "merpati",
                "poultry", "chicken", "duck", "kalkun"]),
    ("babi", ["babi", "pig", "swine", "celeng"]),
    ("lainnya", ["sapi", "kambing", "domba", "kerbau", "kuda", "anjing", "kucing", "lainnya", "lain"]),
]


def norm_spesies(v):
    s = norm_teks(v)
    if not s:
        return None
    if s in ("satwa liar", "satwa_liar"):
        return "satwa_liar"
    for kode, kata in SPESIES_KATA:
        for k in kata:
            if re.search(rf"\b{k}", s):
                return kode
    return None


def hasil_lab(v):
    """'positif'/'negatif'/None dari teks hasil lab."""
    s = norm_teks(v)
    if not s or s in ("belum ada", "belum", "menunggu", "proses", "tidak diperiksa", "td"):
        return None
    if re.search(r"\b(negatif|neg|negative|tidak terdeteksi|not detected)\b", s) or str(v).strip() == "-":
        return "negatif"
    if re.search(r"\b(positif|pos|positive|terdeteksi|detected|reaktif)\b", s) or str(v).strip() == "+":
        return "positif"
    return None
