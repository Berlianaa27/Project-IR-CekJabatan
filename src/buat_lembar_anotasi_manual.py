"""Membekukan klaim manual dan membuat lembar anotasi blind (.xlsx) untuk annotator A dan B.

Format lembar sama dengan src/buat_lembar_anotasi.py (drop-down label, bukti, tag), tetapi:
  - tanpa sheet latihan (annotator sudah berlatih di anotasi 199 klaim test);
  - kolom tipe, jabatan, dan catatan_edit TIDAK ditampilkan (supaya tetap blind);
  - urutan klaim diacak (seed 42) supaya klaim satu tipe tidak berkumpul.

Sumber:
  - data/draf_klaim_manual/klaim_manual_draf.csv -> klaim yang sudah diedit (tanpa label)
  - data/korpus_retrieval.jsonl                  -> daftar doc_id untuk drop-down bukti

Hasil:
  - data/klaim_manual.csv                            -> klaim manual beku (tanpa label)
  - data/anotasi_manual/anotasi_manual_A.xlsx, _B.xlsx
  - data/manifest_klaim_manual.json                  -> SHA-256 semua file di atas

Jalankan dari folder proyek:  .venv/bin/python src/buat_lembar_anotasi_manual.py
"""
import hashlib
import json
import sys
from datetime import date
from pathlib import Path

import pandas as pd
from openpyxl import Workbook

sys.path.insert(0, str(Path(__file__).resolve().parent))
from buat_lembar_anotasi import isi_lembar, pilihan_dokumen, tulis_header  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
DRAF = DATA / "draf_klaim_manual" / "klaim_manual_draf.csv"
KLAIM_MANUAL = DATA / "klaim_manual.csv"
OUT = DATA / "anotasi_manual"
MANIFEST = DATA / "manifest_klaim_manual.json"
KOLOM_BEKU = ["claim_id", "klaim", "as_of", "as_of_teks", "tipe", "jabatan"]
TIPE_SAH = {"manual_bebas", "manual_multihop", "manual_konflik"}
SEED = 42


def sha256(jalur):
    return hashlib.sha256(Path(jalur).read_bytes()).hexdigest()


def periksa(df):
    """Cek format sebelum dibekukan; hentikan kalau ada yang salah."""
    salah = []
    if df.claim_id.duplicated().any():
        salah.append(f"claim_id ganda: {df.claim_id[df.claim_id.duplicated()].tolist()}")
    if not df.tipe.isin(TIPE_SAH).all():
        salah.append(f"tipe tidak sah: {df.tipe[~df.tipe.isin(TIPE_SAH)].tolist()}")
    if pd.to_datetime(df.as_of, format="%Y-%m-%d", errors="coerce").isna().any():
        salah.append("ada as_of yang bukan YYYY-MM-DD")
    usul_hapus = df.claim_id[df.catatan_edit.fillna("").str.contains("USUL HAPUS")].tolist()
    if usul_hapus:
        salah.append(f"masih ada USUL HAPUS yang belum diputuskan: {usul_hapus}")
    if salah:
        sys.exit("Klaim belum bisa dibekukan:\n- " + "\n- ".join(salah))


def bekukan(df):
    """Tulis data/klaim_manual.csv; tidak menimpa versi yang isinya berbeda."""
    baru = df[KOLOM_BEKU].to_csv(index=False, lineterminator="\n")
    if KLAIM_MANUAL.exists() and KLAIM_MANUAL.read_text(encoding="utf-8") != baru:
        sys.exit(f"{KLAIM_MANUAL.relative_to(ROOT)} sudah ada dengan isi berbeda. "
                 "Jangan ditimpa: buat versi baru (mis. klaim_manual_v2.csv).")
    KLAIM_MANUAL.write_text(baru, encoding="utf-8")


def main():
    df = pd.read_csv(DRAF, dtype=str)
    periksa(df)
    bekukan(df)

    acak = df.sample(frac=1, random_state=SEED).reset_index(drop=True)
    pilihan = pilihan_dokumen()
    OUT.mkdir(parents=True, exist_ok=True)
    hasil = {}
    for nama in ("A", "B"):
        wb = Workbook()
        ws = wb.active
        ws.title = "anotasi"
        isi_lembar(ws, acak, len(pilihan) + 1)
        ws_dok = wb.create_sheet("dokumen")
        tulis_header(ws_dok, [("pilihan", 60), ("doc_id", 12), ("judul", 45), ("jenis", 13),
                              ("rev_waktu", 22), ("url", 60)])
        ws_dok.cell(row=2, column=1, value="NONE")
        ws_dok.cell(row=2, column=3, value="(tidak ada bukti di korpus)")
        for i, (teks, d) in enumerate(pilihan, start=3):
            for j, v in enumerate([teks, d["doc_id"], d["judul"], d["jenis"], d["rev_waktu"], d["url"]],
                                  start=1):
                ws_dok.cell(row=i, column=j, value=v)
        ws_dok.freeze_panes = "A2"
        ws_dok.auto_filter.ref = f"A1:F{len(pilihan) + 2}"
        jalur = OUT / f"anotasi_manual_{nama}.xlsx"
        wb.save(jalur)
        hasil[str(jalur.relative_to(ROOT))] = sha256(jalur)
        print(f"Tersimpan: {jalur.relative_to(ROOT)}  (klaim {len(acak)}, pilihan bukti {len(pilihan) + 1})")

    manifest = {
        "dibuat": date.today().isoformat(),
        "keterangan": "Klaim manual Tahap 3 (tanpa label).",
        "pedoman": {
            "docs/pedoman_anotasi.md": sha256(ROOT / "docs" / "pedoman_anotasi.md"),
            "docs/pedoman_klaim_manual.md": sha256(ROOT / "docs" / "pedoman_klaim_manual.md"),
        },
        "klaim": {str(KLAIM_MANUAL.relative_to(ROOT)): sha256(KLAIM_MANUAL)},
        "lembar_anotasi": hasil,
        "urutan_acak_seed": SEED,
        "jumlah_klaim": len(df),
        "jumlah_per_tipe": df.tipe.value_counts().sort_index().to_dict(),
    }
    MANIFEST.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Tersimpan: {MANIFEST.relative_to(ROOT)}  {manifest['jumlah_per_tipe']}")


if __name__ == "__main__":
    main()
