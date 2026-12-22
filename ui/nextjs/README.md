# UI CekJabat (Next.js)

Tampilan demo CekJabat: cek klaim "X menjabat Y" pada tanggal tertentu, dengan vonis, bukti, tautan revisi
Wikipedia, timeline masa jabatan, dan langkah agen B6. Dibuat dengan Next.js 16 (App Router) + TypeScript,
tanpa library UI tambahan (gaya "kaca" ditulis sendiri di `app/globals.css`).

## Cara menjalankan

Butuh Node.js ≥ 20 dan Python `.venv` proyek.

**1. Jalankan backend Python** (dari folder `IR/`), pilih salah satu:

```bash
# a. Sistem langsung (mesin ber-GPU, adapter LoRA ada di checkpoints/)
.venv/bin/uvicorn api:app --app-dir src --port 8000

# b. Putar ulang (laptop tanpa GPU): jawaban diambil dari runs/*.jsonl yang tersimpan
.venv/bin/python src/api_putar_ulang.py
```

**2. Jalankan UI** (dari folder `ui/nextjs/`):

```bash
npm install            # sekali saja
cp .env.local.example .env.local   # opsional, kalau alamat backend bukan 127.0.0.1:8000
npm run dev            # mode pengembangan, buka http://localhost:3000
# atau: npm run build && npm start   (mode produksi, lebih cepat)
```

**Dibuka lewat sub-path** (mis. proxy code-server `/absproxy/3000/`): isi `NEXT_PUBLIC_BASE_PATH` saat build dan start,
karena Next.js menanam awalan alamat saat build:

```bash
NEXT_PUBLIC_BASE_PATH=/absproxy/3000 npx next build
NEXT_PUBLIC_BASE_PATH=/absproxy/3000 npx next start -p 3000   # buka https://<code-server>/absproxy/3000/
```

Kalau backend belum jalan, UI tetap bisa dibuka: status di kanan atas merah dan setiap klaim dijawab fallback.

## Cara kerja

```
Browser ──fetch──► Next.js route handler (app/api/*) ──► backend Python (port 8000)
                    │  • meneruskan permintaan, batas tunggu 180 detik
                    │  • backend mati / galat / terlalu lama → FALLBACK: NOT_ENOUGH_EVIDENCE
                    └─ • mencatat setiap permintaan ke runs/demo/log_<tanggal>.jsonl
```

Browser tidak pernah memanggil backend Python secara langsung, jadi alamat backend tidak terlihat dan CORS
tidak perlu diatur. Kontrak API: `docs/api.md`.

Tiga sumber jawaban (lencana di kartu vonis):

| Lencana | Artinya |
|---|---|
| sistem langsung | `src/api.py` menjalankan model; kalau B6 gagal, backend mencoba B5 lalu B4 (pita oranye) |
| putar ulang | `src/api_putar_ulang.py` mengambil jawaban dari run eksperimen (`runs/`). Hanya klaim dev, test, dan manual yang punya jawaban; klaim lain dijawab abstain |
| fallback | backend tidak bisa dipakai; UI menjawab NOT_ENOUGH_EVIDENCE dan menuliskan sebabnya |

## Halaman

| Alamat | Isi |
|---|---|
| `/` | Cek klaim: form, kartu vonis + cincin confidence, ubin angka, klaim diurai + alasan, bukti mendukung/membantah dengan tautan revisi, timeline masa jabatan (garis tegak = as_of), langkah agen, jejak JSON + id log |
| `/bandingkan` | Satu klaim, dua sistem (A lalu B, bergantian karena satu GPU): kesepakatan, adu metrik, irisan bukti |
| `/riwayat` | 20 pemeriksaan terakhir (disimpan di browser) |
| `/tentang` | Arti label, sumber, mode jawaban, batasan, log |

## Struktur

```
ui/nextjs/
├── app/
│   ├── layout.tsx            kerangka HTML + skrip tema/sidebar sebelum halaman digambar
│   ├── globals.css           semua gaya (kaca, animasi, timeline, mode gelap)
│   ├── page.tsx              /            → components/HalamanCek.tsx
│   ├── bandingkan/page.tsx   /bandingkan  → components/HalamanBandingkan.tsx
│   ├── riwayat/page.tsx      /riwayat     → components/HalamanRiwayat.tsx
│   ├── tentang/page.tsx      /tentang (statis)
│   └── api/                  route handler: periksa (POST), kesehatan (GET), contoh (GET)
├── components/
│   ├── Shell.tsx             sidebar, topbar (status backend, jam, saklar tema), footer
│   ├── Penyedia.tsx          data bersama: status backend, contoh, riwayat, isian form
│   ├── Hasil.tsx             kartu vonis, bukti, timeline, langkah agen, jejak
│   └── EfekInteraktif.tsx    kilau kursor, riak klik, gelombang tombol
└── lib/
    ├── jenis.ts              tipe data respons API
    ├── format.ts             tanggal Indonesia, label, persen
    ├── klien.ts              hook browser (tema, sidebar, hitung naik)
    ├── periksa.ts            fetch /api/periksa dari browser
    └── server/backend.ts     panggilan ke backend Python, fallback, log (hanya di server)
```

## Aturan

- UI tidak membaca data apa pun dari `data/`; semua jawaban datang dari backend.
- Server putar ulang hanya membaca kolom `claim_id`, `klaim`, `as_of`, `split` dari `data/klaim.csv`
  (tanpa label) untuk mencocokkan klaim dengan run yang tersimpan.
- `runs/demo/` tidak di-commit karena berisi ketikan pengguna.
