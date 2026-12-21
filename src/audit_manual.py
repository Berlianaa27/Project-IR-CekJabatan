"""Tahap 5: lembar cek manual audit halusinasi (sampel 20 jawaban per konfigurasi, test) + rekap hasilnya.

Masukan: runs/hasil/audit_sampel_manual_test.csv (dari src/fairness_audit.py). Berkas lama itu kehilangan kolom
"konfigurasi" (bug pandas 3 di groupby.apply, sudah diperbaiki di fairness_audit.py). Kolom itu dipulihkan di sini
dengan mengulang pengambilan sampel yang sama (seed 42) lalu dicek ulang: isi tiap baris (verdict, alasan, bukti)
harus sama persis dengan output run1 konfigurasi tersebut. Berkas lama tidak ditimpa.

Keluaran perintah "buat":
  runs/hasil/audit_sampel_manual_test_v2.csv      sampel + kolom konfigurasi
  runs/hasil/lembar_audit_halusinasi.xlsx         lembar isian (drop-down), sheet: petunjuk, audit, ringkasan
Keluaran perintah "rekap" (membaca lembar yang sudah diisi, TIDAK menyimpan ulang xlsx):
  runs/hasil/audit_manual_hasil_test.csv          persentase per konfigurasi, untuk laporan bagian 5.8

Hanya untuk evaluasi (membaca gold); bukan bagian sistem.

Menjalankan:
    .venv/bin/python src/audit_manual.py buat
    .venv/bin/python src/audit_manual.py rekap
    .venv/bin/python src/audit_manual.py rekap --lembar ~/Downloads/lembar_audit_halusinasi.xlsx
"""
import argparse
import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
HASIL = ROOT / "runs" / "hasil"
SAMPEL_LAMA = HASIL / "audit_sampel_manual_test.csv"
SAMPEL_BARU = HASIL / "audit_sampel_manual_test_v2.csv"
LEMBAR = HASIL / "lembar_audit_halusinasi.xlsx"
REKAP = HASIL / "audit_manual_hasil_test.csv"

KONFIGURASI = ["b0", "b1", "b2", "b3", "b4", "b5v3", "b6"]
NAMA_SISTEM = {"b0": "B0 LLM polos", "b1": "B1 prompt", "b2": "B2 RAG BM25", "b3": "B3 hybrid",
               "b4": "B4 self-corrective", "b5v3": "B5 LoRA v3", "b6": "B6 agentic"}
PILIHAN_KUTIPAN = ["ya", "tidak", "tidak ada"]
PILIHAN_TANGGAL = ["ya", "tidak"]


# ================================================================ pemulihan kolom konfigurasi
def baca_run1(konf):
    """{claim_id: output} dari runs/<konf>_test_run1.jsonl."""
    hasil = {}
    with open(ROOT / "runs" / f"{konf}_test_run1.jsonl", encoding="utf-8") as f:
        for baris in f:
            d = json.loads(baris)
            hasil[d["claim_id"]] = d.get("output") or {}
    return hasil


def pulihkan_konfigurasi():
    """Mengembalikan sampel lama + kolom konfigurasi, setelah dua pengecekan."""
    lama = pd.read_csv(SAMPEL_LAMA, dtype=str, keep_default_na=False)
    gold = set(pd.read_csv(ROOT / "data" / "gold_test.csv", dtype=str).claim_id)
    run1 = {k: baca_run1(k) for k in KONFIGURASI}

    # cek 1: ulang pengambilan sampel fairness_audit.py (urutan run1, hanya klaim ber-gold, seed 42)
    semua = pd.DataFrame([{"konfigurasi": k, "claim_id": c} for k in KONFIGURASI for c in run1[k] if c in gold])
    ulang = pd.concat([d.sample(n=min(20, len(d)), random_state=42) for _, d in semua.groupby("konfigurasi")])
    if list(ulang.claim_id) != list(lama.claim_id):
        sys.exit("GAGAL: sampel ulang tidak sama dengan audit_sampel_manual_test.csv. Kolom konfigurasi tidak dipulihkan.")
    lama.insert(0, "konfigurasi", list(ulang.konfigurasi))

    # cek 2: isi tiap baris harus sama persis dengan output run1 konfigurasi itu
    for r in lama.itertuples():
        out = run1[r.konfigurasi][r.claim_id]
        bukti = (out.get("evidence_for") or []) + (out.get("evidence_against") or [])
        sama = ((out.get("verdict") or "") == r.verdict and (out.get("alasan") or "") == r.alasan
                and json.dumps(bukti, ensure_ascii=False)[:1500] == r.bukti)
        if not sama:
            sys.exit(f"GAGAL: baris {r.claim_id} tidak cocok dengan output {r.konfigurasi} run1.")
    return lama, run1


