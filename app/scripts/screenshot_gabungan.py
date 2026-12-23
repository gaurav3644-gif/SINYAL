"""Screenshot versi gabungan (baca-saja): peta dengan peta dasar CARTO, halaman Sumber publik.
Pakai: python scripts/screenshot_gabungan.py [base_url] [tahun-minggu] [awalan_berkas]
Server harus berjalan dan memakai basis data DATA NYATA.
"""
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"
TM = sys.argv[2] if len(sys.argv) > 2 else "2026-42"
AWALAN = sys.argv[3] if len(sys.argv) > 3 else "30"
OUT = Path(__file__).resolve().parent.parent / "screenshots"
OUT.mkdir(exist_ok=True)

with sync_playwright() as p:
    kw = {}
    for exe in ("/usr/bin/google-chrome", "/usr/bin/chromium"):
        if Path(exe).exists():
            kw["executable_path"] = exe
            break
    b = p.chromium.launch(headless=True, **kw)
    page = b.new_context(viewport={"width": 1440, "height": 900}).new_page()
    ubin = {"ok": 0, "gagal": 0, "status": set()}

    def resp(r):
        if "/light_all/" in r.url or "/tile/" in r.url:
            ubin["ok" if r.status == 200 else "gagal"] += 1
            ubin["status"].add(r.status)
    page.on("response", resp)
    page.goto(f"{BASE}/masuk/")
    page.fill("input[name=username]", "analis")
    page.fill("input[name=password]", "Demo-Analis-2026")
    page.click("button:has-text('Masuk')")
    page.wait_for_load_state("networkidle")
    t, m = TM.split("-")
    page.goto(f"{BASE}/?tahun={t}&minggu={int(m)}")
    page.locator("#peta path.leaflet-interactive").first.wait_for(timeout=60000)
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(3000)
    kelas = page.get_attribute("#peta", "class")
    atribusi = page.inner_text(".leaflet-control-attribution")
    page.screenshot(path=OUT / f"{AWALAN}_peta_{t}W{int(m):02d}_basemap.png", full_page=True)
    page.locator("#peta").screenshot(path=OUT / f"{AWALAN}b_peta_{t}W{int(m):02d}_basemap_dekat.png")
    if AWALAN == "30":
        page.goto(f"{BASE}/sumber-publik/")
        page.wait_for_load_state("networkidle")
        page.screenshot(path=OUT / "31_sumber_publik_gabungan.png", full_page=True)
    print({"ubin_ok": ubin["ok"], "ubin_gagal": ubin["gagal"], "status": sorted(ubin["status"]),
           "tanpa_dasar": "tanpa-dasar" in (kelas or ""), "atribusi": atribusi})
    b.close()
