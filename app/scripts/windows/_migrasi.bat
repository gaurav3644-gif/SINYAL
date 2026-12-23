@echo off
rem Dipanggil oleh .bat lain. Memeriksa DB versi lama, lalu migrate DB data nyata DAN DB data contoh (bila ada).
"%PY%" scripts\periksa_db_lama.py "%DB_NYATA%" "%DB_CONTOH%"
echo [3/4] Memperbarui struktur basis data...
set "SQLITE_PATH=%DB_CONTOH%"
if exist "%DB_CONTOH%" (
  "%PY%" manage.py migrate --noinput -v 0
  if errorlevel 1 exit /b 1
)
set "SQLITE_PATH=%DB_NYATA%"
"%PY%" manage.py migrate --noinput -v 0
if errorlevel 1 exit /b 1
exit /b 0
