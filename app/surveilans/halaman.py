"""Pembagian daftar panjang menjadi halaman-halaman kecil agar layar tidak berat."""


def halamani(request, daftar, per=50):
    """Kembalikan (potongan_daftar, info) untuk parameter ?hal= ; info dipakai oleh templat _halaman.html."""
    total = len(daftar)
    jumlah = max(1, -(-total // per))
    try:
        hal = int(request.GET.get("hal", 1))
    except ValueError:
        hal = 1
    hal = min(max(hal, 1), jumlah)
    awal = (hal - 1) * per
    q = request.GET.copy()
    q.pop("hal", None)
    info = {"hal": hal, "jumlah": jumlah, "total": total, "per": per,
            "dari": awal + 1 if total else 0, "sampai": min(awal + per, total),
            "qs": q.urlencode(), "sebelum": hal - 1, "sesudah": hal + 1,
            "ada_sebelum": hal > 1, "ada_sesudah": hal < jumlah}
    return daftar[awal:awal + per], info
