# ADR-002 – Base model generator B0–B5

- **Status:** Diterima
- **Tanggal:** 2026-12-14
- **Konteks:** TBP mewajibkan base generator yang sama untuk B0–B5, perbandingan LLM plain vs LoRA/QLoRA, dan menyarankan "compact open-weight base model (contoh kelas 0.5B–3B)" yang dapat dilatih di Colab/Kaggle/laptop GPU. Eksperimen mencakup 7 konfigurasi × 3 run, ditambah ablation A1–A7 dan red-team.

## Pilihan yang dipertimbangkan

| Model | Catatan |
| --- | --- |
| Qwen2.5-0.5B-Instruct | Sangat ringan, tetapi lemah membaca bukti panjang |
| **Qwen2.5-1.5B-Instruct** | Di tengah kelas 0.5B–3B; QLoRA muat di GPU T4 (Colab gratis); mendukung bahasa Indonesia dan format tool calling (B6) |
| Qwen2.5-3B-Instruct | Lebih kuat, tetapi QLoRA mepet di T4 dan waktu run ±2× |
| Model ≥7B / API tertutup | Di luar kelas yang disarankan; API tidak dapat di-LoRA |

## Keputusan

`Qwen/Qwen2.5-1.5B-Instruct` untuk B0–B5. B6 memakai parent terbaik (B4 atau B5) yang dipilih di dev, dengan model yang sama.

## Konsekuensi

- Model tidak diganti setelah eksperimen dimulai. Revisi model (commit hash Hugging Face) dicatat di setiap run.
- Batas konteks dan budget token (A7) disesuaikan dengan kapasitas model 1.5B.
- Konfigurasi hardware (GPU, VRAM, waktu training) dicatat sebagai bukti di laporan.

## Catatan pelaksanaan (2026-12-20)

- Revisi yang dipakai: `Qwen/Qwen2.5-1.5B-Instruct` revisi `989aa7980e4cf806f80c7fef2b1adb7bc71aa306`
  (SHA-256 bobot `dd924a11…c6d3ee`); retrieval memakai `intfloat/multilingual-e5-base` revisi `d1287505…` dan
  `BAAI/bge-reranker-v2-m3` revisi `953dc6f6…`.
- Sejak catatan ini, `src/catat_run.py` menulis `revisi_model` (revisi + SHA-256 bobot) di setiap file meta run.
- Run sebelumnya hanya mencatat nama model; revisinya dicatat retrospektif di `runs/manifest_revisi_model.json`
  (dibuat `src/catat_revisi_model.py`) dengan bukti: cache hanya berisi satu snapshot per model dan semua snapshot
  diunduh sebelum run pertama (2026-12-19 12:31 UTC). File meta lama tidak diubah.
