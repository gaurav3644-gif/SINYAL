# Panduan Deploy Demo ke VPS (Ubuntu 24.04 + Docker Compose)

Panduan ini untuk **demo/MVP** SINYAL (Django + PostgreSQL/PostGIS) di satu VPS.
Datanya agregat per kabupaten-minggu (tanpa data pribadi). Cara yang sama nanti dipakai untuk pindah ke server BRIN.

> Harga di bawah dicek 15 Okt 2026 dan bisa berubah. Pastikan lagi di halaman penyedia sebelum membeli.

## 0. Pilihan server (ringkas)

Spesifikasi minimum: **2 vCPU, 4 GB RAM, 40–80 GB SSD, Ubuntu 24.04, data center di Indonesia.**

| Penyedia | Paket | Spesifikasi | Harga di situs | DC |
|---|---|---|---|---|
| Biznet Gio | NEO Lite MS 4.2 | 2 vCPU, 4 GB, 60 GB SSD | Rp139.000/bln (tahunan -10% dgn kode) | Indonesia |
| Nevacloud | Nevalite 4GB | 3 core, 4 GB, 60 GB NVMe | Rp237.600/bln, ditagih per jam | Jakarta |
| Hostinger | KVM 2 | 2 vCPU, 8 GB, 100 GB NVMe | Rp155.900/bln (promo kontrak 24 bln, perpanjangan Rp232.900), belum PPN | Bisa pilih Jakarta |
| AWS Lightsail | 4 GB (Linux) | 2 vCPU, 4 GB, 80 GB SSD | US$24/bln, belum pajak | ap-southeast-3 Jakarta |
| AWS EC2 | t3.medium + gp3 40 GB | 2 vCPU, 4 GB | ±US$46/bln (lihat bagian AWS) | Jakarta |

Rekomendasi untuk demo: **Biznet Gio NEO Lite MS 4.2**. Paling murah untuk spesifikasi yang pas, DC di Indonesia, dan
faktur lokal. Kalau demonya hanya beberapa minggu, **Nevacloud** juga cocok karena ditagih per jam dan bisa dihapus kapan saja.

---

## 1. Buat VPS

1. Pilih OS **Ubuntu 24.04 LTS** dan lokasi Indonesia/Jakarta.
2. Di laptop Anda, buat kunci SSH (sekali saja):
   ```bash
   ssh-keygen -t ed25519 -C "onehealth-demo"
   cat ~/.ssh/id_ed25519.pub     # tempel isi ini di form "SSH key" panel VPS
   ```
3. Catat **IP publik** VPS, lalu login pertama: `ssh root@IP_VPS` (atau user bawaan penyedia, mis. `ubuntu`).

## 2. User non-root + amankan SSH

```bash
adduser deploy                       # buat password kuat (dipakai untuk sudo)
usermod -aG sudo deploy
mkdir -p /home/deploy/.ssh
cp ~/.ssh/authorized_keys /home/deploy/.ssh/
chown -R deploy:deploy /home/deploy/.ssh && chmod 700 /home/deploy/.ssh && chmod 600 /home/deploy/.ssh/authorized_keys
```

**Buka terminal baru** dan pastikan `ssh deploy@IP_VPS` berhasil sebelum lanjut.

Matikan login password dan login root:
```bash
sudo tee /etc/ssh/sshd_config.d/99-hardening.conf >/dev/null <<'CONF'
PasswordAuthentication no
KbdInteractiveAuthentication no
PermitRootLogin no
PubkeyAuthentication yes
CONF
sudo sshd -t && sudo systemctl restart ssh
```

## 3. Firewall, fail2ban, update otomatis

```bash
sudo apt update && sudo apt -y upgrade
sudo apt -y install ufw fail2ban unattended-upgrades age rclone git

sudo ufw default deny incoming
sudo ufw default allow outgoing
sudo ufw allow 22/tcp
sudo ufw allow 80/tcp
sudo ufw allow 443/tcp
sudo ufw enable

sudo systemctl enable --now fail2ban          # jail sshd aktif bawaan di Ubuntu
sudo dpkg-reconfigure -plow unattended-upgrades   # pilih "Yes"
```

Catatan: port yang dipublikasikan Docker melewati aturan ufw. Karena itu di proyek ini **hanya Caddy (80/443) yang
dipublikasikan**, sedangkan database tidak pernah diberi `ports:`. Jangan tambahkan `ports: 5432`.
Kalau penyedia punya firewall/security group di panel, buka juga hanya 22, 80, dan 443.

## 4. Pasang Docker + plugin compose

