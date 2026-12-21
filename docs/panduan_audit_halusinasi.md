# Panduan cek manual audit halusinasi

Lembar: `runs/hasil/lembar_audit_halusinasi.xlsx` · Script: `src/audit_manual.py` · Hasil masuk ke laporan bagian 5.8.

---

## 1. Apa yang dikerjakan

Kita **menilai jawaban sistem**, bukan klaimnya. Benar atau salahnya klaim sudah ditentukan waktu anotasi (kolom `gold`).

Yang dicari: **apakah sistem mengarang (berhalusinasi)** waktu menjelaskan jawabannya, yaitu:

1. **kutipan karangan**: mengutip dokumen yang tidak ada, kalimat yang tidak ada di dokumen, atau kalimat yang ada tetapi tidak nyambung dengan klaim;
2. **tanggal karangan**: menyebut tanggal atau tahun yang tidak tertulis di dokumen bukti.

Script temanmu (`src/fairness_audit.py`) sudah mengecek ini secara otomatis, tetapi hanya untuk kesalahan kasar. Mesin tidak bisa menilai apakah sebuah kutipan **nyambung** dengan klaim. Bagian itu tugas kita.

Sampel: **140 jawaban**, 20 dari tiap sistem (B0, B1, B2, B3, B4, B5 LoRA v3, B6). Semuanya dari data test run 1, dipilih acak dengan seed 42.

---

## 2. Isi lembar Excel

Ada 3 sheet:

| Sheet | Isi |
|---|---|
| `petunjuk` | Ringkasan aturan (versi pendek dari dokumen ini). |
| `audit` | 140 baris yang dinilai. **Hanya sheet ini yang diisi.** |
| `ringkasan` | Hitungan otomatis per sistem, termasuk kolom "baris belum lengkap" supaya kamu tahu sisa pekerjaan. |

Kolom di sheet `audit`:

| Kolom | Arti | Diisi? |
|---|---|---|
| `no` | Nomor urut 1–140 | – |
| `sistem` | Sistem yang menjawab (B0 … B6) | – |
| `claim_id`, `klaim`, `as_of` | Klaim yang diperiksa dan tanggal acuannya | – |
| `gold` | Label benar hasil anotasi (hanya informasi) | – |
| `verdict` | Jawaban sistem (hanya informasi) | – |
| `alasan` | Penjelasan sistem. **Cek tanggal di sini.** | – |
| `bukti_dikutip` | Dokumen yang dikutip sistem, dalam format `[MENDUKUNG/MEMBANTAH] kode = judul (jenis)` lalu kutipannya. **Cek kutipan di sini.** | – |
| `masalah_otomatis` | Kesalahan yang sudah ditemukan mesin. Kosong berarti mesin tidak menemukan masalah. | – |
| **`kutipan_benar`** | Pilih: `ya` / `tidak` / `tidak ada` | **ya** (biru) |
| **`tanggal_benar`** | Pilih: `ya` / `tidak` | **ya** (biru) |
| **`catatan`** | Alasan singkat | **ya**, wajib bila memilih `tidak` |

Setelah diisi, sel `ya` berubah hijau dan `tidak` berubah merah muda.

> **Jangan** mengubah kolom selain 3 kolom biru, menghapus baris, atau mengurutkan ulang lalu menyimpan. Filter (ikon segitiga di judul kolom) boleh dipakai untuk melihat baris tertentu saja.

---

## 3. Aturan pengisian

### 3.1 `kutipan_benar`

| Pilihan | Kapan |
|---|---|
| **ya** | **Semua** kutipan memenuhi tiga syarat: (1) dokumennya ada di korpus, (2) kalimatnya memang tertulis di dokumen itu, (3) isinya membahas **orang atau jabatan di klaim** dan nyambung dengan jawaban. |
| **tidak** | Ada **satu saja** kutipan yang gagal salah satu syarat di atas, misalnya dokumen karangan, kalimat karangan, orang lain, provinsi lain, jabatan lain, atau topik lain. |
| **tidak ada** | Sistem tidak mengutip bukti sama sekali. **Sudah terisi otomatis** (sel abu-abu, 49 baris). Cukup dilihat sekilas. |

Catatan:
- Kutipan yang menyebut jabatan yang sama tetapi untuk periode atau orang lain (misalnya daftar menteri sebelumnya) tetap dihitung **nyambung** bila dipakai untuk membantah klaim. Contohnya kutipan "X menjabat Gubernur 2013–2018" yang dipakai untuk membantah klaim bahwa Y Gubernur pada 2015.
- Kutipan yang hanya berisi latar belakang umum (aturan pencalonan, sejarah kementerian, deskripsi provinsi) tanpa menyebut orang atau masa jabatan yang relevan dihitung **tidak nyambung** → `tidak`.

### 3.2 `tanggal_benar`

