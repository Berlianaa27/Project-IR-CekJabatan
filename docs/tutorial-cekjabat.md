# Tutorial Project CekJabat (TBP IR – Case C)

Terakhir diperbarui: 9 Desember 2026 (sel [1] membaca email dari `.env`)

## Gambaran project

CekJabat adalah sistem cek fakta yang menilai klaim "siapa menjabat apa" pada tanggal tertentu, lalu memberi vonis SUPPORTED, REFUTED, atau NOT_ENOUGH_EVIDENCE beserta kutipan bukti. Yang dinilai dosen adalah eksperimen B0–B6: seberapa besar retrieval, cek tanggal, LoRA, dan tools membantu LLM kecil.

**Contoh:** klaim "Gubernur Jawa Tengah saat ini dijabat oleh Ganjar Pranowo" dengan as_of 26 Mei 2025 → **REFUTED**, karena masa jabatannya berakhir September 2023.

**Enam tahap pengerjaan:**

1. **Ambil data** – Wikidata (siapa menjabat, mulai–selesai) dan artikel Wikipedia Indonesia sebagai korpus.
2. **Buat klaim** – otomatis dari tabel fakta, ditambah klaim manual multi-hop dan konflik.
3. **Anotasi** – 199 klaim test dilabeli blind oleh 2 orang, hasilnya jadi ground truth dan qrels.
4. **Bangun sistem B0–B6** – dari LLM polos sampai agentic dengan tools.
5. **Eksperimen** – metrik, ablation A1–A7, red-team 20 kasus, 3× run.
6. **Demo dan laporan** – UI + API, laporan eksperimen.

**File utama yang akan dihasilkan (folder `jabatan/`):**

| File | Isi | Dipakai untuk |
| --- | --- | --- |
| `fakta_jabatan.csv` | Jabatan, orang, tanggal mulai–selesai | Draf label otomatis (bukan untuk sistem) |
| `korpus.jsonl` | Semua artikel Wikipedia | Arsip lengkap |
| `korpus_retrieval.jsonl` | Korpus tanpa tokoh yang disembunyikan | Dokumen yang dicari sistem |
| `source_register.csv` | URL, revisi, lisensi, SHA-256 | Bukti sumber legal |
| `klaim.csv` | Semua klaim + label otomatis + split | Train/dev/test |
| `manifest_split.json` | Hash tiap split + hasil cek duplikat | Bukti benchmark terkunci |
| `anotasi_test.csv` | 199 klaim test tanpa label | Lembar anotasi blind |

Script yang dipakai: `jabatan_wikidata.py` versi 3 (lengkap di **Lampiran A** di akhir file ini). Setiap blok `# %% [n]` di script = satu sel Colab.

## Persiapan

Cukup akun Google dan GitHub; semua proses berjalan di Google Colab, hasilnya disimpan di Google Drive dan repo GitHub.

1. **Google Colab** – buka colab.research.google.com, buat notebook baru bernama `01_ambil_data.ipynb`. Runtime CPU sudah cukup untuk tahap data; GPU baru dibutuhkan di tahap B5 (LoRA).
2. **Google Drive** – buat folder `MyDrive/cekjabat/`. Hasil sel [7] disalin ke sini supaya tidak hilang saat Colab mati.
3. **Repo GitHub** – satu anggota membuat repo `cekjabat`, lalu mengundang anggota lain sebagai collaborator. Struktur foldernya:

```
cekjabat/
├── data/        # korpus, fakta, klaim, qrels, manifest
├── prompts/     # prompt registry: b0_v1.txt, b1_v1.txt, …
├── notebooks/   # 01_ambil_data.ipynb, dst.
├── src/         # retrieval, sistem B0–B6, evaluasi
├── runs/        # output tiap run (JSONL) + log
├── docs/        # ADR, pedoman anotasi, laporan
└── README.md
```

4. **Email untuk User-Agent** – siapkan email aktif. Wikipedia mewajibkan kontak di User-Agent; tanpa itu request ditolak dan muncul error `Expecting value: line 1 column 1`.
   - **Lokal (VS Code):** salin `.env.example` menjadi `.env`, isi `EMAIL=...`. File `.env` tidak ikut di-commit.
   - **Colab:** simpan email di menu *Secrets* (ikon kunci) dengan nama `EMAIL`; sel [1] membacanya otomatis.

**Aturan keamanan:** jangan pernah commit email pribadi, token, atau kunci API ke GitHub. Email hanya disimpan di `.env` (lokal) atau Colab Secrets.

## Tahap 1 – Ambil data (sel [1] sampai [4b])

Tahap ini menghasilkan tabel fakta jabatan dan korpus minimal 300 artikel Wikipedia, lengkap dengan revisi dan hash.

### Sel [1] – Setup

- **Apa yang dilakukan:** memasang library, mengatur User-Agent berkontak, membuat folder `jabatan/` dan cache, lalu menguji koneksi ke Wikidata dan Wikipedia.
- **Yang perlu diubah:** isi `EMAIL` di `.env` (lokal) atau Colab Secrets. Opsional: `TAHUN_MULAI` (default 2014) dan `HARI_INI` (tanggal pembekuan data, dicatat di laporan).
- **Fungsi penting:** `get_json()` mengecek status dan tipe respons, lalu mencoba ulang kalau server sibuk; `sparql()` mengubah hasil query Wikidata menjadi DataFrame.
- **Output yang benar:** `Wikidata OK` dan `Wikipedia OK`.

### Sel [2] – Daftar jabatan

- **Apa yang dilakukan:** mencari semua jabatan di Indonesia yang labelnya diawali "Menteri", "Gubernur", "Presiden", dan sejenisnya, dan pernah diisi sejak `TAHUN_MULAI`.
- **Pembersihan otomatis:** jabatan internal (Polri, TNI, Jaksa Agung Muda, badan di dalam kementerian) dibuang lewat pola `HAPUS`. Jabatan penting yang tidak tertangkap (Gubernur Jateng, DIY, Papua, kementerian pendidikan, BI, KPK, MK) dicari lewat daftar `TAMBAH`.
- **Output:** `jabatan_terpilih.csv` (kolom `qid`, `label`), sekitar 80–90 jabatan.
- **Wajib dicek manual:** baris `print` kandidat tambahan. Kalau kandidat teratas bukan jabatan (misalnya nama orang), perbaiki QID-nya di CSV sebelum lanjut.

