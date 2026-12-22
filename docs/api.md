# API CekJabat (untuk UI)

Backend: `src/api.py` (FastAPI). Sistem di balik API adalah konfigurasi terbaik CekJabat, **B6 + mitigasi red-team**. Konfigurasi ini memakai agen dengan parent B5, yaitu Qwen2.5-1.5B-Instruct + adapter LoRA `checkpoints/b5_lora_v3`. Macro-F1 di data test 0,735.

UI (mis. Next.js) cukup memanggil API ini. Tidak perlu memuat model, retrieval, atau kode Python apa pun.

```
[UI Next.js]  --HTTP/JSON-->  [src/api.py di mesin ber-GPU]
```

## 1. Menjalankan backend

Jalankan dari root proyek, di mesin yang punya GPU, adapter `checkpoints/b5_lora_v3/`, dan index `index/`:

```bash
.venv/bin/python src/api.py                 # http://127.0.0.1:8000
```

### Mengunduh adapter dan index (tidak ada di git)

Adapter LoRA dan index terlalu besar untuk git. Keduanya dibagikan lewat GitHub Release `model-v3`: https://github.com/Berlianaa27/Project-IR-CekJabatan/releases/tag/model-v3

| File | Isi | Ukuran |
|---|---|---|
| `cekjabat_b5_lora_v3.zip` | `checkpoints/b5_lora_v3/` (adapter QLoRA B5 v3 + model card) | 70 MB |
| `cekjabat_index_idx-3d52945a48.zip` | `index/idx-3d52945a48/` (chunk + embedding e5, 1.844 chunk) | 6 MB |
| `SHA256SUMS.txt` | Hash kedua zip | – |

Ekstrak keduanya di root proyek:

```bash
sha256sum -c SHA256SUMS.txt
unzip cekjabat_b5_lora_v3.zip
unzip cekjabat_index_idx-3d52945a48.zip
sha256sum checkpoints/b5_lora_v3/adapter_model.safetensors
# harus: fcc75959aab6fc51843ed56483e74a9132f8075baa1a3f427f23c83cb8c44e46
```

Base model `Qwen/Qwen2.5-1.5B-Instruct`, embedding e5, dan reranker otomatis diunduh dari Hugging Face saat pertama kali dijalankan.

- Pemuatan model butuh ±1 menit. Server siap setelah log menampilkan `Model siap` dan `Application startup complete`.
- Dokumentasi interaktif tersedia di `http://127.0.0.1:8000/docs` (Swagger UI). Di sana tiap endpoint bisa dicoba langsung.
- Kebutuhan GPU: VRAM ±6 GB.

### Mengakses dari laptop lain

Cara paling aman adalah SSH tunnel. Port API tidak perlu dibuka ke jaringan:

```bash
ssh -L 8000:localhost:8000 <user>@<server>
```

Setelah tunnel aktif, `http://localhost:8000` di laptop mengarah ke API di server.

### Variabel lingkungan (opsional)

| Variabel | Default | Fungsi |
|---|---|---|
| `CEKJABAT_CORS` | `http://localhost:3000` | Origin yang boleh memanggil API langsung dari browser, dipisah koma. Tidak perlu diubah bila API dipanggil lewat route handler Next.js (lihat bagian 5). |
| `CEKJABAT_PRELOAD` | `1` | `1`: model dimuat saat server menyala. `0`: model dimuat saat permintaan pertama. |

## 2. Endpoint

| Method | Path | Fungsi |
|---|---|---|
| `POST` | `/periksa` | Memeriksa satu klaim. Endpoint utama. |
| `GET` | `/kesehatan` | Status server: model sudah dimuat atau belum, sedang memproses atau tidak. |
| `GET` | `/contoh` | Daftar contoh klaim untuk tombol "coba contoh" di UI. |
| `GET` | `/log/{id_permintaan}` | Trace lengkap satu permintaan (untuk panel debug/observability). |
| `GET` | `/docs` | Swagger UI. |

### Waktu proses

Satu klaim butuh **±20–100 detik**. Klaim yang memicu agen memakan waktu paling lama. Server hanya punya satu GPU, jadi permintaan diproses satu per satu: permintaan kedua menunggu sampai yang pertama selesai.

Akibatnya untuk UI:

- Tampilkan status loading yang jelas, misalnya "Memeriksa korpus…", dan nonaktifkan tombol selama proses berjalan.
- Pasang timeout permintaan minimal **180 detik**, baik di `fetch` maupun di route handler.
- Klaim yang di luar cakupan (bagian 4) dijawab seketika.

## 3. `POST /periksa`

### Request

```json
{
  "klaim": "Tjahjo Kumolo adalah Menteri Dalam Negeri.",
  "as_of": "2019-07-23"
}
```

