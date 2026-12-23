"""Buletin surveilans mingguan dalam format Word (.docx), disusun otomatis dari data Tinjauan temuan.

Prinsip: hanya angka agregat kab/kota per minggu ISO (tanpa data individu); istilah mengikuti kamus SINYAL (sinyal, temuan, sektor bersinyal);
tidak menyebut KLB; prakiraan selalu berlabel eksperimental; sektor tanpa data ditulis apa adanya (bukan berarti aman). Cakupan wilayah
mengikuti hierarki pengguna. Dokumen berstatus DRAF sampai ditinjau analis: ia tidak menggantikan verifikasi lapangan.
"""
from datetime import date, datetime
from io import BytesIO

from . import aturan as AT
from . import konteks as K
from . import tinjauan as TJ

BULAN = ["Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli", "Agustus", "September", "Oktober", "November", "Desember"]


def tanggal_id(d):
    return f"{d.day} {BULAN[d.month - 1]} {d.year}"


def _font(ukuran):
    from PIL import ImageFont
    for nama in ("arial.ttf", "calibri.ttf", "DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(nama, ukuran)
        except OSError:
            continue
    return ImageFont.load_default(size=ukuran)


def _langkah_bulat(maks, n=5):
    """Langkah sumbu berupa 1, 2, atau 5 kali pangkat sepuluh sehingga sekitar n garis kisi."""
    kasar = maks / n
    pangkat = 10 ** (len(str(int(kasar))) - 1) if kasar >= 1 else 1
    for k in (1, 2, 5, 10):
        if kasar <= k * pangkat:
            return k * pangkat
    return 10 * pangkat


def grafik_nasional(panel, n_minggu=52):
    """PNG garis ILI dan SARI nasional (n_minggu terakhir) + titik prakiraan eksperimental dengan interval 80%. None bila tidak ada data."""
    from PIL import Image, ImageDraw
    if not panel or not panel.get("x"):
        return None
    x = panel["x"][-n_minggu:]
    ili, sari = panel["ili"][-n_minggu:], panel["sari"][-n_minggu:]
    pr = [f for f in (panel.get("prakiraan_ili"), panel.get("prakiraan")) if f]
    ordi = [date.fromisoformat(d).toordinal() for d in x]
    o_min = ordi[0]
    o_maks = max(ordi + [date.fromisoformat(d).toordinal() for f in pr for d in f["x"]])
    nilai = [v for v in ili + sari if v is not None] + [v for f in pr for v in f["a80"]]
    if not nilai:
        return None
    langkah = _langkah_bulat(max(nilai) * 1.05)
    y_maks = langkah * (int(max(nilai) * 1.05 / langkah) + 1)
    W, H, kiri, kanan, atas, bawah = 1500, 640, 90, 120, 64, 110
    img = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(img)
    f_kecil, f_sedang = _font(24), _font(26)
    px = lambda o: kiri + (o - o_min) / max(1, o_maks - o_min) * (W - kiri - kanan)  # noqa: E731
    py = lambda v: H - bawah - v / y_maks * (H - atas - bawah)  # noqa: E731
    for i in range(int(round(y_maks / langkah)) + 1):     # garis kisi dan sumbu y (kelipatan bulat)
        v = langkah * i
        d.line([(kiri, py(v)), (W - kanan, py(v))], fill="#e5e9f2", width=2)
        d.text((kiri - 10, py(v)), f"{v:.0f}", fill="#566", font=f_kecil, anchor="rm")
    d.text((kiri, 8), "kasus per minggu", fill="#566", font=f_kecil)
    pos = o_min                                           # label sumbu x tiap ~13 minggu
    while pos <= o_maks:
        dd = date.fromordinal(pos)
        d.text((px(pos), H - bawah + 14), f"{BULAN[dd.month - 1][:3]} {dd.year}", fill="#566", font=f_kecil, anchor="ma")
        pos += 91
    warna = {"ILI": "#0a58ff", "SARI": "#dc2626"}
    for nama, seri in (("ILI", ili), ("SARI", sari)):
        titik = [(px(o), py(v)) for o, v in zip(ordi, seri) if v is not None]
        if len(titik) > 1:
            d.line(titik, fill=warna[nama], width=4, joint="curve")
    for f in pr:                                          # prakiraan: titik median dan batang interval 80%
        w = warna.get(f["target"], "#555")
        for xx, md, b, a, h in zip(f["x"], f["median"], f["b80"], f["a80"], f["horizon"]):
            cx = px(date.fromisoformat(xx).toordinal())
            d.line([(cx, py(b)), (cx, py(a))], fill=w, width=3)
            d.polygon([(cx, py(md) - 9), (cx + 9, py(md)), (cx, py(md) + 9), (cx - 9, py(md))], fill=w)
            if h > 4:
                d.text((cx, py(a) - 6), f"+{h} mgg", fill=w, font=f_kecil, anchor="mb")
    yl = H - 38                                           # legenda
    xl = kiri
    for nama, w in (("ILI sentinel (FluID)", warna["ILI"]), ("SARI sentinel (FluID)", warna["SARI"])):
        d.line([(xl, yl), (xl + 40, yl)], fill=w, width=5)
        d.text((xl + 50, yl), nama, fill="#223", font=f_sedang, anchor="lm")
        xl += 50 + int(d.textlength(nama, font=f_sedang)) + 50
    if pr:
        d.polygon([(xl + 12, yl - 9), (xl + 21, yl), (xl + 12, yl + 9), (xl + 3, yl)], fill="#555")
        d.text((xl + 34, yl), "Prakiraan eksperimental (median dan interval 80%)", fill="#223", font=f_sedang, anchor="lm")
    buf = BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


def _sel_warna(sel, hex_):
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    tc = sel._tc.get_or_add_tcPr()
    sh = OxmlElement("w:shd")
    sh.set(qn("w:val"), "clear")
    sh.set(qn("w:color"), "auto")
    sh.set(qn("w:fill"), hex_)
    tc.append(sh)


def _tabel(doc, kepala, baris, lebar_cm):
    from docx.shared import Cm, Pt
    t = doc.add_table(rows=1, cols=len(kepala))
    t.style = "Table Grid"
    for i, h in enumerate(kepala):
        c = t.rows[0].cells[i]
        c.text = ""
        r = c.paragraphs[0].add_run(h)
        r.bold, r.font.size = True, Pt(9.5)
        _sel_warna(c, "DCE6F8")
    for b in baris:
        cs = t.add_row().cells
        for i, v in enumerate(b):
            cs[i].text = ""
            cs[i].paragraphs[0].add_run(str(v)).font.size = Pt(9)
    for row in t.rows:
        for i, w in enumerate(lebar_cm):
            row.cells[i].width = Cm(w)
    return t


def bangun(mode, tahun, minggu, kode_wilayah=None, label_lingkup="Semua kab/kota", pembuat="", label_mode="", url_dasar=""):
    """Kembalikan isi .docx (bytes). Memerlukan paket python-docx (ImportError bila belum terpasang)."""
    from docx import Document
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.shared import Cm, Pt, RGBColor

    d = TJ.susun(mode, tahun, minggu, kode_wilayah)
    panel = K.panel_nasional(104) if mode != "sintetis" else None
    senin = date.fromordinal(d["tanggal_awal"])
    minggu_akhir = date.fromordinal(d["tanggal_awal"] + 6)
    label = d["label"]

    doc = Document()
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Cm(21), Cm(29.7)
    sec.left_margin = sec.right_margin = Cm(2)
    sec.top_margin = sec.bottom_margin = Cm(1.8)
    st = doc.styles["Normal"]
    st.font.name, st.font.size = "Calibri", Pt(10.5)
    for nama, ukuran in (("Heading 1", 14), ("Heading 2", 12)):
        doc.styles[nama].font.name, doc.styles[nama].font.size = "Calibri", Pt(ukuran)
        doc.styles[nama].font.color.rgb = RGBColor(0x0B, 0x2A, 0x6F)

    # --- kop
    p = doc.add_paragraph()
    r = p.add_run("BULETIN SURVEILANS SINYAL")
    r.bold, r.font.size, r.font.color.rgb = True, Pt(22), RGBColor(0x0B, 0x2A, 0x6F)
    p = doc.add_paragraph()
    p.add_run(f"Edisi minggu {tahun}-W{minggu:02d}").bold = True
    p.add_run(f"  |  {tanggal_id(senin)} sampai {tanggal_id(minggu_akhir)}")
    p = doc.add_paragraph()
    p.add_run(f"Cakupan: {label_lingkup}. Data: {label_mode or mode}. Triangulasi ILI/SARI dan One Health (manusia, hewan, lingkungan).").font.size = Pt(9.5)
    p = doc.add_paragraph()
    r = p.add_run("DRAF otomatis. Tinjau oleh analis sebelum diterbitkan. Sinyal belum berarti KLB dan wajib diverifikasi; hanya angka agregat "
                  "kab/kota per minggu ISO, tanpa data individu.")
    r.italic, r.font.size, r.font.color.rgb = True, Pt(9), RGBColor(0x9A, 0x3B, 0x00)

    # --- 1. ringkasan
    r_ = d["ringkas"]
    doc.add_heading("1. Ringkasan minggu ini", level=1)
    for kalimat in d["narasi"]:
        doc.add_paragraph(kalimat)
    _tabel(doc, ["Temuan", "Bersumber rujukan", "Belum diverifikasi", "Notifikasi lewat tenggat"],
           [[r_["n"], r_["n_resmi"], r_["n_belum_diverifikasi"], r_["n_lewat"]]], [4, 4, 4, 4.5])

    # --- 2. situasi nasional
    doc.add_heading("2. Situasi nasional ILI dan SARI", level=1)
    png = grafik_nasional(panel)
    if png:
        doc.add_picture(BytesIO(png), width=Cm(16.5))
        doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
        info = []
        if panel.get("pos_terakhir") is not None:
            info.append(f"Positivitas influenza nasional terakhir {panel['pos_terakhir']}% (FluNet {panel['terakhir']['flunet']}).")
        if panel["terakhir"]["fluid"]:
            info.append(f"Data ILI/SARI FluID sampai {panel['terakhir']['fluid']}.")
        if panel.get("h5_total"):
            info.append(f"Terdeteksi influenza A(H5) pada periode grafik: {panel['h5_total']} spesimen.")
        else:
            info.append("Tidak ada deteksi A(H5) pada periode grafik.")
        doc.add_paragraph(" ".join(info))
        for f in panel.get("prakiraan_list", []):
            p = doc.add_paragraph()
            p.add_run("Eksperimental. ").bold = True
            p.add_run(f"Prakiraan {f['target']} horizon {', '.join(str(h) for h in f['horizon'])} minggu memakai model {f['nama']}; "
                      f"lolos uji retrospektif tetapi bukan sinyal dan tidak memengaruhi sektor bersinyal.").font.size = Pt(9.5)
    else:
        doc.add_paragraph("Konteks nasional tidak tersedia untuk mode data ini.")

    # --- 3. temuan
    def tabel_temuan(daftar):
        return _tabel(doc, ["Kab/kota", "Sektor bersinyal", "Sinyal utama", "Verifikasi", "Status"],
                      [[f"{b['nama']}\n({b['provinsi']})", ", ".join(b["sektor"]),
                        (f"{b['inti_sektor']}: {b['inti']}" + (f" [{b['inti_kode']}]" if b["inti_kode"] else "")) if b["inti"] else "-",
                        b["verifikasi"], b["status"]] for b in daftar], [3.2, 2.6, 6.6, 2.6, 2.0])

    doc.add_heading("3. Temuan lintas sektor", level=1)
    doc.add_heading(f"3a. Bersumber rujukan ({len(d['baris_resmi'])})", level=2)
    doc.add_paragraph("Memuat sinyal kewaspadaan atau indikasi kriteria rujukan (Pedoman SKDR dan sejenisnya). Tetap wajib diverifikasi.").runs[0].font.size = Pt(9.5)
    if d["baris_resmi"]:
        tabel_temuan(d["baris_resmi"])
    else:
        doc.add_paragraph("Tidak ada temuan bersumber rujukan pada minggu ini.")
    doc.add_heading(f"3b. Eksperimental, belum bersumber rujukan resmi ({len(d['baris_eksperimental'])})", level=2)
    doc.add_paragraph("Hanya sinyal statistik SINYAL atau sinyal penyerta. Belum disebut alert: ambangnya rancangan sendiri. Gunakan untuk memandu "
                      "pemeriksaan, bukan sebagai dasar tindakan.").runs[0].font.size = Pt(9.5)
    if d["baris_eksperimental"]:
        tabel_temuan(d["baris_eksperimental"])
    else:
        doc.add_paragraph("Tidak ada.")
    ada_tidak_ada_data = sorted({c for b in d["baris"] for c in b["catatan_bukti"] if "tidak ada data" in c})
    if ada_tidak_ada_data:
        doc.add_paragraph("Catatan: tidak ada data pada suatu sektor BUKAN berarti aman.").runs[0].italic = True

    # --- 4. tindak lanjut
    doc.add_heading("4. Verifikasi dan tindak lanjut", level=1)
    terisi = [b for b in d["baris"] if b["upaya"] or b["rencana"]]
    if terisi:
        _tabel(doc, ["Kab/kota", "Hasil verifikasi", "Upaya", "Rencana tindak lanjut"],
               [[b["nama"], b["verifikasi"], b["upaya"] or "-", b["rencana"] or "-"] for b in terisi], [3.2, 3.2, 5.4, 5.2])
    else:
        doc.add_paragraph("Belum ada upaya atau rencana tindak lanjut yang tercatat untuk temuan minggu ini.")
    if d["lewat"]:
        doc.add_paragraph(f"{len(d['lewat'])} notifikasi koordinasi melewati tenggat tanpa tanggapan:")
        for n in d["lewat"][:10]:
            doc.add_paragraph(f"{n.wilayah.nama}: ke sektor {n.get_ke_domain_display()}, tenggat {n.tenggat:%d %b %H:%M}", style="List Bullet")
    if d["keputusan"]:
        doc.add_paragraph("Perlu diputuskan:").runs[0].bold = True
        for k in d["keputusan"]:
            doc.add_paragraph(k, style="List Bullet")

    # --- 5. catatan rapat
    cr = d["catatan_rapat"]
    if cr and (cr.catatan or cr.keputusan or cr.peserta):
        doc.add_heading("5. Catatan dan keputusan rapat", level=1)
        if cr.peserta:
            doc.add_paragraph(f"Peserta: {cr.peserta}")
        if cr.catatan:
            doc.add_paragraph(cr.catatan)
        if cr.keputusan:
            p = doc.add_paragraph()
            p.add_run("Keputusan: ").bold = True
            p.add_run(cr.keputusan)

    # --- 6. kualitas data
    doc.add_heading("6. Kualitas data dan keterbatasan", level=1)
    q = d["kualitas"]
    pesan = list(q["pesan"]) or ["Tidak ada catatan kualitas khusus untuk minggu ini."]
    for m in pesan:
        doc.add_paragraph(m, style="List Bullet")
    for c in q["cakupan"]:
        doc.add_paragraph(f"{c['nama']}: {c['n']} kab/kota melapor.", style="List Bullet")
    doc.add_paragraph("Sektor manusia hanya dari lokasi sentinel, bukan seluruh kab/kota. Minggu terbaru dapat berubah setelah laporan terlambat masuk.",
                      style="List Bullet")

    # --- 7. metode
    doc.add_heading("7. Metode dan definisi singkat", level=1)
    D_ = AT.DEFINISI_SINYAL
    for k in ("definisi", "bukan", "wajib"):
        doc.add_paragraph(D_[k])
    doc.add_paragraph("Istilah SINYAL: sinyal adalah satu indikator yang melewati satu aturan; temuan adalah satu kab/kota pada satu minggu "
                      "dengan dua sektor bersinyal atau lebih (manusia, hewan, lingkungan).")
    doc.add_paragraph(f"Rujukan: {D_['sumber']}")
    if url_dasar:
        doc.add_paragraph(f"Dasbor: {url_dasar}")

    # --- kaki halaman
    foot = sec.footer.paragraphs[0]
    foot.text = (f"SINYAL | Buletin {label} | dibuat {datetime.now():%d-%m-%Y %H:%M}" + (f" oleh {pembuat}" if pembuat else "")
                 + " | DRAF otomatis, tinjau sebelum terbit")
    foot.runs[0].font.size = Pt(8)

    buf = BytesIO()
    doc.save(buf)
    return buf.getvalue()
