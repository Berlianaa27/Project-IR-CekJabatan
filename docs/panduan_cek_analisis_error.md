# Panduan cek manual analisis error

Lembar: `runs/hasil/lembar_cek_analisis_error.xlsx` · Script: `src/cek_analisis_error.py` · Hasil masuk ke laporan, bagian analisis error (tanda **[ISI hasil cek]**).

---

## 1. Apa yang dikerjakan

Script `src/analisis_error.py` mengambil setiap **jawaban salah** B4, B5 v3, dan B6 (verdict sistem ≠ gold), lalu **menebak penyebabnya** dengan aturan otomatis. Tebakan itu disebut *kategori*.

Tebakan script tidak selalu tepat, karena script hanya mencocokkan pola. Tugas kita adalah **memeriksa apakah tebakan itu benar**. Kalau tidak benar, kita pilih kategori yang seharusnya.

Sampel: **71 jawaban salah**, paling banyak 3 per kategori untuk tiap sistem dan himpunan (run 1). Rinciannya: B4 23, B5 v3 24, B6 24. Dari 71 itu, 39 berasal dari test dan 32 dari klaim manual.

---

## 2. Kategori penyebab error

Sistem B4–B6 bekerja bertahap: **urai klaim → cari dokumen → ekstrak masa jabatan → putuskan verdict** (B6 ditambah agen). Setiap kategori menunjuk tahap mana yang gagal.

Kategori diperiksa **berurutan**. Pilih **langkah pertama** yang memang gagal:

| Urutan | Kategori | Tahap yang gagal | Cara melihatnya di lembar |
|---|---|---|---|
| 1 | **tool** | Agen B6 merusak jawaban yang sebelumnya benar | Hanya B6. Kolom `agen_b6`: `sumber jawaban: agen` atau `ulang`, **dan** `jawaban B5 v3 (parent): … (BENAR)` |
| 2 | **prompt** | Urai klaim salah | `urai_sistem` ≠ `yang_benar`: orang lain, salah ketik nama (misalnya "Yudi" untuk "Yudo"), atau jabatan lain |
| 3 | **retrieval** | Dokumen kunci tidak pernah dibaca | `bukti_utama_masuk_konteks` = **tidak** |
| 4 | **adaptation** (B5/B6) / **ekstraksi** (B4) | Dokumen kunci sudah dibaca, tetapi masa jabatannya tidak terekstrak atau terekstrak **salah** | Di `periode_terekstrak` tidak ada baris bertanda **◀ bukti utama** untuk orang dan jabatan klaim, **atau** ada tetapi tanggalnya beda dengan isi dokumen |
| 5 | **source** | Sumber di korpus memang ambigu atau tidak lengkap | `tag_gold` = `tanggal_tidak_presisi`, `konflik`, atau `kasus_sulit`, dan tahap 1–4 tidak ada yang gagal |
| 6 | **reasoning** | Periode yang benar sudah ada, tetapi aturan keputusan memilih atau menggabungkan periode dengan salah | Ada baris ◀ dengan tanggal yang **sesuai dokumen**, tetapi verdict tetap salah. Contohnya memilih periode orang lain, atau tanggal selesai diabaikan. |

Catatan:
- **Hanya kegagalan yang memengaruhi jawaban yang dihitung.** Contohnya: urai yang kurang rapi tetapi orangnya tetap ditemukan, atau tanggal mulai yang salah tetapi tidak dipakai untuk memutuskan, tidak membuat tahap itu dianggap gagal. Lanjutkan ke tahap berikutnya.
- **Periode yang terekstrak salah dari dokumen mana pun** (bukan hanya bukti utama) yang **dipakai di alasan** sistem dihitung adaptation/ekstraksi. Contohnya calon pilkada yang kalah terekstrak sebagai pemenang, atau tanggal milik orang atau jabatan lain yang ditempelkan.
- **Singkatan atau parafrase jabatan** yang maksudnya sama ("Menteri Hukum dan HAM", "Menteri PANRB", "Kepala Kementerian Perindustrian") bukan kesalahan prompt.
- `adaptation` dan `ekstraksi` sebenarnya **tahap yang sama**. Namanya dibedakan karena B5/B6 memakai adapter LoRA untuk ekstraksi (jadi kesalahannya disebut kesalahan *adaptasi* model), sedangkan B4 memakai model dasar. **B4 → ekstraksi, B5/B6 → adaptation.** Script rekap menolak kalau keduanya tertukar.
- `tool` hanya untuk B6.

---

## 3. Kolom di sheet `cek`

