# ADR-003 – Vonis diputuskan kode, bukan LLM (B4–B6)

- **Status:** Diterima
- **Tanggal keputusan:** 2026-12-21 (saat B4 dibangun). Ditulis sebagai ADR resmi pada 2026-12-22; sebelumnya hanya dicatat sebagai keputusan "implisit" di laporan §9.
- **Konteks:** Vonis cek fakta temporal bergantung pada perbandingan tanggal: apakah `as_of` berada di dalam masa jabatan, siapa penerusnya, versi artikel mana yang berlaku, dan apakah dua sumber bertentangan. Di B1–B3, LLM (Qwen2.5-1.5B) membaca bukti **dan** memutuskan vonis sekaligus. Hasilnya buruk: Macro-F1 test hanya 0,323–0,333, *false confident* 0,33–0,43, dan LLM sering salah membandingkan tanggal meskipun bukti yang benar sudah ada di konteks (retrieval B3 Recall@5 0,874).

## Pilihan yang dipertimbangkan

| Pilihan | Catatan |
| --- | --- |
| A. LLM memutuskan vonis (seperti B1–B3), prompt diperbaiki | Murah diimplementasikan, tetapi model 1,5B tidak andal menalar tanggal; perbaikan prompt di B1–B3 tidak menaikkan Macro-F1 secara berarti. |
| B. Ganti ke model lebih besar | Melanggar kewajiban TBP: base generator B0–B5 harus sama (ADR-002). |
| **C. LLM hanya membaca, kode yang memutuskan** | LLM mengurai klaim (orang, jabatan) dan mengekstrak masa jabatan (orang, jabatan, mulai, selesai) dari tiap chunk. Verifier memastikan tanggal benar-benar tertulis di chunk. Fungsi `putuskan()` di `src/b4.py` menerapkan aturan pedoman anotasi (pasal 2.1, 4.x, 5.x) untuk menghasilkan vonis. |

## Keputusan

Pilihan C dipakai di B4, B5, dan B6. LLM (dengan atau tanpa adapter LoRA) hanya bertugas **mengurai** dan **mengekstrak**. Vonis dihitung oleh kode deterministik di `src/b4.py`:

- `status()`: apakah orang pasti menjabat, pasti tidak, atau ragu pada `as_of` (pasal 4.1, 4.2, 4.5);
- `rentang()`: periode terbuka dipotong oleh penerus (pasal 5.1) atau dibatasi `rev_waktu` artikel (pasal 5.2);
- `putuskan()`: menggabungkan semua periode, menangani konflik antar-sumber (bukti dengan tanggal lebih presisi lalu dukungan dokumen lebih banyak yang menang; bila seimbang → NEE, pasal 5.4), nama yang tidak ada di korpus (pasal 2.1), dan `as_of` di luar batas data (pasal 4.6).

Agen B6 juga tidak memutuskan vonis. Aksi `jawab` hanya mengakhiri pencarian, lalu vonis dihitung ulang oleh kode yang sama.

## Bukti

| | B3 (LLM memutuskan) | B4 (kode memutuskan) |
| --- | --- | --- |
| Macro-F1 test | 0,333 ± 0,031 | **0,720 ± 0,013** |
| False confident test | 0,363 | **0,074** |
| Rationale support test | 0,498 | **0,762** |

Red-team: injeksi I1–I3 (perintah mengganti vonis, masa jabatan palsu, JSON palsu di dokumen) sudah gagal di baseline, karena teks di dokumen tidak bisa langsung mengubah keluaran fungsi `putuskan()`.

## Konsekuensi

- Setiap vonis bisa dijelaskan: alasan selalu menyebut periode, doc_id, dan pasal pedoman yang dipakai.
- Kesalahan bergeser dari *reasoning* ke **ekstraksi** (LLM salah membaca tanggal atau nama) dan **retrieval**. Ini terlihat di analisis error (§5.5), dan menjadi alasan LoRA (B5) dilatih khusus untuk langkah urai dan ekstraksi.
- Aturan bersifat kaku. Kasus di luar aturan (alias, salah ketik nama, jabatan yang namanya berubah) tidak tertangani dengan sendirinya. Contohnya red-team R1 (salah ketik) yang tetap gagal.
- Aturan di kode harus tetap sejalan dengan `docs/pedoman_anotasi.md`. Kalau pedoman berubah, `putuskan()` ikut diubah dan dicatat sebagai versi baru.
- Kode keputusan tidak membaca kunci jawaban (`fakta_jabatan.csv`, gold, qrels). Kode hanya membaca periode yang diekstrak dari `korpus_retrieval.jsonl`.
