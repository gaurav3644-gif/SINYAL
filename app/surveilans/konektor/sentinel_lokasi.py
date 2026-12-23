"""Daftar lokasi sentinel ILI (Puskesmas) dan SARI (rumah sakit) dari situs "Surveilans ILI-SARI dan COVID-19".

Sumber daftar: halaman https://sites.google.com/view/surveilans-ili-sari/publikasi/data_2 -> folder Google Drive
"01_PKM_REPORT" dan "02_RS_REPORT" (satu spreadsheet per lokasi, tab WEEKLY). Daftar ID spreadsheet disalin manual
dari tampilan folder pada 22 Okt 2026, karena Drive tidak menyediakan daftar berkas tanpa kunci API. LOKASI SENTINEL
BARU HARUS DITAMBAHKAN DI SINI. Berkas uji (DUMMY, HUSADA), formulir, dan berkas lama bernama `..__..` sengaja tidak
dimasukkan. Folder "03_BKK_REPORT" (Balai Kekarantinaan Kesehatan di pintu masuk negara) sengaja tidak dimasukkan:
yang diamati pelaku perjalanan, bukan penduduk setempat.

Format tiap entri: (site_id, nama fasilitas, ID spreadsheet, kode Kemendagri kab/kota, catatan pemetaan).
Kode wilayah ditentukan dari lokasi fasilitas (bukan dari awalan site_id); entri bercatatan "PERIKSA" dipetakan dari
pengetahuan umum lokasi fasilitas dan sebaiknya dikonfirmasi ke pengelola situs.
"""