| Kolom | Arti |
|---|---|
| `no`, `sistem`, `himpunan`, `claim_id` | Identitas. `himpunan` = `test` atau `manual` (klaim M-…). |
| `klaim`, `as_of`, `tipe` | Klaim yang diperiksa. `tipe` = jenis klaim, misalnya `orang_tertukar` atau `manual_konflik`. |
| `gold`, `prediksi` | Label benar dan jawaban sistem (selalu berbeda, karena semuanya jawaban salah). |
| `alasan_sistem` | Alasan yang ditulis sistem. Biasanya menyebut periode yang dipakai. |
| `urai_sistem` | Orang dan jabatan hasil urai sistem → **cek kategori prompt**. |
| `yang_benar` | Orang dan jabatan yang seharusnya. Untuk klaim manual, orangnya tidak tersedia, jadi baca sendiri dari klaim. |
| `bukti_utama` | Dokumen kunci menurut gold (hasil anotasi). |
| `bukti_utama_masuk_konteks` | Apakah dokumen kunci pernah dibaca sistem → **cek kategori retrieval**. |
| `periode_terekstrak` | Masa jabatan yang diekstrak sistem, dengan format `orang \| jabatan \| mulai–selesai \| dokumen`. Baris dari dokumen kunci diberi tanda **◀ bukti utama** → **cek kategori adaptation/ekstraksi dan reasoning**. Maksimal 12 baris ditampilkan. |
| `agen_b6` | Khusus B6: apakah agen dipicu, sumber jawaban akhir, jawaban parent B5 v3, dan langkah agen → **cek kategori tool**. |
| `tag_gold` | Tag dari anotasi → **cek kategori source**. |
| `kategori_otomatis` (kuning) | Tebakan script. |
| `rincian_otomatis` (kuning) | Khusus reasoning: rincian tebakan script. |
| **`kategori_benar`** | Isi: `ya` / `tidak`. |
| **`kategori_seharusnya`** | Isi bila `tidak`: pilih dari drop-down. |
| **`catatan`** | Wajib bila `tidak`. |

Yang diisi hanya 3 kolom biru. Kolom lain jangan diubah.

---

## 4. Langkah per baris

1. Baca `klaim`, `as_of`, `gold`, `prediksi`, dan `alasan_sistem`. Pahami dulu kenapa sistem salah.
2. Ikuti urutan di bagian 2, dari atas:
   1. **B6?** Lihat `agen_b6`. Kalau sumbernya agen dan parent-nya BENAR, kategorinya **tool**, dan pemeriksaan berhenti di sini.
   2. Bandingkan `urai_sistem` dengan `yang_benar`. Kalau beda, kategorinya **prompt**. Berhenti.
   3. Kalau `bukti_utama_masuk_konteks` = tidak, kategorinya **retrieval**. Berhenti.
   4. Cari baris ◀ di `periode_terekstrak` untuk orang dan jabatan klaim:
      - tidak ada → **ekstraksi** (B4) atau **adaptation** (B5/B6). Berhenti.
      - ada, tetapi tanggalnya meragukan → buka dokumennya (bagian 5). Kalau tanggalnya **beda** dengan dokumen, kategorinya juga **ekstraksi/adaptation**. Berhenti.
   5. Kalau `tag_gold` berisi tanggal_tidak_presisi, konflik, atau kasus_sulit, kategorinya **source**.
   6. Selain itu, kategorinya **reasoning**.
3. Bandingkan hasilmu dengan `kategori_otomatis`:
   - sama → `kategori_benar` = **ya**, dan `kategori_seharusnya` dikosongkan;
   - beda → `kategori_benar` = **tidak**, `kategori_seharusnya` = hasilmu, dan `catatan` = alasan singkat.

Perkiraan waktu: 2–4 menit per baris.

---

## 5. Melihat isi dokumen dan jejak lengkap

```bash
# isi dokumen
.venv/bin/python src/cari_korpus.py --doc TKH-00148

# cari nama + kata kunci
.venv/bin/python src/cari_korpus.py "Ratu Atut" Gubernur
```

Jejak lengkap satu jawaban ada di file run. Buka file di VS Code lalu cari `claim_id` dengan Cmd+F:
- B4: `runs/b4_test_run1.jsonl` atau `runs/b4_manual_run1.jsonl`
- B5 v3: `runs/b5v3_test_run1.jsonl` atau `runs/b5v3_manual_run1.jsonl`
- B6: `runs/b6_test_run1.jsonl` atau `runs/b6_manual_run1.jsonl`

---

## 6. Kesalahan script yang perlu diwaspadai

- **Periode ada, tetapi tanggalnya salah ekstrak.** Script hanya mengecek *ada atau tidak* periode dari dokumen kunci, tidak mengecek tanggalnya. Akibatnya kesalahan ekstraksi sering ditebak **reasoning**. Ini kesalahan paling penting untuk dicek (lihat contoh C).
- **Tag `tanggal_tidak_presisi` membuat script memilih source**, padahal bisa jadi tahap sebelumnya sudah gagal.
- **Klaim manual:** script tidak tahu orang yang benar, jadi salah urai **orang** tidak tertangkap. Untuk klaim M-…, baca sendiri klaimnya.
- **Ejaan nama berbeda** (gelar, nama panggilan, singkatan) bisa membuat script menebak **prompt**, padahal orangnya sama.

