# Pedoman Menulis Klaim Manual CekJabat

**Versi:** v0.1 (draf, 2026-12-19)
**Berlaku untuk:** 30–40 klaim manual Tahap 3 (`data/draf_klaim_manual/`, nanti `data/klaim_manual.csv`)
**Hubungan dengan pedoman lain:** pedoman ini mengatur cara **menulis** klaim. Cara **melabeli** klaim mengikuti `docs/pedoman_anotasi.md` v1.1 (pasal 0–8 sama dengan v1.0, ditambah bagian 9 khusus klaim manual). Nomor pasal anotasi di bawah merujuk ke file itu.

---

## 0. Kenapa ada klaim manual

Semua 199 klaim test yang sudah dianotasi dibuat dari template ("X menjabat sebagai Y", "X adalah Y", "Y dijabat oleh X"). Sistem bisa mendapat skor tinggi hanya karena pola kalimatnya selalu sama dan nama orang serta jabatannya selalu disebut. Klaim manual menguji hal yang tidak bisa diuji template:

- kalimat bebas dengan sebutan tidak langsung,
- penalaran dua langkah (multi-hop),
- dokumen yang saling bertentangan.

Hasilnya dianalisis per slice di ablation A6. Tanpa klaim manual, perbedaan B2/B3 dengan B4/B6 sulit terlihat.

## 1. Cek cepat sebelum menyimpan satu klaim

| No | Pertanyaan | Kalau "tidak" |
|---|---|---|
| 1 | Jabatannya termasuk kantor split **test** (daftar di pasal 3.1)? | Ganti jabatan. |
| 2 | Bukan duplikat klaim test otomatis (orang + jabatan + as_of sama)? | Ganti as_of atau orangnya. |
| 3 | Bukti untuk label yang kamu maksud benar-benar ada di `korpus_retrieval.jsonl` (sudah dicek dengan `src/cari_korpus.py`)? Untuk NEE: memang tidak ada? | Perbaiki klaim atau ubah label yang dimaksud. |
| 4 | Labelnya bisa diputuskan dengan pedoman anotasi v1.1, tanpa pengetahuan di luar korpus? | Tulis ulang, atau sengaja jadikan kasus sulit dan catat (pasal 5.3). |
| 5 | Klaim hanya menguji **satu** pertanyaan: siapa memegang jabatan apa pada as_of? | Pecah jadi dua klaim. |

## 2. Tiga tipe klaim

Target: 30–40 klaim, kira-kira sepertiga per tipe.

### 2.1 `manual_bebas` – kalimat bebas

Isinya sama dengan klaim template (satu orang, satu jabatan, satu tanggal), tetapi ditulis seperti kalimat berita atau obrolan.

Teknik yang boleh dipakai:
- sebutan tidak langsung untuk jabatan: "bendahara negara" (Menteri Keuangan), "memimpin TNI" (Panglima TNI);
- keterangan tambahan tentang orang: "mantan Wakapolri Budi Gunawan";
- tanggal berupa peristiwa, **asal as_of tetap diisi tanggal pasti**: "pada hari Kabinet Merah Putih dilantik" (as_of 2024-10-21).

> Contoh: "Retno Marsudi masih memimpin Kementerian Luar Negeri pada hari Kabinet Merah Putih dilantik." (as_of 2024-10-21)

Keterangan tambahan harus benar menurut korpus. Kalau keterangannya salah, klaim jadi menguji dua hal sekaligus (melanggar cek no. 5).

### 2.2 `manual_multihop` – butuh dua dokumen

Orang **tidak disebut namanya**. Ia digambarkan lewat fakta lain, sehingga sistem harus:
1. **Hop 1:** menemukan siapa orangnya dari satu dokumen;
2. **Hop 2:** mengecek masa jabatannya di dokumen lain (atau bagian lain dari dokumen yang berbeda).

Pola yang bisa dipakai:
- pengganti/pendahulu: "orang yang menggantikan Bambang Brodjonegoro sebagai Menteri Keuangan pada 2016 …";
- hubungan keluarga atau pasangan: "putra sulung Joko Widodo", "kakak Gubernur Sulawesi Selatan 2022–2023";
- jabatan sebelumnya/sesudahnya: "Menteri PANRB pada awal 2022 pernah menjabat Menteri Dalam Negeri …";
- kementerian yang dipecah/dilebur: "menteri yang membidangi kehutanan pada Januari 2025".