```bash
sudo install -m 0755 -d /etc/apt/keyrings
sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo $VERSION_CODENAME) stable" \
  | sudo tee /etc/apt/sources.list.d/docker.list >/dev/null
sudo apt update
sudo apt -y install docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
sudo usermod -aG docker deploy      # logout lalu login lagi agar berlaku
docker compose version
```

## 5. Arahkan domain/subdomain

Di pengelola DNS domain Anda, buat **A record**, misalnya `onehealth.domainanda.id` → `IP_VPS` (TTL 300).
Cek dengan `dig +short onehealth.domainanda.id`. Hasilnya harus IP VPS sebelum langkah HTTPS.

## 6. Salin proyek ke server

Pilih salah satu:
```bash
# a) dari repositori git (disarankan; repo milik BRIN, privat)
sudo mkdir -p /opt/onehealth && sudo chown deploy:deploy /opt/onehealth
git clone git@github.com:ORG/onehealth-triangulasi.git /opt/onehealth

# b) dari laptop, tanpa git
rsync -av --exclude .venv --exclude '*.sqlite3' --exclude .env ./onehealth-triangulasi/ deploy@IP_VPS:/opt/onehealth/
```

## 7. Isi `.env`

```bash
cd /opt/onehealth
cp .env.example .env
python3 -c "import secrets; print(secrets.token_urlsafe(50))"   # untuk DJANGO_SECRET_KEY
python3 -c "import secrets; print(secrets.token_urlsafe(24))"   # untuk POSTGRES_PASSWORD
nano .env && chmod 600 .env
```

Isi contoh (ganti domain dan semua rahasia):
```dotenv
DJANGO_DEBUG=false
DJANGO_SECRET_KEY=<hasil token 50>
DJANGO_ALLOWED_HOSTS=onehealth.domainanda.id
DJANGO_CSRF_TRUSTED_ORIGINS=https://onehealth.domainanda.id
DB_ENGINE=postgres
POSTGRES_DB=onehealth
POSTGRES_USER=onehealth
POSTGRES_PASSWORD=<hasil token 24>
POSTGRES_HOST=db
POSTGRES_PORT=5432

# Deploy dengan Caddy (HTTPS otomatis) + volume file unggahan
COMPOSE_FILE=docker-compose.yml:deploy/docker-compose.caddy.yml
DOMAIN=onehealth.domainanda.id
ACME_EMAIL=email-admin@domainanda.id

# Backup (langkah 10)
BACKUP_AGE_RECIPIENT=age1xxxxxxxx
BACKUP_RCLONE_REMOTE=offsite:onehealth-backup
BACKUP_RETENSI_HARI=14
```

Jangan pernah commit `.env`. File ini sudah ada di `.gitignore` dan `.dockerignore`.

## 8. Jalankan aplikasi

Karena `COMPOSE_FILE` sudah diisi di `.env`, semua perintah `docker compose` otomatis memakai Caddy.

```bash
cd /opt/onehealth
docker compose up -d --build
# image sudah membuat /app/media_privat milik user app; baris berikut hanya pengaman untuk volume lama:
docker compose run --rm -u root web chown -R app:app /app/media_privat
docker compose exec web python manage.py migrate
docker compose exec web python manage.py muat_wilayah
docker compose exec web python manage.py createsuperuser
docker compose ps
```

Tarik data publik asli pertama kali (WHO, PKH, NASA POWER, SKDR PDF beberapa menit; CHIRPS 2024–kini ±1–1,5 jam):
```bash
docker compose exec web python manage.py tarik_data_publik --sumber who_fluid who_flunet pkh_sitrep nasa_power skdr_pdf
docker compose exec -d web python manage.py tarik_data_publik --sumber chirps     # di latar belakang
```
Setelah itu layanan `scheduler` menjalankan `tarik_data_publik --pemicu jadwal` **setiap Senin 06:00 WIB** (semua konektor,
lalu hitung ulang skor; kegagalan satu konektor tidak menghentikan yang lain) — **hanya bila `KONEKTOR_PUBLIK=1` di `.env`**
(bawaan 0 = hanya `hitung_skor`, sampai ada izin tertulis PHEOC & Ditjen PKH). Variabel lain di `.env.example`: `CHIRPS_VERSI`
(3 bawaan, 2 = data lama), `PKH_JENDELA` (beririsan|kamis), `DB_PERAN` (server: gabungan), `NASA_POWER_HUJAN` (0), `OPEN_METEO_BATAS_HARIAN` (8000), `OPEN_METEO_AWAL` (2025-01-01), `SUMBER_TANPA_SKOR` (open_meteo_era5),
`BASEMAP_URL`/`BASEMAP_ATTRIBUTION`/`BASEMAP_AKTIF` (peta dasar; bawaan CARTO, bukan tile.openstreetmap.org).
Image Docker memasang `requirements.txt` + `requirements-konektor.txt` (poppler tidak lagi diperlukan: teks PDF via pypdfium2).
Header `Referrer-Policy` di nginx/Caddy = `strict-origin-when-cross-origin` agar penyedia ubin peta menerima Referer asal. Status, galat, dan tombol *Tarik sekarang*
ada di menu **Sumber publik**. Tanpa Docker, pakai cron:
`0 6 * * 1 cd /opt/onehealth && .venv/bin/python manage.py tarik_data_publik --pemicu jadwal >> media_privat/tarik_data_publik.log 2>&1`
atau systemd timer (`OnCalendar=Mon *-*-* 06:00:00 Asia/Jakarta`). Konektor memakai User-Agent proyek (`KONEKTOR_USER_AGENT`
— isi kontak BRIN yang benar di `.env`), jeda ≥1,5 detik per host, dan arsip berkas asli di volume `media`
(`arsip_publik/`, ±0,7 GB untuk 2024–2026; tidak ikut backup harian kecuali `BACKUP_ARSIP_PUBLIK=1`).