---

## 7. Contoh dari lembar ini

**Contoh A: no 4 (B4, test), prompt, tebakan benar**

- Klaim: *Menteri Perindustrian dijabat oleh Yudo Margono.* (19 Mei 2019)
- `urai_sistem`: orang **Yudi Setyawan**. `yang_benar`: orang Yudo Margono.
- Tahap 1 (urai) sudah gagal, karena sistem mencari orang yang salah.

| kategori_benar | kategori_seharusnya | catatan |
|---|---|---|
| ya | | |

**Contoh B: no 39 (B5 v3, manual), prompt, tebakan benar**

- Klaim: *Tito Karnavian, mantan Kapolri, sudah memimpin Kementerian Dalam Negeri sejak awal Kabinet Indonesia Maju …*
- `urai_sistem`: jabatan **Mantan Kapolri**. `yang_benar`: jabatan Menteri Dalam Negeri.
- Sistem salah menangkap jabatan, karena keterangan "mantan Kapolri" dianggap jabatan yang diklaim.

| kategori_benar | kategori_seharusnya | catatan |
|---|---|---|
| ya | | |

**Contoh C: no 7 (B4, test), tebakan script reasoning, seharusnya ekstraksi**

- Klaim: *Yudo Margono menjabat sebagai Panglima TNI.* (20 April 2023). Gold SUPPORTED, prediksi REFUTED.
- Urai benar, dan TKH-00148 masuk konteks.
- `periode_terekstrak`: `Yudo Margono | Panglima TNI | 2022-11-28–2022-12-13 | TKH-00148 ◀`
- `cari_korpus.py --doc TKH-00148`: "menjabat Panglima TNI pada tahun **19 Desember 2022 sampai 22 November 2023**".
- Tanggal hasil ekstraksi **beda** dengan dokumen, jadi yang gagal tahap ekstraksi, bukan keputusan.

| kategori_benar | kategori_seharusnya | catatan |
|---|---|---|
| tidak | ekstraksi | TKH-00148: 19-12-2022–22-11-2023, terekstrak 28-11-2022–13-12-2022 |

**Contoh D: no 59 (B6, test), source, tebakan benar**

- Klaim: *Gubernur Banten dijabat oleh Ratu Atut Chosiyah.* (17 April 2014). Gold NEE, prediksi SUPPORTED.
- `agen_b6`: tidak dipicu, sumber jawaban parent, jadi bukan tool.
- Urai benar. TKH-00102 masuk konteks. Periode ◀ ada: `2006–2014-05` dan `2012-01-11–?`.
- `tag_gold` = tanggal_tidak_presisi. Dokumen hanya menulis Atut "diberhentikan dari jabatannya **pada tahun 2014**" tanpa tanggal, sehingga untuk as_of April 2014 sumbernya memang ambigu.

| kategori_benar | kategori_seharusnya | catatan |
|---|---|---|
| ya | | |

---

## 8. Setelah selesai

1. Simpan file Excel. Boleh disimpan dengan nama lain, misalnya `lembar_cek_analisis_error_terisi.xlsx`.
2. Jalankan:

   ```bash
   .venv/bin/python src/cek_analisis_error.py rekap --lembar runs/hasil/lembar_cek_analisis_error_terisi.xlsx
   ```

   - **Bila belum lengkap atau ada isian yang bertentangan**, script menyebutkan nomor barisnya. Contohnya `tidak` tanpa kategori atau catatan, `adaptation` untuk B4, atau `tool` untuk selain B6.
   - **Bila lengkap**, hasil tersimpan di `runs/hasil/analisis_error_cek_manual.csv` (presisi tiap kategori otomatis) dan `analisis_error_cek_manual_rincian.csv` (per baris).

3. Arti hasil:

   | Kolom | Arti |
   |---|---|
   | `presisi_pct` | Persen tebakan script yang benar untuk kategori itu |
   | `dipindah_ke` | Kategori yang seharusnya, untuk tebakan yang salah |
   | Matriks otomatis vs manual | Ke mana saja tebakan yang salah berpindah |

4. Hasil itu dimasukkan ke laporan di tempat bertanda **[ISI hasil cek]**. Presisi yang rendah untuk suatu kategori berarti angka kategori itu di tabel analisis error perlu dibaca hati-hati.

**Hal yang perlu diingat:** jangan menjalankan `src/cek_analisis_error.py buat --timpa` setelah mulai mengisi, karena semua isian akan hilang. Bila ragu pada satu baris, pilih kategori sesuai urutan di bagian 2, lalu tulis keraguanmu di catatan.