> Contoh: "Wakil Presiden yang menjabat pada 1 Desember 2026 adalah putra sulung Joko Widodo." (Hop 1: Gibran. Hop 2: berhenti 12 November 2026.)

Syarat:
- Hop 1 harus punya satu jawaban yang jelas di korpus. Jangan memakai deskripsi yang cocok untuk dua orang. **Pengecualian:** klaim NEE yang sengaja dibuat dengan hop 1 tanpa jawaban di korpus, karena orangnya tokoh tersembunyi (mis. M-038, pemenang Pilgub NTT 2018). Catat alasannya di kunci.
- Jabatan yang dinilai di akhir (hop 2) harus kantor split test. Jabatan perantara di hop 1 boleh dari mana saja.

### 2.3 `manual_konflik` – dokumen bertentangan

Pilih kasus yang dokumennya sengaja tidak sepakat, lalu pilih as_of yang membuat konflik itu **menentukan** label. Sumber konflik yang tersedia (ADR-001):

| Sumber konflik | Cara menemukannya | Pasal anotasi |
|---|---|---|
| Revisi lama `REV-` vs artikel baru | `REV-` yang ditulis "saat ini menjabat", sementara artikel barunya punya tanggal selesai | 5.2 |
| Kalimat "petahana"/"saat ini" yang basi | Artikel pilkada atau tokoh yang belum diperbarui setelah pelantikan penerus | 5.1 |
| Konflik di dalam satu dokumen | Pembuka artikel dan bagian bawahnya menyebut pemegang jabatan berbeda | 5.1 |
| Dua tanggal eksplisit yang berbeda | Tanggal selesai berbeda 1–2 hari antar-dokumen | 5.3, 5.4 |
| Periode rencana vs tanggal nyata | "periode 2019–2024" vs tanggal berhenti nyata | 4.4, 4.5 |

Pilihan as_of yang paling berguna:
- **di celah pergantian**: sesudah orang lama berhenti dan sebelum penerus dilantik (mis. Juliari diberhentikan 6 Desember 2020, Risma dilantik 23 Desember 2020, as_of 15 Desember 2020);
- **tepat di tanggal batas** (pasal 4.1–4.2): hari pelantikan penerus, hari terakhir;
- **sesudah `rev_waktu` revisi lama**, supaya kalimat "saat ini" di revisi itu sudah tidak berlaku.

> Contoh: "Murad Ismail adalah Gubernur Maluku." (as_of 2025-08-01). Artikel tokohnya masih menulis "menjabat sejak 2019", tetapi artikel Pilkada Maluku 2024 menyebut Hendrik Lewerissa dilantik 20 Februari 2025.

## 3. Aturan umum

**Pasal 3.1 – Hanya kantor split test.** Klaim manual masuk ke test, jadi jabatan yang dinilai harus dari split test supaya tidak bocor ke data train/dev. Kantor test (24):

- **Gubernur:** Banten, Jawa Barat, Kalimantan Barat, Kepulauan Riau, Lampung, Maluku, Nusa Tenggara Timur, Papua Barat Daya, Sulawesi Selatan
- **Menteri:** Agama, Dalam Negeri, Hukum dan HAM, Kelautan dan Perikanan, Keuangan, Lingkungan Hidup dan Kehutanan, Luar Negeri, PANRB, Perindustrian, Pertahanan, Riset dan Teknologi, Sosial
- **Lainnya:** Kepala BIN, Panglima TNI, Wakil Presiden

Jabatan hasil pemecahan dari kantor test (mis. Menteri Hukum dari Kemenkumham, Menteri Kehutanan dari KLHK) boleh dipakai, dengan tag `kasus_sulit` sesuai pasal anotasi 6.4.

**Pasal 3.2 – Tidak menduplikasi klaim test otomatis.** Cek `data/anotasi_test.csv` (tanpa label, aman dibuka). Klaim manual boleh tentang orang yang sama, tetapi as_of atau sudut pandangnya harus berbeda.

**Pasal 3.3 – Bukti hanya dari korpus retrieval.** Penulis klaim boleh memakai `fakta_jabatan_v2.csv` atau Wikidata untuk **mencari ide**. Klaim hanya dipakai kalau buktinya ditemukan di `korpus_retrieval.jsonl`. Pengetahuan pribadi atau berita tidak dihitung (pasal anotasi 2.1).