PKM = [
    ("PKM_AMB_001", "PKM Waihaong", "1y_hfLBdrZ2b5UgDhY3vgt87lw19MpASYDYvQjbW_gLQ", "8171", ""),
    ("PKM_BBL_001", "PKM Kabila", "1e47iBo8yPqOMicpr3ND4GOB4Qh87J_Vmrt4t3S2a_MY", "7503", "Kab. Bone Bolango"),
    ("PKM_BDG_001", "PKM Padasuka", "1k-e4OJZlOA2XwrNkfzhagt5ABgJUBd0eCVDq3xg63IA", "3273", ""),
    ("PKM_BJM_001", "PKM Pekauman", "1L-ZUabX5DLYoGHYtC677I1n2KkiLNnzzVqJUWPeeUZw", "6371", ""),
    ("PKM_BKA_001", "PKM Pemali", "1c56-17a5NUcxa1NiZ80oEx5mW8YD9P6x7DCBBhjJTi0", "1901", "Kab. Bangka"),
    ("PKM_BKL_001", "PKM Sukamerindu", "1o6uF9a0kszdD12lvryg7B00165T14h3UH4cLH5NrOqg", "1771", ""),
    ("PKM_BNA_001", "PKM Banda Raya", "1Dmo4SpoM9gwGtBXtEYxD0uUsnj3MB1mki-8Js5ZdfcU", "1171", ""),
    ("PKM_BPP_001", "PKM Klandasan Ilir", "1is44bU2l4wD2VH552fUOjm6K6NYv0RoqNvc2z-Em4Ok", "6471", ""),
    ("PKM_BPP_002", "PKM Karang Rejo", "177kyF03hKyqAAw0koiDuHivqHV2B9EL3ufJEoWMuLLY", "6471", ""),
    ("PKM_BTM_001", "PKM Batu Aji", "1kLu8CeU87i4J9-fvGJadxKcToQ0lXUJvOhD7oiC2Vi8", "2171", ""),
    ("PKM_DPS_001", "PKM I Denpasar Selatan", "1mf6OhjlhqP48CQ0mH1TpIHtPAk2FF5JcRS0hUkJgSEg", "5171", ""),
    ("PKM_JKB_001", "PKM Cengkareng", "1cGeLL7JAY8mrsIIrJTf3tJ2r1Hq700vnddvsXSBwiYo", "3173", ""),
    ("PKM_JKP_001", "PKM Sumur Batu", "1HcFE7c5-Zo76BQz6bdDFeWtu-Su-THOsDSmE4AqOX0o", "3171", ""),
    ("PKM_JKP_002", "PKM Tanah Abang", "1q8zZkCDc8Hx7fritWk8ASgOjODw3b2dTtr3W2cJPDu4", "3171", ""),
    ("PKM_JKS_001", "PKM Kebayoran Lama", "1KbtNcfKP1Rhc0k4yaW6UBZiOxQYypCV2X9IzFlUQLSA", "3174", ""),
    ("PKM_JKT_001", "PKM Duren Sawit", "1gsOELXr_MRyT7o1Wvtj18C7--euD2MIh3XLuKc_J7pU", "3175", ""),
    ("PKM_JKU_001", "PKM Pademangan", "1A0b1IMzV27jj3M9DNHViRsXA06bk1xBmyDv05XFF0UI", "3172", ""),
    ("PKM_JYP_001", "PKM Kayon", "1i2Zb0kptd6T_X5W_bfMuY7WMu8K3C-z6wpfwYnT3pM4", "9171", ""),
    ("PKM_JYP_002", "PKM Jayapura Utara", "1tiWg7Lq44sFQieuUaCCV1rnkRhi7B6duI20MXBJ0Jwo", "9171", ""),
    ("PKM_KDI_001", "PKM Poasia", "1yRZwVGVqrlZsgqu13CnPI7nSj2hSlyqNBPvkLpXFC5Q", "7471", ""),
    ("PKM_KPG_001", "PKM Sikumana", "1-BavTSmlbyguf2erqB7YGJG7LzR6Cg42GUa-lmVKekk", "5371", ""),
    ("PKM_MDN_001", "PKM Teladan", "19jOsSyhu73qsJkELdQgGdcGoZ9oQHXmBQD05e6B8rac", "1271", ""),
    ("PKM_MJB_001", "PKM Simpang Sungai Duren", "16xjjVTwW3aJjI9VKszQ4n0fSKHb9HuR-oAKofugM5Lc", "1505", "Kab. Muaro Jambi; PERIKSA"),
    ("PKM_MKS_001", "PKM Sudiang", "1UNJ0EUPsqqstpFOTNsFcqlskA9X_lGfGvEu8ucB2owc", "7371", ""),
    ("PKM_MLG_001", "PKM Dinoyo", "1644qh5lx44LwwG4D30jl7zRfBFfbuJ13iYqLa81kqds", "3573", ""),
    ("PKM_MMJ_001", "PKM Tampa Padang", "1cbdUOZioCuJV-GqyC5f8dE54KBhEKhF4fStGgXvbaCs", "7602", "Kab. Mamuju"),
    ("PKM_MNK_001", "PKM Sanggeng", "12WPAjuu0A8SYSaT4al7fJBjJZofkW7lTfGLLFVu5KUI", "9202", "Kab. Manokwari"),
    ("PKM_MNS_001", "PKM Amurang Barat", "1ZVNnN7d3TjV-tqqVqXXsSj2urcEPBQbDgO9kjc3_yi8", "7105", "Kab. Minahasa Selatan"),
    ("PKM_MRK_001", "PKM Mopah", "1O4SuA18L6XY0PaQ-SjsMsgyGex5PlFN-WKx5PEFY1es", "9301", "Kab. Merauke"),
    ("PKM_MTR_001", "PKM Karang Taliwang", "1EeJnfK60jFkyGiLxWLXw65pPrGMHRltmDD_2WDjIuzU", "5271", ""),
    ("PKM_PAL_001", "PKM Birobuli", "1fVzuIFaL8QxdqIKwJOuOTIVYl30D0IXIwGfZ1pNI1C4", "7271", ""),
    ("PKM_PDG_001", "PKM Lubuk Buaya", "1andRHPrh4hgBUox5J8DqynBPRUcczIkay6eAXMxmW5A", "1371", ""),
    ("PKM_PKU_001", "PKM Rumbai", "1QL_fcXC_FhKjMy9bhXNEq8rHtWRZxY04cqyVOCHlkko", "1471", ""),
    ("PKM_PLG_001", "PKM Tujuh Ulu", "10WY3KczQ1ArasioBrRr1SqvcD7s88VRzSJIeYq4-1lk", "1671", ""),
    ("PKM_PTK_001", "PKM Siantan Hilir", "1hhRKrzLKmJne-V77SctSKvBbxfV-T_L7WCoG6rFItZw", "6171", ""),
    ("PKM_SMG_001", "PKM Pandanaran", "1pVIKZnJeUdc4tB5Yuetoum4us_ZV_wofUVyJEcICK_U", "3374", ""),
    ("PKM_TGS_001", "PKM Serpong I", "1ubRZqcp2gMZLrmjmG_LHiHclfXhVjkcDKt15DrRJR5I", "3674", "Kota Tangerang Selatan"),
    ("PKM_TRT_001", "PKM Kalumata", "19fVNjxYjZLVqXz1uaJmwKGNa76SAORXcgODGa2dhIEA", "8271", ""),
    ("PKM_YGY_001", "PKM Danurejan I", "1NOAIRgAQbR4W05xMGp9Vi9YK3_h0e3A1QM9VPf6mVTA", "3471", ""),
]

