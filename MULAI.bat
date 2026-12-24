@echo off
rem ======================================================================
rem  SINYAL - VERSI PORTABEL (tanpa instalasi Python)
rem  Klik dua kali. Python sudah ada di folder "python". Data: data\DATA_NYATA_publik.sqlite3
rem ======================================================================
chcp 65001 >nul
cd /d "%~dp0app"
title SINYAL (portabel, port 8000)
set "PY=%~dp0python\python.exe"
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
set "PYTHONDONTWRITEBYTECODE=1"
set "SQLITE_PATH=%~dp0data\DATA_NYATA_publik.sqlite3"
set "PORT=8000"

if not exist "%PY%" (echo [GAGAL] Folder "python" tidak ditemukan. Salin SELURUH folder OneHealth-Portabel. & pause & exit /b 1)
if not exist "%SQLITE_PATH%" (echo [GAGAL] Basis data tidak ditemukan: %SQLITE_PATH% & pause & exit /b 1)
:cari_port
netstat -ano | findstr /r /c:":%PORT% .*LISTENING" >nul
if not errorlevel 1 (
  echo Port %PORT% sudah dipakai, mencoba port berikutnya...
  set /a PORT+=1
  if %PORT% GTR 8020 (echo [GAGAL] Tidak ada port kosong 8000-8020. & pause & exit /b 1)
  goto cari_port
)
title SINYAL (portabel, port %PORT%)
echo Menyiapkan basis data, mohon tunggu beberapa detik...
"%PY%" manage.py migrate --noinput -v 0
if errorlevel 1 (echo [GAGAL] migrate gagal. & pause & exit /b 1)

echo.
echo  Dashboard: http://127.0.0.1:%PORT%/
echo  Data: DATA NYATA publik. Tutup jendela ini atau tekan Ctrl+C untuk berhenti.
echo.
start "" /b cmd /c "timeout /t 4 >nul & start http://127.0.0.1:%PORT%/"
"%PY%" manage.py runserver 127.0.0.1:%PORT% --noreload
pause
