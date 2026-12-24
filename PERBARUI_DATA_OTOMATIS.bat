@echo off
rem  Pembaruan data publik TANPA interaksi (untuk Penjadwal Tugas Windows). Hasil ditulis ke data\log_pembaruan.txt
chcp 65001 >nul
cd /d "%~dp0app"
set "PY=%~dp0python\python.exe"
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
set "PYTHONDONTWRITEBYTECODE=1"
set "SQLITE_PATH=%~dp0data\DATA_NYATA_publik.sqlite3"
set "LOG=%~dp0data\log_pembaruan.txt"
if not exist "%PY%" exit /b 1
echo [%date% %time%] mulai >> "%LOG%"
"%PY%" manage.py migrate --noinput -v 0 >> "%LOG%" 2>&1
"%PY%" manage.py ambil_data_publik --minggu 12 --pemicu jadwal >> "%LOG%" 2>&1
"%PY%" manage.py kesehatan_konektor >> "%LOG%" 2>&1
echo [%date% %time%] selesai >> "%LOG%"
exit /b 0
