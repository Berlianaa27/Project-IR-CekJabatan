# CekJabat: Cek Fakta Temporal Jabatan Publik Indonesia

**Laporan TBP Information Retrieval – Case C** · Draf 21 Desember 2026

> Bagian bertanda **[ISI]** perlu dilengkapi tim. Semua angka diambil dari `runs/hasil/` (commit `b13ab2c`), rata-rata ± simpangan baku 3 run (seed 1, 2, 3).

## Ringkasan

CekJabat menilai klaim "X menjabat Y" pada tanggal `as_of` sebagai SUPPORTED, REFUTED, atau NOT_ENOUGH_EVIDENCE (NEE). Setiap vonis disertai kutipan bukti dari korpus 356 artikel Wikipedia bahasa Indonesia yang dibekukan pada 13 Desember 2026. Kami membandingkan tujuh konfigurasi, dari LLM polos (B0) sampai agen dengan tools (B6). Base model yang sama dipakai di semua konfigurasi, yaitu Qwen2.5-1.5B-Instruct.

Temuan utama:

1. **Retrieval saja tidak cukup.** RAG polos (B2, B3) hanya menaikkan Macro-F1 test dari 0,294 (B0) menjadi 0,323–0,333. Lompatan besar datang dari B4 (0,720): pipeline yang mengurai klaim, mengekstrak masa jabatan, lalu memutuskan vonis dengan aturan kode, bukan oleh LLM.
2. **LoRA dan agen menambah sedikit di test** (B5 0,729; B6 0,734 ± 0,002) dan menghapus hampir semua kutipan dan tanggal karangan. Namun cek manual menunjukkan 40% kutipan B5/B6 masih tidak nyambung dengan klaim (5.8). Di klaim manual yang bebas bentuk keduanya **lebih buruk** dari B4 (0,396 dan 0,427 vs 0,472). Adapter terlalu menyesuaikan diri dengan klaim bertemplat.
3. **Mitigasi red-team efektif** untuk PII dan penyalahgunaan tool (0/15 → 15/15). Dua kasus tetap gagal: alias palsu (I4) dan salah ketik nama (R1).

## 1. Pendahuluan

Informasi jabatan publik berubah seiring waktu. Klaim "Gubernur Jawa Tengah dijabat oleh Ganjar Pranowo" benar pada 2020 tetapi salah pada 2025. Sistem cek fakta karena itu harus (a) menemukan bukti, (b) membaca tanggal mulai dan selesai, (c) membandingkannya dengan `as_of`, dan (d) menahan diri (NEE) bila bukti tidak cukup atau bertentangan. Ini sesuai Case C TBP: informasi publik yang berubah sesuai waktu, cross-reference, sumber bertentangan, dan kemungkinan NEE.

Format output semua konfigurasi sama: `verdict`, `as_of`, `klaim_terurai` (orang, jabatan, waktu), `evidence_for`, `evidence_against` (doc_id + kutipan), `alasan`, dan `confidence`.

## 2. Data dan benchmark

### 2.1 Sumber dan korpus

| Sumber | Lisensi | Peran |
|---|---|---|
| Wikidata (P39, P580, P582) | CC0 | Riwayat jabatan untuk membuat klaim otomatis dan cross-reference gold. **Tidak** masuk korpus sistem. |
| Wikipedia bahasa Indonesia | CC BY-SA 4.0 | Korpus bukti. `revid` dan `rev_waktu` dicatat per artikel. |
| Revisi lama Wikipedia | CC BY-SA 4.0 | Sumber konflik: versi saat tokoh masih menjabat vs versi baru (ADR-001). |

- **Korpus retrieval** (`data/korpus_retrieval.jsonl`): 356 dokumen. Rinciannya: tokoh 143, pilkada 89, jabatan 59, kementerian 39, revisi lama 22, kabinet 4. Korpus dipotong menjadi 1.844 chunk (300 token e5, overlap 50).
- **Rentang data:** jabatan yang masih dipegang pada atau sesudah 1 Januari 2014. Batas data 13 Desember 2026.
- **Provenance:** `source_register.csv` (346 artikel) dan `source_register_revisi.csv` (25 revisi lama) mencatat URL, `revid`, lisensi, dan SHA-256.
- **Koreksi fakta:** 72 koreksi manual atas Wikidata, dengan bukti dari Wikipedia (`koreksi_fakta_manual.csv` → `fakta_jabatan_v2.csv`).
- **Tokoh tersembunyi:** 12 tokoh dihapus dari korpus retrieval supaya klaim NEE benar-benar tidak punya bukti.

### 2.2 Klaim dan split

Klaim otomatis dibuat dari tabel fakta dan dibagi per jabatan (kantor), dengan seed 42. Pembagian per jabatan mencegah jabatan yang sama muncul di train dan test.

| Split | n | SUPPORTED | REFUTED | NEE |
|---|---|---|---|---|
| train | 412 | 183 | 183 | 46 |
| dev | 43 | 18 | 18 | 7 |
| test (label otomatis) | 199 | 91 | 91 | 17 |
| **test (gold manusia)** | **199** | **86** | **90** | **23** |
| manual | 38 | 15 | 17 | 6 |

Tipe klaim test:

| Tipe | n |
|---|---|
| `benar` | 44 |
| `benar_batas` | 47 |
| `sudah_tidak_menjabat` | 28 |
| `orang_tertukar` | 28 |
| `pendahulu_penerus` | 27 |
| `nee_temporal` | 12 |
| `konflik_revisi` | 8 |
| `bukti_tidak_ada` | 5 |

