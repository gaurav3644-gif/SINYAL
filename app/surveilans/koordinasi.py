"""Koordinasi lintas sektor di tingkat kab/kota: notifikasi dari satu domain sinyal ke domain lain."""
from .models import LAPISAN_CHOICES, Notifikasi
from .peran import bisa_analisis

DOMAIN = dict(LAPISAN_CHOICES)


def profil(user):
    if not user.is_authenticated:
        return None
    return getattr(user, "profil_koordinasi", None)


def _cakupan(p):
    """Kode kab/kota yang dicakup: daftar eksplisit + semua kab/kota di provinsi yang ditugaskan (hierarki).
    Himpunan kosong = SEMUA kab/kota, tetapi hanya bila tidak ada penugasan sama sekali; penugasan yang tidak cocok dengan
    master wilayah menghasilkan himpunan yang tidak cocok apa pun (jangan membuka semua wilayah secara tak sengaja)."""
    from django.db.models import Q

    from .models import Wilayah
    kode = set(p.wilayah.values_list("kode", flat=True))
    provinsi = [x.strip() for x in (p.provinsi_kode or "").split(",") if x.strip()]
    if provinsi:
        q = Q()
        for x in provinsi:
            q |= Q(kode__startswith=x)
        kode |= set(Wilayah.objects.filter(q).values_list("kode", flat=True))
    if (provinsi or p.pk and p.wilayah.exists()) and not kode:
        return {"-"}
    return kode


def lingkup_pengguna(user):
    """Hierarki daerah: None = nasional (analis, admin, atau penugasan tanpa batas wilayah); selain itu himpunan kode kab/kota
    (kab/kota tunggal, atau seluruh kab/kota sebuah provinsi)."""
    if bisa_analisis(user):
        return None
    p = profil(user)
    if p is None:
        return None   # pembaca tanpa penugasan: baca saja, semua wilayah
    c = _cakupan(p)
    return c or None


def tingkat_cakupan(user):
    """'nasional' | 'provinsi' | 'kabkota' (untuk label)."""
    c = lingkup_pengguna(user)
    if c is None:
        return "nasional"
    return "kabkota" if len(c) == 1 else "provinsi"


def bisa_kirim(user, wilayah_kode):
    if bisa_analisis(user):
        return True
    p = profil(user)
    if p is None:
        return False
    c = _cakupan(p)
    return not c or wilayah_kode in c


def domain_pengirim(user, pilihan=None):
    """Domain asal: dari profil; analis tanpa profil memilih sendiri."""
    p = profil(user)
    if p:
        return p.domain
    return pilihan if pilihan in DOMAIN else None


def qs_masuk(user):
    qs = Notifikasi.objects.select_related("sinyal", "wilayah", "dibuat_oleh", "ditanggapi_oleh")
    if bisa_analisis(user):
        return qs
    p = profil(user)
    if p is None:
        return qs.none()
    qs = qs.filter(ke_domain=p.domain)
    c = _cakupan(p)
    return qs.filter(wilayah_id__in=c) if c else qs


def qs_keluar(user):
    qs = Notifikasi.objects.select_related("sinyal", "wilayah", "dibuat_oleh", "ditanggapi_oleh")
    return qs if bisa_analisis(user) else qs.filter(dibuat_oleh=user)


def jumlah_baru(user):
    if not user.is_authenticated:
        return 0
    return qs_masuk(user).filter(status="baru").count()


def notifikasi_otomatis(mode):
    """Setelah skor dihitung: untuk sinyal skor >= 2 pada minggu yang sudah stabil, beri tahu domain yang BELUM aktif.

    - Hanya NOTIF_OTOMATIS_MINGGU minggu terakhir (bukan riwayat) dan bukan minggu sementara.
    - Sinyal berstatus 'diabaikan' dilewati.
    - Idempoten: satu notifikasi otomatis per (sinyal, domain tujuan), tidak dikirim ulang setelah dibaca.
    """
    from django.conf import settings

    from . import dukungan as D
    from .models import SelSkor, Sinyal

    akhir = D.minggu_data_terakhir(mode)
    if not akhir:
        return 0
    sementara = D.minggu_sementara(mode)
    n_jendela = int(getattr(settings, "NOTIF_OTOMATIS_MINGGU", 4))
    o = D._senin(*akhir)
    minggu = {D._dari_ordinal(o - 7 * k) for k in range(n_jendela + len(sementara))} - set(sementara)
    if not minggu:
        return 0
    tahun = {t for t, _ in minggu}
    sinyal = {(s.wilayah_id, s.tahun, s.minggu): s for s in
              Sinyal.objects.filter(mode=mode, tahun__in=tahun).exclude(status="diabaikan")}
    sudah = set(Notifikasi.objects.filter(otomatis=True, sinyal__mode=mode).values_list("sinyal_id", "ke_domain"))
    baru = []
    from datetime import timedelta

    from django.utils import timezone
    tenggat = timezone.now() + timedelta(hours=int(getattr(settings, "NOTIF_TENGGAT_JAM", 48)))
    for c in SelSkor.objects.filter(mode=mode, skor__gte=2, tahun__in=tahun).select_related("wilayah"):
        s = sinyal.get((c.wilayah_id, c.tahun, c.minggu))
        if s is None or (c.tahun, c.minggu) not in minggu:
            continue
        aktif = [k for k, a in (("manusia", c.manusia_aktif), ("hewan", c.hewan_aktif),
                                ("lingkungan", c.lingkungan_aktif)) if a]
        for ke in ("manusia", "hewan", "lingkungan"):
            if ke in aktif or (s.pk, ke) in sudah:
                continue
            baru.append(Notifikasi(
                sinyal=s, wilayah_id=c.wilayah_id, dari_domain="", ke_domain=ke, otomatis=True, tenggat=tenggat,
                pesan=(f"Temuan {c.wilayah.nama} {c.tahun}-W{c.minggu:02d}: {c.skor} sektor bersinyal "
                       f"({c.kategori}); sektor bersinyal: {', '.join(aktif) or '-'}. "
                       f"Mohon periksa data atau laporan sektor {DOMAIN[ke].lower()} di kab/kota ini.")))
    Notifikasi.objects.bulk_create(baru, batch_size=500)
    return len(baru)


def bisa_terima(user, notif):
    return qs_masuk(user).filter(pk=notif.pk).exists()


def ringkasan_strip(user, mode):
    """Angka ringkas untuk strip 'Ruang koordinasi' (kotak masuk saya, lewat tenggat, temuan minggu ini, belum diverifikasi)."""
    from django.utils import timezone

    from . import tinjauan as TJ
    from .models import Notifikasi, SelSkor, Sinyal
    masuk = qs_masuk(user)
    tahun, minggu = TJ.minggu_bawaan(mode)
    n_temuan = SelSkor.objects.filter(mode=mode, tahun=tahun, minggu=minggu, skor__gte=2).count() if tahun else 0
    n_belum = Sinyal.objects.filter(mode=mode, tahun=tahun, minggu=minggu, hasil_verifikasi="belum").count() if tahun else 0
    return {"baru": masuk.filter(status="baru").count(),
            "lewat": masuk.filter(status__in=("baru", "dibaca"), tenggat__lt=timezone.now()).count(),
            "temuan": n_temuan, "belum_diverifikasi": n_belum, "label": f"{tahun}-W{minggu:02d}" if tahun else "–",
            "tahun": tahun, "minggu": minggu}
