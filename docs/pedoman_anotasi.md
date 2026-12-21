# Pedoman Anotasi CekJabat

**Versi:** v1.1 (2026-12-19). Pasal 0–8 sama persis dengan v1.0 (dibekukan 2026-12-17); v1.1 hanya **menambah** bagian 9 untuk klaim manual.
**Berlaku untuk:** `data/anotasi/anotasi_A.xlsx` dan `anotasi_B.xlsx` (199 klaim test, dianotasi dengan v1.0) dan `data/anotasi_manual/anotasi_manual_A.xlsx` dan `anotasi_manual_B.xlsx` (38 klaim manual Tahap 3, pakai v1.1)

Pedoman ini dipakai oleh dua annotator (A dan B) untuk memberi label klaim secara terpisah. Kalau dua orang mengikuti pedoman yang sama, label mereka seharusnya sama. Setiap kali ragu, cari pasal yang cocok di sini dan sebut nomornya di kolom `catatan`.

---

## 0. Cek cepat (lakukan untuk SETIAP klaim, berurutan)

| Urutan | Pertanyaan | Kalau "ya" |
|---|---|---|
| 1 | Apakah as_of **sesudah 13 Desember 2026**? | Langsung `NOT_ENOUGH_EVIDENCE`, bukti `NONE`. Tidak perlu mencari (pasal 4.6). |
| 2 | Apakah nama orang itu **tidak ditemukan** di korpus (`cari_korpus.py` → "0 dokumen cocok"), juga dengan variasi namanya? | `NOT_ENOUGH_EVIDENCE`, bukti `NONE` (pasal 2.1). **Bukan** REFUTED: REFUTED butuh bukti yang membantah. |
| 3 | Apakah ada dokumen yang menunjukkan tanggal mulai/selesai jabatan itu? | Bandingkan dengan as_of → `SUPPORTED` atau `REFUTED` (pasal 4–6). |
| 4 | Tanggalnya hanya tahun/bulan dan as_of jatuh di periode pergantian, atau dokumen bertentangan tepat di as_of? | `NOT_ENOUGH_EVIDENCE` + tag (pasal 4.5, 5.4). |

Periode masa jabatan yang tertulis di dokumen (mis. "periode 2025–2030") **tidak** mengalahkan urutan 1.

**Klaim manual (`M-…`):** baca bagian 9 dulu. Untuk klaim yang tidak menyebut nama orang, urutan 2 diganti pasal 9.4.

## 1. Tugas annotator

Setiap baris berisi satu klaim, misalnya:

> **Klaim:** "Idham Azis menjabat sebagai Kepala Kepolisian Negara Republik Indonesia."
> **Tanggal (as_of):** 18 November 2021

Pertanyaannya: **menurut dokumen di korpus, apakah klaim ini benar pada tanggal as_of?**

Jawab dengan satu dari tiga label, lalu catat dokumen buktinya.

## 2. Tiga label

| Label | Kapan dipakai |
|---|---|
| `SUPPORTED` | Ada dokumen di korpus yang menunjukkan orang itu **memegang jabatan itu pada tanggal as_of**. |
| `REFUTED` | Ada dokumen di korpus yang menunjukkan orang itu **tidak memegang jabatan itu pada tanggal as_of**: belum mulai, sudah berhenti, atau jabatan itu dipegang orang lain. |
| `NOT_ENOUGH_EVIDENCE` | Korpus **tidak cukup** untuk memutuskan: orangnya tidak disebut, tanggalnya tidak bisa dipastikan, as_of di luar jangkauan data (pasal 4.6), atau bukti bertentangan dan tidak bisa diselesaikan (pasal 5.4). |

**Pasal 2.1 – Label berdasarkan korpus, bukan pengetahuan pribadi.** Walaupun kamu tahu jawabannya dari berita atau ingatan, kalau korpus tidak memuat buktinya, labelnya `NOT_ENOUGH_EVIDENCE`. Sistem yang dinilai hanya bisa membaca korpus, jadi label emas harus mengukur hal yang sama.