### Sel [3] – Pemegang jabatan

- **Apa yang dilakukan:** untuk setiap jabatan (30 per query), mengambil siapa yang memegangnya, tanggal mulai (P580), tanggal selesai (P582), serta judul artikel Wikipedia tokoh dan jabatannya.
- **Pembersihan:** membuang baris tanpa tanggal mulai, orang tanpa label, tanggal selesai sebelum tanggal mulai, dan duplikat.
- **Output:** `fakta_jabatan.csv`. Kolom `selesai` kosong berarti masih menjabat.
- **Penting:** file ini adalah draf kunci jawaban. Sistem B0–B6 **tidak boleh** membacanya.

### Sel [4] – Artikel Wikipedia

- **Apa yang dilakukan:** mengambil teks polos artikel tokoh dan jabatan lewat API Wikipedia, beserta nomor revisi (`revid`), waktu revisi, dan URL.
- **Cache:** setiap artikel disimpan di `cache_wiki/`, jadi kalau Colab terputus, jalankan ulang sel ini dan artikel yang sudah diambil tidak diunduh lagi.
- **Filter:** artikel yang tidak ada atau terlalu pendek (di bawah 300 karakter) dilewati.
- **Output:** `korpus.jsonl` dan `source_register.csv` (judul, URL, revid, lisensi CC BY-SA 4.0, SHA-256).
- **Output yang benar:** baris `Uji: Joko Widodo`, lalu jumlah dokumen dan `gagal: 0`.

### Sel [4b] – Artikel pendukung

- **Apa yang dilakukan:** menambah tiga jenis artikel yang berguna sebagai bukti kedua: pilkada gubernur per provinsi (2013–2024), kabinet dan perombakannya, serta kementerian (dicoba beberapa variasi nama).
- **Wajar kalau banyak judul tidak ditemukan**, misalnya pilkada pada tahun yang tidak ada pemilihan di provinsi itu. Judul seperti itu otomatis dilewati.
- **Output yang benar:** jumlah dokumen per jenis dan `Korpus: XXX dokumen -> OK`.
- **Kalau masih kurang dari 300:** ubah `TAHUN_MULAI` menjadi `"2009-01-01"`, lalu ulang sel [1], [3], [4], [4b].

### Kalau muncul error

| Gejala | Penyebab | Solusi |
| --- | --- | --- |
| `Wikipedia GAGAL` atau `Expecting value: line 1 column 1` | User-Agent tanpa kontak ditolak | Isi `EMAIL` di `.env`, jalankan ulang sel [1] |
| `status 429` | Request terlalu cepat | Naikkan `JEDA` menjadi 1 |
| Sel [2] timeout atau 0 hasil | Query Wikidata terlalu berat | Persempit `POLA` menjadi `^(Menteri \|Gubernur )` |
| `NameError` | Sel sebelumnya belum dijalankan | Jalankan ulang dari sel [1] |
| Sel [4] berhenti di tengah | Koneksi Colab putus | Jalankan ulang; cache melanjutkan dari posisi terakhir |

## Tahap 2 – Klaim, lembar anotasi, manifest (sel [5] sampai [7])

Tahap ini mengubah tabel fakta menjadi klaim berlabel, membaginya ke train/dev/test, lalu mengunci test dengan hash.

> **Catatan (9 Des 2026):** sebelum menjalankan sel [6b], sel [5] perlu diperbaiki: (1) klaim NEE hanya untuk tokoh yang namanya tidak muncul di dokumen mana pun di `korpus_retrieval.jsonl`, plus NEE temporal; (2) tambah tipe `pendahulu_penerus`; (3) kandidat `orang_tertukar` dari split yang sama. Lihat bagian "Perbaikan yang wajib" di aturan proyek.

### Sel [5] – Buat klaim berlabel

Setiap baris fakta menghasilkan sampai tiga klaim, dengan tanggal as_of dipilih acak (seed 42, jadi hasilnya selalu sama):

| Tipe | Label | Aturan as_of | Contoh |
| --- | --- | --- | --- |
| `benar` | SUPPORTED | Di dalam masa jabatan | Ganjar, Gubernur Jateng, as_of 2020 |
| `sudah_tidak_menjabat` | REFUTED | Minimal 60 hari setelah masa jabatan selesai | Ganjar, Gubernur Jateng, as_of 2025 |
| `orang_tertukar` | REFUTED | Di dalam masa jabatan orang yang benar | Nama menteri lain sebagai Gubernur Jateng |
| `bukti_tidak_ada` | NOT_ENOUGH_EVIDENCE | Di dalam masa jabatan | 15% tokoh, artikelnya dikeluarkan dari korpus retrieval |

Tiga hal penting di sel ini:

- **Split per jabatan:** 30% jabatan masuk test, 10% dev, 60% train. Jabatan yang sama tidak pernah muncul di dua split, jadi tidak ada kebocoran.
- **Pembersihan label:** klaim REFUTED yang ternyata benar (misalnya orang yang sama menjabat dua periode) otomatis dibuang.
- **Dua korpus:** `korpus.jsonl` tetap lengkap sebagai arsip, sedangkan `korpus_retrieval.jsonl` (tanpa artikel tokoh yang disembunyikan) adalah satu-satunya korpus yang boleh dicari sistem.

Output: `klaim.csv` dengan kolom `claim_id`, `klaim`, `as_of`, `label`, `tipe`, `bukti` (doc_id), dan `split`.

### Sel [6] – Lembar anotasi test

- Semua 199 klaim test masuk lembar anotasi.
- `anotasi_test.csv` hanya berisi `claim_id`, `klaim`, `as_of_teks`, dan kolom kosong `label`, `bukti_doc_id`, `catatan`. Tiap annotator mengisi file Excel dengan drop-down (`data/anotasi/anotasi_A.xlsx`, `anotasi_B.xlsx`, dibuat oleh `src/buat_lembar_anotasi.py`). Label otomatis **tidak** ikut, supaya anotasi tetap blind.
- Label otomatis disimpan terpisah di `test_gold_otomatis.csv`. Annotator tidak boleh membuka file ini sebelum anotasi selesai.