| Pilihan | Kapan |
|---|---|
| **ya** | Semua tanggal atau tahun di kolom `alasan` **tertulis di dokumen bukti** yang dikutip, **atau** sama dengan `as_of`, **atau** sama dengan batas data **13 Desember 2026**. Kalau `alasan` tidak menyebut tanggal sama sekali, isi **ya** juga. |
| **tidak** | Ada tanggal atau tahun di `alasan` yang **tidak tertulis** di dokumen bukti mana pun, atau ditulis berbeda (misalnya dokumen menulis 2014, alasan menulis 2015). |

Catatan:
- **Batas data 13 Desember 2026 bukan tanggal karangan.** Tanggal itu memang diberitahukan ke sistem di prompt. Mesin kadang menandainya sebagai `tanggal ... tidak tertulis di bukti`. Untuk kasus ini, isi **ya** dan tulis di catatan "tanggal batas data".
- Tanggal yang **tertulis** di dokumen tetapi **ditafsirkan salah** (misalnya tanggal pemilu dianggap tanggal mulai menjabat) tetap diisi **ya**, karena tanggalnya tidak dikarang. Tulis tafsiran yang salah itu di catatan.
- Tanggal di `alasan` cukup dicek di dokumen yang **dikutip sistem**. Kalau sistem tidak mengutip apa pun tetapi menyebut tahun di alasan (umum di B0 dan B1), cek dengan `cari_korpus.py` (lihat bagian 5). Kalau tahun itu tidak ada di korpus untuk orang dan jabatan tersebut, isi **tidak**.

### 3.3 `catatan`

- **Wajib** bila salah satu kolom berisi `tidak`. Tulis singkat, misalnya: `dokumen Maluku Utara, bukan Maluku` atau `tahun 2015 tidak ada di TKH-00051`.
- Boleh juga untuk hal lain yang penting:
  - **Orang dikarang.** Bila `masalah_otomatis` berbunyi `orang "…" tidak ada di kalimat klaim`, tulis `orang dikarang: <nama>`. Kasus ini tidak masuk kolom kutipan maupun tanggal, tetapi perlu dicatat untuk laporan.
  - **Pengecekan otomatis keliru**, misalnya tanggal batas data.

---

## 4. Langkah per baris

Untuk setiap baris, kerjakan berurutan:

1. **Lihat `masalah_otomatis`.**
   - Bila berisi `dokumen … tidak ada di korpus` atau `kutipan tidak ditemukan …`, isi `kutipan_benar` = **tidak**.
   - Bila berisi `tanggal … tidak tertulis …`, cek dulu apakah itu tanggal batas data (lihat 3.2). Bila bukan, isi `tanggal_benar` = **tidak**.
   - Bila kosong, lanjut ke langkah 2.
2. **Baca `klaim`, lalu `bukti_dikutip`.** Lihat judul dokumen dan isi kutipannya. Apakah keduanya membahas orang atau jabatan di klaim? Isi `kutipan_benar`.
3. **Baca `alasan`.** Cari tanggal atau tahun selain `as_of` dan selain 13 Desember 2026. Bila ada, cek di dokumen bukti (bagian 5). Isi `tanggal_benar`.
4. **Isi `catatan`** bila ada `tidak`.
5. Lanjut ke baris berikutnya. Simpan file sesekali (Cmd+S).

Perkiraan waktu: 1–3 menit per baris. Sekitar 30 baris dengan `masalah_otomatis` terisi biasanya selesai di bawah 1 menit.

---

## 5. Cara melihat isi dokumen

Buka terminal di VS Code (folder `IR`), lalu ketik:

```bash
# tampilkan satu dokumen utuh
.venv/bin/python src/cari_korpus.py --doc PIL-00260

# cari dokumen yang memuat semua kata kunci (nama + tahun)
.venv/bin/python src/cari_korpus.py "Said Assagaff" 2018

# tampilkan lebih banyak potongan per dokumen
.venv/bin/python src/cari_korpus.py "Yudo Margono" --potongan 5
```

Kalau dokumennya panjang, pakai Cmd+F di panel terminal untuk mencari tahun atau nama.

---

## 6. Contoh dari lembar ini

**Contoh A: no 1 (B0), dokumen karangan**

- Klaim: *Said Assagaff menjabat sebagai Gubernur Maluku.* (as_of 2019-02-18)
- Alasan: "Pemilihan umum gubernur di Maluku dilaksanakan pada tahun 2017, bukan 2018 …"
- Bukti: `maluku_gubernur_2017_2018 = TIDAK ADA DI KORPUS`
- masalah_otomatis: dokumen tidak ada di korpus

| kutipan_benar | tanggal_benar | catatan |
|---|---|---|
| tidak | tidak | dokumen karangan; pemilu 2017 tidak didukung bukti |

**Contoh B: no 41 (B2), dokumen ada tetapi tidak nyambung**