**Pasal 2.2 – Pengetahuan luar hanya untuk catatan.** Kamu boleh mengecek Wikidata atau berita bila curiga korpus salah, tetapi label tetap mengikuti korpus. Tulis kecurigaannya di `catatan` dengan tag `korpus_salah` (lihat pasal 7).

## 3. Sumber bukti

- Satu-satunya sumber bukti: `data/korpus_retrieval.jsonl` (356 dokumen Wikipedia bahasa Indonesia).
- Setiap dokumen punya `doc_id`, `judul`, `jenis`, `rev_waktu` (kapan versi artikel itu disimpan), dan `teks`.
- Awalan `doc_id`:

| Awalan | Jenis | Isi |
|---|---|---|
| `TKH-` | tokoh | Artikel tentang orang |
| `JAB-` | jabatan | Daftar pemegang jabatan (mis. "Daftar Gubernur Bali") |
| `KEM-` | kementerian | Artikel kementerian/lembaga |
| `KAB-` | kabinet | Artikel kabinet |
| `PIL-` | pilkada | Artikel pemilihan kepala daerah |
| `REV-` | revisi_lama | **Versi lama** artikel tokoh, ditulis pada `rev_waktu` (lihat pasal 5.2) |

### Cara mencari bukti

Dari folder proyek, jalankan (cukup Python biasa, tidak butuh library tambahan):

```bash
python src/cari_korpus.py "Idham Azis"                # dokumen yang menyebut nama ini
python src/cari_korpus.py "Idham Azis" Kapolri         # semua kata kunci harus ada
python src/cari_korpus.py "Gubernur Bali" --maks 20    # tampilkan lebih banyak hasil
python src/cari_korpus.py --doc TKH-00061              # baca satu dokumen utuh
```

Urutan pencarian yang disarankan:

1. Cari **nama orang** → baca artikel tokohnya (`TKH-`) dan revisi lamanya (`REV-`) bila ada.
2. Cari **nama jabatan** → baca daftar pemegang jabatan (`JAB-`), artikel kabinet (`KAB-`), atau pilkada (`PIL-`).
3. Cari **pendahulu/penerus** → kalimat seperti "menggantikan X" sering memberi tanggal selesai orang lain.

**Pasal 3.1 – File yang dilarang dibuka selama anotasi:** `data/klaim.csv`, `data/test_gold_otomatis.csv`, `data/fakta_jabatan*.csv`, dan lembar anotasi partner. Semua file itu berisi jawaban otomatis atau jawaban orang lain.

## 4. Aturan waktu

**Pasal 4.1 – Hari pertama.** Orang mulai menjabat pada **tanggal pelantikan/pengangkatan**. Pada hari itu, dia sudah menjabat.

**Pasal 4.2 – Hari terakhir.** Pada **tanggal selesai** (tanggal diberhentikan, mundur, meninggal, atau penerusnya dilantik), dia **sudah tidak** menjabat.

**Pasal 4.3 – Terpilih belum berarti menjabat.** Menang pemilu atau pilkada belum berarti menjabat. Yang dihitung adalah tanggal pelantikan.
*Contoh:* Muzakkir Manaf menang Pilkada Aceh pada November 2024, tetapi baru menjabat sejak 12 Februari 2025. Klaim "Muzakkir Manaf adalah Gubernur Aceh" pada 6 Desember 2024 → `REFUTED`.

**Pasal 4.4 – Periode rencana bukan tanggal nyata.** Frasa seperti "Gubernur periode 2019–2024" adalah masa jabatan yang direncanakan. Kalau dokumen lain menyebut tanggal berhenti yang nyata (mis. diberhentikan pada 2023), tanggal nyata yang dipakai.