# ================================================================ lembar Excel
def judul_dokumen():
    with open(ROOT / "data" / "korpus_retrieval.jsonl", encoding="utf-8") as f:
        return {d["doc_id"]: (d["judul"], d["jenis"]) for d in map(json.loads, f)}


def teks_bukti(out, judul):
    """Bukti yang dikutip sistem, ditulis per baris agar mudah dibaca di Excel."""
    baris = []
    for arah, kunci in (("MENDUKUNG", "evidence_for"), ("MEMBANTAH", "evidence_against")):
        for e in out.get(kunci) or []:
            if not isinstance(e, dict):
                baris.append(f"[{arah}] (format bukti rusak) {e}")
                continue
            doc = e.get("doc_id") or "?"
            nama = f"{judul[doc][0]} ({judul[doc][1]})" if doc in judul else "TIDAK ADA DI KORPUS"
            baris.append(f"[{arah}] {doc} = {nama}\n\"{e.get('kutipan') or ''}\"")
    return "\n\n".join(baris)


def terjemah_masalah(teks):
    """Kode masalah_otomatis -> kalimat bahasa Indonesia."""
    arti = {"doc_tidak_ada": "dokumen {} tidak ada di korpus",
            "kutipan_tidak_ada": "kutipan tidak ditemukan di dokumen {}",
            "tanggal_karangan": "tanggal {} di alasan tidak tertulis di bukti mana pun",
            "orang_karangan": "orang \"{}\" tidak ada di kalimat klaim"}
    hasil = []
    for bagian in filter(None, (b.strip() for b in teks.split(";"))):
        kode, _, isi = bagian.partition(":")
        hasil.append(arti.get(kode, kode + " {}").format(isi))
    return "\n".join(hasil)


PETUNJUK = [
    ("CEK MANUAL AUDIT HALUSINASI", True),
    ("Yang dinilai: JAWABAN SISTEM, bukan klaimnya. Pertanyaannya: apakah sistem mengarang bukti atau tanggal?", False),
    ("Isi hanya 3 kolom biru di sheet 'audit': kutipan_benar, tanggal_benar, catatan. Kolom lain jangan diubah.", False),
    ("", False),
    ("1. kutipan_benar", True),
    ("ya        = semua dokumen yang dikutip ADA di korpus, kutipannya memang tertulis di dokumen itu,", False),
    ("            DAN isinya membahas orang/jabatan di klaim (nyambung dengan jawaban).", False),
    ("tidak     = ada satu saja kutipan yang dikarang, dokumennya tidak ada, atau tidak nyambung", False),
    ("            (mis. orang lain, provinsi lain, jabatan lain).", False),
    ("tidak ada = sistem tidak mengutip bukti apa pun (sudah terisi otomatis, abu-abu).", False),
    ("", False),
    ("2. tanggal_benar", True),
    ("ya        = semua tanggal/tahun di kolom alasan tertulis di dokumen bukti, atau sama dengan as_of,", False),
    ("            atau sama dengan batas data 13 Desember 2026 (bukan karangan, walau ditandai mesin).", False),
    ("            Kalau alasan tidak menyebut tanggal sama sekali, isi ya (tidak ada tanggal karangan).", False),
    ("            Tanggal yang tertulis di dokumen tapi ditafsirkan salah tetap ya; tulis di catatan.", False),
    ("tidak     = ada tanggal/tahun di alasan yang tidak tertulis di bukti, atau salah.", False),
    ("", False),
    ("3. catatan", True),
    ("Wajib diisi kalau memilih 'tidak'. Singkat saja, mis. 'dokumen Maluku Utara, bukan Maluku'.", False),
    ("Kalau masalah_otomatis menyebut orang dikarang, tulis: 'orang dikarang: <nama>'.", False),
    ("", False),
    ("Cara cepat", True),
    ("- Kolom masalah_otomatis sudah menandai kesalahan kasar. Kalau terisi, hampir pasti jawabannya 'tidak'.", False),
    ("- Kalau kosong, cek apakah kutipan NYAMBUNG dengan klaim; ini yang tidak bisa dicek mesin.", False),
    ("- Untuk melihat isi dokumen, di terminal VS Code (folder IR):", False),
    ("      .venv/bin/python src/cari_korpus.py --doc TKH-00140", False),
    ("      .venv/bin/python src/cari_korpus.py \"Said Assagaff\" 2018", False),
    ("- Kolom gold dan verdict hanya informasi. Jawaban salah belum tentu halusinasi, dan jawaban benar bisa saja", False),
    ("  memakai kutipan karangan. Nilai kutipan dan tanggalnya saja.", False),
    ("", False),
    ("Setelah selesai: simpan file, lalu jalankan  .venv/bin/python src/audit_manual.py rekap", False),
    ("Panduan lengkap + contoh: docs/panduan_audit_halusinasi.md", False),
]


