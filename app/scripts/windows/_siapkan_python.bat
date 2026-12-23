@echo off
rem Dipanggil oleh .bat lain (call). Membuat .venv dan memasang paket bila perlu.
rem Hasil: variabel PY menunjuk ke python di .venv. errorlevel 1 bila gagal.
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
set "PIP_DISABLE_PIP_VERSION_CHECK=1"
if not exist ".venv\Scripts\python.exe" (
  echo [1/4] Membuat lingkungan Python .venv ^(sekali saja^)...
  where py >nul 2>nul && (py -3 -m venv .venv) || (python -m venv .venv)
  if not exist ".venv\Scripts\python.exe" (
    echo [GAGAL] Python 3.11+ tidak ditemukan. Pasang dari https://www.python.org/downloads/ ^(centang "Add python.exe to PATH"^).
    exit /b 1
  )
)
set "PY=.venv\Scripts\python.exe"
rem Pasang ulang hanya bila requirements berubah sejak pemasangan terakhir.
fc /b requirements.txt ".venv\terpasang-inti.txt" >nul 2>nul
if errorlevel 1 (
  echo [2/4] Memasang paket inti ^(2-5 menit pada pemasangan pertama^)...
  "%PY%" -m pip install -q --upgrade pip
  "%PY%" -m pip install -q -r requirements.txt
  if errorlevel 1 (
    echo [GAGAL] Paket inti gagal dipasang. Periksa koneksi internet lalu jalankan lagi.
    exit /b 1
  )
  copy /y requirements.txt ".venv\terpasang-inti.txt" >nul
)
fc /b requirements-konektor.txt ".venv\terpasang-konektor.txt" >nul 2>nul
if errorlevel 1 (
  echo [2/4] Memasang paket konektor opsional ^(CHIRPS: rasterio+numpy; SKDR PDF: pdfplumber^)...
  "%PY%" -m pip install -q -r requirements-konektor.txt
  if errorlevel 1 (
    echo [PERINGATAN] Paket konektor opsional gagal dipasang. Dashboard, WHO, PKH, NASA POWER tetap jalan;
    echo              CHIRPS dan SKDR PDF akan berstatus "gagal" sampai paket terpasang.
  ) else (
    copy /y requirements-konektor.txt ".venv\terpasang-konektor.txt" >nul
  )
)
exit /b 0
