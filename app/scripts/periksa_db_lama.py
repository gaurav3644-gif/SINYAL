"""Dipanggil oleh .bat SEBELUM migrate. Tanpa Django (hanya sqlite3 bawaan Python).

Basis data dari versi laptop lama (skema migrasi `0003_data_publik_konektor`, cakupan 19 kab/kota) tidak cocok
dengan skema versi gabungan (`0003_data_publik`, 514 kab/kota). Bila ditemukan, berkasnya DIGANTI NAMA
(bukan dihapus) menjadi <nama>.versi-lama-<waktu>.sqlite3, lalu .bat membangun basis data baru.
Pakai: python scripts/periksa_db_lama.py <berkas.sqlite3> [...]
"""
import sqlite3
import sys
import time
from pathlib import Path

LAMA = {"0003_data_publik_konektor"}


def periksa(p: Path):
    if not p.exists():
        return
    try:
        con = sqlite3.connect(p)
        try:
            nama = {r[0] for r in con.execute("SELECT name FROM django_migrations WHERE app='surveilans'")}
        finally:
            con.close()
    except sqlite3.Error:
        return
    if nama & LAMA:
        baru = p.with_name(f"{p.stem}.versi-lama-{time.strftime('%Y%m%d-%H%M%S')}{p.suffix}")
        for ext in ("-wal", "-shm"):
            q = Path(str(p) + ext)
            if q.exists():
                q.rename(Path(str(baru) + ext))
        p.rename(baru)
        print(f"[info] {p.name} berasal dari versi lama (skema tidak cocok) -> disimpan sebagai {baru.name}. "
              "Basis data baru akan dibuat.")


if __name__ == "__main__":
    for a in sys.argv[1:]:
        periksa(Path(a))