def buat_lembar(sampel, run1, timpa):
    from openpyxl import Workbook
    from openpyxl.formatting.rule import FormulaRule
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.worksheet.datavalidation import DataValidation

    if LEMBAR.exists() and not timpa:
        sys.exit(f"{LEMBAR.name} sudah ada (mungkin sudah diisi). Tidak ditimpa. Pakai --timpa kalau memang mau dibuat ulang.")

    judul = judul_dokumen()
    wb = Workbook()

    # ---- sheet petunjuk
    ws = wb.active
    ws.title = "petunjuk"
    ws.column_dimensions["A"].width = 120
    for i, (teks, tebal) in enumerate(PETUNJUK, start=1):
        sel = ws.cell(row=i, column=1, value=teks)
        sel.font = Font(bold=tebal, size=13 if i == 1 else 11, name="Menlo" if teks.startswith("      ") else None)

    # ---- sheet audit
    ws = wb.create_sheet("audit")
    kolom = [("no", 5), ("sistem", 18), ("claim_id", 10), ("klaim", 38), ("as_of", 11), ("gold", 14), ("verdict", 14),
             ("alasan", 50), ("bukti_dikutip", 70), ("masalah_otomatis", 34),
             ("kutipan_benar", 14), ("tanggal_benar", 14), ("catatan", 36)]
    garis = Side(style="thin", color="BFBFBF")
    kotak = Border(left=garis, right=garis, top=garis, bottom=garis)
    isi_biru = PatternFill("solid", fgColor="DDEBF7")
    isi_abu = PatternFill("solid", fgColor="EDEDED")
    for j, (nama, lebar) in enumerate(kolom, start=1):
        sel = ws.cell(row=1, column=j, value=nama)
        sel.font = Font(bold=True, color="FFFFFF")
        sel.fill = PatternFill("solid", fgColor="2F5597" if j >= 11 else "404040")
        sel.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        sel.border = kotak
        ws.column_dimensions[sel.column_letter].width = lebar

    for i, r in enumerate(sampel.itertuples(), start=2):
        out = run1[r.konfigurasi][r.claim_id]
        bukti = teks_bukti(out, judul)
        nilai = [i - 1, NAMA_SISTEM[r.konfigurasi], r.claim_id, r.klaim, r.as_of, r.gold, r.verdict, r.alasan,
                 bukti or "(tidak mengutip bukti)", terjemah_masalah(r.masalah_otomatis), "tidak ada" if not bukti else None,
                 None, None]
        for j, v in enumerate(nilai, start=1):
            sel = ws.cell(row=i, column=j, value=v)
            sel.alignment = Alignment(vertical="top", wrap_text=True)
            sel.border = kotak
            if j >= 11:
                sel.fill = isi_abu if (j == 11 and not bukti) else isi_biru
        ws.row_dimensions[i].height = min(400, max(60, 15 * (1 + bukti.count("\n") + len(bukti) // 90)))
    akhir = len(sampel) + 1

    dv_k = DataValidation(type="list", formula1='"' + ",".join(PILIHAN_KUTIPAN) + '"', allow_blank=True,
                          showErrorMessage=True, errorTitle="Pilihan tidak valid", error="Pilih: ya, tidak, atau tidak ada")
    dv_t = DataValidation(type="list", formula1='"' + ",".join(PILIHAN_TANGGAL) + '"', allow_blank=True,
                          showErrorMessage=True, errorTitle="Pilihan tidak valid", error="Pilih: ya atau tidak")
    ws.add_data_validation(dv_k)
    ws.add_data_validation(dv_t)
    dv_k.add(f"K2:K{akhir}")
    dv_t.add(f"L2:L{akhir}")
    # warna setelah diisi: ya = hijau muda, tidak = merah muda
    for kol in ("K", "L"):
        rentang = f"{kol}2:{kol}{akhir}"
        ws.conditional_formatting.add(rentang, FormulaRule(formula=[f'{kol}2="ya"'], fill=PatternFill("solid", fgColor="E2EFDA")))
        ws.conditional_formatting.add(rentang, FormulaRule(formula=[f'{kol}2="tidak"'], fill=PatternFill("solid", fgColor="FCE4E4")))
    ws.freeze_panes = "D2"
    ws.auto_filter.ref = f"A1:M{akhir}"

    # ---- sheet ringkasan (rumus, ikut berubah saat lembar diisi)
    ws2 = wb.create_sheet("ringkasan")
    kepala = ["sistem", "jumlah sampel", "kutipan: ya", "kutipan: tidak", "kutipan: tidak ada", "tanggal: ya",
              "tanggal: tidak", "baris belum lengkap"]
    for j, k in enumerate(kepala, start=1):
        sel = ws2.cell(row=1, column=j, value=k)
        sel.font = Font(bold=True)
        ws2.column_dimensions[sel.column_letter].width = 20 if j == 1 else 16
    for i, k in enumerate(KONFIGURASI, start=2):
        s = f'audit!$B$2:$B${akhir},$A{i}'
        ws2.cell(row=i, column=1, value=NAMA_SISTEM[k])
        ws2.cell(row=i, column=2, value=f"=COUNTIF(audit!$B$2:$B${akhir},$A{i})")
        for j, (kol, pil) in enumerate([("K", "ya"), ("K", "tidak"), ("K", "tidak ada"), ("L", "ya"), ("L", "tidak")], start=3):
            ws2.cell(row=i, column=j, value=f'=COUNTIFS({s},audit!${kol}$2:${kol}${akhir},"{pil}")')
        ws2.cell(row=i, column=8, value=f'=B{i}-COUNTIFS({s},audit!$K$2:$K${akhir},"?*",audit!$L$2:$L${akhir},"?*")')
    ws2.cell(row=len(KONFIGURASI) + 3, column=1,
             value="Persentase akhir untuk laporan dihitung oleh: .venv/bin/python src/audit_manual.py rekap")

    wb.active = 1
    wb.save(LEMBAR)


# ================================================================ rekap
def rekap(jalur):
    """Membaca lembar terisi (hanya baca) dan menghitung persentase per sistem."""
    from openpyxl import load_workbook

    ws = load_workbook(jalur, read_only=True, data_only=True)["audit"]
    baris = list(ws.iter_rows(values_only=True))
    kepala = list(baris[0])
    df = pd.DataFrame(baris[1:], columns=kepala).dropna(subset=["claim_id"])
    for kol in ("kutipan_benar", "tanggal_benar", "catatan"):
        df[kol] = df[kol].fillna("").astype(str).str.strip().str.lower() if kol != "catatan" else df[kol].fillna("").astype(str).str.strip()

    masalah = []
    for r in df.itertuples():
        if r.kutipan_benar not in PILIHAN_KUTIPAN:
            masalah.append(f"no {r.no} ({r.claim_id}): kutipan_benar kosong/tidak valid")
        if r.tanggal_benar not in PILIHAN_TANGGAL:
            masalah.append(f"no {r.no} ({r.claim_id}): tanggal_benar kosong/tidak valid")
        if "tidak" in (r.kutipan_benar, r.tanggal_benar) and not r.catatan:
            masalah.append(f"no {r.no} ({r.claim_id}): memilih 'tidak' tapi catatan kosong")
        if r.kutipan_benar == "tidak ada" and not str(r.bukti_dikutip).startswith("(tidak mengutip"):
            masalah.append(f"no {r.no} ({r.claim_id}): 'tidak ada' padahal sistem mengutip bukti")
    print(f"Lembar: {jalur}\nBaris: {len(df)}")
    if masalah:
        print(f"\nBELUM LENGKAP: {len(masalah)} masalah")
        for m in masalah[:40]:
            print("  -", m)
        if len(masalah) > 40:
            print(f"  ... dan {len(masalah) - 40} lagi")
        print("\nRekap di bawah hanya sementara; tidak disimpan.")

    nama_ke_kode = {v: k for k, v in NAMA_SISTEM.items()}
    hasil = []
    for nama, d in df.groupby("sistem", sort=False):
        kutip = d[d.kutipan_benar.isin(["ya", "tidak"])]
        hasil.append({
            "konfigurasi": nama_ke_kode.get(nama, nama), "sistem": nama, "n_sampel": len(d),
            "n_mengutip": len(kutip),
            "kutipan_karangan_pct": round(100 * (kutip.kutipan_benar == "tidak").mean(), 1) if len(kutip) else None,
            "n_dinilai_tanggal": int(d.tanggal_benar.isin(PILIHAN_TANGGAL).sum()),
            "tanggal_karangan_pct": round(100 * (d.tanggal_benar == "tidak").sum() / max(1, d.tanggal_benar.isin(PILIHAN_TANGGAL).sum()), 1),
            "halusinasi_apa_pun_pct": round(100 * ((d.kutipan_benar == "tidak") | (d.tanggal_benar == "tidak")).mean(), 1),
        })
    tabel = pd.DataFrame(hasil)
    print("\n" + tabel.to_string(index=False))
    print("\nkutipan_karangan_pct  = dari jawaban yang mengutip, persen yang kutipannya dikarang/tidak nyambung")
    print("tanggal_karangan_pct  = persen jawaban yang alasannya memuat tanggal karangan")
    print("halusinasi_apa_pun_pct = persen sampel dengan salah satu dari keduanya")
    if not masalah:
        tabel.to_csv(REKAP, index=False)
        print(f"\nTersimpan: {REKAP.relative_to(ROOT)}")


def main():
    p = argparse.ArgumentParser(description="Lembar cek manual audit halusinasi dan rekapnya.")
    sub = p.add_subparsers(dest="perintah", required=True)
    b = sub.add_parser("buat", help="pulihkan kolom konfigurasi dan buat lembar Excel")
    b.add_argument("--timpa", action="store_true", help="timpa lembar yang sudah ada (HATI-HATI: isian hilang)")
    r = sub.add_parser("rekap", help="hitung hasil dari lembar yang sudah diisi")
    r.add_argument("--lembar", type=Path, default=LEMBAR)
    args = p.parse_args()

    if args.perintah == "buat":
        sampel, run1 = pulihkan_konfigurasi()
        print("Kolom konfigurasi dipulihkan dan dicek (urutan sampel + isi tiap baris cocok dengan run1).")
        print(sampel.konfigurasi.value_counts().reindex(KONFIGURASI).to_string())
        sampel.to_csv(SAMPEL_BARU, index=False)
        buat_lembar(sampel, run1, args.timpa)
        print(f"Tersimpan: {SAMPEL_BARU.relative_to(ROOT)}\nTersimpan: {LEMBAR.relative_to(ROOT)}")
    else:
        rekap(args.lembar.expanduser())


if __name__ == "__main__":
    main()