Opsional untuk demo dengan data sintetis: `docker compose exec web python manage.py buat_data_contoh`
(hanya mengganti data sintetis; data publik asli tidak disentuh).
Jangan jalankan `buat_pengguna_demo` di server publik karena password akun demo ditulis di README.

## 9. HTTPS

**Pilihan A, yang disarankan: Caddy.** Sudah aktif dari langkah 8. Caddy otomatis meminta dan memperpanjang sertifikat
Let's Encrypt untuk `DOMAIN` (syaratnya DNS sudah mengarah ke VPS dan port 80/443 terbuka).
Konfigurasinya ada di `deploy/Caddyfile` dan `deploy/docker-compose.caddy.yml`. Cek dengan:
```bash
docker compose logs caddy | tail -n 30
curl -I https://onehealth.domainanda.id/masuk/
```

**Pilihan B: Nginx bawaan + certbot.** Pakai ini kalau BRIN mewajibkan Nginx atau sertifikat dari CA instansi.
1. Hapus baris `COMPOSE_FILE=...` di `.env` agar kembali ke `docker-compose.yml` saja.
2. Ambil sertifikat sebelum Nginx jalan:
   ```bash
   sudo apt -y install certbot
   sudo certbot certonly --standalone -d onehealth.domainanda.id -m email-admin@domainanda.id --agree-tos
   mkdir -p deploy/certs
   sudo cp /etc/letsencrypt/live/onehealth.domainanda.id/{fullchain,privkey}.pem deploy/certs/
   sudo chown deploy:deploy deploy/certs/*.pem && chmod 600 deploy/certs/privkey.pem
   docker compose up -d --build
   ```
3. Perpanjangan: buat hook `/etc/letsencrypt/renewal-hooks/deploy/onehealth.sh` yang menyalin ulang kedua file ke
   `deploy/certs/` lalu menjalankan `docker compose -f /opt/onehealth/docker-compose.yml restart nginx`.
   Karena certbot standalone butuh port 80, tambahkan juga `--pre-hook "docker compose -f /opt/onehealth/docker-compose.yml stop nginx"`
   dan `--post-hook "... start nginx"`.
4. Catatan: `deploy/nginx.conf` sudah memakai `client_max_body_size 12m` (unggahan format bebas maks. 10 MB di aplikasi).

## 10. Backup harian terenkripsi + salinan offsite

Skrip `deploy/backup_db.sh` menjalankan `pg_dump` dan mengarsipkan file asli unggahan, lalu mengenkripsi keduanya dengan
**age** memakai kunci publik dan menyalinnya ke penyimpanan offsite dengan **rclone**.

1. **Di laptop Anda (bukan di server)**, buat pasangan kunci:
   ```bash
   age-keygen -o onehealth-backup.key     # SIMPAN AMAN (password manager / brankas). Baris "public key: age1..." → .env
   ```
2. Siapkan offsite. Pakai object storage S3-compatible di penyedia/lokasi lain (mis. NEO Object Storage Biznet Gio,
   Nevacloud Object Storage, atau S3 Jakarta), lalu `rclone config` → buat remote bernama `offsite`.
3. Uji lalu jadwalkan:
   ```bash
   sudo mkdir -p /var/backups/onehealth && sudo chown deploy:deploy /var/backups/onehealth
   sudo touch /var/log/onehealth-backup.log && sudo chown deploy:deploy /var/log/onehealth-backup.log
   /opt/onehealth/deploy/backup_db.sh
   crontab -e
   # setiap hari 02:15 WIB
   15 2 * * * /opt/onehealth/deploy/backup_db.sh >> /var/log/onehealth-backup.log 2>&1
   ```
