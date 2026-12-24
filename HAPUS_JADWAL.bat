@echo off
rem  Menghapus tugas terjadwal pembaruan data SINYAL.
chcp 65001 >nul
schtasks /Delete /TN "SINYAL - Perbarui data" /F
pause
