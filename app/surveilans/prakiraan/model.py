"""Model prakiraan sederhana (Python murni, tanpa pustaka tambahan agar ringan untuk aplikasi portabel).

Semua fungsi hanya membaca amatan pada ordinal <= asal (o_asal); tidak ada kebocoran data masa depan.
Seri = dict {ordinal Senin minggu ISO: nilai >= 0}; minggu tanpa laporan tidak ada di dict (bukan nol).
Nilai dimodelkan pada skala log(1+nilai) agar prakiraan tidak negatif dan galat mendekati simetris.
"""
import math
from datetime import date

from . import metode as M

ALPHA_KISI = (0.2, 0.4, 0.6, 0.8)
TAHUN = 364   # 52 minggu, dalam hari


def _z(v):
    return math.log1p(v)


def _kuantil(nilai, q):
    s = sorted(nilai)
    if not s:
        return None
    pos = q * (len(s) - 1)
    lo, hi = int(math.floor(pos)), int(math.ceil(pos))
    return s[lo] + (s[hi] - s[lo]) * (pos - lo)


def _selesaikan(A, b):
    """Eliminasi Gauss dengan pivot sebagian untuk sistem kecil A x = b."""
    n = len(b)
    M_ = [row[:] + [b[i]] for i, row in enumerate(A)]
    for c in range(n):
        p = max(range(c, n), key=lambda r: abs(M_[r][c]))
        M_[c], M_[p] = M_[p], M_[c]
        piv = M_[c][c]
        for r in range(c + 1, n):
            fct = M_[r][c] / piv
            for k in range(c, n + 1):
                M_[r][k] -= fct * M_[c][k]
    x = [0.0] * n
    for i in range(n - 1, -1, -1):
        x[i] = (M_[i][n] - sum(M_[i][j] * x[j] for j in range(i + 1, n))) / M_[i][i]
    return x