**Pasal 3.4 – Satu klaim, satu pertanyaan.** Yang dinilai selalu: apakah orang X memegang jabatan Y pada as_of? Hindari klaim gabungan seperti "X menjabat Y dan Z menjabat W".

**Pasal 3.5 – as_of selalu tanggal pasti.** Format `YYYY-MM-DD`, walaupun kalimatnya memakai peristiwa ("akhir tahun 2025"). Kata waktu di kalimat harus sesuai dengan as_of.

**Pasal 3.6 – Bahasa netral.** Tidak memuat opini, tuduhan baru, atau data pribadi (alamat, keluarga yang bukan tokoh publik). Fakta yang sudah ada di korpus boleh disebut, misalnya kasus korupsi yang tercatat di artikel.

## 4. Sebaran label

- Klaim template punya sedikit NEE (23 dari 199). Usahakan **minimal 2 NEE per tipe** di klaim manual.
- Sumber NEE yang sah:
  - as_of sesudah 13 Desember 2026 (pasal anotasi 4.6);
  - tokoh tersembunyi yang namanya tidak ada di korpus. Untuk split test: Bey Machmudin, Viktor Laiskodat, Marty Natalegawa;
  - tanggal tidak presisi di tahun pergantian (4.5);
  - konflik tepat di as_of (5.4).
- Jangan membuat NEE dengan klaim tentang hal yang memang tidak dibahas korpus sama sekali (mis. jabatan di luar daftar). Itu menguji cakupan korpus, bukan sistem.

## 5. Cara kerja

**5.1 Menulis.** Isi atau edit `data/draf_klaim_manual/klaim_manual_draf.csv`:

| Kolom | Isi |
|---|---|
| `claim_id` | `M-001`, `M-002`, … (unik, tidak dipakai ulang kalau klaim dihapus) |
| `klaim` | Kalimat klaim |
| `as_of` | `YYYY-MM-DD` |
| `as_of_teks` | Tanggal dalam bahasa Indonesia, mis. `15 Desember 2020` |
| `tipe` | `manual_bebas` / `manual_multihop` / `manual_konflik` |
| `jabatan` | Jabatan yang dinilai (kantor test) |
| `catatan_edit` | Bebas: alasan perubahan, ide, keraguan |

Label yang dimaksud penulis, doc_id bukti, dan alasan dicatat di **file kunci terpisah** (`kunci_usulan_JANGAN_DIBUKA.csv`), bukan di file draf.

**5.2 Mengecek bukti.**

```bash
python src/cari_korpus.py "Juliari Batubara" "Menteri Sosial"
python src/cari_korpus.py --doc TKH-00066
```

**5.3 Kasus sulit yang disengaja.** Klaim yang labelnya bisa diperdebatkan (mis. M-025 Gibran, 11 November 2026) boleh dipakai, asal dicatat di kunci sebagai kasus sulit. Kasus seperti ini menguji apakah sistem berani abstain.

**5.4 Menjaga anotasi tetap blind.** Penulis klaim tahu label yang dimaksud, jadi anotasi orang yang sama tidak sepenuhnya blind. Urutan pilihan, dari yang terbaik:
1. klaim ditulis atau diedit orang ketiga (anggota tim lain), lalu A dan B menganotasi;
2. A menulis separuh klaim dan B separuh; kappa dihitung juga per kelompok penulis;
3. kalau A dan B sama-sama ikut menulis, catat sebagai keterbatasan di laporan.

File kunci hanya dibuka **sesudah** anotasi A dan B selesai, untuk dibandingkan dengan gold label.

**5.5 Sesudah final.**
1. Anotasi blind A/B memakai pedoman anotasi v1.1, lalu hitung kappa, adjudikasi (`disagreement_log`), dan buat gold label + qrels.
2. Simpan sebagai file data baru (`data/klaim_manual.csv`, gold dan qrels versi manual) dan catat SHA-256-nya di manifest. `klaim.csv`, `gold_test.csv`, dan `qrels.csv` yang sudah terkunci tidak ditimpa.
3. Di laporan, sebutkan cara menjaga blind yang dipakai (pasal 5.4).

## Riwayat versi

| Versi | Tanggal | Perubahan |
|---|---|---|
| v0.1 | 2026-12-19 | Draf pertama, disusun bersama 36 draf klaim (lalu ditambah M-037 dan M-038, NEE multi-hop) di `data/draf_klaim_manual/` |