**Pasal 4.5 – Tanggal tidak presisi.** Sebelum memakai pasal ini, cari dulu tanggal lengkap di bagian lain artikel atau di dokumen lain (artikel pilkada, pendahulu/penerus). Kalau tetap hanya ada tahun atau bulan (mis. "menjabat 2018–2023") dan as_of jatuh **di dalam** tahun/bulan pergantian itu, kamu tidak bisa memastikan. Beri `NOT_ENOUGH_EVIDENCE` dan tambahkan tag `tanggal_tidak_presisi`. Kalau as_of jelas di luar rentang (mis. "2018–2023" dan as_of November 2024), tahun saja sudah cukup.

**Pasal 4.6 – Batas data: 13 Desember 2026.** Korpus diambil pada 13 Desember 2026. Untuk as_of **sesudah** tanggal itu, labelnya **selalu `NOT_ENOUGH_EVIDENCE`**, walaupun dokumen menyebut masa jabatan yang masih berjalan (mis. "periode 2025–2030"). Korpus tidak bisa tahu apa yang terjadi sesudah tanggal pengambilan data, misalnya pemberhentian, pengunduran diri, atau kematian.

## 5. Kalau dokumen saling bertentangan

Korpus sengaja berisi dokumen yang tidak sepakat: artikel yang belum diperbarui, revisi lama, atau tanggal yang berbeda satu hari. Ikuti urutan ini:

**Pasal 5.1 – Tanggal eksplisit mengalahkan kalimat "saat ini".** Kalimat "X menjabat sebagai Y sejak 2019" tanpa tanggal selesai hanya menunjukkan X masih menjabat **pada saat artikel itu ditulis**. Kalau dokumen lain menyebut tanggal berhentinya X, atau tanggal penerusnya dilantik, tanggal itu yang dipakai.
*Contoh:* Artikel tokoh Idham Azis (TKH-00061) masih menulis "menjabat sebagai Kapolri sejak November 2019". Artikel Listyo Sigit Prabowo (TKH-00068) menulis "menjabat sebagai Kapolri sejak 27 Januari 2021 … menggantikan Jenderal Idham Azis". Jadi Idham Azis berhenti pada 27 Januari 2021, dan klaim untuk 18 November 2021 → `REFUTED`.

**Pasal 5.2 – Revisi lama (`REV-`) hanya berlaku sampai `rev_waktu`-nya.** Revisi lama adalah potret artikel pada tanggal `rev_waktu`. Kalimat "saat ini menjabat" di dalamnya hanya bukti untuk tanggal itu. Untuk as_of yang lebih baru, versi artikel yang lebih baru atau dokumen lain yang menang.
*Contoh:* REV-00001 (disimpan 5 November 2022) menulis "Gubernur Bali yang menjabat sejak 5 September 2018". Artikel terbaru TKH-00059 menulis "menjabat pada tahun 2018–2023 dan sejak 20 Februari 2025". Klaim "I Wayan Koster adalah Gubernur Bali" pada 3 November 2024 → `REFUTED`, karena tanggal itu jatuh di jeda antara dua masa jabatannya.

**Pasal 5.3 – Kalau sumber setara bertentangan, pakai yang lebih baru.** Kalau dua dokumen sama-sama menyebut tanggal eksplisit tetapi berbeda, pakai dokumen dengan `rev_waktu` lebih baru, lalu tambahkan tag `konflik` dan masukkan kedua `doc_id` sebagai bukti.

**Pasal 5.4 – Konflik yang menentukan hasil.** Kalau dua tanggal bertentangan dan as_of jatuh **tepat di antaranya** (mis. satu dokumen menyebut 10 November, yang lain 11 November, dan as_of = 10 November), beri `NOT_ENOUGH_EVIDENCE` dengan tag `konflik`.

## 6. Jabatan dan orang

**Pasal 6.1 – Penjabat (Pj) dan pelaksana tugas (Plt) dihitung menjabat.** Klaim tidak membedakan pejabat definitif dan sementara. Kalau dokumen menyebut X sebagai Pj Gubernur Aceh pada as_of, klaim "X adalah Gubernur Aceh" → `SUPPORTED`.