class Peramal:
    """Menyiapkan aras SES untuk satu seri sampai asal o_asal, lalu memberi titik prakiraan model untuk asal t <= o_asal."""

    def __init__(self, seri, o_asal, cache=None):
        self.seri, self.o_asal = seri, o_asal
        self._cache = {} if cache is None else cache          # pencocokan regresi per asal t (hanya bergantung pada data <= t)
        self._luar_biasa = [(date.fromisoformat(a).toordinal(), date.fromisoformat(b).toordinal()) for a, b in M.TAHUN_LUAR_BIASA]
        self.kunci = sorted(k for k in seri if k <= o_asal)
        self.z = {k: _z(seri[k]) for k in self.kunci}
        self.alpha = self._pilih_alpha()
        self.aras = self._aras(self.alpha)

    # --- pemulusan eksponensial
    def _aras(self, a):
        aras, L = {}, None
        for k in self.kunci:
            L = self.z[k] if L is None else a * self.z[k] + (1 - a) * L
            aras[k] = L
        return aras

    def _pilih_alpha(self):
        if len(self.kunci) < 8:
            return 0.4
        terbaik, sse_min = 0.4, None
        for a in ALPHA_KISI:
            L, sse = None, 0.0
            for k in self.kunci:
                if L is not None:
                    sse += (self.z[k] - L) ** 2
                L = self.z[k] if L is None else a * self.z[k] + (1 - a) * L
            if sse_min is None or sse < sse_min:
                terbaik, sse_min = a, sse
        return terbaik

    # --- bantu
    def _terakhir(self, t, n=1, mundur=8):
        ada = [t - 7 * i for i in range(mundur + 1) if (t - 7 * i) in self.z]
        return ada[:n]

    def _zs(self, o):
        """Log dari rata-rata 3 minggu (o, o-7, o-14) bila sedikitnya 2 terisi; hanya amatan <= asal."""
        v = [self.seri[x] for x in (o, o - 7, o - 14) if x in self.seri and x <= self.o_asal]
        return _z(sum(v) / len(v)) if len(v) >= 2 else None

    def _zs_tengah(self, o):
        v = [self.seri[x] for x in (o - 7, o, o + 7) if x in self.seri and x <= self.o_asal]
        return _z(sum(v) / len(v)) if len(v) >= 2 else None

    # --- regresi harmonik
    @staticmethod
    def _fitur(o):
        w = o / 7.0
        f = [1.0]
        for k in range(1, M.HARMONIK_PASANG + 1):
            sudut = 2 * math.pi * k * w / M.PERIODE_TAHUN_MINGGU
            f += [math.sin(sudut), math.cos(sudut)]
        return f

    def _ajuk(self, t):
        """(beta, rho) dari data <= t pada jendela latih tanpa masa pengecualian; None bila titik kurang. Di-cache per t."""
        if t in self._cache:
            return self._cache[t]
        awal = t - 7 * (M.HARMONIK_JENDELA_LATIH - 1)
        ks = [k for k in self.kunci if awal <= k <= t and not any(a <= k <= b for a, b in self._luar_biasa)]
        hasil = None
        if len(ks) >= M.HARMONIK_MIN_TITIK:
            p = 1 + 2 * M.HARMONIK_PASANG
            A = [[0.0] * p for _ in range(p)]
            b = [0.0] * p
            X = {k: self._fitur(k) for k in ks}
            for k in ks:
                x, y = X[k], self.z[k]
                for i in range(p):
                    b[i] += x[i] * y
                    for j in range(p):
                        A[i][j] += x[i] * x[j]
            for i in range(p):
                A[i][i] += 1e-8
            beta = _selesaikan(A, b)
            res = {k: self.z[k] - sum(c * f for c, f in zip(beta, X[k])) for k in ks}
            num = sum(res[k] * res[k - 7] for k in ks if (k - 7) in res)
            den = sum(res[k - 7] ** 2 for k in ks if (k - 7) in res)
            rho = min(0.98, max(0.0, num / den)) if den > 0 else 0.0
            hasil = (beta, rho)
        self._cache[t] = hasil
        return hasil

    # --- titik prakiraan (skala log) untuk asal t dan horizon h; None bila data tidak cukup
    def titik(self, model, t, h):
        if t not in self.z or len(self.kunci) < M.MIN_RIWAYAT_LATIH:
            return None
        ot = t + 7 * h
        if model == "naif":
            return self.z[t]
        if model == "rata4":
            ada = self._terakhir(t, 4)
            return sum(self.z[k] for k in ada) / len(ada) if len(ada) >= 2 else None
        if model == "musiman_naif":
            return self._zs_tengah(ot - TAHUN)
        if model == "ses":
            return self.aras.get(t)
        if model == "reg_harmonik":
            aj = self._ajuk(t)
            if aj is None:
                return None
            beta, rho = aj
            f_t = sum(c * f for c, f in zip(beta, self._fitur(t)))
            return sum(c * f for c, f in zip(beta, self._fitur(ot))) + (rho ** h) * (self.z[t] - f_t)
        if model == "ses_musiman":
            L = self.aras.get(t)
            if L is None:
                return None
            dlt = []
            for k in (1, 2, 3):
                a, b = self._zs(ot - TAHUN * k), self._zs(t - TAHUN * k)
                if a is not None and b is not None:
                    dlt.append(a - b)
            return L + sum(dlt) / len(dlt) if dlt else None
        raise KeyError(model)

    def galat_historis(self, model, h):
        """Galat log (aktual - prakiraan) pada asal-asal sebelumnya, sampai asal terakhir yang amatan sasarannya sudah ada."""
        galat = []
        for t in self.kunci[-(M.JENDELA_GALAT + 20):]:
            ot = t + 7 * h
            if ot > self.o_asal or ot not in self.z:
                continue
            f = self.titik(model, t, h)
            if f is not None:
                galat.append(self.z[ot] - f)
        return galat[-M.JENDELA_GALAT:]

    def kuantil(self, model, h, t=None):
        """{q: nilai} pada skala asli untuk asal t (bawaan: o_asal); None bila data atau galat historis tidak cukup."""
        t = self.o_asal if t is None else t
        f = self.titik(model, t, h)
        galat = self.galat_historis(model, h)
        if f is None or len(galat) < M.MIN_GALAT_INTERVAL:
            return None
        return {q: max(0.0, math.expm1(f + _kuantil(galat, q))) for q in M.KUANTIL}
