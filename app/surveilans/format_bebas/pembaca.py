"""Membaca CSV / XLSX / XLS menjadi tabel mentah per sheet (list baris berisi nilai sel).

Sel gabungan (merged) diisi dengan nilai sel kiri-atasnya, sehingga header bertingkat
dan nama wilayah yang digabung vertikal tetap terbaca di setiap baris.
"""
import csv
import io

MAKS_BARIS = 100000
MAKS_KOLOM = 200


class KesalahanBaca(Exception):
    pass


def _rapikan(rows):
    rows = [list(r[:MAKS_KOLOM]) for r in rows[:MAKS_BARIS]]
    lebar = 0
    for r in rows:
        for i in range(len(r) - 1, -1, -1):
            v = r[i]
            if v is not None and not (isinstance(v, str) and not v.strip()):
                lebar = max(lebar, i + 1)
                break
    rows = [(r + [None] * lebar)[:lebar] for r in rows]
    while rows and all(v is None or (isinstance(v, str) and not v.strip()) for v in rows[-1]):
        rows.pop()
    return rows


def baca_csv(isi: bytes):
    for enc in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            teks = isi.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    contoh = "\n".join(teks.splitlines()[:30])
    try:
        delim = csv.Sniffer().sniff(contoh, delimiters=",;\t|").delimiter
    except csv.Error:
        delim = max([",", ";", "\t", "|"], key=contoh.count)
    rows = [[c if c.strip() else None for c in r] for r in csv.reader(io.StringIO(teks), delimiter=delim)]
    return {"CSV": _rapikan(rows)}


def baca_xlsx(isi: bytes):
    from openpyxl import load_workbook

    try:
        wb = load_workbook(io.BytesIO(isi), data_only=True)  # data_only: nilai hasil rumus
    except Exception as e:  # noqa: BLE001
        raise KesalahanBaca(f"File Excel tidak dapat dibaca: {e}")
    hasil = {}
    for ws in wb.worksheets:
        if ws.sheet_state != "visible":
            continue
        rows = [list(r) for r in ws.iter_rows(values_only=True, max_row=MAKS_BARIS)]
        for rng in ws.merged_cells.ranges:
            v = ws.cell(rng.min_row, rng.min_col).value
            for r in range(rng.min_row, min(rng.max_row, len(rows)) + 1):
                for c in range(rng.min_col, rng.max_col + 1):
                    if c - 1 < len(rows[r - 1]):
                        rows[r - 1][c - 1] = v
        hasil[ws.title] = _rapikan(rows)
    return hasil


def baca_xls(isi: bytes):
    import xlrd

    try:
        wb = xlrd.open_workbook(file_contents=isi, formatting_info=True)
    except Exception as e:  # noqa: BLE001
        raise KesalahanBaca(f"File .xls tidak dapat dibaca: {e}")
    hasil = {}
    for sh in wb.sheets():
        rows = []
        for r in range(min(sh.nrows, MAKS_BARIS)):
            baris = []
            for c in range(sh.ncols):
                cell = sh.cell(r, c)
                v = cell.value
                if cell.ctype == xlrd.XL_CELL_DATE:
                    v = xlrd.xldate.xldate_as_datetime(v, wb.datemode)
                elif cell.ctype == xlrd.XL_CELL_EMPTY or v == "":
                    v = None
                elif isinstance(v, float) and v.is_integer():
                    v = int(v)
                baris.append(v)
            rows.append(baris)
        for r0, r1, c0, c1 in sh.merged_cells:
            v = rows[r0][c0] if r0 < len(rows) else None
            for r in range(r0, min(r1, len(rows))):
                for c in range(c0, c1):
                    rows[r][c] = v
        hasil[sh.name] = _rapikan(rows)
    return hasil


def baca_berkas(nama: str, isi: bytes):
    n = nama.lower()
    if n.endswith(".csv") or n.endswith(".txt"):
        return baca_csv(isi)
    if n.endswith(".xlsx") or n.endswith(".xlsm"):
        return baca_xlsx(isi)
    if n.endswith(".xls"):
        return baca_xls(isi)
    raise KesalahanBaca("Format file tidak didukung (gunakan .csv, .xlsx, atau .xls).")