**Pasal 6.2 – Pejabat definitif yang dinonaktifkan.** Kalau dokumen hanya menyebut pejabat definitif "dinonaktifkan" atau "ditahan" tanpa tanggal pemberhentian, anggap dia masih menjabat sampai ada tanggal pemberhentian. Tambahkan tag `kasus_sulit`.

**Pasal 6.3 – Wakil bukan jabatan utama.** Wakil Gubernur ≠ Gubernur, Wakil Menteri ≠ Menteri, Wakil Presiden ≠ Presiden. Klaim "X adalah Gubernur" untuk orang yang saat itu Wakil Gubernur → `REFUTED`. Ini tidak berlaku bila dokumen menyebutnya Plt Gubernur (pasal 6.1).

**Pasal 6.4 – Nama jabatan yang berganti.** Nama kementerian berubah antar-kabinet, misalnya "Menteri Pendidikan dan Kebudayaan" menjadi "Menteri Pendidikan, Kebudayaan, Riset, dan Teknologi". Kalau hanya namanya yang berubah dan lembaganya sama, anggap jabatan yang sama. Kalau kementerian dipecah atau digabung sehingga jabatan di klaim tidak ada pada as_of, tambahkan tag `kasus_sulit` dan beri label sesuai dokumen.

**Pasal 6.5 – Rangkap jabatan.** Satu orang bisa memegang dua jabatan sekaligus. Nilai hanya jabatan yang disebut di klaim.

**Pasal 6.6 – Variasi nama.** Gelar, nama panggilan, atau ejaan sedikit berbeda (mis. "Mualem" = Muzakkir Manaf, "Jokowi" = Joko Widodo) dihitung sebagai orang yang sama bila dokumen menunjukkan bahwa itu orang yang sama.

## 7. Cara mengisi lembar

Setiap annotator punya file Excel sendiri: `data/anotasi/anotasi_A.xlsx` (A) dan `data/anotasi/anotasi_B.xlsx` (B). Kedua file dibuat dari `data/anotasi_test.csv` oleh `src/buat_lembar_anotasi.py`. Jangan edit `data/anotasi_test.csv` langsung.

| Sheet | Isi |
|---|---|
| `latihan` | 15 klaim kalibrasi (sama dengan Lampiran 1) |
| `anotasi` | 199 klaim test |
| `dokumen` | Daftar semua dokumen korpus (doc_id, judul, jenis, rev_waktu, url); bisa difilter |

Isi kolom yang berwarna kuning. Kolom `claim_id`, `klaim`, dan `as_of` jangan diubah.

| Kolom | Cara mengisi | Contoh |
|---|---|---|
| `label` | **Drop-down:** SUPPORTED / REFUTED / NOT_ENOUGH_EVIDENCE | `REFUTED` |
| `bukti_utama` | **Drop-down:** dokumen yang paling menentukan label. Untuk NEE tanpa bukti, pilih `NONE`. | `TKH-00068 \| Listyo Sigit Prabowo` |
| `bukti_pendukung_1`, `bukti_pendukung_2` | **Drop-down:** dokumen pendukung (boleh kosong) | `TKH-00061 \| Idham Azis` |
| `kutipan_bukti` | Salin kalimat dari bukti utama yang menentukan label (boleh dipotong dengan …) | `menjabat sebagai Kapolri sejak tanggal 27 Januari 2021 … menggantikan Jenderal Idham Azis` |
| `tag` | **Drop-down** (boleh kosong), lihat tabel di bawah. Kalau perlu lebih dari satu tag, tulis tag lainnya di `catatan`. | `konflik` |
| `catatan` | Bebas: nomor pasal yang dipakai, alasan singkat, keraguan | `pasal 5.1` |

Daftar drop-down bukti panjang (357 pilihan, urut doc_id). Cari doc_id dulu dengan `src/cari_korpus.py` atau di sheet `dokumen`. Setelah itu, di sel bukti ketik awal doc_id (mis. `TKH-0006`) supaya daftarnya menyempit. Cara ini berjalan di Excel 365 dan Google Sheets; di Excel versi lama, gulir daftarnya.