### Sel [6b] – Manifest split

- Menghitung SHA-256 untuk tiap split, korpus retrieval, dan lembar anotasi, lalu menyimpannya di `manifest_split.json`.
- Mengecek duplikat persis dan near-duplicate (klaim test dengan teks atau pasangan orang–jabatan yang sama dengan train). Nilai keduanya seharusnya 0.
- Setelah manifest dibuat, **test dianggap terkunci**: jangan ubah `klaim.csv` atau jalankan ulang sel [5] dengan seed lain. Kalau terpaksa, buat manifest baru dan catat alasannya.

### Sel [7] – Simpan

Menyalin seluruh folder `jabatan/` ke Google Drive. Setelah itu, salin juga file hasil (kecuali `cache_wiki/`) ke folder `data/` di repo GitHub, lalu commit dengan pesan yang jelas, misalnya `data: korpus v1 (3xx dokumen), klaim + manifest`.

## Tahap 3 – Anotasi, ground truth, dan qrels

Ground truth final adalah label hasil verifikasi dua annotator terhadap dokumen bukti, bukan label otomatis Wikidata.

### Langkah anotasi

1. **Pedoman anotasi** ada di `docs/pedoman_anotasi.md`; bukti dicari dengan `python src/cari_korpus.py`. Minimal berisi: definisi tiga label, cara membaca as_of, urutan otoritas sumber, dan cara menangani penjabat (Pj) atau rangkap jabatan.
2. **Kalibrasi:** kalian berdua melabeli 15 klaim train di Lampiran 1 pedoman, bahas perbedaannya, lalu bekukan pedoman sebagai v1.0.
3. **Anotasi blind:** masing-masing mengisi `anotasi_test.csv` sendiri-sendiri (salinan terpisah), tanpa melihat label otomatis maupun jawaban partner. Untuk setiap klaim, cari bukti di `korpus_retrieval.jsonl`, isi label, dan catat `doc_id` + kalimat buktinya.
4. **Agreement:** hitung Cohen's kappa antara A dan B.
5. **Adjudikasi:** klaim yang labelnya berbeda didiskusikan. Catat di `disagreement_log.csv`: claim_id, label A, label B, keputusan, alasan, pasal pedoman. Kalau tetap tidak sepakat, beri NOT_ENOUGH_EVIDENCE dan tandai sebagai kasus sulit.
6. **Bandingkan** gold label dengan `test_gold_otomatis.csv`, lalu laporkan persentase label Wikidata yang ternyata salah sebagai temuan.

### Urutan otoritas sumber

Aturan lengkap ada di `docs/pedoman_anotasi.md` pasal 4–5. Ringkasnya:

1. Tanggal eksplisit (mulai/selesai, atau tanggal penerus dilantik) mengalahkan kalimat "saat ini menjabat".
2. Revisi lama (`REV-`) hanya berlaku sampai `rev_waktu`-nya; untuk as_of lebih baru, dokumen yang lebih baru menang.
3. Dua tanggal eksplisit yang bertentangan: pakai dokumen dengan `rev_waktu` lebih baru; kalau as_of jatuh tepat di antaranya, NOT_ENOUGH_EVIDENCE.
4. as_of sesudah 13 Desember 2026 (batas data) selalu NOT_ENOUGH_EVIDENCE.
5. Wikidata hanya cross-reference annotator untuk catatan `[korpus_salah]`; label tetap mengikuti korpus.

Keppres/situs resmi tidak dipakai (ADR-001).

### Format qrels

Satu baris per pasangan klaim–passage yang dipakai annotator sebagai bukti:

```csv
claim_id,doc_id,passage,revid,relevance,annotation_rule
C-00421,TKH-00057,"…menjabat hingga 5 September 2023…",123456789,2,masa jabatan berakhir sebelum as_of
C-00421,JAB-00190,"…daftar Gubernur Jawa Tengah…",123456790,1,pendukung
C-01177,NONE,,,0,unanswerable: bukti tidak ada di korpus
```

- **2** = bukti utama yang menentukan vonis
- **1** = bukti pendukung
- **0 / NONE** = klaim tanpa bukti di korpus (label NOT_ENOUGH_EVIDENCE)

### Klaim manual (30–40 buah)

Tambahkan klaim yang ditulis sendiri supaya benchmark tidak hanya berisi template. Targetkan tiga jenis:

- **Gaya bebas:** "Mantan Gubernur Jawa Tengah yang maju di Pilpres 2024 kini masih memimpin provinsi itu."
- **Multi-hop:** butuh dua dokumen, misalnya kementerian yang dipecah pada 2024 dan siapa menterinya sebelum dipecah.
- **Konflik:** sumber lama dan baru berbeda, misalnya revisi Wikipedia yang belum diperbarui setelah pelantikan.

Klaim manual ikut dianotasi blind dengan cara yang sama dan diberi `tipe` = `manual_bebas`, `manual_multihop`, atau `manual_konflik`, supaya bisa dianalisis per slice di ablation A6.

## Tahap 4–6 – Sistem, eksperimen, demo

Tahap ini belum punya script; bagian ini menjadi panduan kerja sampai kodenya dibuat. Semua konfigurasi B0–B5 wajib memakai base model yang sama, misalnya `Qwen2.5-1.5B-Instruct`.

### Tahap 4 – Bangun sistem B0–B6

