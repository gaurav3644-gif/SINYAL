@echo off
rem  Perbarui data publik (WHO, sentinel, Sitrep PKH, NASA POWER, CHIRPS, SKDR PDF) 12 minggu terakhir,
rem  lalu hitung ulang skor dan notifikasi otomatis. Perlu internet. Aman diulang.
chcp 65001 >nul
cd /d "%~dp0app"
title Perbarui data publik (portabel)
set "PY=%~dp0python\python.exe"
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
set "PYTHONDONTWRITEBYTECODE=1"
set "SQLITE_PATH=%~dp0data\DATA_NYATA_publik.sqlite3"
if not exist "%PY%" (echo [GAGAL] Folder "python" tidak ditemukan. & pause & exit /b 1)
"%PY%" manage.py migrate --noinput -v 0
"%PY%" manage.py ambil_data_publik --minggu 12 %*
echo.
echo Selesai. Muat ulang halaman dashboard di browser.
pause