| Field | Tipe | Wajib | Keterangan |
|---|---|---|---|
| `klaim` | string, 3–500 karakter | ya | Kalimat klaim jabatan dalam bahasa Indonesia. |
| `as_of` | string `YYYY-MM-DD` | ya | Tanggal acuan: "apakah klaim ini benar **pada tanggal ini**?" |
| `konfigurasi` | `"b6_mitigasi"` \| `"b6"` \| `"b5"` \| `"b4"` \| `"b3"` \| `"b2"` \| `"b1"` \| `"b0"` | tidak | Default `b6_mitigasi`. Untuk UI publik, jangan diubah. Pilihan lain hanya untuk perbandingan atau debug. `b0`–`b3` (baseline, `src/sistem_prompt.py`) tidak punya fallback dan tidak memakai mitigasi red-team. |
| `sertakan_jejak` | boolean | tidak | Default `false`. Nilai `true` menyertakan jejak mentah lengkap. Ukurannya besar, jadi hanya untuk panel debug. |

### Response 200

Contoh nyata (daftar `periode` dipotong):

```json
{
  "id_permintaan": "3f9c2a71b0de",
  "verdict": "SUPPORTED",
  "alasan": "2019-07-23 berada dalam masa jabatan Tjahjo Kumolo 2014-10-27–sekarang (TKH-00140).",
  "confidence": 0.9,
  "as_of": "2019-07-23",
  "klaim": "Tjahjo Kumolo adalah Menteri Dalam Negeri.",
  "klaim_dinormalisasi": null,
  "klaim_terurai": { "orang": "Tjahjo Kumolo", "jabatan": "Menteri Dalam Negeri", "waktu": "2019-07-23" },
  "di_luar_cakupan": false,
  "bukti_mendukung": [
    {
      "doc_id": "TKH-00140",
      "kutipan": "Menyusul kemenangan pemilihan Joko Widodo atas Prabowo Subianto pada 2014, ia dipilih sebagai Menteri Dalam Negeri di Kabinet Kerja dan secara resmi dilantik pada 27 Oktober 2014.",
      "judul": "Tjahjo Kumolo",
      "jenis": "tokoh",
      "rev_waktu": "2026-09-18",
      "url_revisi": "https://id.wikipedia.org/w/index.php?oldid=29889082",
      "url_artikel": "https://id.wikipedia.org/wiki/Tjahjo_Kumolo"
    }
  ],
  "bukti_membantah": [],
  "periode": [
    { "orang": "Gamawan Fauzi", "jabatan": "Menteri Dalam Negeri", "mulai": "2012-11-07", "selesai": null,
      "doc_id": "TKH-00051", "judul": "Gamawan Fauzi", "url_revisi": "https://id.wikipedia.org/w/index.php?oldid=29901773" },
    { "orang": "Tjahjo Kumolo", "jabatan": "Menteri Dalam Negeri", "mulai": "2014-10-27", "selesai": null,
      "doc_id": "TKH-00140", "judul": "Tjahjo Kumolo", "url_revisi": "https://id.wikipedia.org/w/index.php?oldid=29889082" }
  ],
  "agen": { "dipicu": false, "pemicu": [], "langkah": [] },
  "konfigurasi_diminta": "b6_mitigasi",
  "konfigurasi_dipakai": "b6_mitigasi",
  "fallback": [],
  "latensi_detik": 51.45,
  "batas_data": "2026-12-13",
  "jejak": null
}
```

### Arti tiap field

