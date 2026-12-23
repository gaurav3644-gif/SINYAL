"""Ambil screenshot layar utama (Playwright + Chrome headless).
Pakai: python scripts/screenshot.py [base_url]   (server harus sudah berjalan)
"""
import glob
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8765"
OUT = Path(__file__).resolve().parent.parent / "screenshots"
OUT.mkdir(exist_ok=True)
ROOT = Path(__file__).resolve().parent.parent


def login(page, user, pw):
    page.goto(f"{BASE}/masuk/")
    page.fill("input[name=username]", user)
    page.fill("input[name=password]", pw)
    page.click("button:has-text('Masuk')")
    page.wait_for_load_state("networkidle")


with sync_playwright() as p:
    kw = {}
    for exe in ("/usr/bin/google-chrome", "/usr/bin/chromium"):
        if Path(exe).exists():
            kw["executable_path"] = exe
            break
    b = p.chromium.launch(headless=True, **kw)
    ctx = b.new_context(viewport={"width": 1440, "height": 900}, device_scale_factor=1)
    page = ctx.new_page()

    page.goto(f"{BASE}/masuk/")
    page.screenshot(path=OUT / "00_login.png")

    login(page, "analis", "Demo-Analis-2026")
    page.goto(f"{BASE}/?tahun=2026&minggu=38")
    page.wait_for_timeout(2500)
    page.locator("#peta path.leaflet-interactive").first.wait_for()
    # klik Kab. Bogor (cari path dgn tooltip) -> gunakan evaluasi Leaflet
    page.evaluate("""() => { lapisan.eachLayer(l => { if (l.feature.properties.kode === '3201') l.fire('click'); }); }""")
    page.wait_for_timeout(800)
    page.screenshot(path=OUT / "01_peta_triangulasi_2026W38.png", full_page=True)

    page.goto(f"{BASE}/wilayah/3201/")
    page.wait_for_timeout(2500)
    page.screenshot(path=OUT / "02_detail_wilayah_kab_bogor.png", full_page=True)

    page.goto(f"{BASE}/sinyal/?tahun=2026&skor=3")
    page.wait_for_load_state("networkidle")
    row = page.locator("tr[id^=sinyal-]").filter(has_text="Kab. Bogor").filter(has_text="2026-W38")
    row.locator("select[name=status]").select_option("diteruskan")
    row.locator("textarea").fill("Koinsidensi ILI/SARI naik + kematian unggas lab positif (W36) + hujan ekstrem. Diteruskan ke Dinkes & Disnak Kab. Bogor untuk verifikasi lapangan.")
    row.locator("button").click()
    page.wait_for_timeout(1200)
    page.goto(f"{BASE}/sinyal/?tahun=2026")
    page.wait_for_load_state("networkidle")
    page.screenshot(path=OUT / "03_daftar_sinyal.png", full_page=False)

    page.goto(f"{BASE}/unggah/")
    page.select_option("select[name=sumber]", "skdr")
    f = glob.glob(str(ROOT / "data/contoh/DATA_CONTOH_SINTETIS_skdr_unggahan_bermasalah_*.csv"))[0]
    page.set_input_files("input[name=file]", f)
    page.screenshot(path=OUT / "04_unggah_data.png", full_page=True)
    page.click("button:has-text('Validasi file')")
    page.wait_for_load_state("networkidle")
    page.screenshot(path=OUT / "05_laporan_validasi.png", full_page=True)

    page.goto(f"{BASE}/kelengkapan/?n=12&sumber=skdr")
    page.wait_for_load_state("networkidle")
    page.screenshot(path=OUT / "06_kelengkapan_data.png", full_page=True)

    page.goto(f"{BASE}/ekspor/")
    page.screenshot(path=OUT / "07_ekspor.png", full_page=True)

    page.goto(f"{BASE}/audit/")
    page.screenshot(path=OUT / "08_audit_log.png", full_page=False)

    page.goto(f"{BASE}/tentang/")
    page.screenshot(path=OUT / "09_metode.png", full_page=True)

    # ---- Unggahan format bebas
    def contoh(pola):
        return glob.glob(str(ROOT / "data/contoh" / pola))[0]

    def unggah_bebas(file, sumber="otomatis"):
        page.goto(f"{BASE}/unggah/bebas/")
        page.set_input_files("input[name=file]", file)
        page.select_option("select[name=sumber]", sumber)
        page.click("button:has-text('Unggah & analisis')")
        page.wait_for_load_state("networkidle")

    page.goto(f"{BASE}/unggah/bebas/")
    page.set_input_files("input[name=file]", contoh("*SKDR_rekap_mingguan_berantakan*.xlsx"))
    page.screenshot(path=OUT / "11_unggah_format_bebas.png", full_page=True)
    unggah_bebas(contoh("*SKDR_rekap_mingguan_berantakan*.xlsx"))
    page.screenshot(path=OUT / "12_pemetaan_excel_skdr_judul_header_gabungan.png", full_page=True)
    page.select_option("select[name=wil_kode__0]", "3216")      # 'Bekasi' (ambigu) -> Kab. Bekasi
    page.click("button:has-text('Konfirmasi pemetaan')")
    page.wait_for_load_state("networkidle")
    page.screenshot(path=OUT / "13_validasi_hasil_format_bebas.png", full_page=True)

    unggah_bebas(contoh("*iSIKHNAS_laporan_per_kejadian*.csv"))
    page.screenshot(path=OUT / "14_pemetaan_isikhnas_per_laporan.png", full_page=True)
    unggah_bebas(contoh("*ILI_tabel_lebar_mingguan*.csv"))
    page.screenshot(path=OUT / "15_pemetaan_tabel_lebar_keyakinan_rendah.png", full_page=True)

    unggah_bebas(contoh("*SKDR_rekap_mingguan_berantakan*.xlsx"))   # format sama -> dikenali
    page.screenshot(path=OUT / "16_format_dikenali_konfirmasi_singkat.png", full_page=False)

    # Viewer lintas sektor: baca-saja
    ctx2 = b.new_context(viewport={"width": 1440, "height": 900})
    p2 = ctx2.new_page()
    login(p2, "viewer", "Demo-Viewer-2026")
    p2.goto(f"{BASE}/sinyal/?tahun=2026&skor=3")
    p2.wait_for_load_state("networkidle")
    p2.screenshot(path=OUT / "10_sinyal_viewer_baca_saja.png", full_page=False)
    b.close()
print("Screenshot disimpan di", OUT)
