"""Unggahan format bebas: pemetaan kolom otomatis berbasis aturan (tanpa AI/LLM).

Alur: baca file (CSV/XLSX/XLS) -> deteksi sheet & baris header -> tebak kolom (nama + isi)
-> cocokkan wilayah -> harmonisasi (agregat / per-laporan / lebar) -> CSV kanonik
-> validasi & impor yang sama dengan unggahan template.
"""