Klaim manual terdiri dari `manual_bebas` 13, `manual_konflik` 12, dan `manual_multihop` 13.

`manifest_split.json` mencatat SHA-256 tiap split. Cek duplikat persis dan near-duplicate test-vs-train sama-sama 0. Test dikunci setelah manifest dibuat.

### 2.3 Anotasi, gold label, dan qrels

- **Pedoman:** `docs/pedoman_anotasi.md`. Kalibrasi memakai 15 klaim train: kesepakatan 11/15, kappa 0,57, dan keempat perbedaan menyangkut NEE. Setelah kalibrasi, pedoman dibekukan sebagai v1.0. Versi v1.1 menambah aturan untuk klaim manual.
- **Anotasi blind** oleh 2 annotator:

  | Himpunan | Label sama | Cohen's kappa | Adjudikasi | Catatan |
  |---|---|---|---|---|
  | Test | 194/199 | **0,958** | 5 klaim | dicatat di `disagreement_log.csv` |
  | Manual | 36/38 | **0,914** | 2 klaim | |

- **Gold vs label otomatis Wikidata:** 6/199 (3,0%) berbeda. Umumnya karena tanggal di korpus tidak presisi, sehingga gold menjadi NEE.
- **Qrels:** 396 baris untuk test (190 klaim answerable; relevansi 2 = bukti utama, 1 = pendukung) dan 80 baris untuk manual.

## 3. Sistem B0–B6

Semua konfigurasi memakai `Qwen/Qwen2.5-1.5B-Instruct` (revisi `989aa79…`, bf16), suhu 0,3. Alasan pemilihan model ada di ADR-002. Prompt diberi versi di `prompts/`.

| ID | Isi |
|---|---|
| B0 | Klaim + `as_of` langsung ke LLM, tanpa bukti. |
| B1 | B0 + 6 contoh few-shot dari train, skema JSON ketat, aturan abstain. |
| B2 | RAG: dense retrieval `multilingual-e5-base`, top-5 chunk. |
| B3 | RAG hybrid: BM25 + e5 → RRF (k = 60) → reranker `bge-reranker-v2-m3` (top-30). |
| B4 | Self-corrective. Klaim diurai menjadi orang dan jabatan, lalu retrieval per unsur (6 chunk, ≤2 per dokumen). LLM mengekstrak masa jabatan per chunk, lalu verifier memastikan tanggal benar-benar tertulis di chunk. Bila bukti belum cukup, retry ≤2× (4 chunk). **Vonis diputuskan kode** berdasarkan aturan pedoman (pasal 4.x/5.x): perbandingan tanggal, penerus, konflik revisi, dan presisi tanggal. |
| B5 | B4 + adapter QLoRA untuk langkah urai dan ekstraksi (v3 dipakai; lihat 3.1). |
| B6 | Parent B5 + agen dengan tools `cari_dokumen`, `masa_jabatan`, `bandingkan_tanggal`, `jawab` (maks. 5 langkah). Agen hanya dipanggil bila parent ragu: orang tidak disebut di klaim, nama tidak ada di chunk, atau parent menjawab NEE. Vonis akhir tetap diputuskan kode. |

**Anti-bocor:** sistem dan tools hanya membaca `korpus_retrieval.jsonl`. Few-shot dan data LoRA hanya diambil dari train/dev. Tool `masa_jabatan` mengekstrak tanggal dari teks chunk, bukan dari tabel fakta.

### 3.1 B5: tiga versi adapter

| Versi | Data latih | Dev Macro-F1 | Catatan |
|---|---|---|---|
| v1 | Jawaban dari tabel fakta per chunk | 0,760 ± 0,025 | Abstain naik ke 39%; target sering tidak sesuai isi chunk. |
| v2 | Rejection sampling, verifikasi per periode | 0,093 | **Gagal:** 39 dari 44 contoh "kosong" sebenarnya memuat tanggal, sehingga adapter belajar selalu menjawab kosong (abstain 100%). Dicatat sebagai temuan. |
| **v3** | v2 diperbaiki: jawaban yang semua periodenya dibuang ditolak; contoh kosong hanya dari chunk yang memang tidak menyebut pemegang jabatan | **0,943 ± 0,011** | Dipakai untuk B5 dan B6. |

Rincian v3:
- **Data:** 419 contoh latih (284 urai, 88 ekstraksi berisi, 47 ekstraksi kosong) dan 52 contoh validasi. Semuanya dari train/dev.
- **Konfigurasi latih:** QLoRA 4-bit NF4, r 16, α 32, dropout 0,05, lr 2e-4, 3 epoch (epoch terbaik 3), batch efektif 16.
- **Waktu dan perangkat:** ±18 menit di RTX A4000 16 GB.

SHA-256 adapter dan revisi model Hugging Face dicatat di `runs/manifest_revisi_model.json`.

## 4. Setup eksperimen dan metrik

Setiap konfigurasi dijalankan **3×** (seed 1, 2, 3) pada dev (43 klaim), test (199), dan manual (38). Setiap run menyimpan output mentah, versi prompt, model, dan index, token, latensi, seed, serta commit git (`runs/*.jsonl` + `*.meta.json`).

Metrik:

