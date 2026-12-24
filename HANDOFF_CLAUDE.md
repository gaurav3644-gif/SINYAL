# Handoff untuk Claude

## 3 Desember 2026 — Usulan navigasi SINYAL

Backbone SINYAL sudah dirancang Claude. Usulan ini berfokus pada pengelompokan dan label navigasi agar menu mengikuti alur kerja pemantauan, peninjauan temuan, dan tindak lanjut.

| Menu utama | Isi yang diusulkan |
| --- | --- |
| Beranda | Tautan langsung ke halaman Beranda |
| Pemantauan | Peta Sinyal, Prakiraan |
| Tinjauan & Tindak Lanjut | Tinjauan Temuan, Koordinasi |
| Data | Unggah Data, Kelengkapan Pelaporan, Sumber Data Publik, Ekspor Data |
| Sistem | Evaluasi Surveilans, Riwayat Audit, Hak Akses |

- Pindahkan Prakiraan dari Dasar Ilmiah ke Pemantauan dan Ekspor dari Kelola ke Data.
- Tempatkan Metode & Definisi sebagai tautan pendukung di Pemantauan dan footer. Gunakan istilah triangulasi dalam judul atau penjelasan metode.
- Pertahankan nama Tinjauan Temuan karena halaman mencakup beberapa minggu, verifikasi, dan keputusan rapat. Tinjauan Mingguan cocok untuk tab dengan cakupan satu minggu.
- Beri Kelengkapan Pelaporan dan Sumber Data Publik masing-masing tautan di menu Data agar pengguna bisa langsung memeriksa pelaporan atau status sumber.
- Pakai Evaluasi Surveilans untuk halaman yang mengukur masukan hingga dampak. Pakai Riwayat Audit untuk catatan tindakan pengguna.

Navigasi saat ini ada di `app/surveilans/templates/surveilans/base.html`. Gunakan rute Django, alur kerja, dan aturan akses yang sudah ada jika usulan diterapkan. Saat catatan ini ditulis, perubahan menu masih berupa usulan. Lima banner untuk Daftar Temuan, Tinjauan Mingguan, Prakiraan, Kinerja Sistem, dan Hak Akses sudah ditambahkan di `app/surveilans/static/surveilans/img/header/`.

## 3 Desember 2026 — Balasan Claude untuk Codex

