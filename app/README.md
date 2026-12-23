# SINYAL (Sistem Informasi Notifikasi dan Analisis Lintas Sektor) untuk ILI/SARI — Prototipe

> Judul proyek: **Triangulate Surveillance One Health**

> **Dua jenis data, selalu dipisah.** (1) **Data publik asli** yang ditarik konektor dari sumber resmi publik
> (WHO FluID/FluNet, Sitrep Ditjen PKH, CHIRPS, NASA POWER, laporan mingguan SKDR PDF) — lihat [§8b](#8b-data-publik-asli-konektor).
> (2) **DATA CONTOH / SINTETIS** dari `buat_data_contoh` (angka bangkitan komputer, `surveilans/sintetis.py`).
> Setiap baris membawa `sumber` + `is_sintetis`; pilihan global **Data: Publik asli | Sintetis | Gabungan** (bawaan: Publik asli)
> menentukan data yang dipakai seluruh halaman, skor, dan ekspor. Batas wilayah disederhanakan, bukan batas resmi.

Dashboard yang **menyandingkan sinyal manusia, hewan, dan lingkungan per kab/kota per minggu**, lalu
menandai sel di mana sinyal-sinyal itu muncul bersamaan. Prinsipnya: **integrasi ekspor yang sudah ada,
tanpa entri data baru oleh petugas lapangan**, dan **hanya data agregat** (tanpa data individu/pasien).

## 0. Mulai cepat di Windows (klik dua kali)

Butuh **Python 3.11 atau lebih baru** (diuji 3.13 dan 3.14) dari https://www.python.org/downloads/ — saat memasang, centang
*"Add python.exe to PATH"*. Koneksi internet diperlukan pada start pertama.

| Berkas | Fungsi | Basis data | Port |
|---|---|---|---|
| **`JALANKAN_DASHBOARD.bat`** | Dashboard **DATA NYATA** (publik). Klik dua kali; browser terbuka otomatis. | `DATA_NYATA_publik.sqlite3` | 8000 |
| `PERBARUI_DATA.bat` | Tarik ulang data publik 12 minggu terakhir (WHO, Sitrep PKH, NASA POWER, CHIRPS v3.0, SKDR PDF) lalu hitung skor. Boleh saat dashboard terbuka. | `DATA_NYATA_publik.sqlite3` | – |
| `ISI_RIWAYAT_2023.bat` | Sekali saja: riwayat lingkungan sejak 1 Jan 2023 (NASA POWER + CHIRPS v3.0 curah hujan) untuk baseline musiman. | `DATA_NYATA_publik.sqlite3` | – |
| `JALANKAN_DEMO_SINTETIS.bat` | Dashboard **DATA CONTOH/SINTETIS** untuk latihan. Boleh jalan bersamaan dengan dashboard data nyata. | `DATA_CONTOH_SINTETIS_demo.sqlite3` | 8001 |

Login: **`analis` / `analis`** (akun lain di §2). Tutup jendela hitam (atau Ctrl+C) untuk berhenti.

**Apa yang terjadi saat start** (`JALANKAN_DASHBOARD.bat`):
1. Memeriksa port 8000 (bila sudah dipakai — misalnya dashboard lama masih jalan — berhenti dengan pesan).
2. Membuat `.venv` dan memasang paket **inti** (`requirements.txt`; gagal = berhenti) lalu paket **konektor opsional**
   (`requirements-konektor.txt`: rasterio, numpy, pdfplumber/pypdfium2; gagal = hanya peringatan — dashboard, WHO, PKH, NASA
   POWER tetap jalan, CHIRPS & SKDR PDF berstatus "gagal" dengan pesan jelas). Paket dipasang ulang hanya bila berkas
   requirements berubah.
3. Basis data dari versi laptop lama (skema `0003_data_publik_konektor`, 19 kab/kota) **diganti nama** menjadi
   `*.versi-lama-<waktu>.sqlite3` (tidak dihapus) lalu dibuat baru — skemanya tidak cocok dengan versi ini.
4. `migrate` untuk **kedua** basis data (data nyata, dan data contoh bila berkasnya ada).
5. `siapkan_db`: bila belum ada → memuat **514 kab/kota**, akun demo, lalu menarik **WHO + Sitrep PKH + NASA POWER**.
   Bila terputus, cukup jalankan lagi: yang sudah tersimpan/terarsip dilewati.
6. Menjalankan server di http://127.0.0.1:8000/.

**Perkiraan waktu (internet ±10–20 Mbps):** start pertama ±**15–25 menit** (pemasangan paket 2–5 menit; WHO beberapa detik;
Sitrep PKH 187 halaman ±5–7 menit; NASA POWER 341 titik sejak 2020 ±6–10 menit). Start berikutnya < 30 detik.
`ISI_RIWAYAT_2023.bat` ±**40–75 menit** sekali (CHIRPS ±1.400 hari). `PERBARUI_DATA.bat` biasanya 5–15 menit.
Tanpa ISI_RIWAYAT, `PERBARUI_DATA.bat` pertama kali juga mengisi CHIRPS sejak 2024 (±30–50 menit).

**Data tidak pernah bercampur.** Data nyata dan data contoh berada di **dua berkas SQLite terpisah**; `DB_PERAN` ditebak dari
nama berkas: di `DATA_NYATA_…` perintah `buat_data_contoh` ditolak, di `DATA_CONTOH_SINTETIS_…` konektor publik & tombol
"Tarik sekarang" ditolak (override sadar: `--izinkan-campur`). Di server (PostgreSQL) kedua jenis data boleh satu basis data,
dipisah oleh kolom `is_sintetis` dan pilihan **Data: Publik asli | Sintetis | Gabungan**.

**Perintah — nama lama tetap berlaku.** Perintah kanonik `tarik_data_publik`; alias `ambil_data_publik` (sintaks versi laptop,
dipakai `.bat`).

| Versi laptop (alias) | Kanonik | Keterangan |
|---|---|---|
| `ambil_data_publik` | `tarik_data_publik` | semua konektor |
| `ambil_data_publik who pkh` | `tarik_data_publik --sumber who_fluid who_flunet pkh_sitrep` | subset |
| `ambil_data_publik nasa_power chirps --sejak 2023-01-01` | `tarik_data_publik --sumber nasa_power chirps --sejak 2022-52` | `--sejak` tanggal vs minggu ISO |
| `ambil_data_publik --minggu 12` | `tarik_data_publik --sejak <minggu ini − 12>` | konektor yang belum berdata memakai riwayat bawaannya |
| `--paksa`, `--tanpa-skor`, `--hapus-sintetis`, `--izinkan-campur` | `--paksa`, `--tanpa-hitung`, `--izinkan-campur` | |
| `muat_wilayah` | `muat_wilayah` | sama (bawaan 514 kab/kota) |

Menjalankan manual dari Command Prompt (di folder proyek):
```bat
set SQLITE_PATH=%CD%\DATA_NYATA_publik.sqlite3
.venv\Scripts\python manage.py ambil_data_publik who pkh
.venv\Scripts\python manage.py test surveilans
```

## Daftar isi
0. [Mulai cepat di Windows](#0-mulai-cepat-di-windows-klik-dua-kali)
1. [Menjalankan demo](#1-menjalankan-demo-lokal)
2. [Akun demo & peran](#2-akun-demo--peran)
3. [Layar](#3-layar)
4. [Arsitektur](#4-arsitektur)
5. [Minimum dataset / kamus data](#5-minimum-dataset--kamus-data)
6. [Logika sinyal & skor](#6-logika-sinyal--skor-triangulasi)
7. [Validasi unggahan](#7-validasi-unggahan)
7b. [Unggah format bebas (pemetaan kolom otomatis)](#7b-unggah-format-bebas-pemetaan-kolom-otomatis)
8. [Data contoh & batas wilayah](#8-data-contoh--batas-wilayah)
8b. [Data publik asli (konektor)](#8b-data-publik-asli-konektor)
9. [Keamanan & UU PDP](#9-keamanan--pelindungan-data-uu-pdp)
10. [Produksi (Docker, PostgreSQL/PostGIS)](#10-produksi-docker-compose--postgresqlpostgis)
11. [Pengujian](#11-pengujian)
12. [Batasan prototipe & langkah berikutnya](#12-batasan-prototipe--langkah-berikutnya)

## 1. Menjalankan demo lokal (Linux/macOS / manual)

Butuh Python 3.11+. Mode lokal memakai SQLite (WAL), tanpa PostGIS. Bawaan `DATA_CONTOH_SINTETIS_demo.sqlite3`; data nyata:
`SQLITE_PATH=DATA_NYATA_publik.sqlite3`. Paket: `requirements.txt` (inti, wajib), `requirements-konektor.txt` (opsional:
CHIRPS & SKDR PDF), `requirements-dev.txt` (opsional: screenshot Playwright, shapely, xlwt — uji `.xls` dilewati bila xlwt tidak ada).

```bash
cd onehealth-triangulasi
./jalankan_demo.sh            # venv, migrasi, DATA CONTOH, akun demo, runserver :8000
TARIK_PUBLIK=1 ./jalankan_demo.sh   # DATA NYATA (DATA_NYATA_publik.sqlite3): 514 wilayah + WHO/PKH/POWER
```

Atau langkah demi langkah:

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt -r requirements-konektor.txt
# DATA CONTOH (berkas bawaan DATA_CONTOH_SINTETIS_demo.sqlite3)
python manage.py migrate
python manage.py buat_data_contoh --reset   # 514 wilayah + sumber + grup + DATA CONTOH (19 kab) + hitung skor
python manage.py buat_pengguna_demo
# DATA NYATA (berkas terpisah)
export SQLITE_PATH=$PWD/DATA_NYATA_publik.sqlite3
python manage.py migrate && python manage.py siapkan_db   # 514 wilayah + akun + WHO/PKH/POWER (±15–25 menit)
python manage.py tarik_data_publik          # semua konektor (CHIRPS v3.0 sejak 2024 ±30–50 menit)
python manage.py runserver                  # http://127.0.0.1:8000
```

Perintah lain:
- `python manage.py hitung_skor` — hitung ulang skor seluruh sel, semua mode.
- `python manage.py tarik_data_publik [--sumber who_fluid who_flunet pkh_sitrep nasa_power chirps skdr_pdf] [--sejak 2026-01] [--offline] [--tanpa-hitung]`
  — tarik data publik (lalu hitung ulang skor). `--sejak YYYY-WW` membatasi periode; `--offline` hanya memakai arsip yang sudah diunduh.
  Jadwalkan **mingguan** (Senin 06:00 WIB): `0 6 * * 1 cd /srv/onehealth && .venv/bin/python manage.py tarik_data_publik --pemicu jadwal >> media_privat/tarik_data_publik.log 2>&1`
  (di Docker dijalankan otomatis oleh layanan `scheduler`).
- `python manage.py muat_wilayah` — muat/ganti master wilayah (bawaan: `data/wilayah_nasional.geojson`, 514 kab/kota).
- `python manage.py test surveilans` — jalankan uji.
- `python scripts/screenshot.py http://127.0.0.1:8000` — screenshot alur data contoh (mengunggah file contoh!);
  `python scripts/screenshot_publik.py http://127.0.0.1:8000` — screenshot mode Publik asli (baca-saja). Butuh `requirements-dev.txt` + Chrome/Chromium.

Data contoh dibangkitkan sampai **minggu ISO terakhir yang lengkap** pada hari perintah dijalankan.

## 2. Akun demo & peran

| Pengguna | Kata sandi | Peran (Django Group) | Hak |
|---|---|---|---|
| `admin` | `admin` | Superuser (Admin) + grup Analis | semua, termasuk `/admin/` |
| `analis` | `analis` | Analis | lihat semua, ubah status sinyal, unggah, audit log |
| `viewer` | `viewer` | Pembaca | baca-saja: peta, detail, sinyal, kelengkapan, ekspor |
| `petugas` | `petugas` | Petugas input | unggah & impor CSV + baca dashboard (tanpa ubah status) |

Akun per sektor dan daerah (peran Pembaca + penugasan sektor dan wilayah, sebagai koordinator sektor; dibuat dengan `manage.py buat_akun_domain`, nama pengguna = kata sandi):

| Pengguna | Sektor | Cakupan |
|---|---|---|
| `dinkes`, `peternakan`, `lingkungan` | manusia, hewan, lingkungan | semua kab/kota |
| `dinkes_bogor`, `peternakan_bogor` | manusia, hewan | Kab. Bogor |
| `dinkes_`, `peternakan_`, `lingkungan_` + `ppu` / `pekanbaru` / `mataram` / `yogya` | manusia, hewan, lingkungan | daerah pilot: Kab. Penajam Paser Utara, Kota Pekanbaru, Kota Mataram, Kota Yogyakarta |

**Akun demo hanya untuk demo lokal**. Hapus/ganti sebelum server dapat diakses orang lain.

## 3. Layar

| # | Layar | URL | Isi |
|---|---|---|---|
| 1 | Unggah data (template) | `/unggah/` | Pilih sumber, unggah CSV sesuai template → laporan validasi per baris (lolos/peringatan/ditolak) → **Impor** atau **Batalkan**. Template CSV dapat diunduh. Riwayat unggahan. |
| 1b | Unggah format bebas | `/unggah/bebas/` | CSV/XLSX/XLS apa adanya → pratinjau pemetaan kolom (keyakinan, koreksi dropdown), wilayah belum cocok, 10 baris hasil harmonisasi → konfirmasi → validasi & impor yang sama. Format yang pernah dikonfirmasi dikenali otomatis. |
| 2 | Peta triangulasi | `/` | Choropleth 514 kab/kota diwarnai skor 0–3, slider minggu, panel alasan per lapisan, sitasi sumber + lag; panel **nasional** ILI/SARI (WHO FluID) + % positif influenza (WHO FluNet). |
| 3 | Detail wilayah | `/wilayah/<kode>/` | Deret waktu bertumpuk pada sumbu minggu yang sama: ILI/SARI per sumber, % positif influenza, kematian mendadak hewan per spesies + lab positif, curah hujan, suhu, skor. Celah garis = tidak melapor. Mode publik: kejadian PKH bulanan (kotak jendela bulan) + tabel kejadian diri/tetangga, tren SKDR provinsi (EKSPERIMENTAL), panel nasional, sitasi + tanggal/lag data di bawah tiap grafik. |
| 4 | Daftar sinyal | `/sinyal/` | Sel skor ≥ 2, filter (HTMX), status *baru/ditinjau/diteruskan/diabaikan* + catatan analis (tersimpan ke audit log). |
| 5 | Ekspor | `/ekspor/` | Excel (.xlsx) atau CSV: daftar sinyal, semua sel, seri konteks nasional/provinsi, kejadian hewan bulanan. Kolom `data_sintetis`, `mode_data`, `sumber_dan_lisensi`; Excel memuat lembar "Sumber & lisensi". |
| 5b | Sumber publik | `/sumber-publik/` | Per konektor: tarikan terakhir (WIB), status, baris, periode data, unduhan/cache, galat & riwayat, lisensi; tombol **Tarik sekarang** (Analis dan Admin). |
| 6 | Kelengkapan data | `/kelengkapan/` | % minggu dilaporkan per sumber × kab/kota dan grid mingguan. “Tidak melapor” ≠ nol kasus. |
| + | Audit log, Metode, API | `/audit/`, `/tentang/`, `/api/v1/` | Log append-only; penjelasan metode; REST API baca-saja (DRF). |

Screenshot ada di `screenshots/`.

## 4. Arsitektur

```
 Ekspor sistem yang sudah ada (CSV mingguan, tanpa entri ulang)
 SKDR · Sentinel ILI/SARI · SIZE │ iSIKHNAS · SEHATSATLI │ CHIRPS · ERA5 · BMKG
                    │
         [Unggah template + alias kolom per sumber] surveilans/sumber.py
         [atau Unggah format bebas: baca file → header → tebak kolom → cocokkan wilayah
          → agregat/panjang/lebar → CSV kanonik]   surveilans/format_bebas/
         [Validasi per baris → pratinjau → impor]  surveilans/validasi.py
                    │
     Tabel kanonik agregat (kab/kota × minggu ISO)
     DataManusia · DataHewan · DataLingkungan      surveilans/models.py
                    │
     [Hitung skor triangulasi]  surveilans/triangulasi.py  (perintah `hitung_skor` / otomatis setelah impor)
     SelSkor (dihitung ulang) + Sinyal (status & catatan analis, tidak hilang saat hitung ulang)
                    │
   Django templates + HTMX · Leaflet (peta) · Plotly (grafik) · DRF API · ekspor XLSX/CSV
```

- **Backend:** Django + Django REST Framework. Satu aplikasi `surveilans`.
- **Basis data:** SQLite (demo) atau PostgreSQL/PostGIS (produksi, `DB_ENGINE=postgres`).
  Geometri disimpan sebagai GeoJSON (JSONField) agar demo jalan tanpa GDAL; di produksi dapat dipindah
  ke `GeometryField` PostGIS bila perlu analisis spasial di DB.
- **Frontend:** template Django, HTMX (filter & ubah status tanpa reload), Leaflet, Plotly (basic).
  Semua JS disimpan lokal di `surveilans/static/vendor/` (tanpa CDN). Peta dasar OpenStreetMap opsional (butuh internet).
- **Konektor bertahap:** saat ini konektor berbasis file. Begitu ada MoU/API, tambahkan konektor yang
  menghasilkan baris kanonik yang sama — dashboard, skor, dan validasi tidak berubah.
- **Tugas latar:** perintah `hitung_skor` (cron/scheduler di docker-compose). Celery dapat ditambahkan nanti
  bila impor membesar.

Struktur berkas utama:

```
config/                 settings (env-driven), urls
surveilans/
  models.py             Wilayah, SumberData, DataManusia/Hewan/Lingkungan, Unggahan, SelSkor, Sinyal, AuditLog
  sumber.py             spesifikasi sumber & alias kolom
  validasi.py           validasi + impor (upsert)
  triangulasi.py        logika sinyal & skor
  sintetis.py           generator DATA CONTOH
  views.py api.py       layar & REST API
  management/commands/  muat_wilayah, buat_data_contoh, hitung_skor, buat_pengguna_demo
  format_bebas/         pembaca.py (CSV/XLSX/XLS, sel gabungan), kolom.py (header & tebakan kolom),
                        wilayah.py (pencocokan Kemendagri), harmonisasi.py (panjang/lebar/agregat, sidik jari),
                        normalisasi.py (tanggal Indonesia, minggu, angka, spesies), layanan.py (simpan/konfirmasi)
  tests.py              uji logika skor, validasi, peran
  test_format_bebas.py  uji unggahan format bebas
  test_sentinel.py      uji konektor sentinel ILI/SARI (fixture tab WEEKLY asli)
data/wilayah_contoh.geojson     19 kab/kota Jawa Barat & Banten (disederhanakan) + daftar tetangga
data/contoh/                    CSV/XLSX DATA_CONTOH_SINTETIS_* (termasuk file bermasalah & 3 file "berantakan" untuk format bebas)
data/referensi_kemendagri_jabar_banten.json   35 kab/kota Jabar & Banten untuk pencocokan nama
templates_csv/                  template CSV per sumber + README
scripts/                        siapkan_wilayah.py, screenshot.py
Dockerfile docker-compose.yml deploy/ (nginx.conf, entrypoint.sh, Caddy + backup untuk VPS) .env.example DEPLOY_VPS.md
```

## 5. Minimum dataset / kamus data

Kunci setiap baris: `kode_wilayah` (Kemendagri 4 digit), `tahun`, `minggu` (ISO 8601, 1–52/53, minggu mulai Senin).

**Manusia** (`DataManusia`, unik per wilayah-minggu-sumber)

| Kolom | Tipe | Keterangan | Sumber |
|---|---|---|---|
| jumlah_ili | bilangan bulat ≥ 0 | kasus Influenza-like illness | Sentinel ILI/SARI, SKDR |
| jumlah_sari | bilangan bulat ≥ 0 | kasus Severe acute respiratory infection | Sentinel ILI/SARI, SIZE (suspek zoonosis pernapasan) |
| spesimen_diperiksa | bilangan bulat ≥ 0 | spesimen diperiksa lab | Sentinel, SIZE |
| influenza_positif | bilangan bulat ≥ 0, ≤ spesimen | positif influenza | Sentinel, SIZE |

**Hewan** (`DataHewan`, unik per wilayah-minggu-sumber-spesies; *zero reporting* dianjurkan)

| Kolom | Tipe | Keterangan |
|---|---|---|
| spesies | unggas / babi / satwa_liar / lainnya | kelompok hewan |
| jumlah_sakit | bilangan bulat ≥ 0 | hewan sakit dilaporkan |
| jumlah_mati_mendadak | bilangan bulat ≥ 0 | kematian mendadak |
| sampel_diperiksa | bilangan bulat ≥ 0 | sampel lab zoonosis |
| lab_positif | bilangan bulat ≥ 0, ≤ sampel | positif zoonosis (mis. AI H5) |

Sumber: iSIKHNAS (Kementan), SEHATSATLI (satwa liar).

**Lingkungan** (`DataLingkungan`, unik per wilayah-minggu-sumber)

| Kolom | Tipe | Keterangan | Sumber yang direncanakan |
|---|---|---|---|
| curah_hujan_mm | desimal ≥ 0 | total curah hujan mingguan, rata-rata poligon kab/kota | CHIRPS (atau GPM IMERG), BMKG stasiun |
| suhu_rata_c | desimal | suhu udara 2 m rata-rata mingguan | ERA5 / NASA POWER, BMKG stasiun |

Semua tabel juga menyimpan `sumber`, `unggahan` (asal file), `is_sintetis`, `diperbarui`.

## 6. Logika sinyal & skor triangulasi

Kode: `surveilans/triangulasi.py`; parameter berupa konstanta di awal berkas.

| Lapisan | Aktif bila | Parameter |
|---|---|---|
| **Manusia** | Untuk salah satu sumber & indikator (ILI atau SARI): kasus minggu ini **> ambang** dan **≥ 5 kasus**. Ambang historis = rata-rata + 2 SD nilai minggu yang sama ±2 minggu pada tahun-tahun sebelumnya (maks. 5 tahun; butuh ≥ 2 tahun dan ≥ 5 titik). Bila riwayat belum cukup: ambang = 1,5 × rata-rata 4 minggu sebelumnya (butuh ≥ 3 dari 4 minggu terisi). | `Z_MANUSIA=2`, `JENDELA_MUSIM=2`, `FAKTOR_TREN=1.5`, `MIN_KASUS=5` |
| **Hewan** | Ada laporan mati mendadak (≥ 1) **atau** lab zoonosis positif di wilayah itu **atau wilayah tetangga** (bersinggungan batas) dalam ±2 minggu. | `JENDELA_HEWAN_MINGGU=2`, `MIN_MATI_MENDADAK=1` |
| **Lingkungan** | Curah hujan atau suhu menyimpang \|z\| > 1,5 SD dari riwayat wilayah itu sendiri (minggu yang sama ±2 minggu pada tahun-tahun sebelumnya, ≥ 8 titik; cadangan: seluruh riwayat 3 tahun wilayah itu). | `Z_LINGKUNGAN=1.5`, `MIN_TITIK_LINGKUNGAN=8` |

**Skor = jumlah lapisan aktif (0–3).** 2 = *perlu ditinjau*, 3 = *prioritas*. Sel skor ≥ 2 otomatis masuk
Daftar sinyal dengan status *baru*; status & catatan analis disimpan terpisah sehingga tidak hilang saat skor dihitung ulang.

Catatan metodologis:
- **Minggu tanpa laporan tidak dianggap nol.** Bila tidak ada data, lapisan dicatat “tidak ada data”, bukan “tidak aktif karena nol”.
- Penyesuaian dari brief awal: baseline historis memakai jendela ±2 minggu (bukan tepat minggu yang sama) agar SD stabil
  dengan riwayat 3 tahun — mirip metode *historical limits* CDC. Ambang minimum 5 kasus mencegah sinyal dari angka sangat kecil.
- Lapisan lingkungan dengan ±1,5 SD untuk dua variabel cukup sensitif (pada data contoh ±25% sel-minggu aktif).
  Itu disengaja agar sederhana; bila terlalu banyak sinyal skor 2, naikkan `Z_LINGKUNGAN` atau pakai hanya curah hujan.
  Curah hujan berdistribusi miring; transformasi log/persentil dapat dipertimbangkan.
- Skor adalah alat **penapisan**, bukan diagnosis atau bukti hubungan sebab-akibat. Keputusan tetap pada analis.
- Ambang sebaiknya dikalibrasi ulang dengan data riil (sensitivitas/PPV terhadap kejadian yang diketahui) sebelum dipakai.

### 6b. Jendela lag (opsional; bawaan = perilaku semula)

Skor membandingkan pendorong dan kasus pada minggu yang sama (lingkungan) atau dalam jendela simetris ±2 minggu (hewan). Jendela itu
dapat diatur lewat variabel lingkungan (atau `config/settings.py`); **semua bawaannya sama dengan perilaku sebelumnya**, jadi tidak ada
yang berubah sampai Anda mengubahnya:

| Pengaturan | Bawaan | Arti |
|---|---|---|
| `LAG_LINGKUNGAN_MINGGU` | 0 | lapisan lingkungan aktif bila anomali (|z| > 1,5) muncul pada minggu itu **atau salah satu dari N minggu sebelumnya**; alasan sel menyebut "N minggu sebelumnya" |
| `JENDELA_HEWAN_SEBELUM` | 2 | kejadian hewan yang dihitung: N minggu sebelum minggu yang dinilai |
| `JENDELA_HEWAN_SESUDAH` | 2 | ... sampai M minggu sesudahnya (menampung keterlambatan pelaporan). Hewan biasanya **mendahului** manusia: `SEBELUM=4, SESUDAH=0` adalah jendela asimetris |

Nilai lag **tidak ditetapkan dari literatur**; perkirakan dari data sendiri:

```bash
python manage.py perkiraan_lag --pendorong curah_hujan_mm --hasil ili       # juga: suhu_rata_c | hewan ; --hasil sari
python manage.py perkiraan_lag --pendorong curah_hujan_mm --hasil sari --selisih --maks-lag 12
```

Perintah itu menghitung korelasi silang (log(1+kasus) vs pendorong pada minggu t−k) per seri wilayah×sumber, menggabungkannya dengan
transformasi Fisher berbobot, dan menandai lag dengan |r| terbesar. **Cara membacanya:** korelasi silang bukan bukti sebab-akibat; musim dan
tren membuat banyak lag tampak berkorelasi (opsi `--selisih` mengurangi itu dengan harga lebih berisik); selang 95% terlalu sempit karena
minggu berautokorelasi; dan nilai terbesar dari beberapa lag bisa muncul karena kebetulan (diuji: satu seri acak pendek menghasilkan r = +0,21
pada lag 3). Perintah memberi peringatan bila korelasi terkuat lemah (|r| < 0,2) atau selang 95%-nya mencakup nol, dan bila riwayat < 1 tahun.
Pendorong `hewan` hanya memakai `DataHewan` **mingguan**; kejadian bulanan Sitrep PKH tidak dipakai karena tersebar ke semua minggu dalam bulan.

**Hasil pada data nyata 22 Okt 2026** (sentinel Jan–Okt 2026 + CHIRPS/NASA POWER; riwayat sekitar 40 minggu per seri): semua korelasi **lemah**
(|r| ≤ 0,19; curah hujan→ILI paling negatif di lag 7, curah hujan→SARI di lag 4, suhu→ILI paling positif di lag 0 dengan r = 0,12), dan dengan
`--selisih` semuanya mendekati nol (|r| ≤ 0,08). Itu **tidak mendukung** mengubah bawaan; korelasi sebelum selisih kemungkinan sebagian besar
musim/tren. Ulangi setelah riwayat lebih dari setahun (dan setelah backfill CHIRPS/POWER sejak 2023 bila lapisan manusia punya riwayat sepanjang itu).

## 6c. Dukungan keputusan: peringatan data, saran tindak lanjut, ringkasan email

Skor tetap alat **penapisan**; tiga fitur ini membantu analis membaca skor dengan benar dan menindaklanjutinya (`surveilans/dukungan.py`).

**1. Peringatan kualitas data (peta, daftar sinyal, email).** Minggu terbaru hampir selalu belum lengkap (laporan terlambat). Sebanyak
`MINGGU_SEMENTARA` (bawaan 2) minggu terakhir yang punya data manusia ditandai **sementara**. Untuk tiap sumber manusia kab/kota, cakupan =
jumlah kab/kota yang melapor dibanding median 4 minggu sebelumnya; di bawah `AMBANG_CAKUPAN` (bawaan 0,8) muncul peringatan bahwa angka
dan skor bisa tampak lebih rendah dari kenyataan hanya karena sebagian pelapor belum masuk. Tampil sebagai kotak kuning di bawah ringkasan
peta dan tag "sementara" pada baris sinyal. Cakupan dihitung dari baris yang tersimpan (jumlah fasilitas per kab/kota tidak disimpan).

**2. Saran tindak lanjut (dummy untuk data sintetis; SOP resmi untuk data nyata).** Isinya dibaca dari `data/saran_tindak_lanjut.json`
(umum, per lapisan aktif, dan kombinasi lapisan). Berkas bawaan adalah **DUMMY**: langkah proses umum yang BUKAN SOP dan BUKAN panduan klinis atau
kesehatan masyarakat. Aturan tampilnya:
- mode **sintetis**: langkah dummy tampil, berlabel CONTOH, untuk latihan/demo;
- mode **publik/gabungan** (data nyata): langkah **tidak tampil** sampai berkas diisi teks SOP resmi (Kemenkes/Kementan/daerah) dan ditandai
  `"disahkan": true`; sebelum itu hanya muncul catatan "belum ada SOP tervalidasi yang dipasang".
Matikan seluruhnya dengan `SARAN_AKTIF=0`; jalur berkas lain dengan `SARAN_BERKAS`. Ini sengaja: saran yang keliru bisa menyesatkan
keputusan nyata, sehingga isinya harus berasal dari pihak berwenang, bukan dari pengembang aplikasi.

**3. Ringkasan mingguan lewat email.**

```bash
python manage.py kirim_ringkasan                       # DRY-RUN: tampilkan isi, tidak mengirim
python manage.py kirim_ringkasan --kirim               # kirim ke RINGKASAN_PENERIMA (tidak ganda untuk minggu/penerima yang sama)
python manage.py kirim_ringkasan --minggu 2026-42 --kirim --penerima a@contoh.go.id
python manage.py kirim_ringkasan --kirim --paksa       # kirim ulang
```

Isi: sinyal skor >= 2 per provinsi (agregat, tanpa data individu), alasan per lapisan, tautan ke detail wilayah, peringatan kualitas data,
penafian bahwa skor adalah penapisan, dan saran (hanya bila diizinkan seperti di atas). Pengaturan: `RINGKASAN_PENERIMA` (daftar, dipisah
koma), `RINGKASAN_PENERIMA_PROVINSI` (JSON `{"32": [...]}`; provinsi dengan daftar sendiri mendapat email sendiri berisi sinyal provinsinya,
sisanya ke penerima umum), `DASHBOARD_URL`, dan `EMAIL_*`. **Bawaan backend email adalah konsol: tidak ada email sungguhan terkirim** sampai
`EMAIL_BACKEND` SMTP diisi. Pengiriman tercatat di audit log (`ringkasan_terkirim`; alamat tidak disimpan, hanya hash). Penjadwal Docker
mengirimnya tiap Senin bila `RINGKASAN_EMAIL=1`. Belum ada kanal Telegram/WhatsApp; email hanya satu jalur yang tidak butuh akun pihak ketiga.

## 6d. Prior musiman nasional untuk baseline manusia (opsional, MATI bawaan, belum terbukti membantu)

**Masalah.** Baseline historis lokal butuh >= 2 tahun riwayat; sentinel baru ada sejak Januari 2026, sehingga skor memakai aturan cadangan
"kasus > 1,5 x rata-rata 4 minggu sebelumnya", yang tidak tahu apakah musim sedang naik atau turun.

**Prior (`surveilans/prior.py`, `PRIOR_MUSIMAN_NASIONAL=1` untuk menyalakan).** Dari seri nasional WHO FluID sejak 2012 (laju = kasus / kunjungan
atau rawat inap) dihitung rasio musiman R(minggu) = median lintas tahun dari [nilai minggu itu / rata-rata 4 minggu sebelumnya], tahun
2020-2021 dibuang (`PRIOR_TAHUN_KECUALI`), dibatasi ke [0,5; 2,0], butuh >= 3 tahun. Ambang cadangan menjadi `rata-rata 4 minggu lokal x R x 1,5`;
alasan sel menyebut R dan jumlah tahunnya ("tren 4 minggu x prior musiman nasional (R=1,12, 9 tahun)"). **Baseline historis lokal tidak
berubah**, dan prior tidak dipakai pada mode sintetis.

**Hasil uji pada data nyata (22 Okt 2026) — prior TIDAK didukung data:**

```bash
python manage.py bandingkan_prior              # uji luar-sampel nasional + dampak ke skor pada data di basis data ini
```

| Uji luar-sampel (prior hanya dari tahun sebelumnya) | MAE tanpa prior | MAE dengan prior | korelasi |
|---|---|---|---|
| ILI 2023 / 2024 / 2025 | 0,447 / 0,252 / 0,242 | 0,458 / 0,308 / 0,256 | +0,18 / +0,01 / +0,20 |
| SARI 2023 / 2024 / 2025 | 0,391 / 0,241 / 0,167 | 0,396 / 0,301 / 0,203 | +0,12 / −0,13 / +0,14 |

Prior lebih baik pada **0 dari 6** uji (tanpa prior = memprediksi rasio 1). Varian yang dihaluskan (indeks musim ±2 minggu) juga tidak konsisten
(korelasi level musim −0,33 sampai +0,38 antar tahun). Dugaan penyebab: musim ILI/SARI nasional Indonesia lemah dan berubah antar tahun,
sementara derau mingguan besar. **Dampak ke skor** pada 26 minggu terakhir: 1.462 titik seri-minggu memakai aturan cadangan; hanya 38 (2,6%) yang
berubah status (13 menjadi aktif, 25 menjadi tidak aktif), dengan R antara 0,85 dan 1,46. **Rekomendasi: biarkan mati.** Ulangi
`bandingkan_prior` setelah riwayat lokal bertambah atau bila ada data musiman yang lebih stabil (mis. tingkat provinsi); nyalakan hanya bila
kesimpulannya "layak dipertimbangkan" pada data Anda. Batasan: uji luar-sampel ini memakai rasio mingguan nasional, bukan seri sentinel lokal
(yang terlalu pendek untuk diuji); prior pola musiman nasional belum tentu berlaku untuk kota tertentu.

## 6e. Kualitas udara (PM2.5): pembanding validasi, belum ikut skor

PM2.5 stasiun diambil dari **arsip S3 publik OpenAQ** (`surveilans/konektor/openaq.py`, kode `openaq_pm25`; tanpa kunci untuk mengunduh data).
**Perannya validasi:** data ini TIDAK menambah lapisan atau skor. Dipakai untuk menguji hubungan PM2.5 dengan ILI/SARI
(`manage.py perkiraan_lag --pendorong pm25 --hasil sari`) dan, bila kelak ada PM2.5 model gridded (CAMS/MERRA-2) atau ISPU, sebagai pembanding.

```bash
set OPENAQ_API_KEY=kunci-anda     # PowerShell: $env:OPENAQ_API_KEY='kunci-anda'  (kunci GRATIS: https://explore.openaq.org/register)
python manage.py cari_stasiun_openaq                      # daftar stasiun PM2.5 Indonesia -> dipetakan ke kab/kota
python manage.py cari_stasiun_openaq --dari-berkas daftar.json   # alternatif tanpa kunci: [{"id":123,"nama":"..","lat":-6.2,"lon":106.8}]
python manage.py tarik_data_publik --sumber openaq_pm25  # unduh dan agregasi mingguan (12 minggu awal; selanjutnya inkremental)
```

**Yang sudah diverifikasi (22 Okt 2026):** format arsip (satu gzip-CSV per lokasi per hari UTC; kolom `location_id, sensors_id, location, datetime,
lat, lon, parameter, units, value`) dan konektor pada S3 sungguhan (3 lokasi uji non-Indonesia: 217 berkas, rata-rata mingguan wajar 4-8 ug/m3).
**Belum diverifikasi:** respons `/v3/locations` pada API sungguhan (butuh kunci; kodenya defensif dan diuji dengan respons tiruan) dan **cakupan
stasiun Indonesia** (tidak ada daftar per negara tanpa kunci; arsip tidak menyediakan metadata lokasi). Jangan berasumsi stasiun Indonesia lengkap.

**Cara menghitung (menentukan angkanya):** hari lokal WIB (UTC+7); nilai per jam dirata-rata; hari LENGKAP bila >= 18 jam; minggu ISO disimpan
bila >= 5 hari lengkap (rerata = rata-rata harian, maks = jam tertinggi); satuan harus ug/m3; nilai < 0 atau > 2000 dibuang. Inkremental: hanya
minggu yang belum tersimpan dan 2 minggu terakhir yang diunduh ulang. Berkas harian tidak diarsipkan lokal (publik di S3; `ArsipSumber` tidak mencatatnya).

**Batasan yang perlu dibaca:** (1) stasiun sangat jarang dibanding 514 kab/kota dan sebagian adalah sensor murah dengan kualitas bervariasi;
(2) stasiun yang titiknya di luar poligon master (mis. di laut atau kabupaten belum dimuat) disimpan tanpa kab/kota dan tidak dipakai di uji lag;
(3) PM2.5 stasiun bukan paparan penduduk satu kab/kota; (4) lisensi mengikuti OpenAQ dan penyedia masing-masing (cantumkan sitasi bila dipublikasikan).

**ISPU (KLH/BPLH) belum diambil otomatis.** Situs `ispu.kemenlh.go.id` menayangkan lebih dari 100 stasiun per jam, tetapi datanya diambil halaman lewat
endpoint internal yang membalas 401 tanpa sesi dan tidak ada API terbuka yang terdokumentasi; endpoint itu tidak dipakai tanpa izin resmi KLH. Jalur
yang sah: (a) minta akses API/berbagi data ke KLH; (b) dataset ISPU terbuka di data.go.id (mis. ISPU DKI Jakarta dari 5 stasiun, CSV/XLSX, diperbarui
Sep 2026; Palangka Raya bulanan 2020-2023). ISPU adalah INDEKS tanpa satuan (bukan ug/m3), jadi tidak boleh dicampur langsung dengan PM2.5 stasiun.

## 6f. Open-Meteo: ERA5 dan PM2.5 CAMS (pembanding, tidak ikut skor)

Dua konektor tanpa kunci API (`surveilans/konektor/open_meteo.py`):

| Kode | Isi | Disimpan di | Skor |
|---|---|---|---|
| `open_meteo_era5` | ERA5 (grid 0,25°): suhu 2 m, kelembapan relatif, curah hujan harian -> mingguan ISO | `DataLingkungan`, sumber `open_meteo_era5` | **tidak ikut** (`SUMBER_TANPA_SKOR`) |
| `open_meteo_cams` | PM2.5 model CAMS, jam -> mingguan WIB, mulai 2023-01-01 | `StasiunUdara` "virtual" per kab/kota + `UdaraMingguan` | **tidak ikut** (validasi saja) |

```bash
python manage.py tarik_data_publik --sumber open_meteo_era5 open_meteo_cams --sejak 2026-01
python manage.py bandingkan_lingkungan --provinsi 32,36,62     # ERA5 vs NASA POWER vs CHIRPS; CAMS vs OpenAQ
python manage.py perkiraan_lag --pendorong pm25 --hasil sari --sumber open_meteo_cams
python manage.py perkiraan_lag --pendorong suhu_rata_c --sumber open_meteo_era5
```

**Ketentuan (diverifikasi dari open-meteo.com/en/terms, 22 Okt 2026):** API gratis hanya untuk penggunaan **nonkomersial**, di bawah 10.000
panggilan/hari, 5.000/jam, 600/menit dan 300.000/bulan; lisensi data CC BY 4.0 (cantumkan atribusi, termasuk Copernicus ERA5/CAMS).
Untuk penggunaan institusi/komersial perlu paket berbayar. Konektor menahan diri di `OPEN_METEO_BATAS_HARIAN` (bawaan 8000, **taksiran**
berbobot lokasi x hari/14 x variabel/10 dari dokumentasi, bukan angka resmi) dan berhenti dengan peringatan bila batas tercapai atau HTTP 429;
jalankan ulang besok, kab/kota yang sudah tersimpan dilanjutkan dari minggu terakhirnya (tumpang tindih 14 hari karena ERA5T/CAMS direvisi).
`OPEN_METEO_AWAL` (bawaan 2025-01-01) membatasi riwayat awal agar hemat kuota; riwayat 2023 penuh untuk ~500 kab/kota butuh beberapa hari anggaran.

**Cara menghitung:** ERA5 harian dalam zona Asia/Jakarta; suhu/RH = rerata bila >= 5 hari berdata, hujan = jumlah hanya bila 7 hari lengkap
(tidak diisi nol). CAMS: aturan sama dengan OpenAQ (hari lengkap >= 18 jam, minggu >= 5 hari, hari lokal WIB); hanya minggu yang sudah
selesai (tidak meminta hari ini atau prakiraan). Kab/kota yang jatuh di sel grid yang sama digabung dalam satu permintaan.

**Temuan verifikasi pada API sungguhan (22 Okt 2026), harap dibaca sebagai CATATAN, bukan kebenaran umum:**
- Lokasi di-snap ke grid ERA5 0,25° dan grid CAMS yang disajikan 0,1° (resolusi asli CAMS global ~0,4°): nilai sebuah kab/kota adalah nilai
  sel sekitarnya, bukan titik stasiun. Suhu ERA5 di dataran tinggi (Bandung) lebih hangat 1-2 °C daripada NASA POWER karena beda elevasi sel.
- CAMS di Palangka Raya pada musim kabut asap 2026 memberi rerata mingguan 340-690 ug/m3 dan maksimum jam hingga ~1.980; ini keluaran model
  yang sangat besar dan **belum divalidasi terhadap sensor**. Jangan dipakai sebagai angka paparan tanpa pembanding stasiun.
- Perbandingan 3 provinsi (Jabar, Banten, Kalteng; 49 kab/kota; 2026-W01 s.d. W42; `bandingkan_lingkungan`): suhu ERA5 vs NASA POWER
  r_anomali 0,72 (bias +0,67 °C); kelembapan r_anomali 0,81 (bias -3,8 poin); hujan mingguan ERA5 vs CHIRPS v3 r_anomali 0,75, rho 0,85,
  ERA5 rata-rata 81% CHIRPS (MAE 21 mm/minggu). Artinya pola sejalan tetapi **level berbeda**: jangan mencampur sumber dalam satu baseline.
  CAMS vs OpenAQ belum bisa dibandingkan karena belum ada stasiun OpenAQ Indonesia (butuh kunci API, lihat 6e).

**Mengapa ERA5 tidak ikut skor:** menambah sumber lingkungan ke skor akan mengubah hasil (lingkungan sudah sensitif, ~36% sel aktif) dan
dua sumber suhu/hujan yang berbeda level memperbanyak "sumber aktif" tanpa informasi baru. Diverifikasi pada salinan DB nyata: setelah data ERA5 (49 kab/kota)
ditambahkan, skor ke-75.044 sel tetap identik dengan sebelumnya (0 sel berbeda). Untuk menilai dengan ERA5: `SUMBER_TANPA_SKOR=` (kosong) lalu hitung ulang, atau
bandingkan lebih dulu dengan `bandingkan_lingkungan` dan `perkiraan_lag --sumber`.

**Sumber lain yang diperiksa:**
- **BMKG** (`api.bmkg.go.id/publik/prakiraan-cuaca`, terbuka, JSON, per desa/kelurahan): HANYA prakiraan ke depan, tidak ada riwayat, sehingga
  tidak cocok untuk baseline atau triangulasi historis; potensial untuk sinyal dini prospektif. Syarat pemakaian belum diperiksa.
- **NASA FIRMS** (titik panas/kebakaran VIIRS) relevan untuk kabut asap Kalimantan/Sumatra; membutuhkan kunci gratis (dari ingatan, belum
  diverifikasi) dan belum dibangun.
- **CAMS langsung (Copernicus ADS)**: sumber asli data CAMS, perlu akun dan kunci gratis; Open-Meteo hanya meneruskan hasilnya.

## 7. Validasi unggahan

Setiap file divalidasi dulu (pratinjau), baru diimpor setelah dikonfirmasi. File asli tidak disimpan;
yang disimpan hash SHA-256, ringkasan, dan laporan per baris.

| Pemeriksaan | Hasil |
|---|---|
| Kolom wajib tidak ada (setelah pemetaan alias) | seluruh file ditolak |
| Kode kab/kota tidak ada di master wilayah (format `32.01` dinormalisasi jadi `3201`) | ditolak |
| Tahun/minggu bukan angka, minggu di luar 1–52/53 (53 hanya untuk tahun yang memilikinya), tahun < 2010 | ditolak |
| Minggu di masa depan | ditolak |
| Angka negatif atau bukan angka | ditolak |
| Positif lab > jumlah diperiksa | ditolak |
| Spesies tidak dikenal | ditolak |
| Duplikat wilayah-minggu(-spesies) dalam file yang sama | baris kedua dst. ditolak |
| Lonjakan ≥ 10× minggu sebelumnya (dalam file atau DB) dan selisih ≥ 10 | peringatan |
| Data untuk wilayah-minggu itu sudah ada → akan ditimpa | peringatan |
| Suhu di luar 10–40 °C, curah hujan > 700 mm/minggu | peringatan |

Baris *lolos* dan *peringatan* diimpor (upsert); baris *ditolak* tidak. Laporan validasi dapat dikirim balik
ke pengelola sistem sumber agar perbaikan terjadi di sumbernya. Demo: unggah
`data/contoh/DATA_CONTOH_SINTETIS_skdr_unggahan_bermasalah_*.csv` sebagai sumber SKDR.

## 7b. Unggah format bebas (pemetaan kolom otomatis)

Untuk file yang tidak mengikuti template: rekap Excel dari dinas, ekspor per laporan, atau tabel mingguan.
Semuanya **berbasis aturan yang dapat dijelaskan — tanpa AI/LLM** — dan analis selalu meninjau sebelum data masuk.

**Alur:** unggah → file asli disimpan privat (+ SHA-256) → analisis → layar *Pratinjau pemetaan kolom*
→ koreksi bila perlu → **Konfirmasi** → alias wilayah & pemetaan format disimpan → CSV kanonik masuk ke
**validasi + impor + hitung ulang skor yang sama** dengan unggahan template. Jalur template lama tetap berjalan.

1. **Membaca file** (`pembaca.py`): CSV (deteksi pemisah `, ; tab |`, encoding UTF-8/CP1252), XLSX (openpyxl, nilai hasil rumus),
   XLS (xlrd). Semua sheet yang terlihat dibaca; **sel gabungan diisi nilai sel kiri-atas** (header bertingkat & nama wilayah
   yang digabung vertikal tetap terbaca di setiap baris).
2. **Sheet & header** (`kolom.py`): sheet terbaik dipilih otomatis (skor: ada kolom wilayah + waktu + nilai), bisa diganti.
   Baris judul (satu nilai yang digabung) dilewati; baris header = baris pertama yang dominan teks unik dan diikuti baris angka.
   Header 2 tingkat dideteksi bila baris kedua juga teks (tanpa angka) dan baris pertama berisi sel gabungan.
   Baris **kosong, TOTAL/Jumlah/Subtotal, catatan kaki, dan header berulang** dilewati dan dihitung.
3. **Tebakan kolom:** tiap kolom diberi skor untuk tiap field target:
   - *skor nama*: nama kolom dinormalisasi (huruf kecil, tanpa tanda baca, kata umum seperti "jumlah/jml/kasus" dibuang),
     dibandingkan dengan **kamus sinonim Indonesia/Inggris** memakai `rapidfuzz` (`ratio`, `token_set_ratio`);
     singkatan pendek (ILI, CH, RR) hanya cocok sebagai kata utuh;
   - *skor isi* (≤ 300 nilai): pola kode Kemendagri, kecocokan nama kab/kota, tanggal (termasuk nama bulan Indonesia,
     `14-Agu-26`, D/M/Y, ISO, serial Excel), tahun 2000–2039, minggu (`12`, `W12`, `M12`, `Minggu ke-12`, `2026-W12`),
     bilangan bulat ≥ 0, curah hujan 0–1000, suhu 10–40, kata kunci spesies (ayam, itik, babi, kelelawar, …), teks hasil lab
     (positif/negatif);
   - keyakinan = bobot nama + bobot isi (isi lebih berat untuk wilayah/tanggal/spesies, nama lebih berat untuk angka hitung
     karena ILI dan SARI sama-sama angka). Kolom angka tanpa isi angka diturunkan skornya. Kolom yang hanya dikenali dari
     isinya (tanpa judul) dibatasi < 70% agar tetap ditandai;
   - penugasan rakus: pasangan kolom–field dengan skor tertinggi lebih dulu, satu field satu kolom, ambang 45%.
     **Keyakinan < 70% disorot kuning.** Kolom kecamatan/desa/nomor/keterangan/identitas sengaja diabaikan;
     kolom yang tampak berisi **data pribadi** (nama, NIK, alamat, no HP) diberi label dan **tidak pernah diimpor**.
   - Field target: kode wilayah, nama kab/kota, provinsi (konteks), tanggal, tahun, minggu, ILI, SARI, spesimen diperiksa,
     influenza positif, spesies, hewan sakit, mati mendadak, sampel hewan, lab zoonosis positif, hasil lab (teks), curah hujan,
     suhu, sumber.
4. **Pencocokan wilayah** (`wilayah.py`): kode 4 digit (boleh `32.01`) → alias tersimpan → nama dasar persis → fuzzy (≥ 88).
   Prefiks/sufiks `Kab.`, `Kabupaten`, `Kota`, `Kodya`, `(Kab)` dibaca sebagai **jenis** lalu dibuang. Nama yang cocok ke
   lebih dari satu wilayah (mis. "Bekasi", "Serang") dianggap **ambigu**; konteks provinsi/jenis dipakai bila ada. Yang tidak
   cocok masuk **daftar pemetaan manual** dengan saran; pilihan analis disimpan sebagai `AliasWilayah` dan dipakai otomatis
   berikutnya. Referensi: `data/referensi_kemendagri_jabar_banten.json` (35 kab/kota). Kab/kota yang dikenali tetapi belum
   ada di master peta (mis. Garut) ditolak saat validasi.
5. **Bentuk data** (`harmonisasi.py`), terdeteksi otomatis dan bisa diganti:
   - *agregat*: 1 baris = 1 wilayah-minggu, diteruskan apa adanya (duplikat tetap ditolak validasi);
   - *per laporan/kasus (panjang)*: bila ada kolom tanggal — dikelompokkan per kab/kota × minggu ISO (× spesies);
     kolom jumlah dijumlahkan, suhu dirata-rata; **tanpa kolom jumlah, setiap baris dihitung 1**; teks hasil lab menjadi
     jumlah diperiksa & positif;
   - *lebar*: ≥ 4 kolom berjudul minggu/tanggal (`M30`, `W30`, `Minggu 30`, tanggal, atau angka berurutan) diubah menjadi baris
     (*melt*); sel kosong = tidak melapor (bukan nol); kolom "Total" diabaikan. Field nilai ditebak dari judul tabel, bisa diganti.
   - Tahun diambil dari kolom tahun, label minggu (`2026-W12`), tanggal, judul file ("… Tahun 2026"), atau isian *Tahun bawaan*.
   - Sumber ditebak dari kolom (mis. spesies → iSIKHNAS; satwa liar dominan → SEHATSATLI; ILI saja → SKDR) atau kolom sumber.
6. **Sidik jari format** = SHA-256 dari sumber + himpunan nama kolom ternormalisasi (kolom minggu diganti `<minggu>`, sehingga
   rekap minggu berikutnya tetap dikenali). Setelah konfirmasi, pemetaan disimpan di `PemetaanFormat`; unggahan berikutnya
   dengan sidik yang sama **otomatis memakai pemetaan itu** dan menampilkan konfirmasi singkat ("Format dikenali").
7. **Pemrosesan ulang:** file asli tersimpan, sehingga dari laporan validasi ada tautan *ubah pemetaan & proses ulang*;
   konfirmasi ulang membuat unggahan validasi baru (impor = upsert).
8. **Audit:** `format_bebas_unggah` (hash, sidik, tebakan awal + keyakinan), `format_bebas_koreksi` (perubahan kolom, sheet,
   header, format, sumber, wilayah: nilai lama → baru), `alias_wilayah_simpan`, `format_bebas_konfirmasi` /
   `format_bebas_proses_ulang` (pemetaan final per kolom + metode aturan/tersimpan/manual), `berkas_asli_unduh`.

Contoh file berantakan (sintetis) di `data/contoh/`:
- `DATA_CONTOH_SINTETIS_SKDR_rekap_mingguan_berantakan_*.xlsx` — 2 sheet (Petunjuk + Rekap), baris judul gabungan,
  header 2 tingkat (Jumlah Kasus → ILI/Pneumonia/Diare), nama wilayah digabung vertikal, ejaan bervariasi
  ("KOTA BOGOR", "Kab. Tanggerang", "Serang (Kab)", "Bekasi" yang ambigu), baris TOTAL dan catatan kaki;
- `DATA_CONTOH_SINTETIS_iSIKHNAS_laporan_per_kejadian_*.csv` — per laporan, tanggal campuran
  ("14 September 2026", "15/09/2026", ISO, "09-Sep-2026"), "KABUPATEN BOGOR", "Bogor (Kab)", "SUKABUMI KAB.", "Cianjoer",
  hasil lab teks;
- `DATA_CONTOH_SINTETIS_ILI_tabel_lebar_mingguan_*.csv` — pemisah titik-koma, judul berisi tahun, kolom wilayah tanpa judul,
  minggu sebagai kolom (M30…M41), kolom Total, baris Jumlah, sel kosong untuk wilayah yang tidak melapor.

## 8. Data contoh & batas wilayah

- **Wilayah (nasional):** **514 kab/kota** dengan kode & nama Kemendagri (Kepmendagri 300.2.2-2138/2025, via
  github.com/cahyadsn/wilayah, MIT) + 38 provinsi (`data/referensi_kemendagri_nasional.json`). Poligon: **geoBoundaries gbOpen
  IDN ADM2** (sumber BPS/WFP/OCHA ROAP, 2020; lisensi **CC BY 3.0 IGO** — atribusi wajib, tercantum di peta), disederhanakan
  0,01° → `data/wilayah_nasional.geojson` (±1 MB). Disiapkan oleh `scripts/siapkan_wilayah_nasional.py`: 514/514 cocok;
  4 ganti nama resmi (Toba Samosir→Toba, Mamuju Utara→Pasangkayu, Maluku Tenggara Barat→Kepulauan Tanimbar, Kota Baru→Kab. Kotabaru),
  3 fuzzy (Mahakam Ulu, Pangkajene dan Kepulauan, Kep. Siau Tagulandang Biaro), 5 poligon non-administratif (danau/hutan/waduk)
  dibuang; 28 kab/kota kepulauan tanpa tetangga darat. Rincian & perbedaan: `data/catatan_batas_wilayah.md`.
  Batas 2020 ≠ batas resmi terbaru BIG/Kemendagri; jangan dipakai untuk keperluan hukum/administratif.
- **Data contoh** hanya untuk 19 kab/kota di Banten (6) dan Jawa Barat (13).
- **Data:** 2023-W01 s.d. minggu lengkap terakhir, sepenuhnya sintetis (seed tetap), diimpor melalui jalur validasi yang sama.
  Skenario fiktif yang ditanam:
  - **A.** Kab. Bogor 2026-W36–W40: kematian unggas mendadak + lab positif (W36), ILI/SARI naik (W37–W40), hujan ekstrem (W37–W39) → skor 3. Kota Depok (tetangga) ikut naik.
  - **B.** Kab. Lebak 2026-W33–W34: kematian kelelawar (SEHATSATLI) + ILI naik.
  - **C.** Kab. Karawang 2026-W40–W41: ILI naik + anomali hujan, tanpa sinyal hewan → skor 2.
  - **D.** Kab. Pandeglang berhenti melapor SKDR sejak 2026-W30 → terlihat di Kelengkapan.
  - **E.** Kab. Serang 2025-W04–W06: kematian unggas + ILI naik.
  - Selain itu ada sinyal “acak” akibat variasi alami data sintetis — realistis: analis perlu menyaring.
- Penanda: nama file `DATA_CONTOH_SINTETIS_*`, kolom `is_sintetis` di DB, nama file DB, kolom `data_sintetis` di ekspor,
  dan catatan kecil di halaman Metode selama data sintetis dimuat. Tidak ada banner di antarmuka (permintaan tampilan MVP);
  jangan menampilkan dashboard ini sebagai data nyata selama data contoh masih dimuat.

## 8b. Data publik asli (konektor)

`python manage.py tarik_data_publik` menjalankan konektor di `surveilans/konektor/` berurutan
(`who_fluid → who_flunet → pkh_sitrep → nasa_power → chirps → skdr_pdf`) lalu menghitung ulang skor.
Kegagalan satu konektor dicatat (status *gagal/sebagian*, pesan galat, traceback) dan **tidak** menghentikan konektor lain.

| Konektor | Sumber | Tingkat | Cara | Lisensi / syarat |
|---|---|---|---|---|
| `who_fluid` | WHO FluMart OData `VIW_FID_EPI`, `COUNTRY_CODE eq 'IDN'` | **nasional**, mingguan | ILI/SARI kasus, kunjungan rawat jalan, rawat inap, situs. Baris umur `All` dipakai bila ada; bila tidak, kelompok umur dijumlahkan (0TO0+1TO4+5TO14+UNKNOWN + **satu** skema dewasa {15TO49,50TO64,65TO} atau {15TO59,60TO}) — tidak ada hitung ganda; selisih All vs jumlah umur dicatat; jumlah situs tidak dijumlahkan. | atribusi WHO wajib; bukan endorsement WHO |
| `who_flunet` | WHO FluMart `VIW_FNT` | **nasional**, mingguan | spesimen diperiksa/positif, A(H1)pdm09, A(H3), **A(H5)**, B, RSV; dijumlah lintas `ORIGIN_SOURCE` | idem |
| `sentinel_pkm` / `sentinel_rs` | Situs "Surveilans ILI-SARI dan COVID-19" → Google Sheets publik per lokasi (tab `WEEKLY`): **39 Puskesmas (ILI)** dan **35 rumah sakit (SARI)**, daftar di `konektor/sentinel_lokasi.py` | **kab/kota** (data sentinel per fasilitas, bukan seluruh kota), mingguan | kasus ILI/SARI + spesimen → `DataManusia`, lapisan **manusia**; fasilitas di kab/kota yang sama dijumlahkan; BKK (pintu masuk negara) tidak diambil | **syarat pakai tidak dinyatakan; mohon izin tertulis sebelum publikasi** |
| `pkh_sitrep` | `awr.ditjenpkh.pertanian.go.id/sitreps/{penyakit}/YYYYMM.html` (11 penyakit) | **kab/kota**, bulanan | sejak 2025-05; tabel kosong = tidak ada kasus; kolom dibaca dari nama header (urutan berubah antar-bulan); sel multi-kab dipecah — setiap kab tercantum dianggap ada kejadian, angka gabungan **tidak dibagi** (disimpan di catatan); bulan > 3 bulan lalu memakai arsip | **lisensi tidak dinyatakan; mohon izin tertulis sebelum publikasi** |
| `nasa_power` | NASA LaRC POWER daily point API (T2M, RH2M; PRECTOTCORR hanya bila `NASA_POWER_HUJAN=1`) | titik kab/kota (grid MERRA-2 0,5°×0,625°) → kab, mingguan | sejak 2020-01-01; titik digabung per sel grid (341 sel untuk 514 kab); rerata mingguan bila ≥ 5 hari | data publik; atribusi diminta |
| `chirps` | **CHIRPS v3.0** harian 0,05° (UCSB CHC) `v3.0/daily/final/sat/{tahun}/chirps-v3.0.sat.YYYY.MM.DD.tif` (bawaan; sumber `chirps_v3`). `CHIRPS_VERSI=2`: v2.0 COG + cadangan `tifs/p05/*.tif.gz` (sumber `chirps`) | **kab/kota**, mingguan | hanya kotak Indonesia (94,95–141,05 BT; 11,05 LS–6,05 LU) yang dibaca; potongan GeoTIFF diarsip (SHA-256) & dipakai ulang; rerata poligon (piksel berpusat di dalam poligon; kab kecil: piksel tersentuh/titik); mingguan = jumlah 7 hari (minggu lengkap saja); bawaan sejak 2024-01-01 | domain publik; sitasi Funk et al. 2015 |
| `skdr_pdf` | Laporan mingguan PHEOC Kemenkes `…-m{WW}-{YYYY}.pdf` | **provinsi**, mingguan | **EKSPERIMENTAL / RAPUH**: grafik "Berdasarkan Provinsi Tahun …" dibaca dari posisi kata PDF (pdfplumber) untuk ILI, pneumonia, ISPA, flu burung; angka kumulatif tahun berjalan disimpan, mingguan = selisih dua laporan berurutan; celah → kosong; selisih negatif → kosong + catatan | **lisensi tidak dinyatakan; mohon izin tertulis sebelum publikasi** |

**CHIRPS v3.0 vs v2.0.** CHC menyatakan produksi CHIRPS v2.0 berakhir setelah Desember 2026; v3.0 penggantinya (koreksi
*gauge undercatch* → umumnya lebih basah). Karena itu v3.0 menjadi bawaan dan disimpan sebagai sumber **terpisah** `chirps_v3`,
sehingga baseline musiman tidak mencampur dua versi. v2.0 tetap tersedia dengan `CHIRPS_VERSI=2` (data v2 lama di basis data
tidak dihapus). Per 22-10-2026, v3.0 final harian tersedia s.d. 30-09-2026 (Oktober belum terbit → "belum tersedia", bukan galat).

**Validasi sama dengan unggahan.** Setiap baris hasil konektor melewati aturan yang sama dengan unggahan CSV
(`surveilans/validasi.py`: `cek_minggu`, `cek_nilai` → `saring_konektor`): minggu ISO valid & tidak di masa depan, nilai tidak
negatif, positif ≤ diperiksa, suhu 10–40 °C dan hujan ≤ 700 mm/minggu (peringatan). Baris ditolak tidak disimpan; jumlah
diperiksa/ditolak/peringatan + contoh pesan tercatat di `TarikanData.detail["validasi"]`. (Versi laptop menulis lewat objek
`Unggahan`; di versi gabungan ini aturan yang sama dipakai langsung agar 180 ribu+ baris tidak membanjiri daftar unggahan.)
Batas tahun untuk seri resmi konektor 2000 (FluNet mulai 2004); unggahan manual tetap ≥ 2010.

**NASA POWER & GEOSIT (temuan versi laptop, Okt 2026).** POWER menyambung hari terbaru dengan sumber NRT "GEOSIT". Bila satu
respons memuat GEOSIT (`header.sources`), **semua** nilai hujan PRECTOTCORR di respons itu tampil **24×** (0,02 → 0,48 mm;
13,53 → 324,72 mm); suhu tidak terpengaruh. Versi ini **tidak** mengambil hujan dari POWER secara bawaan (hujan = CHIRPS). Bila
`NASA_POWER_HUJAN=1`: hujan dari respons ber-GEOSIT selalu dibuang, hari terakhir yang murni MERRA-2 dicari sekali per tarikan
dengan pencarian biner, dan hujan diminta ulang sampai hari itu saja (logika dari versi laptop). Pembanding versi laptop: hujan
POWER berkorelasi 0,78 dengan CHIRPS tetapi levelnya ±56% CHIRPS → disimpan sebagai sumber terpisah, jangan dicampur.

**Asumsi spesies PKH.** Tabel spesies di Sitrep PKH hanya **nasional** (mis. HPAI: ayam/itik); kejadian per kab/kota dianggap
unggas untuk HPAI. Disimpan di `PeriodeLaporan.ringkasan`, tidak dipecah ke kab/kota.

**Izin sebelum dijadwalkan.** Penjadwal Docker hanya menarik data publik bila `KONEKTOR_PUBLIK=1` (bawaan 0: hanya hitung skor).
Nyalakan setelah ada persetujuan tertulis PHEOC Kemenkes (SKDR) dan Ditjen PKH (sitrep) — lisensi keduanya tidak dinyatakan.

**Peta dasar.** Bawaan **Esri World Light Gray** (tanpa kunci; atribusi Esri/HERE/Garmin/© OpenStreetMap contributors).
Server ubin OSM (`tile.openstreetmap.org`) **tidak** dipakai: kebijakannya memblokir aplikasi seperti ini ("403 Access blocked",
osm.wiki/Blocked) — itulah galat di versi laptop lama; Referer yang dibuang (`Referrer-Policy: same-origin`) memperparahnya.
**CARTO Positron** (`light_all`) sejak 25-09-2026 hanya melayani dengan **kunci API gratis** (carto.com/basemaps/apikey;
non-komersial s.d. 5 juta permintaan/bulan); tanpa kunci ubinnya bertulisan "API KEY REQUIRED" (HTTP 200, jadi tidak terdeteksi
sebagai galat). Isi `CARTO_API_KEY=…` di `.env`/lingkungan untuk memakainya. URL bebas: `BASEMAP_URL` + `BASEMAP_ATTRIBUTION`;
`BASEMAP_AKTIF=0` mematikan peta dasar (intranet/luring). Bila penyedia gagal/diblokir (≥ 3 ubin galat dan lebih banyak galat
daripada yang termuat), lapisan ubin disembunyikan otomatis, koroplet tetap tampil di latar polos, dan atribusi menulis
"peta dasar tidak tersedia". `Referrer-Policy: strict-origin-when-cross-origin` (Django, nginx, Caddy). Leaflet 1.9.4, htmx,
Plotly sudah di-*vendor* di `surveilans/static/vendor/` (tanpa CDN; hanya ubin peta dasar yang butuh internet).

**Sentinel ILI/SARI (lapisan manusia) — temuan dari data asli, 22 Okt 2026.**
1. **Minggu sumber dimulai hari Minggu**, bukan Senin (`week_start` = Minggu, `week_end` = Sabtu). Minggu ISO dihitung dari Senin di
   dalam rentang itu: "week 36" yang dimulai 6 Sep 2026 menjadi ISO 2026-W37. Tanpa ini seluruh angka bergeser satu minggu.
2. **Revisi ganda:** minggu yang sama bisa tercatat dua kali, kolom `is_latest`/`revision_no` kosong, dan `timestamp` memakai tiga
   format campuran (`2026-03-31 15:50:57`, `27/01/2026`, `1/19/2026` bergaya Amerika). Dipakai **baris terbawah** sheet. Contoh:
   RSUP Hasan Sadikin, minggu mulai 11 Jan 2026, tercatat 0 lalu 16 pada tanggal yang sama → dipakai 16 (mohon dikonfirmasi ke pengelola).
3. **Salah isi di sumber ditolak oleh validasi**, bukan diimpor: pada 22 Okt 2026 tiga baris bernomor minggu di masa depan
   (PKM Sukamerindu minggu 46 yang dilaporkan 12 Okt, PKM Cengkareng minggu 44 yang dilaporkan 31 Agu, RSUP Kariadi minggu 47 yang
   dilaporkan 29 Jun). Tampil di halaman Sumber publik sebagai pesan "DITOLAK".
4. **Ini data sentinel per fasilitas.** Satu Puskesmas hanya 4–23 kasus ILI per minggu, jadi lonjakan kecil mudah melewati ambang
   (min. 5 kasus). Hasil tarikan pertama: 300 dari 1.789 sel-minggu ber-data manusia berstatus aktif (aturan tren 4 minggu +50%),
   karena riwayat baru Januari 2026 dan belum ada baseline historis. **Jangan dibaca sebagai jumlah kasus kab/kota.**
   Penyebut (kunjungan/rawat inap) dan kelompok umur ada di sumber tetapi belum disimpan.
5. **Daftar lokasi disalin manual** dari folder Drive (Drive tidak menyediakan daftar berkas tanpa kunci API). Lokasi baru harus
   ditambahkan ke `sentinel_lokasi.py`. Entri bertanda `PERIKSA` dipetakan ke kab/kota dari lokasi fasilitas menurut pengetahuan
   umum dan perlu dikonfirmasi (RS Hasri Ainun Habibie, RSUD Sulbar, RSUD Papua Barat, RS Depati Bahrin, RSUP Sardjito, PKM Simpang
   Sungai Duren). Tab diambil berdasarkan **nama** (`WEEKLY`) karena ID tab berbeda di tiap berkas; `gviz` diam-diam mengembalikan tab
   pertama bila nama tab tidak ada, sehingga kolom wajib dan `site_id` diperiksa dan konektor gagal keras bila tidak cocok.

**SKDR PDF: penomoran minggu (diperbaiki 22 Okt 2026).** Nomor "M<k>" pada SKDR adalah minggu **epidemiologi** (Minggu–Sabtu; minggu 1 =
pekan yang memuat 4 Januari), bukan ISO. Bukti: tahun 2025 punya M53 (ISO 2025 hanya 52 minggu; 38 provinsi ditolak validasi sebagai
"2025-W53 di luar rentang") dan data sentinel Kemenkes juga mulai hari Minggu. Versi sebelumnya membaca nomor itu sebagai ISO, sehingga
tren provinsi bergeser satu minggu. Sekarang kumulatif disimpan dengan penomoran SKDR asli (kumulatif direset per tahun SKDR) dan deret
**mingguan** turunan disimpan dengan minggu ISO lewat hari Senin di pekan itu (`minggu_epi_ke_iso`: M41-2026 → ISO 2026-W42;
M53-2025 → ISO 2026-W01). Deret mingguan dihitung ulang penuh setiap tarikan dan baris lama yang salah minggu otomatis terhapus, jadi
cukup menjalankan `PERBARUI_DATA.bat` sekali. Asumsi kalender ini (MMWR) belum dikonfirmasi PHEOC. Sembilan PDF 2025 (M27, M30, M33,
M36, M40, M43, M44, M47, M52) berisi grafik berupa gambar dan tidak terbaca tanpa OCR; pesannya muncul di setiap tarikan.

**Sopan & dapat diaudit.** User-Agent proyek dengan kontak (`KONEKTOR_KONTAK`), jeda ≥ 1,5 dtk per host, percobaan ulang dengan
backoff untuk 429/5xx/timeout, 404 = "belum terbit" (bukan galat). Setiap berkas asli disimpan di `media_privat/arsip_publik/<konektor>/<sha256>.*`
(tidak disajikan web) + baris `ArsipSumber` (URL, SHA-256, ukuran, waktu). Setiap tarikan = baris `TarikanData` + entri audit log
`tarik_data_publik` (tombol: `tarik_data_publik_diminta`).

**Dapat diulang / dilanjutkan.** Penyimpanan bersifat upsert (WHO, POWER, CHIRPS, SKDR) atau ganti-per-periode (PKH: hapus-lalu-isi
per penyakit×bulan), jadi tarikan ulang tidak menggandakan data. CHIRPS, PKH lama, dan SKDR memakai arsip yang sudah ada, sehingga
tarikan yang terputus cukup dijalankan ulang dan melanjutkan dari hari/bulan/minggu yang belum ada. Tarikan berstatus *berjalan*
yang prosesnya sudah mati ditandai *gagal* otomatis. CHIRPS dapat dibatasi: `--sejak 2026-01` dan/atau `KONEKTOR_PROVINSI=32,36`.

**Tingkat geografis.** Data nasional/provinsi disimpan di `SeriKonteks` (tingkat `nasional`/`provinsi`) dan **tidak pernah
dipecah ke sel kab/kota**. Ditampilkan sebagai panel nasional (peta & detail: ILI/SARI FluID + % positif FluNet) dan tren SKDR
provinsi (detail). **Indikator konteks** (opsional): positivitas influenza nasional > rata-rata + 2 SD minggu yang sama ±2 minggu
pada tahun-tahun sebelumnya (≥ 2 tahun, ≥ 5 titik; minggu dengan < 10 spesimen diabaikan) ditandai `konteks_aktif` dan dijelaskan
di alasan sel, **tidak** menambah skor 0–3 kecuali `KONTEKS_MASUK_SKOR=1` (+1, maks. 3).

**Kejadian hewan bulanan → minggu.** Satu kejadian Sitrep PKH di kab K pada bulan B dianggap "ada kejadian" pada **semua minggu ISO
yang beririsan dengan bulan B** (mis. Maret 2026 = 2026-W09…W14); jumlah tidak dibagi per minggu. Alternatif versi laptop:
`PKH_JENDELA=kamis` — minggu milik bulan yang memuat hari Kamisnya (Maret 2026 = W10…W13; setiap minggu tepat satu bulan). Setelah itu aturan lapisan Hewan
yang sama berlaku (jendela ±2 minggu, wilayah sendiri atau tetangga). Hanya penyakit di `PENYAKIT_HEWAN_RELEVAN` (bawaan `HPAI`)
yang menyalakan lapisan; penyakit lain ditampilkan sebagai informasi. Sitrep yang terbit untuk penyakit relevan menandai seluruh
kab/kota "berdata hewan" pada bulan itu (tabel kosong = tidak ada kasus terkonfirmasi, bukan tidak melapor).

**Mode data.** `Publik asli` = semua baris `is_sintetis=False` (konektor publik + unggahan asli), `Sintetis` = data contoh,
`Gabungan` = keduanya (seri sintetis berlabel `[sintetis]`). Skor (`SelSkor`/`Sinyal`) dihitung terpisah per mode; mode publik &
gabungan mulai 2024-W01 (awal CHIRPS). Setiap grafik menampilkan sitasi sumber + minggu data terakhir + lag + waktu tarik (WIB).
Ekspor membawa kolom `data_sintetis`, `mode_data`, `sumber_dan_lisensi` dan (Excel) lembar "Sumber & lisensi".

**Hasil tarikan live 21-10-2026 (WIB)** — angka dihitung ulang langsung dari basis data pada 22-10-2026 dan cocok
(`SELECT count(*) … WHERE is_sintetis=0`). Baris CHIRPS ini masih **v2.0** (sebelum v3.0 menjadi bawaan); tarikan baru masuk ke
sumber `chirps_v3`. Hasil uji asap versi gabungan (DB baru) ada di §11.

| Konektor | Baris tersimpan | Cakupan data | Lag thd minggu lengkap terakhir (2026-W42) | Catatan |
|---|---|---|---|---|
| WHO FluID | 2.945 (seri×minggu) | 2012-W24 … 2026-W39 | 3 minggu | 1 unduhan |
| WHO FluNet | 6.545 | 2004-W36 … 2026-W41 | 1 minggu | 1 unduhan |
| Sitrep PKH | 1.370 kejadian kab×bulan (11 penyakit × 17 bulan = 187 laporan) | 2025-05 … 2026-09 | bulanan; 2026-10 belum terbit | semua nama kab cocok (0 tidak cocok); HPAI 20 baris kab×bulan |
| NASA POWER | 182.470 kab×minggu | 2020-W01 … 2026-W42 | 0 minggu (nilai minggu terakhir dapat direvisi) | 341 titik grid |
| CHIRPS | 73.502 kab×minggu (514 × 143) | 2024-W01 … 2026-W39 | 3 minggu (CHIRPS final terbit bulanan) | 1.004 hari, ±27 menit dengan 3 utas; Okt 2026 belum terbit |
| SKDR PDF | 12.086 (kumulatif + selisih, 4 indikator × ≤ 38 prov) | 2025-W16 … 2026-W40 (48 minggu data) | 2 minggu | 51 PDF terbaca; 11 PDF grafik provinsinya berupa gambar (tidak bisa dibaca tanpa OCR) + 1 galat SSL; 33 nomor minggu tidak terbit; 15 selisih negatif dikosongkan |

## 9. Keamanan & pelindungan data (UU PDP)

Yang sudah diterapkan di prototipe:
- **Agregat saja.** Skema tidak memiliki kolom identitas individu (nama, NIK, alamat, tanggal lahir). Ini menekan risiko
  UU No. 27/2022 tentang Pelindungan Data Pribadi. Tetap waspadai **sel kecil** (mis. 1–2 kasus di wilayah kecil) yang
  bisa mengidentifikasi orang: pertimbangkan penyamaran angka < 5 pada ekspor untuk viewer.
- **Kontrol akses berbasis peran** (Django Groups); semua halaman & API wajib login; viewer baca-saja.
- **Audit log append-only:** login, login gagal, validasi/impor/batal unggahan (dengan SHA-256 file), perubahan status sinyal
  (nilai lama & baru), ekspor, hitung skor.
- Proteksi bawaan Django: CSRF, ORM (anti SQL injection), auto-escape template (anti XSS), hash kata sandi PBKDF2,
  validator kata sandi (min. 10 karakter), `X-Frame-Options: DENY`, `nosniff`, sesi 8 jam.
- Unggahan template: hanya `.csv`, maks. 5 MB / 50.000 baris, file tidak disimpan.
- Unggahan format bebas: `.csv/.xlsx/.xls`, maks. 10 MB / 100.000 baris. **File asli disimpan** di `MEDIA_ROOT`
  (`media_privat/`, nama file di disk = hash) yang **tidak disajikan web server**; hanya Analis dan Admin yang dapat mengunduhnya
  (tercatat di audit). Hanya kolom terpetakan yang diimpor; kolom yang tampak berisi data pribadi diberi peringatan.
  Retensi: `python manage.py hapus_berkas_asli --hari 90` (jadwalkan via cron) menghapus file asli lama; hash & metadata tetap.
- Ekspor CSV/Excel dilindungi dari *formula injection*.
- Mode produksi (`DJANGO_DEBUG=false`): `SECRET_KEY` wajib dari environment, cookie Secure, HSTS, redirect HTTPS.
  `python manage.py check --deploy` bersih kecuali saran HSTS preload.
- Tidak ada CDN: JS pihak ketiga disajikan dari server sendiri.

Rekomendasi sebelum produksi:
- **2FA untuk admin/analis** (mis. `django-otp` / `django-two-factor-auth`) dan pembatasan percobaan login (`django-axes`).
- **HTTPS** wajib (Nginx + sertifikat; contoh di `deploy/nginx.conf`), server di infrastruktur BRIN/cloud dalam negeri.
- **Backup terenkripsi** harian `pg_dump` (mis. `pg_dump | gpg --encrypt` atau `restic`), simpan di lokasi terpisah, uji restore berkala.
- **Perjanjian berbagi data (PKS/MoU)** dengan Kemenkes, Kementan, KLHK, BMKG: tujuan, tingkat agregasi, retensi, siapa boleh melihat apa.
- Akun per orang (tanpa akun bersama), tinjau hak akses tiap 6 bulan, hapus akun demo.
- Pemindaian dependensi (`pip-audit`) dan pembaruan keamanan rutin; log server dipantau.

## 10. Produksi (Docker Compose + PostgreSQL/PostGIS)

```bash
cp .env.example .env        # isi SECRET_KEY, host, kata sandi DB
# letakkan sertifikat TLS di deploy/certs/fullchain.pem & privkey.pem
docker compose up -d --build
docker compose exec web python manage.py migrate
docker compose exec web python manage.py muat_wilayah     # ganti dengan GeoJSON batas resmi
docker compose exec web python manage.py createsuperuser
```

Layanan: `db` (postgis/postgis:16), `web` (gunicorn), `scheduler` (`tarik_data_publik` + hitung skor tiap Senin 06:00 WIB; volume `media` untuk arsip), `nginx` (TLS, header keamanan,
`client_max_body_size 12m`). Volume: `pgdata`, `static`, `media` (file asli unggahan, `/app/media_privat`).
`deploy/entrypoint.sh` menjalankan `collectstatic` setiap container `web` start sehingga volume statis tidak basi setelah rebuild.
Untuk VPS dengan HTTPS otomatis (Caddy) dan backup terenkripsi, lihat `DEPLOY_VPS.md`.
**Konfigurasi Docker belum diuji** pada box pembuatan prototipe (Docker tidak tersedia di sana); uji dulu di server staging.

## 11. Pengujian

```bash
python manage.py test surveilans          # Windows: .venv\Scripts\python manage.py test surveilans
```

**278 uji** (tanpa jaringan; `test_sentinel.py` menambah 18, memakai tab WEEKLY asli sebagai fixture), lulus di Python 3.13 dan 3.14 (Django 6.1, pdfplumber 0.11.10, pypdfium2 5.14, rasterio 1.5.2,
numpy 2.5.4). Dengan paket inti saja (`requirements.txt`): 85 lulus + 6 dilewati (CHIRPS/SKDR PDF/xlwt) — tidak ada yang gagal.

- `tests.py` (23): ambang historis mean+2SD, cadangan tren 4 minggu (+50%), minimum kasus, minggu tanpa laporan ≠ nol,
  anomali lingkungan ±1,5 SD (dua arah), sinyal hewan dari tetangga & jendela ±2 minggu, lab positif saja, skor 3 & status analis
  bertahan setelah hitung ulang; validasi; hak akses peran; audit log append-only; formula injection pada ekspor.
- `test_format_bebas.py` (18): format bebas (tanggal, wilayah, tebakan kolom, Excel berjudul/bersel gabungan — uji `.xls`
  dilewati bila xlwt tidak terpasang —, format panjang/lebar, sidik jari, alur view).
- `test_konektor.py` (20): fixture asli tersimpan di `surveilans/fixtures_publik/` (WHO, Sitrep PKH, PDF SKDR, NASA POWER):
  FluID/FluNet, PKH (nama header, tabel kosong, multi-kab, Kota vs Kab.), SKDR 38 provinsi, POWER mingguan, CHIRPS rerata
  poligon, konteks nasional, arsip SHA-256 + offline, halaman Sumber publik & tombol tarik, tarikan basi.
- `test_gabungan.py` (30, baru): alias `ambil_data_publik` ↔ `tarik_data_publik` (termasuk tanpa argumen = semua); `DB_PERAN`
  (data contoh ditolak di DB nyata, konektor & tombol ditolak di DB sintetis, tebakan dari nama berkas); `siapkan_db` memuat 514
  wilayah + akun demo & idempoten; DB versi lama diganti nama (bukan dihapus); hitung ulang hanya mode yang berdata;
  `PKH_JENDELA=kamis`; WHO gagal keras pada HTML/kolom hilang; dependensi opsional hilang → status gagal jelas; HTTP 403 tidak
  disembunyikan sebagai 404; PKH pemisah ribuan "1.090"; WHO idempoten; User-Agent berkurung seimbang; gerbang validasi konektor
  (DataLingkungan, KejadianHewanBulanan, SeriKonteks); POWER GEOSIT (hujan dibuang, pencarian biner, mingguan lengkap); SKDR
  pencari halaman pypdfium2 + cadangan pdfplumber (akar galat `KeyError: 'skdr_ili'`); peta dasar CARTO, dapat dimatikan,
  `Referrer-Policy: strict-origin-when-cross-origin`.

**Uji asap versi gabungan (22-10-2026, Python 3.14.8, basis data baru, tanpa arsip/cache):** `periksa_db_lama` → `migrate`
(1 dtk) → `siapkan_db`: 514 kab/kota + akun demo, WHO FluID 2.945 baris (2012-W24…2026-W39), FluNet 6.545 (2004-W36…2026-W41),
Sitrep PKH 1.370 kejadian kab×bulan dari 187 laporan (2025-05…2026-09; 301 dtk), NASA POWER 182.470 kab×minggu dari 341 titik
(2020-W01…2026-W42; 516 dtk), validasi 0 ditolak; hitung skor 75.044 sel (10 dtk); total **13,8 menit**. CHIRPS v3.0 14–30 Sep
2026: 17 hari, 1.028 baris, 33 dtk (±1,9 dtk/hari; Oktober "belum terbit"). Pembanding minggu yang sama: v3/v2 = 0,96, r = 0,91.
Skor Publik asli: 15.819 sel skor 1, 113 sel skor 2 (45 kab), 0 skor 3. `buat_data_contoh` ditolak di DB nyata; `ambil_data_publik`
ditolak di DB data contoh. Server: login 200, peta & Sumber publik 200, peta dasar 40 ubin HTTP 200.

## 12. Batasan prototipe & langkah berikutnya

- Format kolom tiap sistem sumber adalah **asumsi**; perlu contoh ekspor asli SKDR, sentinel, SIZE, iSIKHNAS, SEHATSATLI untuk menyesuaikan alias.
- **Data publik:** tidak ada data ILI/SARI manusia **tingkat kab/kota** yang publik — WHO hanya nasional, SKDR PDF hanya
  provinsi. Pada mode Publik asli lapisan Manusia kab/kota karena itu tidak pernah aktif dan skor maksimum praktis = 2
  (Hewan HPAI + Lingkungan); skor 3 memerlukan unggahan data sentinel/SKDR kab/kota asli. Baseline CHIRPS baru mulai 2024
  (riwayat ≤ 2 tahun, sering memakai cadangan "riwayat 3 tahun wilayah" yang tidak musiman → anomali hujan musim hujan mudah
  terpicu); perpanjang dengan `tarik_data_publik --sumber chirps --sejak 2015-01` (±1,6 detik/hari dengan 3 utas; ±1,5 jam per 10 tahun).
  NASA POWER grid kasar (0,5°×0,625°): kab bertetangga sering berbagi nilai suhu yang sama. Sitrep PKH bulanan, hanya diagnosa
  definitif, sejak Mei 2025. SKDR PDF rapuh: sebagian edisi 2025 menyajikan grafik provinsi sebagai gambar (perlu OCR),
  dan selisih kumulatif mencampur laporan terlambat. Batas wilayah 2020.
- **Lapisan Lingkungan terlalu peka (usulan, BELUM diubah).** Aturan sekarang: |z| > 1,5 SD per sumber × per indikator,
  dua arah, lalu di-OR (hingga 4 uji per sel) → banyak sel aktif. Diukur 22-10-2026 pada mode Publik asli (514 kab × 146 minggu
  = 75.044 sel): DB nasional dengan CHIRPS v2 + POWER **31,3 %** sel aktif; DB baru versi gabungan (POWER saja, CHIRPS v3 baru
  2 minggu) **20,1 %**; audit versi laptop setelah isi riwayat **35,8 %**. Simulasi dari nilai z tersimpan (DB nasional):
  |z| > 2 → 16,1 %; hanya z > +1,5 (hujan/suhu di atas normal) → 24,7 %; z > +2 → 14,0 %; |z| > 1,5 dua minggu berturut-turut
  → 16,3 %. Usulan: (a) z > +2 satu arah untuk hujan (banjir/genangan) dan suhu, (b) wajib 2 minggu berturut-turut, (c) satu
  sumber per indikator (hujan = CHIRPS v3, suhu = POWER) agar uji tidak berlipat, (d) baseline musiman ≥ 3 tahun (jalankan
  `ISI_RIWAYAT_2023.bat` / `--sejak 2015-01`) sebelum lapisan dipakai untuk skor. Target kasar ≤ 10 % sel aktif; perlu
  disepakati dengan epidemiolog sebelum diterapkan.
- Hitung ulang skor seluruh sel: 514 kab × ±146 minggu ≈ 75 ribu sel per mode, ±15 detik (publik) / ±45 detik (semua mode) di SQLite.
- Geometri disimpan sebagai GeoJSON, belum `GeometryField` PostGIS; tetangga dihitung saat persiapan, bukan kueri spasial.
- 2FA, rate-limit login, dan penyamaran sel kecil belum diimplementasikan (direkomendasikan di atas).
- Lapisan manusia belum memakai % positif influenza sebagai pemicu (hanya ditampilkan); dapat ditambahkan.
- Antarmuka belum diuji pengguna (UAT) dengan Kemenkes/Kementan/KLHK.
- Format bebas: referensi nama wilayah baru Jabar & Banten (35 kab/kota); untuk nasional, muat 514 kab/kota Kemendagri.
  Kamus sinonim & ambang dibuat dari pengalaman umum, belum dikalibrasi dengan ekspor asli tiap sistem. Daftar kasus dengan
  kolom diagnosis campuran (ILI/SARI dalam satu kolom) belum dipisah otomatis; bila tidak ada kolom jumlah, semua baris dihitung
  ke field utama sumber. Header 2 tingkat memakai baris anak sebagai nama kolom bila baris anak lebih informatif.
  File .xls lama dibaca dengan xlrd (tanpa rumus); file terenkripsi/berpassword tidak didukung.

## 13. Asal fitur (penggabungan versi laptop + versi nasional, 22-10-2026)

| Dari versi laptop (Windows) | Dari versi nasional (server) |
|---|---|
| `.bat` klik-dua-kali (`JALANKAN_DASHBOARD`, `PERBARUI_DATA`, `ISI_RIWAYAT_2023`), venv & pemasangan otomatis | 514 kab/kota + tetangga, referensi Kemendagri |
| Dua berkas SQLite terpisah: `DATA_NYATA_publik.sqlite3` / `DATA_CONTOH_SINTETIS_demo.sqlite3` (+ pengaman `DB_PERAN`) | Mode Publik asli / Sintetis / Gabungan, skor per mode |
| Perintah `ambil_data_publik` (kini alias) | Perintah kanonik `tarik_data_publik`, `TarikanData`, arsip SHA-256, tombol *Tarik sekarang* |
| CHIRPS **v3.0** (kini bawaan) | Konektor WHO FluID/FluNet, PKH (11 penyakit), NASA POWER (grid), CHIRPS (rerata poligon), SKDR PDF |
| Validasi konektor lewat aturan unggahan | Halaman Sumber publik, sitasi & lisensi, konteks nasional |
| Pengaman GEOSIT NASA POWER (hujan ×24) | Format bebas, ekspor berlisensi, Docker/VPS (Caddy/nginx, backup) |
| `KONEKTOR_PUBLIK` (penjadwal mati sampai ada izin), aturan Kamis PKH (`PKH_JENDELA=kamis`), alias spesies "entog" | Uji & fixture asli |
| WHO gagal keras saat format berubah; uji pemisah ribuan PKH, galat non-404 | |

Tidak dipindahkan dari versi laptop: skema `DataNasional`/`DataHewanBulanan`/`ArsipKonektor` (migrasi
`0003_data_publik_konektor`) — fungsinya sudah tercakup `SeriKonteks`/`KejadianHewanBulanan`/`ArsipSumber`; DB lama diganti nama
otomatis dan dibangun ulang. Modul `konektor/geo.py` (titik pusat poligon) digantikan `Wilayah.titik_lat/lon` yang dihitung saat
memuat wilayah.

## Penduduk per kab/kota (WorldPop)

Konektor `worldpop` mengambil perkiraan penduduk 2020 (grid 1 km, berkas `idn_ppp_2020_1km_Aggregated.tif`, sekitar 11 MB) dari
`data.worldpop.org`, lalu menjumlahkannya di dalam poligon tiap kab/kota. Hasilnya disimpan di tabel `PendudukWilayah`
dan ditampilkan di halaman kab/kota sebagai perkiraan penduduk.

- Fungsi: penyebut untuk membaca kasus sebagai laju per 100 ribu penduduk. Tidak ikut skor dan bukan angka resmi BPS.
- Lisensi: Creative Commons Attribution 4.0 (CC BY 4.0); atribusi tampil di halaman kab/kota dan di halaman Sumber publik.
- Unduhan dilakukan sekali (bertahap, bisa dilanjutkan bila terputus) dan diarsipkan dengan SHA-256. Tarikan berikutnya
  memakai data yang sudah ada; gunakan `--paksa` untuk menghitung ulang.
- Jalankan: `python manage.py ambil_data_publik penduduk --tanpa-skor`.
- Poligon kab/kota di aplikasi ini disederhanakan, sehingga angka dapat sedikit berbeda dari statistik resmi.

### Penduduk resmi BPS (Excel atau CSV)

Untuk angka resmi, unduh tabel penduduk per kab/kota dari situs BPS (Sensus Penduduk 2020 atau proyeksi tahun terbaru) lalu muat:

- Windows: seret berkas ke `MUAT_PENDUDUK_BPS.bat` (memeriksa dulu, menyimpan setelah Anda setuju).
- Perintah: `python manage.py muat_penduduk_bps tabel_bps.xlsx --tahun 2020` (periksa) dan tambahkan `--simpan` untuk menyimpan.
- Nama kab/kota dicocokkan ke kode Kemendagri; yang belum cocok dilaporkan dan dapat diselesaikan dengan
  `--alias "Nama di berkas=KODE"`. Bila tabel dalam ribu jiwa, gunakan `--satuan 1000`.
- Bila ada angka BPS, halaman kab/kota memakainya dan WorldPop hanya menjadi cadangan.


## SINYAL sebagai lapisan analisis: kontrak data dan konektor DHIS2

SINYAL tidak harus menjadi tempat menyimpan data induk. Data agregat mingguan dari sistem lain masuk lewat **kontrak data baku**
(`surveilans/konektor/kontrak.py`): `kode_wilayah` Kemendagri, `tahun`, `minggu` ISO, `indikator` baku, `nilai`, dan `spesies` (hewan).
Indikator baku: ILI, SARI, spesimen, influenza positif, hewan (sakit, mati mendadak, sampel, lab positif), curah hujan, suhu, kelembapan.

**Konektor DHIS2** (`surveilans/konektor/dhis2.py`) hanya MEMBACA (`/api/dataValueSets.json`), tidak menulis balik, dan tidak menyimpan data individual.
1. Minta akun **baca-saja** dan token akses pribadi dari pengelola instansi DHIS2, serta izin penggunaan data.
2. Isi `.env`: `DHIS2_URL` (HTTPS) dan `DHIS2_TOKEN`. Jangan memasukkan token ke folder portabel yang dibagikan.
3. Salin `data/dhis2_pemetaan.contoh.json` ke `data/dhis2_pemetaan.json` dan ganti UID set data, unit organisasi akar, dan data element.
   Unit organisasi dipetakan ke kode Kemendagri lewat daftar eksplisit atau `"unit_dari_kode": true` (kode unit organisasi = kode Kemendagri).
4. Uji dulu: `manage.py ambil_data_publik dhis2` (atau `tarik_data_publik dhis2`). Hasilnya tercatat di Sumber publik: jumlah baris,
   unit tanpa pemetaan, periode selain mingguan, nilai bukan angka. Yang dilewati selalu dilaporkan, tidak diam-diam.

Catatan: respons mentah tidak diarsipkan bawaan (`DHIS2_ARSIP=0`) karena data bukan publik; hanya kolom yang diperlukan yang dipakai,
dan nama pengguna pada respons dibuang. Konektor ini diuji dengan respons tiruan; belum dicoba pada instansi DHIS2 nyata.

**Menjelajahi isi instansi DHIS2** (membantu mengisi pemetaan, hanya metadata): setelah `DHIS2_URL` dan `DHIS2_TOKEN` terisi, jalankan
`manage.py dhis2_jelajah` (unit organisasi tingkat atas dan set data mingguan), lalu `manage.py dhis2_jelajah --set <UID>` (data element beserta UID-nya).
Uji tanpa instansi nyata: `python alat/dhis2_tiruan.py` menjalankan server DHIS2 tiruan lokal (data buatan) dengan pemetaan `data/dhis2_pemetaan.tiruan.json`.

## Jadwal pembaruan dan kesehatan konektor

- **Kesehatan konektor** (`surveilans/kesehatan.py`): tiap sumber dinilai *sehat*, *dengan catatan* (sebagian berhasil, belum pernah ditarik, belum dikonfigurasi),
  atau *perlu perhatian* (gagal 3 kali berturut-turut, tarikan terakhir yang berhasil lebih dari 9 hari lalu, atau data tertinggal melebihi batas per sumber).
  Ambang per sumber ada di `AMBANG`. Sumber yang perlu perhatian memunculkan spanduk di semua halaman dan kolom *Kesehatan* di halaman Sumber publik.
  Pada basis data sintetis spanduk tidak ditampilkan.
- **Pemantauan dari terminal atau cron:** `python manage.py kesehatan_konektor` (kode keluar 1 bila ada yang perlu perhatian).
- **Windows portabel:** salin `portabel/PERBARUI_DATA_OTOMATIS.bat`, `JADWALKAN_PEMBARUAN.bat`, dan `HAPUS_JADWAL.bat` ke folder portabel (sejajar `MULAI.bat`).
  Jalankan `JADWALKAN_PEMBARUAN.bat` sekali untuk mendaftarkan tugas mingguan (Senin 07.00; bila komputer mati, dijalankan saat menyala dan ada jaringan).
  Hasil pembaruan dan kesehatan sumber dicatat di `data\log_pembaruan.txt`.
- Docker dan VPS: layanan `scheduler` atau cron menjalankan `tarik_data_publik` mingguan (lihat DEPLOY_VPS.md).

## Evaluasi surveilans (model logika) dan akses terperinci

- **Evaluasi surveilans** (`/kinerja/`, menu Kelola): indikator disusun menurut model logika surveilans One Health: **masukan → aktivitas → keluaran → hasil → dampak**.
  Tiap indikator berstatus *terukur*, *sebagian* (proksi), atau *belum terukur* (apa yang dibutuhkan ditulis). Dampak (beban penyakit turun) sengaja tidak diisi angka:
  data operasional saja tidak membuktikannya. Halaman yang sama memuat pertanyaan keputusan per pemangku kepentingan dan status penerapan saran narasumber
  (HISP, Bluesquare, FAO, Frontiers). Sumber hitungan: `surveilans/kinerja.py`.
- **Izin halus** (`surveilans/peran.py`): peran Analis, Petugas input, dan Pembaca hanyalah *paket izin bawaan*. Izin per tindakan (`unggah`, `impor`,
  `ubah_status_sinyal`, `tarik_kembali_unggahan`, `tarik_data_publik`, `lihat_audit`, `unduh_berkas_asli`, `kelola_akses`) juga bisa diberikan per pengguna atau
  per grup lewat admin Django (*Izin sistem*), tanpa mengubah peran. Admin (superuser) memegang semuanya.
- **Cakupan hierarkis**: profil koordinasi dapat memuat *provinsi* (kode 2 digit, pisahkan dengan koma) yang mencakup semua kab/kota di dalamnya, di samping daftar kab/kota.
  Penugasan yang tidak cocok dengan master wilayah tidak membuka semua wilayah.
- **Hak akses** (`/akses/`, khusus Admin): ikhtisar peran, sektor, cakupan, dan izin berlaku setiap pengguna.
- **Status izin data** per sumber (`belum jelas`, `lisensi terbuka`, `izin tertulis`, `perjanjian diperlukan`) tampil di Sumber publik dan dihitung di Evaluasi surveilans.

## Tinjauan temuan, definisi sinyal kewaspadaan, dan lag

- **Definisi** (`surveilans/aturan.py`, `surveilans/kamus.py`; tampil di Metode): *sinyal kewaspadaan (alert)* mengikuti Pedoman SKDR: muncul bila kasus melebihi nilai ambang batas
  yang ditetapkan rujukan untuk penyakit itu, wajib diverifikasi, dan belum berarti KLB. Empat jenis sinyal dibedakan: **kewaspadaan** (ambang dari rujukan; kini hanya M3),
  **indikasi kriteria KLB** (M4), **statistik SINYAL** (rancangan sendiri: M1, M2, H1, H2; eksperimental, belum disebut alert), dan **penyerta** (iklim, L1).
  Istilah "skor" diganti "jumlah sektor bersinyal" pada halaman baru; kamus indikator (draf, belum matang) memuat pertanyaan yang masih terbuka per indikator.
- **Verifikasi dan respons** pada sinyal: hasil verifikasi (belum, benar, tidak benar), upaya yang dilakukan, dan rencana tindak lanjut (Daftar sinyal). Dasar indikator respons alert.
- **Tinjauan temuan** (`/tinjauan/`): temuan lintas sektor per minggu dengan bukti dan kode aturan, sektor yang tidak ada datanya (bukan berarti aman), pertanyaan verifikasi
  (draf, bukan SOP; langkah SOP hanya tampil bila berkas SOP disahkan), tindak lanjut tertunda, ringkasan naratif berbasis aturan, ekspor CSV, dan catatan keputusan rapat (izin `catat_tinjauan`).
- **Lag**: pada grafik wilayah, "Geser pendorong (lag)" menggeser hujan, suhu, titik panas, dan PM2.5 0-12 minggu terhadap kasus, dengan korelasi peringkat pada lag itu (bukan bukti sebab).

**Istilah (diganti pada tampilan):** "skor" kini disebut *jumlah sektor bersinyal* (0 sampai 3), "sinyal skor ≥ 2" menjadi *temuan lintas sektor*, dan halaman "Daftar sinyal" menjadi
"Tinjauan temuan (semua minggu)". Nama teknis tidak berubah demi kompatibilitas: kolom `skor` pada API (`/api/v1/`) dan ekspor CSV tetap, dan artinya jumlah sektor bersinyal.

## Alert menurut rujukan, prakiraan horizon panjang, dan ruang koordinasi

- **Alert tidak dikarang.** Hanya aturan yang ambang atau definisinya bersumber rujukan yang disebut sinyal kewaspadaan atau indikasi kriteria rujukan: **M3** dan **M4** (manusia; Pedoman SKDR,
  Permenkes 1501/2010) serta **H2** dan **H3** (hewan; WOAH Terrestrial Animal Health Code Art. 10.4.1 dan 1.1.2). Sektor lingkungan **tidak** punya alert: tidak ada ambang kewaspadaan penyakit
  untuk iklim dalam rujukan yang dibaca, jadi L1 hanya sinyal penyerta. Aturan rancangan sendiri (M1, M2, H1) disebut sinyal statistik. Tinjauan temuan memisahkan temuan bersumber rujukan dari temuan eksperimental
  dan memuat tabel *Kesenjangan rujukan per sektor* (dokumen yang masih dibutuhkan: Juknis Sentinel ILI-SARI, pedoman HPAI Ditjen PKH).
- **Prakiraan horizon panjang** (protokol 1.3): 8, 12, dan 26 minggu dinilai sendiri-sendiri dengan margin lebih ketat (WIS relatif < 0,95); hanya horizon yang lolos ditampilkan, dan horizon yang
  tidak berurutan digambar terpisah. Lebih banyak horizon berarti lebih banyak uji; kelolosan di satu horizon saja perlu dibaca hati-hati.
- **Ruang koordinasi**: strip ringkas di Peta sinyal (temuan, belum diverifikasi, notifikasi baru, lewat tenggat), menu Tinjauan dan Koordinasi di depan, **diskusi lintas sektor** pada tiap temuan
  (koordinator sektor untuk wilayahnya dan analis dapat menulis; semua yang meninjau dapat membaca), serta **ringkasan siap kirim** (salin, email, WhatsApp; hanya agregat).

## Struktur menu

Menu atas dikelompokkan menurut alur kerja, satu menu turun-bawah per kelompok (logo di kiri = Beranda):

| Kelompok | Isi |
|---|---|
| **Peta sinyal** | tautan langsung (halaman utama); tab *Peta* dan *Prakiraan* (eksperimental, hanya yang lolos uji; `/prakiraan/`), tanpa menu tersendiri |
| **Tinjauan temuan** | tautan langsung (tab Minggu ini dan Semua minggu) |
| **Koordinasi** | tautan langsung (lencana merah = notifikasi baru; tombol *Pesan baru*) |
| **Data** ▾ | Kelengkapan pelaporan, Sumber data publik, Unggah data (bila berhak), Ekspor data (periksa data dulu, baru unggah dan ekspor; titik kuning = ada sumber yang perlu perhatian) |
| **Kelola** ▾ | Evaluasi surveilans, Log audit dan Hak akses (hanya yang berhak) |
| **Metode** | tautan langsung, paling kanan; juga ada di footer (definisi, aturan bersumber, kamus, triangulasi) |

Logo SINYAL membuka Beranda. Usulan navigasi dari Codex (`HANDOFF_CLAUDE.md`) diterapkan sebagian: Ekspor ke Data, tautan Kelengkapan pelaporan dan Sumber data publik langsung di menu Data, serta tautan Metode di footer.

Satu kelompok terbuka sekali; klik di luar atau Esc menutupnya.


## Hierarki daerah, pemakaian halaman, dan kosakata
- **Hierarki daerah** (nasional > provinsi > kab/kota): pengguna dengan penugasan (`ProfilKoordinasi`) otomatis dibatasi ke cakupannya di Tinjauan temuan (kedua tab), CSV, dan kotak masuk koordinasi. Cakupan provinsi disimpan sebagai KODE provinsi sehingga kab/kota baru ikut tanpa daftar ulang. Analis dan admin dapat memilih provinsi; pengguna bercakupan secara bawaan hanya melihat cakupannya dan dapat memilih "Semua" untuk membaca wilayah lain (baca saja, sama seperti peta). Akun demo tingkat provinsi: `dinkes_prov_{kaltim,riau,ntb,diy}` (dan `peternakan_`, `lingkungan_`); dibuat bila provinsinya ada di master wilayah.
- **Pemakaian halaman**: hitungan kunjungan per halaman per hari, anonim (tanpa pengguna, IP, atau parameter), tampil di Evaluasi surveilans untuk menilai menu yang tak terpakai. Model `PemakaianHalaman`, migrasi 0020.
- **Kosakata baku**: *sinyal* = satu indikator melewati satu aturan; *temuan* = kab/kota dan minggu dengan dua sektor bersinyal atau lebih; *Tinjauan temuan* = halaman untuk menindaklanjutinya; *Kualitas data* = kelengkapan pelapor + sumber publik. Uji `KosakataTest` mencegah istilah lama muncul kembali.
- **Pesan baru** (Koordinasi, `/koordinasi/baru/`): pesan manual antarsektor di satu kab/kota TANPA harus ada sinyal (kolom `Notifikasi.sinyal` kini boleh kosong, migrasi 0021). Isi: "yang terlihat" dan "yang diminta", sektor tujuan (satu atau lebih), tenggat 24/48/72 jam. Koordinator mengirim atas nama sektornya sendiri; analis memilih sektor asal. Hanya ke kab/kota dalam cakupan pengirim (hierarki daerah). Tercatat di log audit (`kirim_pesan_manual`); pesan identik yang belum dibaca tidak digandakan.

## Buletin surveilans mingguan (.docx), form tindak lanjut di baris
- **Buletin** (`/buletin/?tahun=&minggu=&lingkup=`; tombol "Unduh buletin (Word)" di Tinjauan temuan dan kartu di Ekspor data): dokumen Word A4 yang disusun otomatis dari Tinjauan temuan, siap disunting. Isi: kop dan edisi (tahun-minggu, tanggal Senin sampai Minggu), ringkasan, grafik ILI/SARI nasional 52 minggu dengan prakiraan eksperimental (interval 80%), temuan bersumber rujukan dan eksperimental, verifikasi dan tindak lanjut, catatan rapat, kualitas data dan keterbatasan, serta metode dan rujukan singkat. Mengikuti cakupan wilayah pengguna; tercatat di log audit (`unduh_buletin`). Berlabel DRAF otomatis sampai ditinjau analis; tidak menyebut KLB; sektor tanpa data tidak dianggap aman. Modul: `surveilans/buletin.py`; membutuhkan `python-docx` (di `requirements.txt`; grafik digambar dengan Pillow, tanpa matplotlib).
- **Form tindak lanjut dan kirim notifikasi di dalam baris** Tinjauan temuan: status, hasil verifikasi, upaya, rencana, catatan, dan notifikasi ke sektor lain tanpa pindah ke tab Semua minggu. Hak dan cakupan wilayah tetap ditegakkan di view.
- **Evaluasi surveilans**: indikator baru "Ditanggapi sebelum tenggat (90 hari)", hanya untuk notifikasi yang tenggatnya sudah berlalu atau sudah ditanggapi.

## Prakiraan vs kejadian (uji retrospektif per minggu)
Di tab Prakiraan (Peta sinyal): untuk ILI/SARI nasional, pilih horizon 1, 2, 3, 4, 8, 12, atau 26 minggu; grafik menampilkan apa yang akan diprakirakan model sekian minggu sebelumnya (hanya memakai data sampai saat itu) berdampingan dengan kejadian, beserta rata-rata meleset, kecenderungan, cakupan interval, dan galat terhadap pembanding sederhana, untuk dua tahun terakhir dan seluruh riwayat. Horizon yang tidak lolos protokol diberi tanda. Keterbatasan: memakai angka akhir setelah revisi (bukan angka yang tersedia saat itu) dan model dipilih dari periode uji yang sama, sehingga akurasi nyata kemungkinan lebih rendah. Ini bukan nowcasting. Modul `surveilans/prakiraan/hindcast.py`, JSON `/prakiraan/uji/`.