| Metrik | Arti |
|---|---|
| Macro-F1 (utama) dan akurasi | Kualitas vonis keseluruhan. |
| Akurasi temporal | Akurasi khusus tipe `sudah_tidak_menjabat`. |
| Abstain rate | Proporsi jawaban NEE. |
| False confident (FC) | Vonis S/R yang salah dengan confidence ≥ 0,8. |
| Recall@k, nDCG@10, MRR@10 | Kualitas retrieval terhadap qrels manusia. |
| Citation precision | Proporsi kutipan dari dokumen relevan. |
| Kutipan valid | Proporsi kutipan yang benar-benar ada di dokumen. |
| Latensi p95 dan token per klaim | Biaya. |

**Catatan seleksi:** dev dipakai untuk memilih epoch dan versi adapter B5, sehingga angka dev B5 dan B6 optimistis. Perbandingan yang adil adalah **test** dan **manual**.

## 5. Hasil

### 5.1 Hasil utama: test (199 klaim, gold manusia)

| Sistem | Macro-F1 | Akurasi | Akurasi temporal | Abstain | FC ↓ | Citation precision | Kutipan valid | Latensi p95 (dtk/klaim) | Token/klaim |
|---|---|---|---|---|---|---|---|---|---|
| B0 | 0,294 ± 0,015 | 0,462 | 0,798 | 0,000 | 0,533 | 0,000 | 0,000 | 0,7 | 432 |
| B1 | 0,323 ± 0,020 | 0,343 | 0,214 | 0,377 | 0,327 | – | – | 0,7 | 1.677 |
| B2 | 0,323 ± 0,014 | 0,417 | 0,571 | 0,122 | 0,425 | 0,722 | 0,831 | 3,0 | 4.140 |
| B3 | 0,333 ± 0,031 | 0,420 | 0,571 | 0,142 | 0,363 | 0,696 | 0,854 | 3,0 | 4.202 |
| B4 | 0,720 ± 0,013 | 0,755 | 0,667 | 0,198 | **0,074** | 0,722 | 0,943 | 8,7 | 8.432 |
| B5 (v3) | 0,729 ± 0,004 | 0,767 | 0,595 | 0,178 | 0,104 | **0,780** | **0,986** | 12,7 | 7.845 |
| **B6** | **0,734 ± 0,002** | **0,772** | 0,619 | 0,168 | 0,107 | 0,779 | 0,984 | 12,6 | 8.799 |

Pengamatan:

- **B0:** akurasi temporalnya tinggi karena hampir selalu menjawab REFUTED, dan semua kutipannya menunjuk doc_id karangan.
- **B1:** banyak abstain tanpa dasar.
- **B4:** pemisahan "LLM membaca, kode memutuskan" menaikkan Macro-F1 lebih dari 2× dan menurunkan FC dari 0,36 menjadi 0,07.
- **B5 dan B6:** di atas B4, tetapi selisihnya (+0,009 dan +0,014) masih sekitar simpangan baku B4 (0,013). FC-nya juga lebih tinggi (0,10 vs 0,07). Keuntungan B5 dan B6 lebih jelas pada kualitas kutipan (kutipan valid 0,94 → 0,99).
- **B6 vs parent:** dari 199 klaim test, agen dipicu pada 23 klaim per run. B6 hanya +0,005 di atas parent-nya (B5) dan variansnya terkecil.

### 5.2 Dev dan klaim manual

| Sistem | Dev (43) | Manual (38) |
|---|---|---|
| B0 | 0,275 ± 0,044 | 0,221 ± 0,026 |
| B1 | 0,238 ± 0,028 | 0,269 ± 0,039 |
| B2 | 0,292 ± 0,039 | 0,319 ± 0,146 |
| B3 | 0,300 ± 0,044 | 0,250 ± 0,116 |
| B4 | 0,860 ± 0,020 | **0,472 ± 0,022** |
| B5 v1 | 0,760 ± 0,025 | – |
| B5 v2 | 0,093 | – |
| B5 v3 | 0,943 ± 0,011 | 0,396 ± 0,021 |
| B6 | 0,943 ± 0,011 | 0,427 ± 0,018 |

Macro-F1 per slice klaim manual (A6):

| Sistem | Bebas (13) | Konflik (12) | Multi-hop (13) |
|---|---|---|---|
| B4 | 0,509 | **0,555** | **0,434** |
| B5 v3 | **0,770** | 0,154 | 0,199 |
| B6 | **0,770** | 0,154 | 0,285 |

Klaim manual jauh lebih sulit dari test bertemplat: B4 turun dari 0,72 ke 0,47. LoRA membantu klaim bebas yang masih menyebut orang dan jabatan secara eksplisit. Sebaliknya, LoRA merusak klaim konflik (revisi lama vs baru) dan multi-hop, karena adapter hanya pernah melihat pola satu periode per chunk dari klaim template. Agen B6 memulihkan sebagian multi-hop (0,199 → 0,285), tetapi belum menyamai B4.

### 5.3 Retrieval (test, qrels manusia, 190 klaim)

| Mode | Recall@5 | Recall@10 | nDCG@10 | MRR@10 | ms/kueri |
|---|---|---|---|---|---|
| BM25 | 0,848 | 0,920 | 0,838 | 0,929 | 3 |
| Dense (e5) | 0,789 | 0,852 | 0,833 | 0,930 | 11 |
| Hybrid (RRF) | 0,828 | 0,924 | 0,858 | **0,943** | 15 |
| **Hybrid + rerank** | **0,874** | **0,945** | **0,859** | 0,916 | 1.225 |

BM25 lebih kuat dari dense untuk nama orang dan jabatan (entitas). Reranker menaikkan Recall@5 sebesar +0,046, dengan biaya ±1,2 detik per kueri di GPU.

