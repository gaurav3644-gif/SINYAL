@echo off
rem  Mendaftarkan pembaruan data mingguan (Senin 07.00) di Penjadwal Tugas Windows untuk pengguna ini.
rem  Bila komputer mati pada jam itu, tugas dijalankan saat komputer menyala kembali dan ada jaringan.
rem  Untuk menghapus: HAPUS_JADWAL.bat
chcp 65001 >nul
set "TUGAS=SINYAL - Perbarui data"
powershell -NoProfile -ExecutionPolicy Bypass -Command "$a=New-ScheduledTaskAction -Execute '%~dp0PERBARUI_DATA_OTOMATIS.bat'; $t=New-ScheduledTaskTrigger -Weekly -DaysOfWeek Monday -At 7am; $s=New-ScheduledTaskSettingsSet -StartWhenAvailable -RunOnlyIfNetworkAvailable; Register-ScheduledTask -TaskName '%TUGAS%' -Action $a -Trigger $t -Settings $s -Force | Out-Null; Write-Host 'Terdaftar: %TUGAS% (setiap Senin 07.00).'"
if errorlevel 1 (echo [GAGAL] Tugas tidak terdaftar. Coba jalankan sebagai pengguna yang sama dengan yang memakai aplikasi.) else (echo Log pembaruan: %~dp0data\log_pembaruan.txt)
pause
