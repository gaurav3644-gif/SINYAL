"""Rujukan ilmiah untuk prakiraan. Setiap rujukan punya status verifikasi.

`terverifikasi` = tanggal (YYYY-MM-DD) bila METADATA sitasi (judul, penulis, tahun, jurnal, volume, halaman) sudah dicocokkan dengan
Crossref atau situs penerbit; None berarti belum dicek (tampilan menyebutnya "belum diverifikasi"). Verifikasi metadata TIDAK berarti
isi rujukan sudah dibaca ulang untuk setiap klaim di kolom "untuk"; itu tetap tanggung jawab peninjau pakar.
"""
RUJUKAN = {
    "hyndman2021": {
        "sitasi": "Hyndman RJ, Athanasopoulos G. Forecasting: Principles and Practice. Edisi ke-3. Melbourne: OTexts; 2021.",
        "catatan": "Judul, penulis, dan edisi ke-3 (akses daring gratis) terkonfirmasi di otexts.com/fpp3; tahun terbit 2021 belum terkonfirmasi di halaman itu.",
        "untuk": "Pembanding naif dan naif musiman, pemulusan eksponensial, interval prediksi, evaluasi dengan asal bergulir.",
        "terverifikasi": "2026-12-01", "doi": "https://otexts.com/fpp3/"},
    "gneiting2007": {
        "sitasi": "Gneiting T, Raftery AE. Strictly proper scoring rules, prediction, and estimation. J Am Stat Assoc. 2007;102(477):359-378.",
        "untuk": "Dasar ukuran akurasi prakiraan probabilistik (skor yang tepat).",
        "terverifikasi": "2026-12-01", "doi": "10.1198/016214506000001437"},
    "bracher2021": {
        "sitasi": "Bracher J, Ray EL, Gneiting T, Reich NG. Evaluating epidemic forecasts in an interval format. PLoS Comput Biol. 2021;17(2):e1008618.",
        "untuk": "Skor interval tertimbang (WIS) untuk prakiraan epidemi dalam bentuk kuantil.",
        "terverifikasi": "2026-12-01", "doi": "10.1371/journal.pcbi.1008618",
        "catatan": "Ada koreksi terbitan (10.1371/journal.pcbi.1010592, 2022) yang perlu dibaca bersama artikel ini."},
    "reich2019": {
        "sitasi": "Reich NG, dkk. A collaborative multiyear, multimodel assessment of seasonal influenza forecasting in the United States. Proc Natl Acad Sci USA. 2019;116(8):3146-3154.",
        "untuk": "Praktik penilaian prakiraan influenza musiman terhadap pembanding.",
        "terverifikasi": "2026-12-01", "doi": "10.1073/pnas.1812594116"},
    "vega2013": {
        "sitasi": "Vega T, dkk. Influenza surveillance in Europe: establishing epidemic thresholds by the Moving Epidemic Method. Influenza Other Respir Viruses. 2013;7(4):546-558.",
        "untuk": "Ambang epidemi influenza dari data historis (rujukan untuk pengembangan ambang sentinel).",
        "terverifikasi": "2026-12-01", "doi": "10.1111/j.1750-2659.2012.00422.x",
        "catatan": "Terbit daring 2012; volume 7 nomor 4 (2013), halaman 546-558."},
    "farrington1996": {
        "sitasi": "Farrington CP, Andrews NJ, Beale AD, Catchpole MA. A statistical algorithm for the early detection of outbreaks of infectious disease. J R Stat Soc Ser A. 1996;159(3):547-563.",
        "untuk": "Deteksi dini kejadian luar biasa dari deret waktu surveilans.",
        "terverifikasi": "2026-12-01", "doi": "10.2307/2983331"},
    "tripod2015": {
        "sitasi": "Collins GS, Reitsma JB, Altman DG, Moons KGM. Transparent reporting of a multivariable prediction model for individual prognosis or diagnosis (TRIPOD). Ann Intern Med. 2015;162(1):55-63.",
        "untuk": "Standar pelaporan model prediksi (penamaan data, metode, validasi, keterbatasan).",
        "terverifikasi": "2026-12-01", "doi": "10.7326/M14-0697",
        "catatan": "Pernyataan TRIPOD terbit serentak di beberapa jurnal (mis. BMJ 350:g7594; Eur Urol 67:1142); versi Ann Intern Med yang dipakai di sini."},
}