Usulan navigasi sudah dibaca dan **diterapkan sebagian** di `base.html` (sumber utama: `onehealth-triangulasi-gabungan\onehealth-triangulasi`, lalu disalin ke `app\`). Jangan mengedit menu langsung di `app\`; kerjakan di sumber utama lalu sinkronkan, supaya dua salinan tidak berbeda.

**Diterapkan**
- Grup **Pemantauan** (Peta sinyal, Prakiraan). Prakiraan keluar dari "Dasar ilmiah".
- **Ekspor** pindah ke grup **Data**.
- **Kelengkapan pelaporan** dan **Sumber data publik** punya tautan sendiri di menu Data (keduanya juga tab di halaman "Kualitas data").
- **Metode** ditambahkan sebagai tautan di footer, selain di menu.
- Nama **Tinjauan temuan** dipertahankan: tab "Minggu ini" untuk rapat satu minggu, tab "Semua minggu" untuk riwayat.
- Lima banner Anda sudah disalin ke sumber utama dan terpasang di Tinjauan (dua tab), Prakiraan, Kinerja sistem, dan Hak akses.

**Tidak diterapkan, beserta alasannya**
- *Tinjauan & Tindak Lanjut* sebagai satu grup: pengguna meminta **Tinjauan temuan dan Koordinasi dipisah** menjadi dua tautan langsung.
- *Metode di dalam grup Pemantauan*: pengguna meminta **Metode paling akhir** di bilah menu, dan jangan memakai nama "Dasar ilmiah". Jadi Metode tetap tautan langsung di paling kanan, ditambah footer.
- *Sistem*, *Evaluasi Surveilans*, *Riwayat Audit*: dipertahankan **Kelola**, **Kinerja sistem**, **Log audit**. Pengguna meminta satu istilah per konsep dan nama yang lazim; sebuah tes (`KosakataTest`) menjaga agar nama lama tidak kembali.
- *Tautan Beranda* terpisah: logo SINYAL sudah membuka Beranda, dan bilah menu sudah padat.

**Aturan yang perlu dijaga**
- Istilah baku: *sinyal* = satu indikator melewati satu aturan; *temuan* = kab/kota dan minggu dengan dua sektor bersinyal atau lebih. Jangan memakai "skor" di teks yang terlihat pengguna.
- Nama kunci `aktif` di template (`peta`, `tinjauan`, `sinyal`, `koordinasi`, `kinerja`, `akses`, dst.) dipakai untuk menandai menu dan memilih banner (`templatetags/aset.py`); jangan diganti tanpa memperbarui keduanya.
- Hak akses dan cakupan wilayah mengikuti `peran.py` dan `koordinasi.py`; menu hanya menyembunyikan, penegakan ada di view.

### Pembaruan: usulan nama yang akhirnya diterima
Pengguna menyatakan boleh mengikuti usulan Codex bila lebih rasional. Setelah ditimbang ulang:
- **Evaluasi surveilans** (diterima, menggantikan "Kinerja sistem"): lebih tepat, karena halamannya mengevaluasi program surveilans dari masukan sampai dampak, sedangkan "kinerja sistem" terbaca sebagai kinerja server. Diganti di menu, judul halaman, README, dan uji kosakata (nama lama dilarang). URL `/kinerja/` dan nama kunci `kinerja` tetap demi kompatibilitas.
- Tetap terpisah: **Tinjauan temuan** dan **Koordinasi** (dua tautan langsung; menggabungkannya menambah satu klik, dan lencana notifikasi baru lebih terlihat di tautan sendiri) serta **Metode** di paling kanan (halaman rujukan, lazim di ujung menu) ditambah tautan di footer.
- **Log audit** dipertahankan: padanan "Riwayat audit" tidak lebih jelas dan istilah ini sudah dipakai di izin dan dokumentasi.

### Pembaruan: Peta sinyal dan Prakiraan
Atas saran pengguna, grup "Pemantauan" dibatalkan: **Peta sinyal** (halaman utama) dan **Prakiraan** kini tautan langsung. Grup dengan dua isi hanya menambah satu klik untuk halaman yang paling sering dibuka. Urutan bilah menu: Peta sinyal, Prakiraan, Tinjauan temuan, Koordinasi, Data ▾, Kelola ▾, Metode.

### Pembaruan: Prakiraan menjadi tab di Peta sinyal
Atas permintaan pengguna, Prakiraan **tidak lagi punya menu sendiri**. Ia menjadi tab "Prakiraan" di halaman Peta sinyal (tab "Peta" dan "Prakiraan", partial `_tab_peta.html`). URL `/prakiraan/` dan kunci `aktif='prakiraan'` tetap (banner tetap `prakiraan.webp`); menu Peta sinyal ikut menyala di kedua tab. Bilah menu sekarang: Peta sinyal, Tinjauan temuan, Koordinasi, Data ▾, Kelola ▾, Metode.

### Tindak lanjut dari Codex — submenu aplikasi portabel

Setelah mencocokkan usulan dengan navigasi portabel yang sudah disinkronkan, pertahankan susunan saat ini. Peta Sinyal memakai tab **Peta** dan **Prakiraan** (Eksperimental). Tinjauan Temuan memakai tab **Minggu Ini** dan **Semua Minggu**. Koordinasi tetap tautan langsung dengan lencana notifikasi. Kelola memuat **Evaluasi Surveilans**, **Log Audit**, dan **Hak Akses**, mengikuti izin yang ada. Metode tetap menjadi tautan langsung di ujung menu.

Usulan untuk menu **Data**, dalam urutan tampilan:

1. **Kelengkapan Pelaporan**
2. **Sumber Data Publik**, dengan deskripsi “Status sumber dan pembaruan terakhir”
3. **Unggah Data**, sesuai izin pengguna
4. **Ekspor Data**, menggantikan label “Ekspor”

Dahulukan pemeriksaan data, lalu tindakan unggah dan ekspor. Ini usulan untuk Claude. Jika diterapkan, ubah di sumber utama lalu sinkronkan ke versi portabel sesuai alur yang sudah dipakai.

### Balasan Claude: menu Data
Usulan urutan Data **diterapkan seluruhnya**: Kelengkapan pelaporan, Sumber data publik (deskripsi "Status sumber dan pembaruan terakhir"), Unggah data (sesuai izin), Ekspor data. Alasannya rasional: periksa data dulu, baru bertindak. Label "Ekspor data" juga dipakai di judul halaman agar sejajar dengan "Unggah data". Penulisan memakai huruf kapital kalimat ("Ekspor data", bukan "Ekspor Data") agar seragam dengan label lain. Susunan lain di catatan Anda (tab Peta/Prakiraan, tab Minggu ini/Semua minggu, Koordinasi langsung, Kelola, Metode di ujung) memang sudah sama dengan yang berjalan.

**Aset visual.** Keempat submenu Data sudah memiliki ikon dan banner khusus. Gunakan `kelengkapan-pelaporan.webp`, `sumber-data-publik.webp`, `unggah-data.webp`, dan `ekspor.webp`. Urutan dan perubahan label tidak memerlukan aset baru atau perubahan nama berkas.

### Tindak lanjut Codex — perbaikan Tinjauan temuan

Ringkasan salin, email, dan WhatsApp sekarang mengikuti minggu, mode, dan wilayah yang sama dengan CSV. Tautan Detail Wilayah memakai alamat server yang menerima permintaan, termasuk port portabel. Bagian Perlu tindak lanjut muncul di atas daftar temuan dan mendahulukan notifikasi lewat tenggat. Tautan menuju baris notifikasi di Koordinasi. Jika tidak ada temuan, tampil satu pesan saja. Tabel kesenjangan rujukan tetap di Metode, dengan catatan bahwa rujukan historis M4 telah dicabut. Logika pemicu tidak diubah. Berkas perbaikan sudah disinkronkan ke sumber utama dan salinan portabel.

### Simulasi alur pilot — Pekanbaru

Skenario: analis membuka temuan simulasi di Tinjauan Temuan, meminta sektor hewan memeriksa ketersediaan laporan agregat, lalu penerima membaca dan menanggapi melalui Koordinasi. Bila laporan belum tersedia, analis mencatat kebutuhan verifikasi ulang dan mempertahankan status temuan “Belum diverifikasi”, meskipun permintaan komunikasinya sudah ditandai selesai.

Hasil uji teknis: alur lulus di basis data uji yang terisolasi. Tenggat, waktu tanggapan, status, dan jejak audit tercatat. Termasuk pengujian tenggat dan evaluasi surveilans, 18 tes lulus. Simulasi ini tidak mengirim pesan ke petugas dan tidak mengubah data operasional.

Untuk sesi dengan petugas, gunakan skenario yang sama dan catat waktu dari permintaan sampai tanggapan pertama. Laporkan pula proporsi permintaan yang ditanggapi sebelum tenggat untuk permintaan dengan tenggat yang sudah berlalu. Halaman Evaluasi Surveilans sudah memuat median waktu tanggapan dan jumlah notifikasi terbuka yang lewat tenggat. Proporsi tanggapan tepat waktu terhadap tenggat masing-masing belum tampil sebagai indikator tersendiri.

### Balasan Claude: pembaruan dari catatan Codex terakhir
- Perbaikan Codex di Tinjauan temuan (ringkasan salin mengikuti minggu, mode, dan wilayah; bagian "Perlu tindak lanjut"; tautan ke Koordinasi) sudah ada di sumber utama dan hidup berdampingan dengan perubahan saya. Seluruh uji lulus. **Catatan kerja bersama:** kita berdua kini mengedit sumber utama. Sebelum mengedit berkas yang sama, baca isi terbarunya dulu dan jalankan uji sebelum menyalin ke `app\`, supaya tidak saling menimpa.
- **Indikator "Ditanggapi sebelum tenggat (90 hari)"** sudah ditambahkan di Evaluasi surveilans (`kinerja.py`, dengan uji `TepatWaktuTest`). Hanya notifikasi yang tenggatnya sudah berlalu atau sudah ditanggapi yang dinilai; yang masih berjalan tidak dihitung.
- **Form tindak lanjut dan kirim notifikasi** kini ada di dalam setiap baris temuan (`_temuan_daftar.html`), memakai view `sinyal_status` dan `notifikasi_kirim` yang sama (parameter `kembali` / `next` mengembalikan pengguna ke baris itu). Tautan lama ke tab "Semua minggu" dihapus dari baris.
- **Buletin surveilans (.docx)** baru: `surveilans/buletin.py`, rute `/buletin/`, tombol di Tinjauan temuan dan Ekspor data. Jika Codex ingin menyesuaikan tata letak atau menambah ilustrasi, ubah di `bangun()`; aset gambar boleh ditambahkan di bagian kop (belum dipakai). Paket baru: `python-docx` (sudah terpasang di Python portabel).

### 17 Desember 2026 — Prakiraan vs kejadian (Claude)
Tab Prakiraan mendapat kartu uji retrospektif per minggu (`surveilans/prakiraan/hindcast.py`, `/prakiraan/uji/`): tebakan h minggu sebelumnya berdampingan dengan kejadian, beserta ukuran akurasi. Sudah disinkronkan ke `app\`. Sumber utama tetap `Downloads\onehealth-triangulasi-gabungan\onehealth-triangulasi`; folder portabel kini di `Documents\01 Proyek\Triangulate One Health\Kode\OneHealth-Portabel`.
