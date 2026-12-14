"""Membuat lembar anotasi Excel (.xlsx) dengan drop-down untuk annotator A dan B.

Drop-down mencegah salah ketik (typo, huruf besar/kecil) pada kolom label, bukti, dan tag.

Sumber:
  - data/anotasi_test.csv       -> 199 klaim test (tanpa label)
  - data/korpus_retrieval.jsonl -> daftar doc_id untuk drop-down bukti
  - data/klaim.csv              -> HANYA kolom claim_id, klaim, as_of_teks, split untuk 15 klaim latihan (train)

Hasil:
  data/anotasi/anotasi_A.xlsx, data/anotasi/anotasi_B.xlsx

Jalankan dari folder proyek:  .venv/bin/python src/buat_lembar_anotasi.py
"""
import json
from pathlib import Path

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.worksheet.datavalidation import DataValidation

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
OUT = DATA / "anotasi"

# 15 klaim latihan dari split train (sama dengan Lampiran 1 pedoman_anotasi.md)
ID_LATIHAN = ["C-00263", "C-00180", "C-00313", "C-00148", "C-00002", "C-00069", "C-00005", "C-00049",
              "C-00023", "C-00112", "C-00621", "C-00564", "C-00642", "C-00331", "C-00411"]

LABEL = ["SUPPORTED", "REFUTED", "NOT_ENOUGH_EVIDENCE"]
TAG = ["konflik", "tanggal_tidak_presisi", "kasus_sulit", "korpus_salah"]

# (nama kolom, lebar, diisi annotator?)
KOLOM = [
    ("claim_id", 10, False),
    ("klaim", 55, False),
    ("as_of", 17, False),
    ("label", 24, True),
    ("bukti_utama", 38, True),
    ("bukti_pendukung_1", 38, True),
    ("bukti_pendukung_2", 38, True),
    ("kutipan_bukti", 55, True),
    ("tag", 20, True),
    ("catatan", 35, True),
]

ISI_KUNING = PatternFill("solid", fgColor="FFFCEB")  # kuning sangat muda
GARIS = Side(style="thin", color="BFBFBF")
BINGKAI = Border(left=GARIS, right=GARIS, top=GARIS, bottom=GARIS)
ISI_HEADER = PatternFill("solid", fgColor="D9E1F2")


def pilihan_dokumen():
    """Pilihan bukti: 'NONE' lalu 'doc_id | judul' (revisi lama diberi tanggal revisinya)."""
    pilihan = []
    with open(DATA / "korpus_retrieval.jsonl", encoding="utf-8") as f:
        for baris in f:
            d = json.loads(baris)
            teks = f"{d['doc_id']} | {d['judul']}"
            if d["jenis"] == "revisi_lama":
                teks += f" (revisi {d['rev_waktu'][:10]})"
            pilihan.append((teks, d))
    return pilihan


def tulis_header(ws, kolom):
    for j, (nama, lebar) in enumerate(kolom, start=1):
        sel = ws.cell(row=1, column=j, value=nama)
        sel.font = Font(bold=True)
        sel.fill = ISI_HEADER
        sel.border = BINGKAI
        ws.column_dimensions[sel.column_letter].width = lebar


def isi_lembar(ws, klaim, n_pilihan):
    """Menulis klaim ke satu sheet dan memasang drop-down."""
    tulis_header(ws, [(nama, lebar) for nama, lebar, _ in KOLOM])
    for i, r in enumerate(klaim.itertuples(), start=2):
        ws.cell(row=i, column=1, value=r.claim_id)
        ws.cell(row=i, column=2, value=r.klaim)
        ws.cell(row=i, column=3, value=r.as_of_teks)
        for j, (_, _, diisi) in enumerate(KOLOM, start=1):
            ws.cell(row=i, column=j).alignment = Alignment(wrap_text=True, vertical="top")
            ws.cell(row=i, column=j).border = BINGKAI
            if diisi:
                ws.cell(row=i, column=j).fill = ISI_KUNING
    akhir = len(klaim) + 1
    ws.freeze_panes = "D2"

    dv_label = DataValidation(type="list", formula1='"' + ",".join(LABEL) + '"', allow_blank=True,
                              showErrorMessage=True, errorTitle="Label tidak valid",
                              error="Pilih SUPPORTED, REFUTED, atau NOT_ENOUGH_EVIDENCE.")
    dv_bukti = DataValidation(type="list", formula1=f"dokumen!$A$2:$A${n_pilihan + 1}", allow_blank=True,
                              showErrorMessage=True, errorTitle="doc_id tidak valid",
                              error="Pilih dari daftar (lihat sheet 'dokumen').")
    dv_tag = DataValidation(type="list", formula1='"' + ",".join(TAG) + '"', allow_blank=True,
                            showErrorMessage=True, errorTitle="Tag tidak valid",
                            error="Pilih salah satu tag; tag lain tulis di catatan.")
    for dv in (dv_label, dv_bukti, dv_tag):
        ws.add_data_validation(dv)
    dv_label.add(f"D2:D{akhir}")
    dv_bukti.add(f"E2:G{akhir}")
    dv_tag.add(f"I2:I{akhir}")


def buat_workbook(test, latihan, pilihan):
    wb = Workbook()
    ws_latihan = wb.active
    ws_latihan.title = "latihan"
    isi_lembar(ws_latihan, latihan, len(pilihan) + 1)
    isi_lembar(wb.create_sheet("anotasi"), test, len(pilihan) + 1)

    ws_dok = wb.create_sheet("dokumen")
    tulis_header(ws_dok, [("pilihan", 60), ("doc_id", 12), ("judul", 45), ("jenis", 13),
                          ("rev_waktu", 22), ("url", 60)])
    ws_dok.cell(row=2, column=1, value="NONE")
    ws_dok.cell(row=2, column=3, value="(tidak ada bukti di korpus)")
    for i, (teks, d) in enumerate(pilihan, start=3):
        for j, v in enumerate([teks, d["doc_id"], d["judul"], d["jenis"], d["rev_waktu"], d["url"]], start=1):
            ws_dok.cell(row=i, column=j, value=v)
    ws_dok.freeze_panes = "A2"
    ws_dok.auto_filter.ref = f"A1:F{len(pilihan) + 2}"
    return wb


def main():
    test = pd.read_csv(DATA / "anotasi_test.csv")
    semua = pd.read_csv(DATA / "klaim.csv", usecols=["claim_id", "klaim", "as_of_teks", "split"])
    latihan = semua.set_index("claim_id").loc[ID_LATIHAN].reset_index()
    assert (latihan.split == "train").all(), "klaim latihan harus dari split train"
    pilihan = pilihan_dokumen()

    OUT.mkdir(parents=True, exist_ok=True)
    for nama in ("A", "B"):
        jalur = OUT / f"anotasi_{nama}.xlsx"
        buat_workbook(test, latihan, pilihan).save(jalur)
        print(f"Tersimpan: {jalur.relative_to(ROOT)}  (latihan {len(latihan)}, anotasi {len(test)}, "
              f"pilihan bukti {len(pilihan) + 1})")


if __name__ == "__main__":
    main()
