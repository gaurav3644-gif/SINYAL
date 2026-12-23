# Template CSV per sumber (prototipe)

Satu baris = satu kab/kota × satu minggu ISO (× satu spesies untuk data hewan). Data **agregat** saja, tanpa nama/NIK/alamat individu.
Pemisah koma atau titik-koma, encoding UTF-8. Kode wilayah = kode Kemendagri 4 digit (`3201` atau `32.01`).

| File | Sumber | Kolom |
|---|---|---|
| template_sentinel_ili_sari.csv | Sentinel ILI/SARI (Kemenkes) | kode_wilayah, tahun, minggu, jumlah_ili, jumlah_sari, spesimen_diperiksa, influenza_positif |
| template_skdr.csv | SKDR (Kemenkes) | kode_kab, tahun, minggu_epid, kasus_ili |
| template_size.csv | SIZE | kode_wilayah, tahun, minggu, suspek_zoonosis_pernapasan, spesimen_diperiksa, lab_positif |
| template_isikhnas.csv | iSIKHNAS (Kementan) | kode_wilayah, tahun, minggu, spesies, jumlah_sakit, jumlah_mati_mendadak, sampel_diperiksa, lab_positif |
| template_sehatsatli.csv | SEHATSATLI (KLHK) | kode_wilayah, tahun, minggu, spesies, jumlah_sakit, jumlah_mati_mendadak, sampel_diperiksa, lab_positif |
| template_chirps.csv | CHIRPS | kode_wilayah, tahun, minggu, curah_hujan_mm |
| template_era5.csv | ERA5 | kode_wilayah, tahun, minggu, suhu_rata_c |
| template_bmkg.csv | BMKG (stasiun) | kode_wilayah, tahun, minggu, curah_hujan_mm, suhu_rata_c |

Nama kolom di atas adalah **asumsi** sampai ekspor asli tiap sistem diperoleh. Aplikasi menerima beberapa alias
(lihat `surveilans/sumber.py`), sehingga penyesuaian ke format ekspor asli cukup dengan menambah alias, tanpa membebani petugas.

`spesies`: `unggas` (alias ayam/itik/bebek/burung), `babi`, `satwa_liar` (alias kelelawar/primata), `lainnya`.
