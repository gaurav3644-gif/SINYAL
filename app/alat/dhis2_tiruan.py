"""Server DHIS2 TIRUAN (lokal) untuk menguji konektor DHIS2 melalui HTTP sungguhan tanpa instansi nyata dan tanpa kredensial siapa pun.

    python alat/dhis2_tiruan.py [--port 8765] [--token tiruan-token-uji]

Menyediakan GET /api/organisationUnits.json dan GET /api/dataValueSets.json (dengan potongan tanggal dan kolom storedBy seperti DHIS2
nyata), hanya bila header `Authorization: ApiToken <token>` cocok. Datanya buatan komputer dan deterministik: BUKAN data nyata.
Pemetaan yang cocok: data/dhis2_pemetaan.tiruan.json.
"""
import argparse
import json
from datetime import date, timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlparse

UNIT = [{"id": "OU_BDG", "code": "3273", "displayName": "Kota Bandung"}, {"id": "OU_BGR", "code": "3201", "displayName": "Kab. Bogor"},
        {"id": "OU_LUAR", "code": "9999", "displayName": "Di luar master"}, {"id": "OU_AKAR", "code": "ID", "displayName": "Indonesia (tiruan)"}]
SETS = [{"id": "DS_MINGGUAN", "displayName": "Laporan mingguan (tiruan)", "periodType": "Weekly",
         "dataSetElements": [{"dataElement": {"id": "DE_ILI", "displayName": "Kasus ILI", "valueType": "INTEGER_ZERO_OR_POSITIVE"}},
                             {"dataElement": {"id": "DE_HUJAN", "displayName": "Curah hujan", "valueType": "NUMBER"}}]},
        {"id": "DS_BULANAN", "displayName": "Laporan bulanan (tiruan)", "periodType": "Monthly", "dataSetElements": []}]
# (unit, data element, kategori) -> fungsi nilai per minggu ke-i
DATA = [("OU_BDG", "DE_ILI", "TOTAL", lambda i: 20 + (i % 5)), ("OU_BGR", "DE_ILI", "TOTAL", lambda i: 30 + (i % 7)),
        ("OU_BDG", "DE_SARI", "TOTAL", lambda i: 3 + (i % 3)), ("OU_BDG", "DE_SARI", "LAKI", lambda i: 99),
        ("OU_BGR", "DE_UNGGAS_MATI", "X", lambda i: 1 + (i % 2)), ("OU_BDG", "DE_HUJAN", "X", lambda i: 40 + 3 * (i % 4)),
        ("OU_TIDAK_DIPETAKAN", "DE_ILI", "TOTAL", lambda i: 5)]


def nilai(awal, akhir):
    hasil = []
    senin = awal - timedelta(days=awal.weekday())
    while senin <= akhir:
        t, w, _ = senin.isocalendar()
        for ou, de, coc, f in DATA:
            hasil.append({"dataElement": de, "period": f"{t}W{w}", "orgUnit": ou, "categoryOptionCombo": coc,
                          "attributeOptionCombo": "AOC", "value": str(f(w)), "storedBy": "pengguna.tiruan", "comment": "tiruan"})
        hasil.append({"dataElement": "DE_ILI", "period": f"{t}{senin.month:02d}", "orgUnit": "OU_BDG", "categoryOptionCombo": "TOTAL",
                      "value": "7", "storedBy": "pengguna.tiruan"})            # periode bulanan: harus dilewati
        senin += timedelta(days=7)
    return hasil


def buat(token):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _kirim(self, kode, isi):
            b = json.dumps(isi).encode()
            self.send_response(kode)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(b)))
            self.end_headers()
            self.wfile.write(b)

        def do_GET(self):
            if self.headers.get("Authorization") != f"ApiToken {token}":
                return self._kirim(401, {"httpStatus": "Unauthorized", "message": "token salah"})
            u = urlparse(self.path)
            q = parse_qs(u.query)
            if u.path == "/api/organisationUnits.json":
                return self._kirim(200, {"organisationUnits": [x for x in UNIT if x["id"] == "OU_AKAR"] if q.get("level") else UNIT})
            if u.path == "/api/dataSets.json":
                return self._kirim(200, {"dataSets": SETS})
            if u.path == "/api/dataValueSets.json":
                a, b = date.fromisoformat(q["startDate"][0]), date.fromisoformat(q["endDate"][0])
                return self._kirim(200, {"dataValues": nilai(a, b)})
            return self._kirim(404, {"message": "tidak ada"})
    return H


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--token", default="tiruan-token-uji")
    a = p.parse_args()
    print(f"DHIS2 tiruan di http://127.0.0.1:{a.port} (token: {a.token}). Ctrl+C untuk berhenti.")
    HTTPServer(("127.0.0.1", a.port), buat(a.token)).serve_forever()