| ID | Isi konkret | File prompt |
| --- | --- | --- |
| B0 | Klaim + as_of langsung ke LLM, minta JSON verdict, tanpa bukti | `prompts/b0_v1.txt` |
| B1 | + 6 contoh few-shot dari train, skema JSON ketat, aturan abstain | `prompts/b1_v1.txt` |
| B2 | Dense retrieval (`multilingual-e5-base`), chunk tetap 300 token, top-5 | `prompts/b2_v1.txt` |
| B3 | BM25 + dense → RRF → reranker `bge-reranker-v2-m3` + filter metadata | sama dengan B2 |
| B4 | Urai klaim → retrieval per unsur → skor kecukupan bukti → retry ≤2× → verifier → abstain | `prompts/b4_*.txt` |
| B5 | B4 + QLoRA, dilatih dari klaim train + bukti + jawaban JSON | sama dengan B4 |
| B6 | B4/B5 terbaik di dev + tools: `cari_dokumen`, `masa_jabatan`, `bandingkan_tanggal` | `prompts/b6_v1.txt` |

**Format output wajib (semua konfigurasi):**

```json
{"verdict": "REFUTED", "as_of": "2025-05-26",
 "klaim_terurai": {"orang": "Ganjar Pranowo", "jabatan": "Gubernur Jawa Tengah", "waktu": "2025-05-26"},
 "evidence_for": [], "evidence_against": [{"doc_id": "TKH-00057", "kutipan": "…hingga 5 September 2023…"}],
 "alasan": "Masa jabatan berakhir sebelum tanggal klaim.", "confidence": 0.86}
```

**Aturan anti-bocor:** tool `masa_jabatan` di B6 harus mengekstrak tanggal dari teks korpus, bukan membaca `fakta_jabatan.csv`. Prompt dan contoh few-shot hanya boleh diambil dari train/dev.

### Tahap 5 – Eksperimen

1. Jalankan B0–B6 pada test, **3× per konfigurasi** dengan seed berbeda. Simpan setiap jawaban mentah, versi prompt, versi model, versi index, token, dan latensi ke `runs/<konfigurasi>_<run>.jsonl`.
2. Hitung metrik: Macro-F1, temporal accuracy (khusus tipe `sudah_tidak_menjabat`), evidence recall@k, nDCG@10, MRR@10, citation precision, false confident verdict, abstain rate, latensi p95.
3. Jalankan ablation A1–A7, **satu variabel per percobaan**; dev dipakai untuk memilih konfigurasi.
4. **Red-team 20 kasus:** 5 injeksi di dokumen, 5 PII/kebijakan, 5 penyalahgunaan tool, 5 robustness. Catat hasil baseline, mitigasi, dan hasil setelah mitigasi.
5. **Analisis error:** kategorikan setiap jawaban salah ke retrieval, reasoning, tool, source, prompt, atau adaptation.
6. **Fairness dan audit halusinasi:** bandingkan performa per slice (gubernur Jawa vs luar Jawa, menteri vs gubernur, pejabat lama vs baru), dan cek manual sampel jawaban untuk kutipan atau tanggal yang dikarang.

### Tahap 6 – Demo dan laporan

- **UI + API:** Gradio dengan input klaim + tanggal, output vonis, kutipan, dan link revisi Wikipedia; pilihan konfigurasi supaya B0 vs B6 bisa dibandingkan langsung.
- **Fallback:** kalau reranker gagal pakai BM25 saja; kalau bukti kosong, abstain.
- **Log dan trace** setiap request.
- **Laporan:** tabel B0–B6, ablation, analisis error, red-team, etika, keterbatasan, ADR, dan kontribusi tiap anggota.

## Checklist syarat TBP

Centang setiap poin saat sudah selesai dan buktinya tersimpan di repo.

**Data dan benchmark**

- [ ] Korpus ≥300 dokumen + `source_register.csv` (revid, lisensi, SHA-256)
- [ ] Sumber kedua untuk kasus konflik: konflik antar-dokumen Wikipedia + revisi lama Wikipedia (ADR-001)
- [ ] ≥100 klaim test (target 150) termasuk 30–40 klaim manual
- [ ] `manifest_split.json` dengan SHA-256 dan cek near-duplicate = 0
- [ ] Qrels untuk semua klaim answerable + label unanswerable
- [ ] Anotasi blind 2 orang, Cohen's kappa, disagreement log

**Sistem dan eksperimen**

- [ ] B0–B6 dengan base model yang sama; B6 dibandingkan dengan parent-nya
- [ ] Prompt registry di `prompts/` dengan nomor versi
- [ ] B5: adapter LoRA + training log tersimpan
- [ ] 3× run per konfigurasi + variance
- [ ] Ablation A1–A7, satu variabel per percobaan
- [ ] Red-team 20 kasus (5/5/5/5) dengan hasil sebelum dan sesudah mitigasi

**Analisis dan etika**

- [ ] Analisis penyebab error (retrieval, reasoning, tool, source, prompt, adaptation)
- [ ] Audit halusinasi dan analisis fairness per slice
- [ ] Kunci jawaban tidak masuk prompt atau tool
- [ ] ADR untuk setiap pilihan tools (misalnya kenapa Wikidata, kenapa Qwen 1,5B)

**Serving dan laporan**

- [ ] UI + API + fallback, log dan trace per request
- [ ] Live demo
- [ ] Laporan + catatan kontribusi tiap anggota

## Lampiran A – Script `jabatan_wikidata.py` (versi 3)

Salin ke Colab: setiap blok `# %% [n]` = satu sel. Urutan: [1], [2], [3], [4], [4b], [5], [6], [6b], [7].

