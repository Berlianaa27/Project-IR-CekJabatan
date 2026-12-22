# UI Demo CekJabat

> **UI utama untuk demo dan presentasi: [`nextjs/`](nextjs/README.md)** (Next.js 16). UI ini tersambung ke
> `src/api.py` (sistem asli B0–B6 di mesin ber-GPU) atau `src/api_putar_ulang.py` (jawaban run tersimpan, tanpa GPU).
> Cara menjalankan dan menyambungkannya ada di `nextjs/README.md`.
>
> Folder `backend/` + `frontend/` adalah **UI cadangan** (FastAPI + HTML). UI ini juga tersambung ke sistem asli
> lewat `backend/sambungan.py`, dan dipakai kalau Next.js tidak bisa dijalankan. `gradio/` adalah cadangan
> paling sederhana. Bagian di bawah ini menjelaskan UI cadangan tersebut.

Folder ini berisi semua bagian **tampilan demo** CekJabat: halaman web untuk mengecek klaim
"X menjabat Y pada tanggal T", beserta API-nya.

## Struktur folder

```
ui/
├── README.md          ← file ini
├── nextjs/            ← UI UTAMA (Next.js), lihat nextjs/README.md
├── backend/           ← UI cadangan, "dapur": menerima permintaan dan memanggil sistem
│   ├── api.py         ← server FastAPI: alamat /api/... + menyajikan halaman web
│   ├── sistem.py      ← colokan sistem B0–B6 + fallback BM25 + log
│   └── sambungan.py   ← penghubung ke sistem asli di src/ (B0–B6)
├── frontend/          ← UI cadangan, "etalase": yang dilihat pengguna di browser
│   ├── index.html     ← struktur halaman (sidebar, form, kartu hasil)
│   ├── gaya.css       ← gaya "liquid glass" ala iOS (kartu kaca, latar gradasi)
│   └── app.js         ← logika: kirim klaim ke API, tampilkan hasil
└── gradio/
    └── app.py         ← versi cadangan memakai Gradio (memakai sistem.py yang sama)
```

## Cara menjalankan UI cadangan

Dari folder `IR/`:

```bash
source .venv/bin/activate
uvicorn api:app --app-dir ui/backend
```

Buka **http://127.0.0.1:8000** di browser. Hentikan dengan `Ctrl + C`.

**Sistem asli B0–B6.** Semua tombol menjalankan model sungguhan dari `src/` lewat `backend/sambungan.py`:
B0–B3 memakai prompt, parameter, dan seed yang sama dengan run 1 evaluasi (B3 = hybrid + reranker tanpa saringan
B3v2); B4 = self-corrective tanpa LoRA, B5 = B4 + LoRA v3, B6 = agen + tools dengan mitigasi red-team.
Kalau satu sistem error atau terlalu lama, jawabannya otomatis pindah ke fallback.
Syaratnya: GPU (VRAM ±8 GB untuk B4 + B5/B6 sekaligus), serta adapter `checkpoints/b5_lora_v3/` dan index
`index/idx-3d52945a48/` dari GitHub Release `model-v3` (cara ekstrak di `docs/api.md`). Saat server menyala, model
dimuat ±1 menit. Satu klaim butuh 20–100 detik, dan permintaan antre karena GPU hanya satu. Di laptop tanpa GPU,
jalankan dengan `CEKJABAT_SISTEM_ASLI=0` supaya semua tombol memakai fallback. Jangan pakai `--reload` saat model
dimuat, karena setiap perubahan file akan memuat ulang model.

Halaman bisa dibuka di root (`http://127.0.0.1:8000/`) atau lewat proxy, misalnya code-server `/proxy/8000/`,
karena semua alamat aset dan API di frontend relatif.

- Dokumentasi dan uji coba API: **http://127.0.0.1:8000/docs**
- Versi cadangan Gradio: `python ui/gradio/app.py`, lalu buka http://127.0.0.1:7860

## Cara kerjanya

```
 Pengguna di browser
        │  1. isi klaim + tanggal + pilih sistem, klik "Periksa"
        ▼
 frontend/app.js ── 2. fetch POST /api/periksa ──►  backend/api.py
                                                        │ 3. periksa_klaim(klaim, as_of, sistem)
                                                        ▼
                                                  backend/sistem.py
                                                   ├─ sistem B0–B6 tersambung? → jalankan
                                                   └─ belum / error / >120 detik → FALLBACK
                                                        │ 4. catat ke runs/demo/log_<tanggal>.jsonl
        ┌───────────────── 5. jawaban JSON ◄────────────┘
        ▼
 frontend/app.js ── 6. tampilkan vonis, bukti, kutipan, link revisi Wikipedia
```

## Syarat demo (tutorial Tahap 6) dan di mana dipenuhi

| Syarat | Di mana |
|---|---|
| **UI**: input klaim + tanggal; output vonis, kutipan, link revisi Wikipedia | `frontend/` |
| **Pilihan konfigurasi** supaya B0 vs B6 bisa dibandingkan | tombol B0–B6 dan halaman *Bandingkan sistem* |
| **API** | `backend/api.py`: `GET /api/info`, `POST /api/periksa`, `POST /api/bandingkan` |
| **Fallback**: bukti kosong atau sistem gagal → abstain | `backend/sistem.py`, fungsi `fallback()` |
| **Log dan trace** setiap permintaan | `runs/demo/log_<tanggal>.jsonl` + panel *Jejak proses* di halaman |

## Halaman

1. **Cek klaim**: form, kartu vonis berwarna (hijau SUPPORTED, merah REFUTED, abu-abu NEE),
   cincin *confidence*, ubin statistik, klaim diurai, dan daftar bukti (mendukung / membantah / terkait).
2. **Bandingkan sistem**: satu klaim, dua sistem, berdampingan.
3. **Riwayat**: 20 pemeriksaan terakhir, disimpan di browser.
4. **Tentang**: arti label, sumber data, fallback, log.

## Format jawaban (sama untuk semua sistem)

```json
{"verdict": "REFUTED", "as_of": "2025-05-26",
 "klaim_terurai": {"orang": "...", "jabatan": "...", "waktu": "2025-05-26"},
 "evidence_for": [], "evidence_against": [{"doc_id": "TKH-00057", "kutipan": "..."}],
 "alasan": "...", "confidence": 0.86}
```

## Menyambungkan sistem B0–B6

Di `backend/sistem.py`, isi kamus `SISTEM` dengan fungsi yang menerima `(klaim, as_of)`
dan mengembalikan JSON berformat di atas:

```python
from sistem_b3 import jalankan as jalankan_b3
SISTEM["B3"] = jalankan_b3
```

Tombol sistem yang sudah tersambung diberi titik hijau. Yang belum tersambung memakai fallback.

## Aturan

- UI hanya membaca `data/korpus_retrieval.jsonl` (tidak membaca gold, klaim berlabel, atau qrels).
- Contoh klaim di halaman diambil dari split **train**, bukan test.
- Folder `runs/demo/` tidak di-commit karena berisi ketikan pengguna.