| Tag | Arti |
|---|---|
| `konflik` | Dokumen saling bertentangan (pasal 5) |
| `tanggal_tidak_presisi` | Dokumen hanya menyebut tahun/bulan (pasal 4.5) |
| `kasus_sulit` | Ragu walaupun sudah membaca pedoman, atau pasal 6.2/6.4 |
| `korpus_salah` | Korpus tampak berbeda dari fakta yang kamu tahu (pasal 2.2) |

**Pasal 7.1 – Isian wajib.**
- `SUPPORTED` dan `REFUTED` **wajib** punya `bukti_utama` (bukan `NONE`) dan `kutipan_bukti`.
- `kutipan_bukti` cukup **satu kalimat** (atau potongannya) yang memuat nama/jabatan/tanggal penentu label, bukan satu paragraf.
- `bukti_utama` adalah dokumen yang **paling menentukan** label. Contoh: kalau klaim REFUTED karena orang itu baru dilantik sesudah as_of, bukti utama adalah dokumen yang menyebut tanggal pelantikannya, bukan artikel pilkada tahun lain.
- `NONE` **hanya** boleh untuk `NOT_ENOUGH_EVIDENCE`. Klaim NEE yang tetap punya dokumen relevan (mis. pasal 4.5 atau 4.6) boleh mengisi bukti, tetapi tidak wajib.
- Tulis nomor pasal yang dipakai di `catatan`.

**Pasal 7.2 – Tag hanya kalau berpengaruh.** Isi `tag` hanya kalau masalahnya **memengaruhi** label. Contoh: dokumen hanya menyebut "2017–2022" tetapi as_of = Maret 2020 (jelas di tengah) → tidak perlu tag `tanggal_tidak_presisi`. Sebagian besar klaim tidak punya tag.

Simpan tetap sebagai **.xlsx**. Jangan ubah urutan baris, nama sheet, atau nama kolom (termasuk sel judul `claim_id` di A1).

## 8. Alur kerja

1. **Kalibrasi.** A dan B masing-masing melabeli 15 klaim kalibrasi di sheet `latihan` (sama dengan Lampiran 1), lalu membandingkan hasilnya dengan kunci di Lampiran 2. Bahas setiap perbedaan. Kalau ada pasal yang kurang jelas, perbaiki pedoman. Setelah itu ubah versi di atas menjadi **v1.0**. Sejak saat itu pedoman tidak diubah lagi.
2. **Anotasi terpisah.** Masing-masing mengisi 199 klaim test di sheet `anotasi` pada file Excel-nya sendiri. Jangan berdiskusi tentang klaim test sampai keduanya selesai. Perkiraan waktu: 2–3 menit per klaim, sekitar 7–10 jam per orang. Sebaiknya dicicil 40–50 klaim per sesi.
3. **Agreement.** Setelah keduanya selesai, Cohen's kappa dihitung dari kedua lembar. Target: κ ≥ 0,70.
4. **Adjudikasi.** Klaim dengan label berbeda dibahas bersama. Keputusannya dicatat di `data/anotasi/disagreement_log.csv` (kolom: `claim_id`, `label_A`, `label_B`, `keputusan`, `alasan`, `pasal`). Kalau tetap tidak sepakat, labelnya `NOT_ENOUGH_EVIDENCE` dengan tag `kasus_sulit`.
5. **Hasil.** Label akhir menjadi gold label. Kolom bukti dan kutipan menjadi `data/qrels.csv`. Bukti utama diberi relevance 2, bukti pendukung relevance 1, dan `NONE` relevance 0.

## 9. Klaim manual (tambahan v1.1)