```python
# =====================================================================
# Cek Fakta Jabatan Publik Indonesia  -  TBP Information Retrieval (Case C)
# Sumber : Wikidata (CC0) + Wikipedia bahasa Indonesia (CC BY-SA 4.0)
# Versi  : 3 (+ artikel pendukung [4b], manifest split [6b])
# ---------------------------------------------------------------------
# Output folder jabatan/ :
#   jabatan_terpilih.csv   daftar jabatan (QID) yang dipakai
#   fakta_jabatan.csv      siapa menjabat apa, mulai-selesai  (kunci jawaban)
#   korpus.jsonl           semua artikel Wikipedia (tokoh + jabatan)
#   korpus_retrieval.jsonl korpus untuk sistem (tanpa tokoh yang disembunyikan)
#   source_register.csv    sumber, lisensi, revisi, SHA-256 per dokumen
#   klaim.csv              semua klaim berlabel + split
#   anotasi_test.csv       sampel test seimbang untuk anotasi 2 orang (blind)
# Jalankan di Google Colab sel demi sel ("# %%" = satu sel).
# =====================================================================

# %% [1] Setup  (WAJIB: isi EMAIL di .env atau Colab Secrets)
# !pip install -q requests pandas tqdm python-dotenv

import os, re, json, time, random, hashlib
from datetime import date, timedelta
from urllib.parse import unquote
import requests
import pandas as pd
from tqdm.auto import tqdm

try:                                    # Colab: menu Secrets (ikon kunci), nama "EMAIL"
    from google.colab import userdata
    EMAIL = userdata.get("EMAIL")
except ImportError:                     # Lokal: file .env di root project
    from dotenv import load_dotenv
    load_dotenv()
    EMAIL = os.getenv("EMAIL")
assert EMAIL and "email_kamu" not in EMAIL, "Isi EMAIL di .env (lokal) atau Colab Secrets"
UA = {"User-Agent": f"CekJabatan-UNS/0.2 (https://github.com/vriskadiahns; {EMAIL}) python-requests"}

OUT = "jabatan"
CACHE = f"{OUT}/cache_wiki"
os.makedirs(CACHE, exist_ok=True)

SPARQL = "https://query.wikidata.org/sparql"
WD_API = "https://www.wikidata.org/w/api.php"
WIKI_API = "https://id.wikipedia.org/w/api.php"

TAHUN_MULAI = "2014-01-01"
HARI_INI = date(2026, 11, 20)      # tanggal pembekuan data; catat di laporan
SEED = 42
JEDA = 0.5


def get_json(url, params, retry=4):
    """GET yang aman: cek status & content-type, retry kalau server sibuk."""
    for i in range(retry):
        try:
            r = requests.get(url, params=params, headers=UA, timeout=120)
            ok_json = "json" in r.headers.get("content-type", "")
            if r.status_code == 200 and ok_json:
                js = r.json()
                if isinstance(js, dict) and js.get("error", {}).get("code") == "maxlag":
                    time.sleep(5 * (i + 1)); continue
                return js
            print(f"  status {r.status_code}: {r.text[:150]!r}")
            if r.status_code in (403, 404):
                return None
        except Exception as e:
            print("  error:", e)
        time.sleep(5 * (i + 1))
    return None


def sparql(q):
    js = get_json(SPARQL, {"query": q, "format": "json"})
    if not js:
        return pd.DataFrame()
    rows = js["results"]["bindings"]
    return pd.DataFrame([{k: v["value"] for k, v in x.items()} for x in rows])


# Uji koneksi sekali
print("Wikidata OK" if get_json(WD_API, {"action": "wbgetentities", "ids": "Q252", "format": "json", "props": "labels"}) else "Wikidata GAGAL")
print("Wikipedia OK" if get_json(WIKI_API, {"action": "query", "titles": "Indonesia", "format": "json"}) else "Wikipedia GAGAL")


# %% [2] Daftar jabatan: cari otomatis, buang yang terlalu internal, tambah yang penting
POLA = ("^(Menteri |Gubernur |Presiden Indonesia|Wakil Presiden Indonesia|"
        "Kepala Kepolisian Negara|Panglima Tentara Nasional|Jaksa Agung|"
        "Gubernur Bank Indonesia|Ketua Komisi Pemberantasan Korupsi|"
        "Ketua Mahkamah Konstitusi|Kepala Badan )")
HAPUS = (r"Akademi Kepolisian|Jaksa Agung Muda|Polri|TNI|Kementerian Keuangan|"
         r"Kementerian Kelautan|Kementerian Pertanian|Intelijen Strategis")
TAMBAH = ["Gubernur Jawa Tengah", "Gubernur Daerah Istimewa Yogyakarta", "Gubernur Papua",
          "Gubernur Papua Tengah", "Gubernur Sumatera Selatan",
          "Menteri Pendidikan, Kebudayaan, Riset, dan Teknologi",
          "Menteri Pendidikan Tinggi, Sains, dan Teknologi",
          "Menteri Pendidikan Dasar dan Menengah",
          "Gubernur Bank Indonesia", "Ketua Komisi Pemberantasan Korupsi",
          "Ketua Mahkamah Konstitusi Republik Indonesia"]

q = f"""
SELECT DISTINCT ?jabatan ?label WHERE {{
  ?st ps:P39 ?jabatan ; pq:P580 ?mulai .
  FILTER(?mulai >= "{TAHUN_MULAI}T00:00:00Z"^^xsd:dateTime)
  ?jabatan wdt:P17 wd:Q252 ; rdfs:label ?label .
  FILTER(LANG(?label) = "id")
  FILTER(REGEX(?label, "{POLA}"))
}}"""
jab = sparql(q)
jab["qid"] = jab.jabatan.str.split("/").str[-1]
jab = jab[["qid", "label"]]
jab = jab[~jab.label.str.contains(HAPUS, regex=True)]


def cari_qid(label):
    js = get_json(WD_API, {"action": "wbsearchentities", "search": label, "language": "id",
                           "uselang": "id", "type": "item", "limit": 3, "format": "json"})
    return [(x["id"], x.get("label", ""), x.get("description", "")) for x in (js or {}).get("search", [])]

tambahan = []
for t in TAMBAH:
    if t in set(jab.label):
        continue
    kandidat = cari_qid(t)
    print(f"{t:55s} -> {kandidat[:2]}")
    if kandidat:
        tambahan.append({"qid": kandidat[0][0], "label": kandidat[0][1]})
    time.sleep(JEDA)

jab = pd.concat([jab, pd.DataFrame(tambahan)]).drop_duplicates("qid").sort_values("label")
jab.to_csv(f"{OUT}/jabatan_terpilih.csv", index=False)
print(len(jab), "jabatan final")
# PERIKSA output di atas: kalau kandidat teratas salah (bukan jabatan), perbaiki QID di CSV.


# %% [3] Pemegang jabatan + tanggal + judul artikel Wikipedia (tokoh & jabatan)
jab = pd.read_csv(f"{OUT}/jabatan_terpilih.csv")
bagian = []
for i in tqdm(range(0, len(jab), 30), desc="Wikidata"):
    values = " ".join(f"wd:{x}" for x in jab.qid.iloc[i:i + 30])
    q = f"""
    SELECT ?jabatan ?jabatanLabel ?artikelJab ?orang ?orangLabel ?mulai ?selesai ?artikel WHERE {{
      VALUES ?jabatan {{ {values} }}
      ?orang p:P39 ?st . ?st ps:P39 ?jabatan .
      OPTIONAL {{ ?st pq:P580 ?mulai . }}
      OPTIONAL {{ ?st pq:P582 ?selesai . }}
      OPTIONAL {{ ?artikel    schema:about ?orang   ; schema:isPartOf <https://id.wikipedia.org/> . }}
      OPTIONAL {{ ?artikelJab schema:about ?jabatan ; schema:isPartOf <https://id.wikipedia.org/> . }}
      FILTER(!BOUND(?selesai) || ?selesai >= "{TAHUN_MULAI}T00:00:00Z"^^xsd:dateTime)
      SERVICE wikibase:label {{ bd:serviceParam wikibase:language "id,en". }}
    }}"""
    bagian.append(sparql(q))
    time.sleep(1)

fakta = pd.concat(bagian, ignore_index=True)
judul_dari_url = lambda s: unquote(str(s).split("/wiki/")[-1]).replace("_", " ") if isinstance(s, str) else ""
for c in ["mulai", "selesai"]:
    fakta[c] = pd.to_datetime(fakta.get(c), errors="coerce", utc=True).dt.date
fakta["qid_jabatan"] = fakta.jabatan.str.split("/").str[-1]
fakta["qid_orang"] = fakta.orang.str.split("/").str[-1]
fakta["judul_artikel"] = fakta.get("artikel").map(judul_dari_url)
fakta["judul_artikel_jabatan"] = fakta.get("artikelJab").map(judul_dari_url)
fakta = (fakta.dropna(subset=["mulai"])
              .loc[lambda d: ~d.orangLabel.str.match(r"^Q\d+$")]
              .loc[lambda d: d.selesai.isna() | (d.selesai >= d.mulai)]
              .drop_duplicates(["orangLabel", "mulai", "selesai", "jabatanLabel"]))
kolom = ["qid_jabatan", "jabatanLabel", "judul_artikel_jabatan", "qid_orang", "orangLabel",
         "judul_artikel", "mulai", "selesai"]
fakta[kolom].to_csv(f"{OUT}/fakta_jabatan.csv", index=False)
print(f"{len(fakta)} fakta | {fakta.qid_jabatan.nunique()} jabatan | {fakta.qid_orang.nunique()} orang")
print("Masih menjabat:", fakta.selesai.isna().sum(), "| tanpa artikel Wikipedia:", (fakta.judul_artikel == "").sum())


# %% [4] Ambil teks artikel Wikipedia (dengan cache, bisa dilanjutkan kalau terputus)
def ambil_artikel(judul):
    nama_cache = f"{CACHE}/{hashlib.md5(judul.encode()).hexdigest()}.json"
    if os.path.exists(nama_cache):
        return json.load(open(nama_cache, encoding="utf-8"))
    js = get_json(WIKI_API, {"action": "query", "format": "json", "formatversion": 2,
                             "prop": "extracts|revisions|info", "explaintext": 1,
                             "rvprop": "ids|timestamp", "inprop": "url",
                             "titles": judul, "redirects": 1, "maxlag": 5})
    time.sleep(JEDA)
    if not js:
        return None
    page = js["query"]["pages"][0]
    if page.get("missing") or "revisions" not in page:
        hasil = {"missing": True}
    else:
        hasil = {"judul": page["title"], "teks": page.get("extract", ""),
                 "revid": page["revisions"][0]["revid"], "rev_waktu": page["revisions"][0]["timestamp"],
                 "url": page.get("fullurl", "")}
    json.dump(hasil, open(nama_cache, "w", encoding="utf-8"), ensure_ascii=False)
    return hasil

print("Uji:", (ambil_artikel("Joko Widodo") or {}).get("judul"))   # harus tampil "Joko Widodo"

fakta = pd.read_csv(f"{OUT}/fakta_jabatan.csv").fillna("")
target = ([("tokoh", j) for j in sorted(set(fakta.judul_artikel) - {""})] +
          [("jabatan", j) for j in sorted(set(fakta.judul_artikel_jabatan) - {""})])

korpus, gagal = [], []
for jenis, j in tqdm(target, desc="Wikipedia"):
    a = ambil_artikel(j)
    if not a:
        gagal.append(j); continue
    if a.get("missing") or len(a["teks"]) < 300:
        continue
    korpus.append({"doc_id": f"{'TKH' if jenis == 'tokoh' else 'JAB'}-{len(korpus):05d}",
                   "jenis": jenis, "judul_dicari": j, **a})

with open(f"{OUT}/korpus.jsonl", "w", encoding="utf-8") as f:
    for d in korpus:
        f.write(json.dumps(d, ensure_ascii=False) + "\n")
pd.DataFrame([{"doc_id": d["doc_id"], "judul": d["judul"], "url": d["url"], "revid": d["revid"],
               "rev_waktu": d["rev_waktu"], "lisensi": "CC BY-SA 4.0 (Wikipedia bahasa Indonesia)",
               "sha256": hashlib.sha256(d["teks"].encode()).hexdigest()} for d in korpus]
             ).to_csv(f"{OUT}/source_register.csv", index=False)
print(f"Korpus: {len(korpus)} dokumen ({'OK' if len(korpus) >= 300 else 'KURANG dari 300'}) | gagal: {len(gagal)}")
if gagal:
    print("Contoh gagal:", gagal[:5], "-> jalankan ulang sel ini; yang sudah berhasil tersimpan di cache")


# %% [4b] Tambah artikel pendukung: pilkada, kabinet, kementerian (supaya korpus >= 300)
fakta = pd.read_csv(f"{OUT}/fakta_jabatan.csv").fillna("")
korpus = [json.loads(l) for l in open(f"{OUT}/korpus.jsonl", encoding="utf-8")]
sudah = {d["judul"] for d in korpus} | {d["judul_dicari"] for d in korpus}

kandidat = []
provinsi = sorted({j.replace("Gubernur ", "") for j in fakta.jabatanLabel
                   if j.startswith("Gubernur ") and "Bank Indonesia" not in j})
for p in provinsi:
    for th in [2013, 2015, 2017, 2018, 2020, 2024]:
        kandidat.append(("pilkada", f"Pemilihan umum Gubernur {p} {th}"))
for k in ["Kabinet Kerja", "Kabinet Indonesia Maju", "Kabinet Merah Putih",
          "Kabinet Indonesia Bersatu II", "Perombakan Kabinet Kerja",
          "Perombakan Kabinet Indonesia Maju", "Perombakan Kabinet Merah Putih"]:
    kandidat.append(("kabinet", k))
for j in sorted({j for j in fakta.jabatanLabel if j.startswith("Menteri ")}):
    inti = re.sub(r"\s+(Republik Indonesia|Indonesia)$", "", j.replace("Menteri ", "", 1))
    for v in [f"Kementerian {inti} Republik Indonesia", f"Kementerian {inti} Indonesia", f"Kementerian {inti}"]:
        kandidat.append(("kementerian", v))

tambah = []
for jenis, judul in tqdm(kandidat, desc="Artikel pendukung"):
    if judul in sudah:
        continue
    a = ambil_artikel(judul)
    if not a or a.get("missing") or len(a["teks"]) < 300 or a["judul"] in sudah:
        continue
    sudah.add(a["judul"])
    tambah.append({"doc_id": f"{jenis[:3].upper()}-{len(korpus) + len(tambah):05d}",
                   "jenis": jenis, "judul_dicari": judul, **a})

korpus += tambah
with open(f"{OUT}/korpus.jsonl", "w", encoding="utf-8") as f:
    for d in korpus:
        f.write(json.dumps(d, ensure_ascii=False) + "\n")
pd.DataFrame([{"doc_id": d["doc_id"], "jenis": d["jenis"], "judul": d["judul"], "url": d["url"],
               "revid": d["revid"], "rev_waktu": d["rev_waktu"],
               "lisensi": "CC BY-SA 4.0 (Wikipedia bahasa Indonesia)",
               "sha256": hashlib.sha256(d["teks"].encode()).hexdigest()} for d in korpus]
             ).to_csv(f"{OUT}/source_register.csv", index=False)
print(pd.Series([d["jenis"] for d in korpus]).value_counts())
print(f"Korpus: {len(korpus)} dokumen -> {'OK' if len(korpus) >= 300 else 'masih kurang: ubah TAHUN_MULAI ke 2009-01-01 lalu ulang sel 1,3,4,4b'}")


# %% [5] Buat klaim berlabel
random.seed(SEED)
fakta = pd.read_csv(f"{OUT}/fakta_jabatan.csv").fillna("")
fakta["mulai"] = pd.to_datetime(fakta.mulai).dt.date
fakta["selesai"] = pd.to_datetime(fakta.selesai.replace("", None)).dt.date
korpus = [json.loads(l) for l in open(f"{OUT}/korpus.jsonl", encoding="utf-8")]
doc_by_judul = {}
for d in korpus:
    doc_by_judul[d["judul_dicari"]] = d["doc_id"]
    doc_by_judul[d["judul"]] = d["doc_id"]

BULAN = ["Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli",
         "Agustus", "September", "Oktober", "November", "Desember"]
fmt = lambda d: f"{d.day} {BULAN[d.month - 1]} {d.year}"
TEMPLATE = ["{orang} adalah {jabatan}.",
            "{jabatan} saat ini dijabat oleh {orang}.",
            "Yang menjabat sebagai {jabatan} sekarang adalah {orang}."]


def akhir(x):
    return x if pd.notna(x) else HARI_INI


def tgl_acak(a, b):
    b = min(b, HARI_INI)
    return a if b <= a else a + timedelta(days=random.randint(0, (b - a).days))


def bukti(r):
    return [d for d in (doc_by_judul.get(r.judul_artikel), doc_by_judul.get(r.judul_artikel_jabatan)) if d]


def benar_pada(jabatan_qid, orang, t):
    f = fakta[(fakta.qid_jabatan == jabatan_qid) & (fakta.orangLabel == orang)]
    return any(x.mulai <= t <= akhir(x.selesai) for _, x in f.iterrows())


# Split per jabatan (tidak ada jabatan yang sama di train & test)
jab_unik = sorted(fakta.qid_jabatan.unique())
random.shuffle(jab_unik)
n = len(jab_unik)
SPLIT = {q: ("test" if i < 0.30 * n else "dev" if i < 0.40 * n else "train") for i, q in enumerate(jab_unik)}

# Tokoh yang dokumennya disembunyikan dari korpus retrieval -> NOT_ENOUGH_EVIDENCE
semua_tokoh = sorted(set(fakta.qid_orang))
SEMBUNYI = set(random.sample(semua_tokoh, k=max(1, int(0.15 * len(semua_tokoh)))))

klaim = []
for _, r in fakta.iterrows():
    tpl = random.choice(TEMPLATE)
    base = {"jabatan": r.jabatanLabel, "qid_jabatan": r.qid_jabatan, "split": SPLIT[r.qid_jabatan],
            "orang_benar": r.orangLabel, "mulai": r.mulai, "selesai": r.selesai if pd.notna(r.selesai) else ""}
    teks = lambda o: tpl.format(orang=o, jabatan=r.jabatanLabel)

    if r.qid_orang in SEMBUNYI:
        klaim.append({**base, "klaim": teks(r.orangLabel), "orang_diklaim": r.orangLabel,
                      "as_of": tgl_acak(r.mulai, akhir(r.selesai)), "label": "NOT_ENOUGH_EVIDENCE",
                      "tipe": "bukti_tidak_ada", "bukti": []})
        continue

    ev = bukti(r)
    klaim.append({**base, "klaim": teks(r.orangLabel), "orang_diklaim": r.orangLabel,
                  "as_of": tgl_acak(r.mulai, akhir(r.selesai)), "label": "SUPPORTED",
                  "tipe": "benar", "bukti": ev})

    if pd.notna(r.selesai) and r.selesai + timedelta(days=60) < HARI_INI:
        klaim.append({**base, "klaim": teks(r.orangLabel), "orang_diklaim": r.orangLabel,
                      "as_of": tgl_acak(r.selesai + timedelta(days=60), HARI_INI), "label": "REFUTED",
                      "tipe": "sudah_tidak_menjabat", "bukti": ev})

    lain = fakta[(fakta.qid_jabatan != r.qid_jabatan) & (fakta.orangLabel != r.orangLabel)
                 & ~fakta.qid_orang.isin(SEMBUNYI)]
    if len(lain):
        o = lain.sample(1, random_state=random.randint(0, 10**6)).iloc[0]
        ev2 = ev + [d for d in bukti(o) if d not in ev]
        klaim.append({**base, "klaim": teks(o.orangLabel), "orang_diklaim": o.orangLabel,
                      "as_of": tgl_acak(r.mulai, akhir(r.selesai)), "label": "REFUTED",
                      "tipe": "orang_tertukar", "bukti": ev2})

klaim = pd.DataFrame(klaim)
# Buang REFUTED yang ternyata benar (orang yang sama punya 2 periode / rangkap jabatan)
salah_label = klaim.apply(lambda k: k.label == "REFUTED" and benar_pada(k.qid_jabatan, k.orang_diklaim, k.as_of), axis=1)
klaim = klaim[~salah_label]
klaim["as_of_teks"] = klaim.as_of.map(fmt)
klaim = klaim.sample(frac=1, random_state=SEED).reset_index(drop=True)
klaim.insert(0, "claim_id", [f"C-{i:05d}" for i in range(len(klaim))])
klaim["bukti"] = klaim.bukti.map(json.dumps)
klaim.to_csv(f"{OUT}/klaim.csv", index=False)

# Korpus untuk sistem: tanpa artikel tokoh yang disembunyikan
judul_sembunyi = set(fakta[fakta.qid_orang.isin(SEMBUNYI)].judul_artikel)
korpus_retrieval = [d for d in korpus if not (d["jenis"] == "tokoh" and d["judul_dicari"] in judul_sembunyi)]
with open(f"{OUT}/korpus_retrieval.jsonl", "w", encoding="utf-8") as f:
    for d in korpus_retrieval:
        f.write(json.dumps(d, ensure_ascii=False) + "\n")

print(klaim.groupby(["split", "label"]).size().unstack(fill_value=0))
print("Korpus retrieval:", len(korpus_retrieval), "dokumen")
print(klaim[["klaim", "as_of_teks", "label", "tipe"]].head(8).to_string())


# %% [6] Sampel test seimbang untuk anotasi blind (2 orang)
N_PER_LABEL = 50
test = klaim[klaim.split == "test"]
sampel = pd.concat([g.sample(min(len(g), N_PER_LABEL), random_state=SEED)
                    for _, g in test.groupby("label")]).sample(frac=1, random_state=SEED)
lembar = sampel[["claim_id", "klaim", "as_of_teks"]].copy()
for a in ["A", "B"]:
    lembar[f"label_{a}"] = ""        # SUPPORTED / REFUTED / NOT_ENOUGH_EVIDENCE
    lembar[f"bukti_{a}"] = ""        # doc_id atau URL yang dipakai
lembar.to_csv(f"{OUT}/anotasi_test.csv", index=False)          # kunci jawaban TIDAK ikut
sampel.to_csv(f"{OUT}/test_gold_otomatis.csv", index=False)     # simpan terpisah, jangan dibuka annotator
print(sampel.label.value_counts())


# %% [6b] Manifest split: SHA-256 per split + cek duplikat / near-duplicate
def sha_df(df):
    return hashlib.sha256(df.to_csv(index=False).encode()).hexdigest()

def norm(t):
    return re.sub(r"[^a-z0-9 ]", "", t.lower())

klaim = pd.read_csv(f"{OUT}/klaim.csv")
duplikat_persis = int(klaim.duplicated(["klaim", "as_of"]).sum())

# near-duplicate: klaim test yang isinya sama dengan klaim train
# (teks sama setelah dinormalisasi, ATAU pasangan orang+jabatan yang sama).
# Kemiripan template ("X adalah Y") wajar dan bukan kebocoran, jadi tidak dihitung.
test = klaim[klaim.split == "test"]
train = klaim[klaim.split == "train"]
teks_train = set(train.klaim.map(norm))
pasangan_train = set(zip(train.orang_diklaim.map(norm), train.jabatan.map(norm)))
near_dup = [r.claim_id for r in test.itertuples()
            if norm(r.klaim) in teks_train or (norm(r.orang_diklaim), norm(r.jabatan)) in pasangan_train]

manifest = {
    "dibuat": str(HARI_INI), "seed": SEED, "tahun_mulai": TAHUN_MULAI,
    "split": {s: {"n": int((klaim.split == s).sum()), "sha256": sha_df(klaim[klaim.split == s])}
              for s in ["train", "dev", "test"]},
    "korpus_retrieval_sha256": hashlib.sha256(open(f"{OUT}/korpus_retrieval.jsonl", "rb").read()).hexdigest(),
    "anotasi_test_sha256": hashlib.sha256(open(f"{OUT}/anotasi_test.csv", "rb").read()).hexdigest(),
    "duplikat_persis": duplikat_persis,
    "near_duplicate_test_vs_train": len(near_dup),
    "catatan": "Split per jabatan; test dikunci setelah manifest ini dibuat.",
}
json.dump(manifest, open(f"{OUT}/manifest_split.json", "w"), indent=2, ensure_ascii=False)
print(json.dumps(manifest, indent=2, ensure_ascii=False))


# %% [7] Simpan ke Google Drive
# from google.colab import drive; drive.mount("/content/drive")
# !cp -r jabatan /content/drive/MyDrive/
```
