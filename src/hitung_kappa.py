"""
Hitung Cohen's kappa antara annotator A dan B (sheet `anotasi`, 199 klaim test).

Cara pakai (dari folder IR/):
    python src/hitung_kappa.py
    python src/hitung_kappa.py --a path/anotasi_A.xlsx --b path/anotasi_B.xlsx

Script ini hanya MEMBACA file Excel, tidak mengubah apa pun.
"""

import argparse
import warnings
from collections import Counter
from pathlib import Path

import openpyxl

# File hasil Google Sheets punya aturan drop-down yang tidak dikenali openpyxl;
# peringatannya tidak penting karena kita hanya membaca.
warnings.filterwarnings("ignore", category=UserWarning, module="openpyxl")

FOLDER_HASIL = Path(__file__).resolve().parent.parent / "data" / "anotasi" / "hasil"
DAFTAR_LABEL = ["SUPPORTED", "REFUTED", "NOT_ENOUGH_EVIDENCE"]


def baca_anotasi(path_file):
    """Baca sheet `anotasi` dan kembalikan list dict (satu dict per klaim)."""
    wb = openpyxl.load_workbook(path_file, read_only=True)
    baris = list(wb["anotasi"].iter_rows(values_only=True))
    kolom = list(baris[0])
    hasil = [dict(zip(kolom, b)) for b in baris[1:] if b and b[0]]
    wb.close()
    return hasil


def cohens_kappa(label_a, label_b):
    """Kappa = (p_o - p_e) / (1 - p_e).

    p_o = proporsi klaim yang labelnya sama (kesepakatan teramati).
    p_e = peluang sama secara kebetulan, dari sebaran label masing-masing annotator.
    """
    n = len(label_a)
    p_o = sum(a == b for a, b in zip(label_a, label_b)) / n
    hitung_a, hitung_b = Counter(label_a), Counter(label_b)
    p_e = sum((hitung_a[l] / n) * (hitung_b[l] / n) for l in set(label_a) | set(label_b))
    kappa = (p_o - p_e) / (1 - p_e) if p_e < 1 else 1.0
    return kappa, p_o, p_e


def main():
    parser = argparse.ArgumentParser(description="Hitung Cohen's kappa annotator A vs B")
    parser.add_argument("--a", default=FOLDER_HASIL / "anotasi_A_selesai.xlsx")
    parser.add_argument("--b", default=FOLDER_HASIL / "anotasi_B_selesai.xlsx")
    args = parser.parse_args()

    data_a = baca_anotasi(args.a)
    data_b = baca_anotasi(args.b)

    # Cek dasar: jumlah dan urutan claim_id harus sama
    id_a = [d["claim_id"] for d in data_a]
    id_b = [d["claim_id"] for d in data_b]
    if id_a != id_b:
        raise SystemExit("❌ Urutan/jumlah claim_id A dan B berbeda. Cek file-nya dulu.")

    label_a = [str(d["label"] or "").strip() for d in data_a]
    label_b = [str(d["label"] or "").strip() for d in data_b]
    kosong = [i for i, (a, b) in zip(id_a, zip(label_a, label_b)) if not a or not b]
    if kosong:
        raise SystemExit(f"❌ Ada {len(kosong)} label kosong, mis. {kosong[:5]}")

    kappa, p_o, p_e = cohens_kappa(label_a, label_b)
    n = len(label_a)
    sama = sum(a == b for a, b in zip(label_a, label_b))

    print(f"Jumlah klaim       : {n}")
    print(f"Sebaran label A    : {dict(Counter(label_a))}")
    print(f"Sebaran label B    : {dict(Counter(label_b))}")
    print(f"Label sama         : {sama}/{n} (p_o = {p_o:.3f})")
    print(f"Sama karena kebetulan (p_e) : {p_e:.3f}")
    print(f"Cohen's kappa      : {kappa:.3f}  ->  {'LULUS' if kappa >= 0.70 else 'BELUM LULUS'} (target >= 0,70)")

    # Matriks kebingungan: baris = A, kolom = B
    print("\nMatriks (baris = A, kolom = B):")
    singkat = {"SUPPORTED": "SUP", "REFUTED": "REF", "NOT_ENOUGH_EVIDENCE": "NEE"}
    print("        " + "".join(f"{singkat[l]:>6}" for l in DAFTAR_LABEL))
    for la in DAFTAR_LABEL:
        isi = [sum(1 for a, b in zip(label_a, label_b) if a == la and b == lb) for lb in DAFTAR_LABEL]
        print(f"  {singkat[la]:<6}" + "".join(f"{x:>6}" for x in isi))

    # Daftar klaim yang labelnya berbeda (bahan adjudikasi)
    print("\nKlaim yang labelnya berbeda:")
    for d_a, d_b in zip(data_a, data_b):
        if str(d_a["label"]).strip() != str(d_b["label"]).strip():
            print(f"  {d_a['claim_id']} | {d_a['klaim']} | as_of {d_a['as_of']}")
            print(f"      A: {d_a['label']:<20}  B: {d_b['label']}")


if __name__ == "__main__":
    main()