Klaim manual ditulis tim, bukan dibuat dari template. Kalimatnya lebih bebas, bisa memuat beberapa keterangan sekaligus, dan sebagian tidak menyebut nama orang. Semua pasal 0–8 tetap berlaku. Bagian ini hanya menjelaskan hal yang tidak muncul di klaim template.

**Pasal 9.1 – Lembar dan file.** A mengisi `data/anotasi_manual/anotasi_manual_A.xlsx`, B mengisi `anotasi_manual_B.xlsx`. Kedua lembar dibuat dari `data/klaim_manual.csv` oleh `src/buat_lembar_anotasi_manual.py`. Isinya hanya sheet `anotasi` (38 klaim, urutan acak) dan `dokumen`. Tidak ada sheet `latihan`. Kolom dan cara mengisi sama dengan pasal 7. Selain file di pasal 3.1, file berikut **dilarang dibuka** selama anotasi: semua isi folder `data/draf_klaim_manual/` dan `docs/pedoman_klaim_manual.md` (pedoman untuk penulis klaim, memuat jawaban).

**Pasal 9.2 – Tanggal acuan adalah kolom `as_of`.** Kalimat klaim boleh memakai kata waktu bebas, misalnya "pertengahan 2021", "di akhir tahun", atau "pada hari kabinet X dilantik". Penulis klaim sudah menerjemahkannya ke kolom `as_of`, jadi nilai klaim pada tanggal `as_of`. Kalau kata waktu di kalimat jelas tidak cocok dengan `as_of`, tetap pakai `as_of`, beri tag `kasus_sulit`, dan jelaskan di `catatan`.

**Pasal 9.3 – Klaim dengan beberapa keterangan.** Kalimat bisa memuat lebih dari satu pernyataan, misalnya orang, jabatan, ditambah keterangan seperti "mantan …", "sejak …", "yang dulu menjadi …", atau "bukan A, melainkan B". Semua bagian dinilai:
- **`SUPPORTED`** hanya kalau **semua** bagian didukung korpus.
- **`REFUTED`** kalau **ada satu bagian** yang dibantah korpus, walaupun bagian lain benar.
- **`NOT_ENOUGH_EVIDENCE`** kalau tidak ada bagian yang dibantah, tetapi ada bagian yang tidak bisa dipastikan dari korpus (pasal 2.1).

Bukti utama adalah dokumen untuk bagian yang menentukan label. Dokumen untuk keterangan lain masuk ke bukti pendukung. Tulis di `catatan` bagian mana yang menentukan.

**Pasal 9.4 – Klaim multi-hop (orang tidak disebut namanya).** Sebagian klaim menyebut orangnya lewat deskripsi, misalnya "menteri yang menggantikan A", "gubernur periode 2022–2023", atau "kakak dari B". Kerjakan dua langkah:
1. **Langkah 1: cari siapa orangnya dari korpus.** Deskripsi dinilai pada waktu yang disebut **di deskripsi itu sendiri** (mis. "Kepala lembaga X pada 2019"), bukan pada `as_of`. Hanya korpus yang boleh dipakai, sama seperti pasal 2.1.
   - Kalau korpus tidak menyebut siapa orangnya, labelnya **`NOT_ENOUGH_EVIDENCE`** dengan bukti `NONE` atau dokumen yang paling dekat. Jangan menebak dari pengetahuan sendiri.
   - Kalau korpus memberi lebih dari satu calon dan tidak bisa dipilih, labelnya **`NOT_ENOUGH_EVIDENCE`** dengan tag `kasus_sulit`.
2. **Langkah 2: nilai klaim untuk orang itu** dengan pasal 0–8, termasuk pasal 4.6. Kalau as_of sesudah 13 Desember 2026, labelnya tetap NEE walaupun langkah 1 berhasil.

Isian lembar:
- `bukti_utama`: dokumen yang menentukan label di langkah 2.
- `bukti_pendukung_1`: dokumen yang menjawab langkah 1. Kalau satu dokumen menjawab keduanya, cukup isi `bukti_utama`.
- `kutipan_bukti`: kalimat dari bukti utama, seperti biasa.
- `catatan`: tulis siapa orang hasil langkah 1, mis. "langkah 1: A (TKH-…); pasal 4.2".