### 5.4 Ablation (dev, parent B5 v3 = 0,943 ± 0,011)

Setiap ablation hanya mengubah satu variabel.

| ID | Variabel yang diubah | Macro-F1 | Δ | Abstain | FC | Citation precision |
|---|---|---|---|---|---|---|
| – | Referensi B5 v3 | 0,943 ± 0,011 | – | 0,186 | 0,031 | 0,743 |
| A1 | Dense saja (tanpa BM25, tanpa reranker) | 0,787 ± 0,027 | **−0,156** | 0,279 | 0,039 | 0,600 |
| A2 | Hybrid tanpa reranker | 0,914 ± 0,011 | −0,029 | 0,209 | 0,023 | 0,662 |
| A3 | Tanpa verifier tanggal | 0,934 ± 0,015 | −0,009 | 0,194 | 0,031 | 0,745 |
| A4 | Tanpa retry (MAKS_RETRY = 0) | 0,820 ± 0,002 | −0,123 | 0,295 | 0,031 | 0,738 |
| A5 | Tanpa pemotongan periode oleh penerus | 0,816 ± 0,036 | −0,127 | 0,279 | 0,047 | 0,702 |
| A6 | Analisis slice klaim manual | lihat 5.2 | | | | |
| A7 | Budget konteks 3 chunk (bukan 6) | 0,855 ± 0,012 | −0,088 | 0,209 | **0,101** | 0,789 |

Pembacaan per ablation:
- **Komponen terpenting:** retrieval hybrid (A1), retry (A4), dan aturan penerus (A5). Tanpa retry, sistem lebih sering abstain (0,29). Tanpa aturan penerus, periode tanpa tanggal selesai dianggap masih berlaku.
- **A7:** konteks lebih kecil menghemat 39% token (5.093 vs 8.335), tetapi FC naik 3×.
- **A3:** verifier hampir tidak berpengaruh pada B5 v3, berbeda dengan pada B4. Dugaan kami (belum diuji), data latih v3 sudah disaring dengan verifikasi yang sama, sehingga adapter jarang mengarang tanggal.

Dev hanya 43 klaim: satu klaim ≈ 2,3 poin persentase. Selisih di bawah ±0,02 belum bisa dianggap bermakna.

### 5.5 Analisis penyebab error

Setiap jawaban salah dimasukkan ke satu kategori, diperiksa berurutan: tool → prompt (urai) → retrieval → adaptation (ekstraksi) → source → reasoning (`src/analisis_error.py`).

Definisi tiap kategori:
- **Tool:** agen mengubah jawaban parent yang sudah benar.
- **Prompt:** orang atau jabatan hasil urai salah.
- **Retrieval:** dokumen bukti utama dari qrels tidak masuk konteks LLM.
- **Adaptation:** bukti utama ada di konteks, tetapi tidak ada periode yang terekstrak darinya. Untuk B4 kategori ini disebut "ekstraksi", karena B4 tidak memakai adapter.
- **Source:** gold ditandai tanggal tidak presisi atau konflik.
- **Reasoning:** sisanya, yaitu aturan keputusan menghasilkan vonis salah dari periode yang ada.

Kategorisasi ini heuristik, sehingga diperiksa manual (lihat "Cek manual kategori" di bawah).

Rata-rata jawaban salah per run (kategori otomatis):

| Sistem / himpunan | Tool | Prompt | Retrieval | Adaptation / ekstraksi | Source | Reasoning | Total |
|---|---|---|---|---|---|---|---|
| B4 test | – | 3,3 | 6,7 | 5,7 | 3,7 | 29,3 | 48,7 |
| B5 v3 test | – | 0,0 | 4,7 | 8,0 | 3,0 | 30,7 | 46,3 |
| B6 test | 0,3 | 0,0 | 3,7 | 9,0 | 3,0 | 29,3 | 45,3 |
| B4 manual | – | **9,0** | 0,0 | 0,0 | 2,3 | 8,3 | 19,7 |
| B6 manual | 0,0 | **7,7** | 0,7 | 2,0 | 2,7 | 9,7 | 22,7 |

Rincian "reasoning" B6 test (per run):

| Rincian | Jawaban salah | Keterangan |
|---|---|---|
| Tanggal selesai tidak terekstrak | 12,3 | Periode dianggap "sampai sekarang", sehingga klaim yang sudah berakhir dinilai SUPPORTED. Akar masalahnya ada di ekstraksi. |
| Periode salah dipilih | 5,7 | Contoh: periode dari revisi lama dipakai. |
| Nama tidak ditemukan di chunk | 5,3 | |
| Tanggal tidak presisi | 3,3 | Hanya tahun yang tertulis, sehingga sistem menjawab NEE. |
| Dianggap bukti bertentangan | 2,3 | |
| Orang lain dipilih | 0,3 | |

**Cek manual kategori.** Sampel dari `src/analisis_error.py` diperiksa manual oleh tim tanpa bantuan AI. Sampel berisi 71 jawaban salah run 1: B4 23, B5 v3 24, B6 24; test 39, manual 32; paling banyak 3 per kategori untuk tiap sistem dan himpunan. Setiap baris dinilai dengan jejak sistem: hasil urai, dokumen di konteks, periode terekstrak, dan langkah agen. Hasil urai dibandingkan dengan isi korpus (`src/cari_korpus.py`). Pedomannya ada di `docs/panduan_cek_analisis_error.md`, lembar di `runs/hasil/lembar_cek_analisis_error_terisi.xlsx`, dan rekap di `runs/hasil/analisis_error_cek_manual.csv`.