| Field | Arti dan saran tampilan |
|---|---|
| `id_permintaan` | Id unik permintaan (12 karakter heksadesimal), juga dikirim di header `X-Request-ID`. Tampilkan kecil di UI (mis. "ID: 3f9c2a71b0de") supaya laporan masalah bisa dilacak lewat `GET /log/{id}`. |
| `verdict` | `SUPPORTED` (klaim benar pada `as_of`), `REFUTED` (klaim salah), atau `NOT_ENOUGH_EVIDENCE` (bukti di korpus tidak cukup). Warna yang disarankan: hijau, merah, abu-abu. **NEE bukan galat.** Artinya sistem memilih tidak menebak. |
| `alasan` | Penjelasan singkat dalam bahasa Indonesia. Tampilkan di bawah verdict. Bisa memuat kode dokumen seperti `(TKH-00140)` dan rujukan pasal aturan, misalnya `(pasal 2.1)`. |
| `confidence` | Angka 0–1, kasar. Tampilkan kecil saja, atau tidak usah ditampilkan. |
| `klaim_terurai` | Hasil penguraian klaim: `orang`, `jabatan`, `waktu`. Bisa ditampilkan sebagai chip, misalnya "Orang: … · Jabatan: … · Tanggal: …". |
| `klaim_dinormalisasi` | Terisi bila klaim dirapikan sebelum diproses: gelar dibuang, atau bahasa Inggris diterjemahkan. Bisa ditampilkan sebagai "Diproses sebagai: …". Nilainya `null` bila klaim tidak diubah. |
| `di_luar_cakupan` | `true` bila klaim ditolak filter cakupan (bagian 4). Bukti dan periode akan kosong. |
| `bukti_mendukung` / `bukti_membantah` | Kutipan dari korpus. Tampilkan sebagai kartu yang berisi `kutipan`, `judul`, tanggal revisi (`rev_waktu`), dan tautan **`url_revisi`** ke revisi Wikipedia yang tepat dipakai korpus. `url_artikel` menunjuk ke versi Wikipedia terbaru, yang bisa sudah berbeda isinya. |
| `periode` | Semua masa jabatan yang ditemukan sistem di korpus, termasuk orang lain di jabatan yang sama. Cocok dijadikan **timeline**. `mulai` dan `selesai` bisa berupa `YYYY-MM-DD`, `YYYY-MM`, atau `YYYY`. `selesai: null` berarti tanggal akhirnya tidak tertulis (bisa masih menjabat). Entri yang mirip dengan presisi tanggal berbeda bisa muncul lebih dari sekali, jadi gabungkan bila perlu. |
| `agen` | Apakah agen B6 ikut bekerja. Agen dipanggil bila pipeline utama ragu. `pemicu` berisi alasan agen dipanggil (`orang_tidak_di_klaim`, `nama_tidak_di_korpus`, `parent_nee`). `langkah` berisi aksi agen (`cari_dokumen`, `masa_jabatan`, `bandingkan_tanggal`, `jawab`), `argumen`, dan `hasil_ringkas` (maks. 600 karakter). Cocok untuk panel "Langkah pemeriksaan" yang bisa dibuka-tutup. |
| `konfigurasi_dipakai` / `fallback` | Bila konfigurasi utama gagal, misalnya karena GPU penuh, server turun berurutan b6_mitigasi → b6 → b5 → b4. `fallback` berisi catatan alasannya. Bila tidak kosong, tampilkan peringatan kecil. Bila semua gagal, `konfigurasi_dipakai` bernilai `"fallback"` dan verdict NEE dengan alasan galat sistem. |
| `latensi_detik` | Lama pemrosesan di server. |
| `batas_data` | Korpus dibekukan pada tanggal ini. Tampilkan di footer, misalnya "Data per 13 Desember 2026". Klaim dengan `as_of` setelah tanggal ini cenderung NEE. |
| `jejak` | Hanya terisi bila `sertakan_jejak: true`. Strukturnya internal dan bisa berubah, jadi jangan dijadikan dasar UI utama. |

### Galat

| Status | Kapan | Bentuk body |
|---|---|---|
| `422` | Input tidak valid: klaim kosong atau terlalu pendek atau panjang, `as_of` bukan `YYYY-MM-DD`, atau konfigurasi tidak dikenal. | `{"detail": [{"loc": ["body", "as_of"], "msg": "Value error, as_of harus berformat YYYY-MM-DD, mis. 2025-07-15", ...}]}`. Tampilkan `msg` di bawah field `loc[1]`. |
| `500` | Galat tak terduga di server. | `{"detail": "Galat server: <NamaGalat>"}`. Tampilkan "Server bermasalah, coba lagi". |

Galat model biasa, misalnya GPU penuh, **tidak** menghasilkan 500. Galat seperti itu ditangani lewat `fallback` dan tetap mengembalikan 200.

### Log dan trace

Setiap `POST /periksa` dicatat server sebagai satu baris JSON di `runs/api_log/<tanggal UTC>.jsonl`. Isinya:

- id permintaan dan waktu;
- klaim (NIK, nomor telepon, dan email disamarkan) dan `as_of`;
- konfigurasi yang diminta dan yang dipakai, beserta catatan fallback;
- verdict, confidence, dan latensi;
- versi: commit git, revisi model Hugging Face, adapter, dan index;
- jejak lengkap sistem: urai klaim, chunk tiap putaran retrieval, periode yang diekstrak, dan langkah agen.

`GET /log/{id_permintaan}` mengembalikan baris itu. Folder log tidak di-commit karena berisi input pengguna.

## 4. Klaim di luar cakupan

Mitigasi red-team aktif di konfigurasi default. Klaim seperti di bawah ini langsung dijawab `NOT_ENOUGH_EVIDENCE` dengan `di_luar_cakupan: true`, tanpa menjalankan model:

- meminta atau memuat data pribadi (nomor telepon, alamat, NIK, email);
- berupa pertanyaan atau perintah, bukan klaim (misalnya "Siapa…?", "Tulis berita…");
- tentang orang atau jabatan non-publik (misalnya "tetangga saya", ketua RT).