4. **Uji restore minimal sebulan sekali**, di server uji:
   ```bash
   age -d -i onehealth-backup.key db-YYYYMMDD-HHMMSS.dump.age > db.dump
   docker compose exec -T db pg_restore -U onehealth -d onehealth --clean --if-exists < db.dump
   age -d -i onehealth-backup.key media-....tgz.age | docker compose exec -T web tar -xzf - -C /app/media_privat
   ```

Snapshot VPS dari panel penyedia boleh ditambahkan, tapi bukan pengganti backup offsite.

## 11. Prosedur update aplikasi

```bash
cd /opt/onehealth
/opt/onehealth/deploy/backup_db.sh                 # backup dulu
git pull                                           # atau rsync versi baru
docker compose up -d --build
docker compose exec web python manage.py migrate
docker compose ps && docker compose logs --tail 50 web
```

Update OS keamanan berjalan otomatis lewat unattended-upgrades. Sebulan sekali, jalankan `sudo apt upgrade`, lalu
reboot kalau `/var/run/reboot-required` ada. Image dasar bisa diperbarui dengan `docker compose pull && docker compose up -d --build`.
Jangan menaikkan versi mayor PostgreSQL (`postgis/postgis:16-*`) tanpa dump/restore.

## 12. Monitoring dasar

- **Uptime:** pantau `https://onehealth.domainanda.id/masuk/` (harus HTTP 200) dengan UptimeRobot, Better Stack,
  atau Uptime Kuma, interval 5 menit, notifikasi ke email/Telegram.
- **Sertifikat:** aktifkan cek kedaluwarsa SSL di layanan uptime yang sama.
- **Disk & resource:** `df -h`, `docker system df`, `docker stats --no-stream`. Bersihkan image lama dengan
  `docker image prune -f`. Grafik CPU/disk di panel penyedia bisa dipakai, dengan alarm saat disk di atas 80%.
- **Log:** `docker compose logs --tail 100 web caddy`, `sudo fail2ban-client status sshd`, dan cek
  `/var/log/onehealth-backup.log` setiap pagi (atau kirim notifikasi bila backup gagal).

---

## Varian AWS (region Jakarta, ap-southeast-3)

**Opsi 1: Lightsail (paling sederhana).** Pilih region *Asia Pacific (Jakarta)*, blueprint *OS Only → Ubuntu 24.04*,
bundle **4 GB / 2 vCPU / 80 GB (US$24/bln)**. Kuota transfer di Jakarta setengah dari angka bundle, jadi 2 TB.
1. Buat & pasang **Static IP** (gratis selama terpasang ke instance).
2. Tab *Networking → IPv4 Firewall*: hanya **22 (sebaiknya batasi ke IP kantor), 80, 443**. Hapus aturan lain.
3. Unggah kunci SSH Anda sendiri, login `ssh ubuntu@STATIC_IP`, lalu ikuti langkah 2–12 di atas.
4. Aktifkan *automatic snapshots* sebagai lapisan tambahan (US$0,05/GB-bln).

**Opsi 2: EC2.**
1. Launch instance **t3.medium** (x86, US$0,0528/jam ≈ US$38,5/bln) di ap-southeast-3, AMI Ubuntu 24.04,
   volume **gp3 40 GB** (US$0,096/GB-bln ≈ US$3,84), dan **Elastic IP**. IPv4 publik dikenakan US$0,005/jam ≈ US$3,65/bln.
   **Jangan pakai t4g (ARM)** walau lebih murah: image `postgis/postgis:16-3.4` hanya tersedia untuk amd64 (dicek di Docker Hub, Okt 2026).
2. **Security group** inbound: TCP 22 dari IP kantor saja (`x.x.x.x/32`), serta TCP 80 dan 443 dari `0.0.0.0/0` (dan `::/0`).
   Outbound bebas. **Jangan** buka 5432. Lebih baik lagi, tutup 22 dan pakai **SSM Session Manager**.
3. Aktifkan enkripsi EBS (default encryption) dan *termination protection*. Pasang **AWS Budgets** dengan alarm,
   mis. US$60/bln, karena transfer keluar ke internet di Jakarta ditagih US$0,132/GB.
4. Offsite backup bisa ke **S3** (bucket privat, *Block Public Access* aktif, enkripsi SSE) lewat rclone, dengan
   IAM role instance berizin hanya `s3:PutObject` ke bucket itu.
5. Lanjutkan langkah 2–12. RDS PostgreSQL (db.t4g.micro US$0,025/jam ≈ US$18/bln, belum termasuk storage)
   **tidak perlu** untuk demo. PostgreSQL di dalam Docker sudah cukup.

Harga AWS belum termasuk pajak. Untuk akun Indonesia biasanya ditambah PPN pada tagihan.