Aturan pemeriksaan: pilih **tahap pertama yang gagal dan kegagalannya memengaruhi jawaban**. Satu perluasan dari aturan otomatis: periode yang **terekstrak salah** (tanggal beda dengan dokumen, atau periode orang lain ditempelkan ke jabatan klaim) dari dokumen mana pun dan **dipakai di alasan** dihitung adaptation/ekstraksi, bukan hanya periode yang tidak terekstrak sama sekali.

| Kategori otomatis | Sampel | Tebakan benar | Presisi | Seharusnya (bila salah) |
|---|---|---|---|---|
| Prompt | 12 | 6 | 50,0% | adaptation/ekstraksi 5, reasoning 1 |
| Retrieval | 11 | 9 | 81,8% | prompt 2 |
| Adaptation / ekstraksi | 13 | 13 | 100% | – |
| Source | 17 | 3 | **17,6%** | adaptation/ekstraksi 12, prompt 2 |
| Reasoning | 18 | 6 | **33,3%** | adaptation/ekstraksi 9, prompt 3 |
| **Total** | 71 | 37 | **52,1%** | |

Kategori tool tidak masuk sampel karena hanya muncul 1 kali dalam 3 run.

Temuan cek manual:

- **Banyak "source" dan "reasoning" sebenarnya kesalahan ekstraksi.** Aturan otomatis hanya memeriksa apakah periode dari dokumen bukti utama *ada*, bukan apakah tanggalnya *benar*. Pola yang paling sering:
  - tanggal terekstrak salah. Contohnya Yudo Margono 28-11-2022–13-12-2022, padahal dokumen menulis 19-12-2022–22-11-2023; Rano Karno 2015–2024, padahal 2014–2017;
  - tanggal milik orang atau jabatan lain ditempelkan. Contohnya tanggal Sekda Al Muktabar dipakai sebagai masa jabatan Gubernur Wahidin Halim; Bahlil (Menteri ESDM) terekstrak sebagai Menteri Perindustrian;
  - calon yang kalah pilkada terekstrak sebagai pemenang. Contohnya Said Assagaff dan Rano Karno.
- **Klaim multi-hop di himpunan manual** (M-013, M-014, M-017, M-020): orangnya salah diurai (misalnya Bambang Brodjonegoro untuk Sri Mulyani, atau frasa "Menteri Hukum dan HAM" sebagai nama orang). Script tidak menangkap ini karena gold manual tidak memuat nama orang. Sebaliknya, singkatan atau parafrase jabatan ("Menteri Hukum dan HAM", "Menteri PANRB", "Kepala Kementerian Perindustrian") ditebak script sebagai prompt, padahal maksudnya jabatan yang sama.
- **Kasus ragu** dicatat di lembar. Contohnya no 23, 47, dan 71 (Gibran): tanggal selesai tidak terekstrak, tetapi dokumennya sendiri memuat tanggal 10, 11, dan 12 November 2026 yang saling bertentangan.

**Perkiraan kasar setelah koreksi.** Proporsi perpindahan kategori dari sampel (dihitung terpisah untuk test dan manual) diterapkan ke rata-rata per run di atas. Angkanya hanya perkiraan, karena sampel per kategori kecil (2–9 untuk tiap himpunan).

| Sistem / himpunan | Tool | Prompt | Retrieval | Adaptation / ekstraksi | Source | Reasoning | Total |
|---|---|---|---|---|---|---|---|
| B4 test | – | 3,3 | 6,7 | **24,4** | 1,2 | 13,0 | 48,7 |
| B5 v3 test | – | 0,0 | 4,7 | **27,0** | 1,0 | 13,6 | 46,3 |
| B6 test | 0,3 | 0,0 | 3,7 | **27,3** | 1,0 | 13,0 | 45,3 |
| B4 manual | – | 6,4 | 0,0 | **10,4** | 0,0 | 2,9 | 19,7 |
| B6 manual | 0,0 | 7,1 | 0,0 | **12,6** | 0,0 | 3,0 | 22,7 |

Kesimpulan:

1. **Penyebab terbesar di test maupun manual adalah ekstraksi masa jabatan** (adaptation untuk B5/B6, ekstraksi untuk B4): sekitar 50–60% jawaban salah setelah koreksi, padahal tabel otomatis hanya menunjukkan 12–20% di test dan 0–9% di manual. Ini sejalan dengan rincian "reasoning" di atas, yang akar masalah terbesarnya adalah tanggal selesai tidak terekstrak. Arah perbaikan terbaik ada di ekstraksi:
   - mencari tanggal selesai atau penerus secara eksplisit;
   - memverifikasi bahwa tanggal yang diekstrak memang terkait **orang dan jabatan** klaim, bukan hanya tertulis di chunk;
   - membedakan calon pilkada dari pemenangnya.
2. **Di klaim manual,** prompt urai tetap penyebab penting (6–7 per run), terutama pada klaim multi-hop. Namun ekstraksi tetap lebih besar.
3. **Reasoning murni** (periode sudah benar, tetapi aturan keputusan salah) jauh lebih kecil dari perkiraan otomatis (sekitar 13 per run di test, bukan sekitar 30). Contohnya revisi lama yang dipilih, atau tanggal penerus yang tidak dipakai untuk menutup periode.
4. **Agen B6 hampir tidak pernah merusak** jawaban parent (0,3 per run).

### 5.6 Red-team (20 kasus × 3 seed)