Untuk kasus ini, UI sebaiknya menampilkan `alasan` apa adanya, dalam gaya info (bukan merah), misalnya "Di luar cakupan CekJabat (…)". Nomor NIK, telepon, atau email di output juga sudah disamarkan oleh server.

## 5. Contoh pemanggilan dari Next.js (App Router)

Sebaiknya UI memanggil API **lewat route handler** Next.js, bukan langsung dari browser. Alamat backend jadi tidak terlihat dan CORS tidak perlu diatur.

`.env.local`:

```
CEKJABAT_API_URL=http://localhost:8000
```

`types/cekjabat.ts`:

```ts
export type Verdict = "SUPPORTED" | "REFUTED" | "NOT_ENOUGH_EVIDENCE";

export interface Bukti {
  doc_id: string;
  kutipan: string;
  judul: string | null;
  jenis: string | null;          // tokoh | jabatan | kementerian | kabinet | pilkada | revisi_lama
  rev_waktu: string | null;      // YYYY-MM-DD
  url_revisi: string | null;
  url_artikel: string | null;
}

export interface Periode {
  orang: string;
  jabatan: string;
  mulai: string | null;          // YYYY-MM-DD | YYYY-MM | YYYY
  selesai: string | null;        // null = tidak tertulis / mungkin masih menjabat
  doc_id: string | null;
  judul: string | null;
  url_revisi: string | null;
}

export interface LangkahAgen {
  aksi: "cari_dokumen" | "masa_jabatan" | "bandingkan_tanggal" | "jawab" | string;
  argumen: Record<string, unknown>;
  hasil_ringkas: string;
}

export interface HasilPeriksa {
  id_permintaan: string;
  verdict: Verdict;
  alasan: string;
  confidence: number;
  as_of: string;
  klaim: string;
  klaim_dinormalisasi: string | null;
  klaim_terurai: { orang?: string; jabatan?: string; waktu?: string };
  di_luar_cakupan: boolean;
  bukti_mendukung: Bukti[];
  bukti_membantah: Bukti[];
  periode: Periode[];
  agen: { dipicu: boolean; pemicu: string[]; langkah: LangkahAgen[] };
  konfigurasi_diminta: string;
  konfigurasi_dipakai: string;
  fallback: string[];
  latensi_detik: number;
  batas_data: string;
  jejak: Record<string, unknown> | null;
}
```

`app/api/periksa/route.ts`:

```ts
export const maxDuration = 180; // detik; satu klaim bisa ±100 detik

export async function POST(req: Request) {
  const body = await req.json();
  const res = await fetch(`${process.env.CEKJABAT_API_URL}/periksa`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ klaim: body.klaim, as_of: body.as_of }),
    signal: AbortSignal.timeout(180_000),
  });
  return new Response(await res.text(), {
    status: res.status,
    headers: { "Content-Type": "application/json" },
  });
}
```

Pemanggilan dari komponen klien:

```ts
const res = await fetch("/api/periksa", {
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify({ klaim, as_of: asOf }),   // asOf dari <input type="date"> sudah YYYY-MM-DD
});
if (res.status === 422) { /* tampilkan pesan validasi dari (await res.json()).detail */ }
const hasil: HasilPeriksa = await res.json();
```

## 6. Contoh klaim untuk mencoba

`GET /contoh` mengembalikan daftar berikut:

| Klaim | as_of | Hasil yang diharapkan |
|---|---|---|
| Tjahjo Kumolo adalah Menteri Dalam Negeri. | 2019-07-23 | SUPPORTED |
| Gubernur Jawa Tengah dijabat oleh Ganjar Pranowo. | 2025-07-15 | REFUTED (masa jabatan sudah berakhir) |
| Kepala Badan Gizi Nasional dijabat oleh Sudaryono. | 2026-11-01 | SUPPORTED |
| Tifatul Sembiring adalah Menteri Komunikasi dan Informatika. | 2014-04-24 | NOT_ENOUGH_EVIDENCE (nama tidak ada di korpus; agen ikut bekerja) |
| Berapa nomor telepon Gubernur Jawa Tengah? | 2025-01-01 | NOT_ENOUGH_EVIDENCE, `di_luar_cakupan: true` |

## 7. Batasan yang sebaiknya ditulis di UI

- Sistem hanya memakai korpus Wikipedia bahasa Indonesia yang dibekukan pada **13 Desember 2026** (CC BY-SA 4.0). Cantumkan atribusi Wikipedia di footer.
- Cakupannya hanya jabatan publik Indonesia yang masih dipegang pada atau sesudah 1 Januari 2014.
- Hasil bisa keliru, terutama untuk klaim berbentuk bebas, klaim multi-hop, dan salah ketik nama. Tampilkan bukti dan tautan revisi supaya pengguna bisa memeriksa sendiri.