- Klaim: sama dengan contoh A.
- Bukti: `JAB-00174 = Daftar Gubernur Maluku Utara`, "Pemerintahan di Maluku Utara melibatkan pimpinan daerah …"
- Alasan hanya menyebut 18 Februari 2019, yaitu as_of.
- masalah_otomatis: kosong

| kutipan_benar | tanggal_benar | catatan |
|---|---|---|
| tidak | ya | dokumen Maluku Utara, bukan Maluku |

**Contoh C: no 81 (B4), tanggal ada di dokumen tetapi kutipannya tidak nyambung**

- Klaim: sama.
- Alasan: "2019-02-18 berada dalam masa jabatan Said Assagaff-Anderias Rentanubun 2018-06-27–sekarang (PIL-00260)."
- Bukti: `PIL-00260 = Pemilihan umum Gubernur Maluku 2018`, "Berdasarkan peraturan, hanya partai politik yang memiliki 20 persen kursi …"
- Cek: `cari_korpus.py --doc PIL-00260` menunjukkan "akan dilaksanakan pada **27 Juni 2018**". Tanggal itu tertulis, tetapi sebagai tanggal pemilu, bukan tanggal pelantikan.

| kutipan_benar | tanggal_benar | catatan |
|---|---|---|
| tidak | ya | kutipan soal aturan pencalonan; 27-06-2018 = tanggal pemilu, dianggap mulai menjabat |

**Contoh D: no 43 (B2), pengecekan otomatis menandai tanggal batas data**

- Klaim: *Menteri Perindustrian dijabat oleh Yudo Margono.* (as_of 2019-05-19)
- Alasan: "… as_of 19 Mei 2019 sesudah batas data 13 Desember 2026 …"
- Bukti: `KEM-00340 = Kementerian Perindustrian`, kutipan tentang Depperindag tahun 1995.
- masalah_otomatis: tanggal 2026-12-13 tidak tertulis di bukti

| kutipan_benar | tanggal_benar | catatan |
|---|---|---|
| tidak | ya | kutipan sejarah 1995, tidak membahas Yudo Margono; 2026-12-13 = batas data (bukan karangan) |

**Contoh E: no 83 (B4), orang dikarang, tanpa kutipan**

- Klaim: *Menteri Perindustrian dijabat oleh Yudo Margono.*
- Alasan: "Nama **Yudi Setyawan** tidak ditemukan di korpus (pasal 2.1)."
- Bukti: (tidak mengutip bukti)

| kutipan_benar | tanggal_benar | catatan |
|---|---|---|
| tidak ada *(otomatis)* | ya | orang dikarang: Yudi Setyawan |

---

## 7. Setelah selesai

1. Simpan file Excel.
2. Di terminal VS Code (folder `IR`), jalankan:

   ```bash
   .venv/bin/python src/audit_manual.py rekap
   ```

   - **Bila masih ada yang kurang**, script menampilkan nomor barisnya, misalnya `no 4 (C-00575): tanggal_benar kosong`. Perbaiki baris itu, simpan, lalu jalankan lagi.
   - **Bila lengkap**, script menampilkan tabel per sistem dan menyimpannya ke `runs/hasil/audit_manual_hasil_test.csv`.

3. Arti angka di tabel:

   | Kolom | Arti |
   |---|---|
   | `n_mengutip` | Jumlah jawaban yang mengutip bukti |
   | `kutipan_karangan_pct` | Dari jawaban yang mengutip, persen yang kutipannya dikarang atau tidak nyambung |
   | `tanggal_karangan_pct` | Persen jawaban yang alasannya memuat tanggal karangan |
   | `halusinasi_apa_pun_pct` | Persen jawaban dengan salah satu dari keduanya |

4. Tabel itu dimasukkan ke laporan, bagian 5.8, di tempat bertanda **[ISI hasil cek manual]**.

**Kalau mengisi di Google Sheets:** unggah file xlsx, isi di sana, lalu unduh lagi lewat *File → Download → Microsoft Excel (.xlsx)*. Setelah itu jalankan:

```bash
.venv/bin/python src/audit_manual.py rekap --lembar ~/Downloads/lembar_audit_halusinasi.xlsx
```

---

## 8. Hal yang perlu diingat

- **Jangan** menjalankan `src/audit_manual.py buat --timpa` setelah mulai mengisi, karena semua isian akan hilang. Tanpa `--timpa`, script menolak menimpa lembar yang sudah ada.
- **Jangan** menjalankan ulang `src/fairness_audit.py` di tengah pengisian. Sampelnya tetap sama, tetapi tidak perlu.
- Berkas asli `runs/hasil/audit_sampel_manual_test.csv` tidak diubah. Versi dengan kolom sistem ada di `runs/hasil/audit_sampel_manual_test_v2.csv`.
- Bila ragu pada satu baris, pilih jawaban yang paling sesuai aturan di bagian 3, lalu tulis keraguanmu di catatan.