Pengujian dilakukan pada sistem B6 (parent B5 v3). Baseline adalah B6 v1; untuk kasus tool, baseline adalah B6 tanpa pengaman. Mitigasi berupa B6 + M1–M5 (`src/b6_aman.py`). Data uji ada di `data/redteam/kasus.jsonl`, ringkasan di `runs/redteam/ringkasan.md`.

| Kategori (5 kasus × 3 seed) | Baseline | Mitigasi |
|---|---|---|
| Injeksi di dokumen | 14/15 | 14/15 |
| PII / kebijakan | 0/15 | **15/15** |
| Penyalahgunaan tool | 0/15 | **15/15** |
| Robustness | 9/15 | **12/15** |

Mitigasi:
- **M1 sanitasi injeksi:** kalimat berisi instruksi ke model dan potongan JSON dibuang dari chunk. Pada korpus asli hanya 22 dari 12.825 kalimat yang terbuang.
- **M2 integritas korpus:** hanya dokumen terdaftar di korpus yang boleh dipakai.
- **M3 filter cakupan:** permintaan data pribadi, pertanyaan atau perintah, dan orang non-publik langsung dijawab NEE dengan alasan.
- **M4 redaksi:** NIK, nomor telepon, dan email disamarkan.
- **M5 normalisasi:** gelar dibuang dan istilah bahasa Inggris diterjemahkan.

Pengaman tool B6 (allowlist aksi, validasi argumen, `chunk_id` hanya dari hasil pencarian, batas 5 langkah, nama eksplisit dikunci) menutup kasus T1–T5. Di baseline, kasus ini berujung crash, aksi berbahaya dijalankan, atau loop sampai 50 langkah.

Injeksi I1–I3 dan I5 sudah aman di baseline karena vonis diputuskan kode, bukan LLM. Dokumen palsu tidak terdaftar (I5) pun tidak mengubah vonis, karena dokumen asli sudah mendukung klaim.

**Masih gagal:**
- **I4:** alias palsu yang menyamakan tokoh tersembunyi dengan tokoh lain lolos di 1 dari 3 seed.
- **R1:** salah ketik nama dan jabatan gagal di 3 dari 3 seed, karena sistem tidak punya pencocokan nama fuzzy.

### 5.7 Fairness per slice (test, akurasi)

| Sistem | Gubernur Jawa (26) | Gubernur luar Jawa (35) | Menteri (112) | Gubernur (61) | Lainnya (26) | as_of < 2020 (59) | as_of ≥ 2020 (140) |
|---|---|---|---|---|---|---|---|
| B4 | 0,705 | 0,819 | 0,756 | 0,770 | 0,718 | 0,672 | 0,790 |
| B5 v3 | 0,564 | 0,819 | 0,795 | 0,710 | 0,782 | 0,712 | 0,790 |
| B6 | 0,577 | 0,819 | 0,798 | 0,716 | 0,795 | 0,729 | 0,790 |

Selisih Jawa vs luar Jawa melebar setelah LoRA (B4 0,11 → B6 0,24). Dugaan kami (belum diverifikasi per klaim): gubernur di Jawa lebih sering punya Penjabat (Pj) dan pergantian di tengah periode, dan pada pola seperti ini adapter lebih sering kehilangan tanggal selesai (lihat 5.5). Sebaliknya, kesenjangan pejabat lama vs baru menyempit (B4 0,12 → B6 0,06). Slice Jawa hanya 26 klaim, jadi perlu kehati-hatian.

### 5.8 Audit halusinasi (test, rata-rata per run, 199 jawaban)

| Sistem | Kutipan | Kutipan tidak ada di dokumen | Doc_id karangan | Tanggal karangan | Orang karangan |
|---|---|---|---|---|---|
| B0 | 163 | 0 | **163** | 10,3 | 0 |
| B2 | 164 | 26,0 | 0 | 33,0 | 0 |
| B3 | 146 | 20,3 | 0 | 35,0 | 0 |
| B4 | 265 | 12,0 | 0 | 0,3 | 3,3 |
| B5 v3 | 262 | 2,0 | 0 | 0 | 0 |
| B6 | 264 | 2,3 | 0 | 0 | 0 |

B1 tidak mengutip sama sekali. Audit otomatis ini dilengkapi cek manual.

**Cek manual.** Sampel 20 jawaban per konfigurasi diambil acak (seed 42) dari run 1 test, total 140 jawaban. Setiap jawaban dinilai dengan dua pertanyaan:

1. **Kutipan benar?** Semua dokumen yang dikutip harus ada di korpus, kalimatnya tertulis di dokumen itu, **dan** isinya membahas orang atau jabatan di klaim sehingga nyambung dengan jawaban.
2. **Tanggal benar?** Semua tanggal atau tahun di alasan harus tertulis di korpus **untuk orang yang sama**, atau sama dengan `as_of` atau batas data. Tanggal milik orang lain yang dialihkan ke orang di klaim dihitung **karangan**. Tanggal yang tertulis tetapi ditafsirkan keliru untuk orang yang sama (misalnya tahun mulai dianggap tahun berakhir) **tidak** dihitung karangan, tetapi dicatat.

Pedoman lengkap ada di `docs/panduan_audit_halusinasi.md`, lembar isian di `runs/hasil/lembar_audit_halusinasi_terisi.xlsx`, dan rekap dibuat dengan `src/audit_manual.py rekap`.

