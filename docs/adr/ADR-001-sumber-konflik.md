# ADR-001 – Sumber kedua untuk kasus konflik

- **Status:** Diterima
- **Tanggal:** 2026-12-14
- **Konteks:** Case C (TBP) mewajibkan "cross referensi, dua sumber yang bertentangan". Sistem hanya boleh membaca `korpus_retrieval.jsonl` (Wikipedia). Wikidata tidak ada di korpus, sehingga konflik Wikidata vs Wikipedia tidak dapat diamati sistem.

## Pilihan yang dipertimbangkan

| Opsi | Kelebihan | Kekurangan |
| --- | --- | --- |
| A. Wikidata vs Wikipedia | Data sudah ada (5 kasus di `koreksi_fakta_manual.csv`) | Sisi Wikidata tidak ada di korpus retrieval, jadi tidak bisa diuji pada sistem |
| B. Konflik antar-dokumen Wikipedia | Kedua sisi ada di korpus; tanpa data baru | Hanya ±3 kasus (Hadi Tjahjanto, Budi Santoso, Gibran), terlalu sedikit untuk slice konflik (A6) |
| C. Revisi lama vs revisi baru Wikipedia | Legal (CC BY-SA 4.0), ber-`revid`; paling sesuai tema temporal; jumlah kasus dapat diatur | Perlu pengambilan data tambahan |
| D. Keppres / situs resmi | Otoritas tertinggi | PDF perlu diproses manual; sebagian situs memblokir bot (dilarang diakali) |

## Keputusan

B + C. Konflik diuji dari dokumen yang sama-sama ada di korpus:

1. Konflik antar-dokumen Wikipedia (artikel tokoh vs artikel kabinet/jabatan).
2. Revisi lama Wikipedia: untuk sejumlah tokoh yang masa jabatannya selesai dalam rentang data, diambil revisi saat ia masih menjabat. Disimpan di `data/korpus_revisi.jsonl` beserta `revid` dan `rev_waktu`, lalu digabung ke `korpus_retrieval.jsonl`.

Wikidata (opsi A) tetap dipakai sebagai cross-reference saat menentukan gold label, tetapi tidak menjadi bukti bagi sistem.

## Konsekuensi

- Setiap dokumen membawa `rev_waktu`; sistem harus memilih bukti yang sesuai `as_of` (bukti dari revisi yang lebih baru tidak otomatis menang bila `as_of` lebih lama).
- Slice "conflict" pada ablation A6 berisi klaim yang buktinya berbeda antara revisi lama dan baru, ditambah konflik antar-dokumen.
- Klaim NOT_ENOUGH_EVIDENCE harus memeriksa nama tokoh juga di `korpus_revisi.jsonl`.
