@echo off
rem  Muat penduduk per kab/kota dari tabel BPS (Excel atau CSV): versi portabel (tanpa Python di sistem).
rem  Cara pakai: seret berkas tabel BPS ke ikon file ini. Langkah 1 memeriksa; langkah 2 menyimpan bila Anda setuju.
chcp 65001 >nul
cd /d "%~dp0app"
title Muat penduduk BPS (portabel)
if "%~1"=="" (echo Seret berkas tabel BPS ^(.xlsx/.xls/.csv^) ke file ini. & pause & exit /b 1)
set "PY=%~dp0python\python.exe"
set "PYTHONUTF8=1"
set "PYTHONDONTWRITEBYTECODE=1"
set "SQLITE_PATH=%~dp0data\DATA_NYATA_publik.sqlite3"
if not exist "%PY%" (echo [GAGAL] Folder "python" tidak ditemukan. & pause & exit /b 1)
set /p TAHUN=Tahun data pada tabel (mis. 2020):
echo.
echo === LANGKAH 1: PERIKSA (belum menyimpan) ===
"%PY%" manage.py muat_penduduk_bps "%~1" --tahun %TAHUN%
echo.
choice /m "Laporan sudah benar. Simpan ke basis data sekarang"
if errorlevel 2 (echo Dibatalkan, tidak ada yang disimpan. & pause & exit /b 0)
"%PY%" manage.py muat_penduduk_bps "%~1" --tahun %TAHUN% --simpan
echo.
echo Selesai. Muat ulang halaman kab/kota di dasbor.
pause