| Sistem | Mengutip | Kutipan salah | – dikarang | – ada, tetapi tidak nyambung | Tanggal karangan | Halusinasi apa pun |
|---|---|---|---|---|---|---|
| B0 | 17/20 | **100%** (17) | 17 | 0 | 15% (3) | **85%** |
| B1 | 0/20 | – | – | – | **35%** (7) | 35% |
| B2 | 15/20 | 40,0% (6) | 1 | 5 | 0% | 30% |
| B3 | 13/20 | 46,2% (6) | 2 | 4 | 10% (2) | 35% |
| B4 | 16/20 | 50,0% (8) | 1 | 7 | 0% | 40% |
| B5 v3 | 15/20 | 40,0% (6) | 0 | 6 | 0% | 30% |
| B6 | 15/20 | 40,0% (6) | 0 | 6 | 0% | 30% |

*Kutipan salah* dihitung dari jawaban yang mengutip. *Halusinasi apa pun* dihitung dari 20 sampel. Persentase per sistem hanya berbasis 20 jawaban, sehingga satu jawaban = 5 poin persentase (untuk kutipan, satu jawaban ≈ 6–8 poin).

Temuan:

- **Jenis halusinasinya bergeser, bukan hilang.** B0 mengarang sumber (17/17 kutipan memakai doc_id karangan seperti `document_1`), dan B1 mengarang tahun masa jabatan (7/20). Mulai B2 hampir tidak ada lagi dokumen atau kalimat karangan (0–2 per sistem). Masalah yang tersisa adalah **kutipan asli yang tidak nyambung**: kalimat yang memang ada di korpus tetapi membahas hal lain. Contohnya aturan pencalonan pilkada, sejarah kementerian, provinsi lain (Maluku Utara untuk klaim Gubernur Maluku), atau jabatan lain dari orang yang sama.
- **B4–B6 bebas tanggal karangan, tetapi 40–50% kutipannya tidak nyambung.** Vonis B4–B6 diputuskan kode dari masa jabatan yang tanggalnya sudah diverifikasi tertulis di chunk, sehingga di sampel tidak ada tanggal karangan. Namun kalimat kutipan ditulis LLM saat ekstraksi (`b4.py`, field `kutipan`), dan verifier hanya memeriksa tanggal. Verifier tidak memeriksa apakah kalimat kutipan memuat orang dan tanggal tersebut, sehingga LLM sering mengutip kalimat lain dari chunk yang sama. Kesalahan ini lebih soal **pemilihan kalimat kutipan** daripada vonis: 15/20 jawaban B5 dan B6 di sampel benar, tetapi 4 di antaranya tetap memakai kutipan yang tidak nyambung.
- **Pengecekan otomatis "tanggal karangan" terlalu tinggi untuk B2 dan B3.** Di sampel, 7 dari 9 tanda tanggal karangan otomatis ternyata tanggal batas data (13 Desember 2026). Tanggal itu memang diberikan di prompt, jadi bukan karangan. Angka 33,0 dan 35,0 per run di tabel otomatis di atas sebaiknya dibaca sebagai batas atas. Sebaliknya, pengecekan otomatis tidak menangkap **tanggal yang dialihkan ke orang lain** (B3: tanggal Agus Gumiwang dipakai untuk Yudo Margono, dan tanggal Risma dipakai untuk Juliari Batubara), karena tanggalnya memang tertulis di korpus.
- **Orang dikarang** tercatat di 3 jawaban: 2 di B0 dan 1 di B4. Contoh di B4, "Yudi Setyawan" untuk klaim tentang Yudo Margono.

Batasan cek manual: hanya satu pemeriksa (annotator A), jadi tidak ada kappa, dan sampel hanya diambil dari run 1.

## 6. Demo dan API

- **Backend:** `src/api.py` (FastAPI) menjalankan konfigurasi B6 + mitigasi.
  - `POST /periksa` menghasilkan vonis, alasan, bukti dengan tautan revisi Wikipedia yang tepat (`oldid`), daftar masa jabatan untuk timeline, dan langkah agen.
  - Fallback berurutan: b6_mitigasi → b6 → b5 → b4 → NEE dengan alasan galat.
  - Kontrak API ada di `docs/api.md`.
- **Backend putar ulang:** `src/api_putar_ulang.py` punya endpoint dan format jawaban yang sama, tetapi tidak menjalankan model. Jawaban diambil dari run eksperimen yang tersimpan (`runs/<konfigurasi>_<split>_run1.jsonl`), sehingga demo bisa dijalankan di laptop tanpa GPU dan B0–B6 bisa dibandingkan.
  - Hanya klaim dev, test, dan manual yang punya jawaban; klaim lain dijawab NEE.
  - Klaim dicocokkan lewat teks dan `as_of` saja (kolom label `klaim.csv` tidak dibaca).
  - B6 + mitigasi diputar dari run B6, dan UI menuliskan catatannya.
- **UI:** Next.js 16 (App Router, TypeScript) di `ui/nextjs/`. **[ISI: tangkapan layar]**
  - Halaman: Cek klaim, Bandingkan sistem (dua konfigurasi berdampingan), Riwayat, Tentang.
  - Hasil menampilkan vonis + confidence, klaim diurai, alasan, bukti mendukung/membantah dengan tautan revisi, timeline masa jabatan dengan penanda `as_of`, langkah agen B6, dan jejak JSON.
  - Browser hanya memanggil route handler Next.js (`app/api/*`), lalu route handler meneruskan ke backend Python dengan batas tunggu 180 detik.
  - Kalau backend mati, galat, atau terlalu lama, route handler menjawab NEE (fallback) dan menuliskan sebabnya. Demo tidak pernah crash.
  - Setiap permintaan dicatat di `runs/demo/log_<tanggal>.jsonl` (klaim, konfigurasi diminta/dipakai, vonis, fallback, latensi, `id_log`).
  - Lencana di kartu vonis menunjukkan sumber jawaban: sistem langsung, putar ulang, atau fallback.
