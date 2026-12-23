"""Tampilkan kesehatan tiap konektor data. Kode keluar 1 bila ada yang 'perlu perhatian' (cocok untuk cron atau pemantauan)."""
from django.core.management.base import BaseCommand

from surveilans import kesehatan as K


class Command(BaseCommand):
    help = "Kesehatan konektor: sehat, dengan catatan, atau perlu perhatian (kode keluar 1 bila ada yang perlu perhatian)."

    def handle(self, *a, **o):
        daftar = K.kesehatan_semua()
        for d in daftar:
            tanda = {"baik": "OK ", "catatan": "~  ", "perhatian": "!! "}[d["tingkat"]]
            ket = "; ".join(d["alasan"]) or (f"data s.d. {d['data_akhir']}" if d["data_akhir"] else "")
            self.stdout.write(f"{tanda}{d['kode']:<16} {d['status']:<16} {ket}")
        r = K.ringkas(daftar)
        self.stdout.write(f"\n{len(r['baik'])} sehat, {len(r['catatan'])} dengan catatan, {len(r['perhatian'])} perlu perhatian.")
        if r["perhatian"]:
            raise SystemExit(1)