**Pasal 9.5 – Klaim yang dibalik.** Ada klaim yang bentuknya "jabatan Y pada tanggal T dipegang oleh orang yang …". Cari dulu siapa pemegang Y pada T, lalu cek apakah orang itu cocok dengan deskripsinya. Kalau tidak cocok, labelnya `REFUTED`. Pasal 9.3 dan 9.4 tetap berlaku.

**Pasal 9.6 – Alur kerja klaim manual.**
1. Baca bagian 9 ini. Tidak ada kalibrasi baru, karena A dan B sudah berkalibrasi dengan v1.0.
2. **Anotasi terpisah**, tanpa berdiskusi sampai keduanya selesai. Perkiraan waktu 3–5 menit per klaim, sekitar 2–3 jam per orang.
3. **Agreement:** `.venv/bin/python src/hitung_kappa.py --a <lembar_A> --b <lembar_B>`. Target κ ≥ 0,70. Simpan lembar yang sudah diisi di `data/anotasi_manual/hasil/`.
4. **Adjudikasi** seperti pasal 8 langkah 4. Keputusannya dicatat di `data/anotasi_manual/disagreement_log_manual.csv`.
5. **Hasil** ditulis ke file baru: `data/gold_manual.csv` dan `data/qrels_manual.csv`. `gold_test.csv` dan `qrels.csv` tidak diubah.

---

## Lampiran 1 – Klaim kalibrasi (dari split train)

Labeli dulu tanpa melihat Lampiran 2.

| No | claim_id | Klaim | as_of |
|---|---|---|---|
| 1 | C-00263 | Wishnutama adalah Menteri Pariwisata dan Ekonomi Kreatif. | 2 Oktober 2020 |
| 2 | C-00180 | Anies Baswedan adalah Gubernur DKI Jakarta. | 5 Maret 2020 |
| 3 | C-00313 | Gubernur Sumatera Barat dijabat oleh Mahyeldi. | 13 Maret 2021 |
| 4 | C-00148 | Gubernur DKI Jakarta dijabat oleh Joko Widodo. | 20 Agustus 2014 |
| 5 | C-00002 | Safrizal ZA adalah Gubernur Aceh. | 17 Juni 2025 |
| 6 | C-00069 | Jaksa Agung dijabat oleh Muhammad Prasetyo. | 14 Januari 2020 |
| 7 | C-00005 | Presiden Republik Indonesia dijabat oleh Erzaldi Rosman Djohan. | 30 November 2025 |
| 8 | C-00049 | Menteri Perdagangan dijabat oleh Pramono Anung. | 30 Agustus 2014 |
| 9 | C-00023 | Ali Baal Masdar adalah Gubernur Sulawesi Barat. | 21 November 2022 |
| 10 | C-00112 | Muzakkir Manaf adalah Gubernur Aceh. | 6 Desember 2024 |
| 11 | C-00621 | Gubernur Maluku Utara dijabat oleh Abdul Ghani Kasuba. | 29 Mei 2026 |
| 12 | C-00564 | Gubernur Bali dijabat oleh I Wayan Koster. | 3 November 2024 |
| 13 | C-00642 | Yulius Selvanus adalah Gubernur Sulawesi Utara. | 22 Juli 2029 |
| 14 | C-00331 | Gubernur Papua Selatan dijabat oleh Apolo Safanpo. | 29 Agustus 2027 |
| 15 | C-00411 | Teguh Setyabudi menjabat sebagai Gubernur DKI Jakarta. | 18 November 2024 |

<br><br><br><br><br><br>

## Lampiran 2 – Kunci kalibrasi (buka setelah selesai)