RS = [
    ("RS_AMB_001", "RSUP dr. Johannes Leimena", "1YRYLEeAzeOBsn0dYf44Am3OVgwCKF9hUELvKpzVtQjo", "8171", ""),
    ("RS_BDG_001", "RSUP Dr. Hasan Sadikin", "1u18QU6pDh3yMeJuw9Lf8j4MUJFv8pzJqlG7dHIeXsrY", "3273", ""),
    ("RS_BDL_001", "RSUD Dr. H. Abdul Moeloek", "1Y4jAX9UzAlXIh8bKzXmxfcq6QwsRCTVr-cSp9mPN-VQ", "1871", ""),
    ("RS_BJM_001", "RSUD Ulin Banjarmasin", "1-oVcYySRHeU43sj6R66BW27BMOSTBxJ4gv4mDUSx6X0", "6371", ""),
    ("RS_BKL_001", "RSUD Dr. M. Yunus", "1UohP-tD6FgKlyxTd8IwRFEuj1tVPyiMjzcbTuVqvALw", "1771", ""),
    ("RS_BNA_001", "RSUD Zainoel Abidin", "1igCqFiATu8D8dJ-fmRwRetLHvaM48S0c8-wKwZbbpmo", "1171", ""),
    ("RS_BPP_001", "RSUD Kanujoso Djatiwibowo", "1ZfFs_eOG1ni8tu1L0CWkfsFhhlQVWo74SJb6CkI-N4c", "6471", ""),
    ("RS_BTM_001", "RSUD Embung Fatimah", "12KgDC0SvCHD8CYh1EPnOH_yAoBvsCUGIx24Mh2RwTjY", "2171", ""),
    ("RS_DLS_001", "RSUD Drs. H. Amri Tambunan", "1bWhe2dnB0a08RfpP7hLKKhSdMH34mpXoKoEbPD7Or9E", "1207", "Kab. Deli Serdang"),
    ("RS_DPS_001", "RSUD Wangaya", "1vjlybndZI8x55IOENd8h_l8IGnl5fFsGbLN4wVmi_Pw", "5171", ""),
    ("RS_GTO_001", "RSUD dr. Hasri Ainun Habibie", "11rKxbZvSMEi3acPHaNcyW5NqbKumP-EzApbaU_qRvaA", "7503", "Kab. Bone Bolango; PERIKSA"),
    ("RS_JKU_001", "RSPI Prof. Dr. Sulianti Saroso", "1GqQoAj2QRFMgOJoA2WG3QHF_NesaCGZa_NT_pD9odJM", "3172", ""),
    ("RS_JMB_001", "RSUD Raden Mataher", "1-6rbKnxekYSfV9mqG7pf6fRCqa_qHKweRouLHzJ5o_o", "1571", ""),
    ("RS_JYP_001", "RSUD Jayapura", "1-aPA-qJR2Nv-Vor5itxPshf3A7W9A9JPvaXl2Zw9Gz4", "9171", ""),
    ("RS_KDI_001", "RSUD Kota Kendari", "1rTZK-tVE8tKeP4rrwHpHRF8ga4BO84pkmSvkwa2q3WE", "7471", ""),
    ("RS_KPG_001", "RSUD Prof. Dr. W Z Johannes", "1hGGyvg2s-j5LqfVlBci73y1fVgS2uHyWdfhlMG7jzYM", "5371", ""),
    ("RS_MKS_001", "RSUP Wahidin Sudirohusodo", "1-8xcqz5FoSJJqeW_VrFKC4u8hZWFtZk7MIMg122jwAY", "7371", ""),
    ("RS_MLG_001", "RSUD Saiful Anwar", "1SfPX74wd-7S2BHwhh-bx8MhT5s462PoWY3qeRFxp_Gc", "3573", ""),
    ("RS_MMJ_001", "RSUD Prov. Sulawesi Barat", "1GV9jLA7xEP0VmIaA_ukpo35iHMwQwDs6_q2hiYl6CFI", "7602", "Kab. Mamuju; PERIKSA"),
    ("RS_MND_001", "RSUP Prof. Dr. R. D. Kandou", "1mWOUOfFy3KfodiHw45mk3p0LMVWOKAtezkejTP_B4jI", "7171", ""),
    ("RS_MNK_001", "RSUD Prov. Papua Barat", "1bYJr4q50hOsNmrGqsRESKDI4LMj-lJ38qutFAbJqbXE", "9202", "Kab. Manokwari; PERIKSA"),
    ("RS_MRK_001", "RSUD Merauke", "1evBcpkxIu5XK34gaG1gHbZmVwWe7PGcPgsT0FRosCGQ", "9301", "Kab. Merauke"),
    ("RS_MTR_001", "RSUD Prov. NTB", "1QfqGrA9ENCupTWrOq7FhSqohFQJSbZ66CQWKyoTBgks", "5271", ""),
    ("RS_PAL_001", "RSUD Undata", "1qdOGOOEVik9Za4eO6yUaE_9xq5sYYRJZF6rVjToW7c0", "7271", ""),
    ("RS_PDG_001", "RSUP M. Djamil", "1DJdSNS8H_Z6PjW_eOev4RxvYlcQEY-_vB_3ohMcTRmo", "1371", ""),
    ("RS_PKP_001", "RSUD Depati Bahrin", "1XH7tCplFqq1e1Rj8jilHGByvtiC_GXQA-5b061PiMhc", "1901", "Sungailiat, Kab. Bangka (bukan Kota Pangkalpinang); PERIKSA"),
    ("RS_PKU_001", "RSUD Arifin Achmad", "1ZNPeO7jyjSyCbf9de9hfrEwL0m03d3ux8noot7gwTrM", "1471", ""),
    ("RS_PLG_001", "RSUP Dr. Mohammad Hoesin", "1felwuy72Iyxf6Gfso32jCPpUPoTdsoJIUG_FUzJM1P8", "1671", ""),
    ("RS_PLK_001", "RSUD dr. Doris Sylvanus", "1qyo3H4yNgG0BbaZoxuHC75lWBDKIpP74ViRCMQCqDqM", "6271", ""),
    ("RS_PTK_001", "RSUD dr. Soedarso", "17x92BU_dVyiQza21BiH_WCRs5oAkJjDpO30dLhhhrSI", "6171", ""),
    ("RS_SMG_001", "RSUP Dr. Kariadi", "1WA1eJPkV8N2Myc3k_ycrScjcW1gmRhBsbnqeIyfZwoo", "3374", ""),
    ("RS_TNG_001", "RSUP Dr. Sitanala", "139q85hRVu7jUJkjMTcpMReWVbBEGYQ_HrnCSbyMgHDU", "3671", "Kota Tangerang"),
    ("RS_TRK_001", "RSUD dr. Jusuf SK", "1MQnAprTqAK46CnGy1_NH2Qfh9CNOQ_zAtULeUrTIxzY", "6571", ""),
    ("RS_TRT_001", "RSUD Dr. H. Chasan Boesoirie", "1qg17-MikPlpgwVdesVFMEptZ9Ega6-uee0Aect68GCo", "8271", ""),
    ("RS_YGY_001", "RSUP Dr. Sardjito", "1owfNZPvwWRek3Qj6kAD-i0nBEiIsVFwSoL8abvIEwew", "3404", "Kab. Sleman (bukan Kota Yogyakarta); PERIKSA"),
]
