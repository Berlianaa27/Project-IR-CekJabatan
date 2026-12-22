# CekJabat – Cek Fakta Temporal Jabatan Publik Indonesia

CekJabat menilai klaim berbentuk **"X menjabat Y"** pada tanggal tertentu (`as_of`) dan menjawab
**SUPPORTED**, **REFUTED**, atau **NOT_ENOUGH_EVIDENCE**. Setiap jawaban disertai bukti yang mendukung atau
membantah, kutipan dari dokumen, dan klaim yang sudah diurai menjadi orang, jabatan, dan waktu.

Proyek ini dikerjakan untuk tugas besar mata kuliah Information Retrieval (Case C: informasi publik yang berubah
seiring waktu, dua sumber yang bertentangan, dan kemungkinan bukti tidak cukup).

![Tampilan demo CekJabat](docs/gambar/ui_1_cek_anies.jpg)

## Ringkasan

- **Korpus:** 356 artikel Wikipedia bahasa Indonesia yang dibekukan pada 13 Desember 2026, termasuk 22 revisi
  lama sebagai sumber konflik. Setiap dokumen disimpan dengan `revid`-nya.
- **Benchmark:** 199 klaim test dan 38 klaim manual yang lebih sulit (bebas, konflik, multi-hop). Gold label
  berasal dari dua annotator blind (Cohen's kappa 0,958 dan 0,914). Riwayat jabatan dari Wikidata hanya dipakai
  sebagai cross-reference gold label dan tidak masuk korpus retrieval.
- **Sistem:** tujuh konfigurasi (B0–B6) dengan base model yang sama, `Qwen/Qwen2.5-1.5B-Instruct`, masing-masing
  dijalankan 3 kali.
- **Temuan utama:** retrieval saja tidak cukup. Lompatan terbesar datang dari B4, yaitu pipeline self-corrective
  tempat LLM hanya membaca dan mengekstrak masa jabatan, sedangkan **vonis diputuskan oleh kode** berbasis aturan.

## Konfigurasi dan hasil (test, 199 klaim)

| ID | Isi | Macro-F1 |
|---|---|---|
| B0 | LLM polos, tanpa bukti | 0,294 |
| B1 | B0 + few-shot, skema JSON, aturan abstain | 0,323 |
| B2 | RAG dense (`multilingual-e5-base`) | 0,323 |
| B3 | RAG hybrid BM25 + e5 + reranker `bge-reranker-v2-m3` | 0,333 |
| B4 | Self-corrective: urai klaim, ekstrak masa jabatan, verifier, vonis oleh kode | 0,720 |
| B5 | B4 + adapter QLoRA | 0,729 |
| **B6** | B5 + agen dengan tools, dipanggil saat parent ragu | **0,734** |

Angka di atas adalah rata-rata 3 run. Hasil lengkap (akurasi temporal, citation precision, latensi, ablation
A1–A7, red-team, fairness, dan audit halusinasi) ada di [laporan](docs/laporan_lengkap.md).

![Pipeline B4–B6](docs/gambar/g4_pipeline_sistem.png)

## Struktur repositori

| Folder | Isi |
|---|---|
| [`data/`](data/) | Korpus (`korpus_retrieval.jsonl`), source register, klaim dan split, gold label, qrels, manifest SHA-256, kasus red-team |
| [`prompts/`](prompts/) | Prompt berversi untuk setiap konfigurasi (`b0_v1.txt` … `b6_v1.txt`) |
| [`notebooks/`](notebooks/) | Pengambilan data dan pembuatan klaim serta split |
| [`src/`](src/) | Retrieval, sistem B0–B6, evaluasi, ablation, red-team, fairness, audit, dan API |
| [`runs/`](runs/) | Output mentah setiap run beserta metadata dan rekap hasil |
| [`ui/`](ui/) | UI demo: Next.js (utama), FastAPI + HTML, dan Gradio (cadangan) |
| [`docs/`](docs/) | Laporan, pedoman anotasi, ADR, kontrak API, dan tutorial |

Adapter LoRA dan index retrieval terlalu besar untuk git. Keduanya tersedia di GitHub Release
[`model-v3`](https://github.com/Berlianaa27/Project-IR-CekJabatan/releases/tag/model-v3) beserta SHA-256-nya.

## Menjalankan

Kebutuhan: Python 3.11, Node.js ≥ 20. GPU (VRAM ±8 GB) hanya diperlukan untuk menjalankan model secara langsung.

```bash
python -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env        # isi EMAIL untuk header User-Agent saat mengambil data
```

**Demo tanpa GPU (putar ulang).** Jawaban diambil dari run eksperimen yang tersimpan di `runs/`, jadi hanya
klaim dev, test, dan manual yang punya jawaban.

```bash
.venv/bin/python src/api_putar_ulang.py     # backend di http://127.0.0.1:8000

cd ui/nextjs
npm install
npm run dev                                 # buka http://localhost:3000
```

**Sistem langsung (mesin ber-GPU).** Unduh dan ekstrak adapter serta index dari Release `model-v3` di root
proyek, lalu jalankan backend dengan:

```bash
.venv/bin/uvicorn api:app --app-dir src --port 8000
```

Detail lebih lanjut: [UI Next.js](ui/nextjs/README.md), [UI cadangan](ui/README.md), dan
[kontrak API](docs/api.md).

## Dokumentasi

- [Laporan lengkap](docs/laporan_lengkap.md)
- [Tutorial pipeline](docs/tutorial-cekjabat.md)
- [Pedoman anotasi](docs/pedoman_anotasi.md) dan [pedoman klaim manual](docs/pedoman_klaim_manual.md)
- Keputusan arsitektur: [ADR-001 sumber konflik](docs/adr/ADR-001-sumber-konflik.md),
  [ADR-002 base model](docs/adr/ADR-002-base-model.md),
  [ADR-003 vonis oleh kode](docs/adr/ADR-003-vonis-oleh-kode.md)

## Sumber data dan lisensi

- **Wikipedia bahasa Indonesia** – teks artikel di bawah lisensi
  [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). Setiap dokumen di korpus menyimpan `revid`
  sehingga versi yang dipakai dapat ditelusuri.
- **Wikidata** – data di bawah lisensi [CC0](https://creativecommons.org/publicdomain/zero/1.0/), dipakai untuk
  riwayat jabatan (P39, P580, P582).

## Tim

- Berliana Syifa Maharani
- Vriska Diah Novita Sari