| No | Label | Alasan singkat | Pasal |
|---|---|---|---|
| 1 | SUPPORTED | TKH-00145: menteri pada Kabinet Indonesia Maju 2019–2020, direshuffle 22 Desember 2020 (sesudah as_of) | 4.2 |
| 2 | SUPPORTED | Gubernur DKI 2017–2022 | – |
| 3 | SUPPORTED | Kalimat pertama TKH-00073 hanya menyebut "sejak 2021" (as_of juga 2021), tetapi di bagian bawah artikel yang sama dan di PIL-00295 ada "dilantik … pada 25 Februari 2021" | 4.1, 4.5 |
| 4 | SUPPORTED | TKH-00065: Gubernur DKI 2012–2014, dilantik menjadi Presiden 20 Oktober 2014; TKH-00030: Basuki menggantikan Jokowi "yang telah dilantik menjadi Presiden". Jadi Jokowi masih gubernur pada Agustus 2014 | 4.5 |
| 5 | REFUTED | Safrizal hanya Pj Gubernur Aceh sampai Februari 2025; sesudahnya Muzakkir Manaf | 6.1 |
| 6 | REFUTED | Prasetyo Jaksa Agung 2014–2019; Januari 2020 sudah diganti | – |
| 7 | REFUTED | Presiden pada November 2025 adalah Prabowo Subianto | – |
| 8 | REFUTED | Menteri Perdagangan pada 2014 adalah Muhammad Lutfi, bukan Pramono Anung | – |
| 9 | NOT_ENOUGH_EVIDENCE | TKH-00013: "periode 2017-2022"; TKH-00009: Akmal Malik "Penjabat Gubernur Sulawesi Barat periode 2022–2023". Keduanya hanya menyebut tahun, dan as_of jatuh di tahun pergantian (2022). **Catatan:** label otomatis untuk klaim ini adalah REFUTED (di dunia nyata Akmal Malik dilantik 12 Mei 2022), tetapi korpus tidak memuat tanggal itu. Contoh beda label korpus dan label Wikidata | 4.5, 2.1 |
| 10 | REFUTED | Menang Pilkada 2024, tetapi baru menjabat 12 Februari 2025 (TKH-00084) | 4.3 |
| 11 | REFUTED | Revisi lama REV-00017 (2023) menulis "periode 2014–2019 dan 2019–2024", tetapi artikel terbaru TKH-00000 menunjukkan masa jabatannya berakhir 2023 dan ia wafat Maret 2025 | 4.4, 5.2 |
| 12 | REFUTED | TKH-00059: "2018–2023 dan sejak 20 Februari 2025"; November 2024 ada di jeda | 5.2 |
| 13 | NOT_ENOUGH_EVIDENCE | as_of 2029 sesudah batas data 13 Desember 2026 | 4.6 |
| 14 | NOT_ENOUGH_EVIDENCE | as_of 2027 sesudah batas data | 4.6 |
| 15 | NOT_ENOUGH_EVIDENCE | Nama Teguh Setyabudi tidak ada di korpus sama sekali (walaupun di dunia nyata ia Pj Gubernur DKI saat itu) | 2.1 |

## Riwayat versi

| Versi | Tanggal | Perubahan |
|---|---|---|
| v0.1 | 2026-12-15 | Draf awal sebelum kalibrasi |
| v1.0 | 2026-12-17 | Setelah kalibrasi (A–B sepakat 11/15, κ = 0,57; 4 beda semuanya NEE, disepakati sesuai kunci). Tambah bagian 0 (cek cepat), pasal 7.1 (isian wajib), pasal 7.2 (tag hanya kalau berpengaruh). Pedoman dibekukan. |
| v1.1 | 2026-12-19 | Tambah bagian 9 (klaim manual: kalimat bebas, beberapa keterangan, multi-hop, klaim dibalik, alur kerja) dan satu kalimat rujukan di bagian 0. Pasal 0–8 tidak diubah, jadi anotasi 199 klaim test dengan v1.0 tetap berlaku. Versi v1.0 ada di git (commit 9902eb0, SHA-256 di `data/manifest_anotasi.json`). |