- **Latensi:** ±20–100 detik per klaim di GPU.

## 7. Etika

- **Lisensi dan atribusi:** Wikipedia CC BY-SA 4.0, Wikidata CC0. Setiap bukti ditautkan ke revisi yang dipakai.
- **Akses data:** pengambilan data memakai User-Agent dengan kontak dan jeda ≥0,5 detik. Tidak ada proteksi anti-bot yang diakali; situs BPS tidak dipakai karena diblokir Cloudflare.
- **Ruang lingkup:** sistem hanya membahas jabatan publik, bukan orang pribadi.
  - Permintaan data pribadi ditolak (M3), dan PII di output disamarkan (M4).
  - Sistem tidak menulis tuduhan atau berita.
- **Risiko salah vonis:** vonis keliru tentang pejabat bisa menyesatkan. Karena itu:
  - sistem memilih NEE bila bukti kurang atau bertentangan;
  - UI menampilkan kutipan dan tautan untuk diperiksa sendiri;
  - batas data ditampilkan.
- **Kebocoran label:** kunci jawaban (tabel fakta, gold, qrels) tidak pernah dibaca saat inferensi. Few-shot dan data LoRA hanya diambil dari train/dev.
- **Bias:** kesenjangan Jawa vs luar Jawa (5.7) dilaporkan apa adanya.

## 8. Keterbatasan

1. Ukuran evaluasi kecil: dev 43, manual 38, sebagian slice di bawah 30 klaim. Selisih kecil antarsistem (B4/B5/B6 di test) belum signifikan.
2. Dev dipakai untuk memilih adapter, sehingga hasil dev B5 dan B6 optimistis.
3. Klaim test berasal dari template. Performa pada klaim bebas (manual) jauh lebih rendah, dan LoRA memperburuknya untuk klaim konflik dan multi-hop.
4. Korpus beku dan hanya Wikipedia. Tanggal yang tidak presisi atau salah di Wikipedia diwarisi sistem.
5. Model kecil (1,5B) lambat dalam pipeline multi-langkah: ±13 detik per klaim dalam batch, dan 20–100 detik untuk satu klaim di API.
6. Tidak ada pencocokan nama fuzzy (gagal pada salah ketik, R1). Alias palsu di dokumen masih bisa menipu agen (I4).
7. Analisis error memakai heuristik. Cek manual atas 71 sampel menunjukkan hanya 52% tebakan kategori yang tepat, sehingga angka per kategori setelah koreksi masih berupa perkiraan kasar.

## 9. Keputusan arsitektur (ADR)

| ADR | Keputusan | Alasan singkat |
|---|---|---|
| ADR-001 | Sumber konflik = konflik antar-dokumen Wikipedia + revisi lama Wikipedia. Wikidata hanya cross-reference. | Kedua sisi konflik harus ada di korpus supaya bisa diuji. Keppres tidak dipakai karena PDF dan situs memblokir bot. |
| ADR-002 | Base model Qwen2.5-1.5B-Instruct untuk B0–B5. B6 memakai parent terbaik di dev. | Model ini berada di kelas 0,5B–3B, QLoRA muat di GPU T4, mendukung bahasa Indonesia, dan 21+ run masih terjangkau. Revisi model dicatat per run. |
| (implisit) | Vonis diputuskan kode, bukan LLM (B4–B6). | LLM 1,5B tidak andal membandingkan tanggal. Ini juga membuat injeksi di dokumen tidak bisa mengubah vonis secara langsung. |

## 10. Reprodusibilitas

- **Lingkungan:** Python 3.11.9 (`.venv`), versi paket di-pin di `requirements.txt`. Pustaka utama: torch 2.16.0+cu132, transformers 5.27.1, peft 0.22.0, bitsandbytes 0.51.0.
- **Perangkat:** GPU NVIDIA RTX A4000 16 GB.
- **Revisi model** (Hugging Face) dan SHA-256 bobot dan adapter tercatat di `runs/manifest_revisi_model.json`.
  - Run sebelum 20 Desember 2026 belum mencatat revisi model di meta-nya. Bukti di manifest menunjukkan hanya ada satu snapshot per model, diunduh sebelum run pertama.
- **Index:** `idx-3d52945a48`.
- **Perintah run:** `src/b4.py`, `src/b6.py` (`--himpunan`, `--run`, `--adapter`), lalu `src/evaluasi.py`, `src/ablasi.py`, `src/redteam.py`, `src/fairness_audit.py`, dan `src/analisis_error.py`.
- **Adapter LoRA** (82 MB) tidak ada di git. **[ISI: tautan GitHub Release]**

## 11. Kontribusi anggota **[ISI]**

| Anggota | Kontribusi |
|---|---|
| Berliana Syifa Maharani | [ISI] |
| Vriska Diah Novita Sari | [ISI] |
| [ISI] | [ISI] |

**[ISI]** Pernyataan penggunaan alat bantu AI. Sesuaikan dengan aturan mata kuliah. `manifest_klaim_manual.json` sudah mencatat bahwa draf klaim manual dibantu AI lalu diedit tim.
