"""Screenshot mode DATA PUBLIK ASLI (baca-saja; tidak mengubah data). Server harus berjalan.
Pakai: python scripts/screenshot_publik.py [base_url] [tahun-minggu peta] [kode:tahun-minggu detail ...]
"""
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8765"
PETA = sys.argv[2] if len(sys.argv) > 2 else "2026-12"
DETAIL = sys.argv[3:] or ["3210:2026-12", "3604:2025-50"]
OUT = Path(__file__).resolve().parent.parent / "screenshots"
OUT.mkdir(exist_ok=True)


def mode(page, m):
    page.locator(f"form.mode-data button[value={m}]").click()
    page.wait_for_load_state("networkidle")


with sync_playwright() as p:
    kw = {}
    for exe in ("/usr/bin/google-chrome", "/usr/bin/chromium"):
        if Path(exe).exists():
            kw["executable_path"] = exe
            break
    b = p.chromium.launch(headless=True, **kw)
    page = b.new_context(viewport={"width": 1440, "height": 900}).new_page()
    page.goto(f"{BASE}/masuk/")
    page.fill("input[name=username]", "analis")
    page.fill("input[name=password]", "Demo-Analis-2026")
    page.click("button:has-text('Masuk')")
    page.wait_for_load_state("networkidle")
    page.goto(f"{BASE}/")
    mode(page, "publik")
    t, m = PETA.split("-")
    page.goto(f"{BASE}/?tahun={t}&minggu={int(m)}")
    page.locator("#peta path.leaflet-interactive").first.wait_for(timeout=60000)
    page.wait_for_timeout(4000)
    page.screenshot(path=OUT / f"20_peta_publik_asli_{t}W{int(m):02d}_panel_nasional.png", full_page=True)

    page.goto(f"{BASE}/sumber-publik/")
    page.wait_for_load_state("networkidle")
    page.screenshot(path=OUT / "21_sumber_publik.png", full_page=True)

    for i, d in enumerate(DETAIL):
        kode, tm = d.split(":")
        t, m = tm.split("-")
        page.goto(f"{BASE}/wilayah/{kode}/?tahun={t}&minggu={int(m)}")
        page.wait_for_load_state("networkidle")
        page.wait_for_timeout(3500)
        page.screenshot(path=OUT / f"{22 + i}_detail_{kode}_{t}W{int(m):02d}_publik.png", full_page=True)
        # potongan grafik utama + tabel kejadian PKH (resolusi penuh, untuk laporan)
        page.locator("div.kartu").nth(0).screenshot(path=OUT / f"{22 + i}b_grafik_{kode}_{t}W{int(m):02d}.png")
        page.locator("div.kartu").nth(1).screenshot(path=OUT / f"{22 + i}c_kejadian_pkh_{kode}.png")

    page.goto(f"{BASE}/sinyal/")
    page.wait_for_load_state("networkidle")
    page.screenshot(path=OUT / "24_sinyal_publik.png", full_page=False)
    page.goto(f"{BASE}/ekspor/")
    page.screenshot(path=OUT / "25_ekspor_lisensi.png", full_page=True)
    page.goto(f"{BASE}/tentang/")
    page.screenshot(path=OUT / "26_metode_sumber_publik.png", full_page=True)
    b.close()
print("Screenshot disimpan di", OUT)
