# Draf klaim manual (38 klaim) – sudah dibekukan 19 Des 2026

Draf disusun dari `data/korpus_retrieval.jsonl`. Semua jabatan berasal dari kantor split **test**, dan tidak ada klaim yang menduplikasi klaim test otomatis.

| File | Isi | Siapa yang boleh membuka |
| --- | --- | --- |
| `klaim_manual_draf.csv` | 38 klaim tanpa label (13 `manual_bebas`, 13 `manual_multihop`, 12 `manual_konflik`), riwayat edit di `catatan_edit` | Annotator A dan B |
| `kunci_usulan_JANGAN_DIBUKA.csv` | Usulan label, doc_id, kutipan (sudah dicek ada di korpus), alasan | Baru dibuka **sesudah** anotasi blind selesai, untuk dibandingkan |
| `pembuat_draf_BERISI_KUNCI.py` | Script pembuat kedua file di atas (berisi label) | Sama dengan kunci |

Aturan menulis dan mengedit klaim: `docs/pedoman_klaim_manual.md`.

## Langkah berikutnya
1. ~~Edit klaim~~ (selesai). Klaim beku: `data/klaim_manual.csv` (SHA-256 di `data/manifest_klaim_manual.json`). `klaim.csv` tidak diubah.
2. Anotasi blind: A mengisi `data/anotasi_manual/anotasi_manual_A.xlsx`, B mengisi `..._B.xlsx` (dibuat oleh `src/buat_lembar_anotasi_manual.py`). Jangan buka file ini (`draf_klaim_manual/`) selama anotasi.
3. Kappa: `.venv/bin/python src/hitung_kappa.py --a <A_selesai.xlsx> --b <B_selesai.xlsx>`, lalu adjudikasi, gold label, dan qrels (pedoman anotasi v1.1, bagian 9). Bandingkan dengan `kunci_usulan_JANGAN_DIBUKA.csv` baru sesudah gold final.
4. Di laporan, sebutkan bahwa draf awal klaim manual dibantu AI lalu diedit tim.
