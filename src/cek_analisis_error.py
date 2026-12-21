"""Tahap 5: lembar cek manual kategori penyebab error (sampel dari src/analisis_error.py) + rekap hasilnya.

Masukan: runs/hasil/analisis_error_sampel.csv (71 jawaban salah B4/B5 v3/B6, test + manual, run 1, ≤3 per kategori).
Kategori otomatis diperiksa manusia: benar atau tidak, dan kalau tidak, kategori yang seharusnya.
Agar bisa dinilai, setiap baris dilengkapi jejak dari runs/<konf>_<himpunan>_run1.jsonl: hasil urai, apakah bukti utama
masuk konteks, periode yang terekstrak, dan langkah agen (B6). Logika jejak sama dengan analisis_error.py
(disalin, bukan diimpor, karena analisis_error.py mengimpor b4/b6 yang butuh torch).

Keluaran perintah "buat":  runs/hasil/lembar_cek_analisis_error.xlsx  (sheet: petunjuk, cek, ringkasan)
Keluaran perintah "rekap": runs/hasil/analisis_error_cek_manual.csv   (membaca lembar terisi, TIDAK menyimpan ulang xlsx)

Hanya untuk evaluasi (membaca gold dan klaim.csv); bukan bagian sistem.

Menjalankan:
    .venv/bin/python src/cek_analisis_error.py buat
    .venv/bin/python src/cek_analisis_error.py rekap
    .venv/bin/python src/cek_analisis_error.py rekap --lembar runs/hasil/lembar_cek_analisis_error_terisi.xlsx
"""
import argparse
import json
import re
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
HASIL = ROOT / "runs" / "hasil"
SAMPEL = HASIL / "analisis_error_sampel.csv"
LEMBAR = HASIL / "lembar_cek_analisis_error.xlsx"
REKAP = HASIL / "analisis_error_cek_manual.csv"

KATEGORI = ["tool", "prompt", "retrieval", "adaptation", "ekstraksi", "source", "reasoning"]
NAMA_SISTEM = {"b4": "B4 self-corrective", "b5v3": "B5 LoRA v3", "b6": "B6 agentic"}
SUMBER_AMBIGU = {"tanggal_tidak_presisi", "konflik", "kasus_sulit"}


# ================================================================ jejak (sama dengan analisis_error.py)
def baca_run1(konf, himpunan):
    f = ROOT / "runs" / f"{konf}_{himpunan}_run1.jsonl"
    with open(f, encoding="utf-8") as isi:
        return {d["claim_id"]: d for d in map(json.loads, isi)}


def doc_utama(nilai):
    if not isinstance(nilai, str) or not nilai.strip():
        return set()
    return {d for d in re.split(r"[;,\s]+", nilai) if re.match(r"^[A-Z]{3}-\d{5}$", d)}


def doc_konteks(j):
    d = {c["chunk_id"].split("#")[0] for p in (j.get("parent") or j).get("putaran", []) for c in p.get("chunk", [])}
    for l in ((j.get("agen") or {}).get("langkah") or []):
        d |= set(re.findall(r"\b([A-Z]{3}-\d{5})#", str(l.get("hasil", ""))))
    return d


def periode_parent(j):
    p = (j.get("parent") or {}).get("periode")
    return p if p is not None else j.get("periode") or []


def urai(j):
    return (j.get("parent") or {}).get("urai") or j.get("urai") or {}


def data_gold():
    """claim_id -> {orang_benar, jabatan_benar, tag, label}."""
    g = {}
    t = pd.read_csv(ROOT / "data" / "gold_test.csv", dtype=str, keep_default_na=False)
    k = pd.read_csv(ROOT / "data" / "klaim.csv", dtype=str, keep_default_na=False).set_index("claim_id")
    for r in t.itertuples():
        g[r.claim_id] = {"orang": k.at[r.claim_id, "orang_diklaim"], "jabatan": k.at[r.claim_id, "jabatan"], "tag": r.tag}
    m = pd.read_csv(ROOT / "data" / "gold_manual.csv", dtype=str, keep_default_na=False)
    km = pd.read_csv(ROOT / "data" / "klaim_manual.csv", dtype=str, keep_default_na=False).set_index("claim_id")
    for r in m.itertuples():
        g[r.claim_id] = {"orang": "", "jabatan": km.at[r.claim_id, "jabatan"], "tag": r.tag}
    return g


def judul_dokumen():
    with open(ROOT / "data" / "korpus_retrieval.jsonl", encoding="utf-8") as f:
        return {d["doc_id"]: d["judul"] for d in map(json.loads, f)}


def susun_baris(r, h, g, parent_b5, judul):
    """Kolom-kolom jejak untuk satu jawaban."""
    j = h.get("jejak") or {}
    u = urai(j)
    utama = doc_utama(r.bukti_utama)
    konteks = doc_konteks(j)
    masuk = sorted(utama & konteks)
    periode = periode_parent(j)
    baris_p = []
    for p in periode[:12]:
        tanda = " ◀ bukti utama" if p.get("doc_id") in utama else ""
        baris_p.append(f"{p.get('orang')} | {p.get('jabatan')} | {p.get('mulai')}–{p.get('selesai') or '?'} | "
                       f"{p.get('doc_id')}{tanda}")
    if len(periode) > 12:
        baris_p.append(f"... dan {len(periode) - 12} periode lagi")
    agen = "-"
    if r.konfigurasi == "b6":
        langkah = (j.get("agen") or {}).get("langkah") or []
        akhir = j.get("akhir") or {}
        agen = (f"dipicu: {', '.join(j.get('pemicu') or []) or 'tidak'}\n"
                f"sumber jawaban: {j.get('sumber')}\n"
                f"jawaban B5 v3 (parent): {parent_b5 or '?'}"
                + (f"\nlangkah agen: {len(langkah)} ({', '.join(str((l.get('aksi') or {}).get('aksi')) for l in langkah[:6])})"
                   if langkah else "")
                + (f"\nakhir: {akhir.get('orang')} / {akhir.get('jabatan')} (berubah: {akhir.get('berubah')})" if akhir else ""))
    return {
        "urai_sistem": f"orang: {u.get('orang')}\njabatan: {u.get('jabatan')}",
        "yang_benar": (f"orang: {g['orang']}\n" if g["orang"] else "orang: (lihat klaim)\n") + f"jabatan: {g['jabatan']}",
        "bukti_utama": "\n".join(f"{d} = {judul.get(d, '?')}" for d in sorted(utama)) or "(tidak ada / NEE)",
        "bukti_utama_masuk_konteks": ("ya: " + ", ".join(masuk)) if masuk else ("tidak" if utama else "-"),
        "periode_terekstrak": "\n".join(baris_p) or "(tidak ada periode)",
        "agen_b6": agen,
        "tag_gold": g["tag"] or "-",
    }


# ================================================================ lembar Excel
PETUNJUK = [
    ("CEK MANUAL ANALISIS ERROR", True),
    ("Setiap baris = satu jawaban SALAH (verdict sistem != gold). Script sudah menebak PENYEBAB-nya (kategori_otomatis).", False),
    ("Tugas kita: apakah tebakan itu benar? Isi 3 kolom biru di sheet 'cek': kategori_benar, kategori_seharusnya, catatan.", False),
    ("", False),
    ("Kategori diperiksa BERURUTAN. Pilih langkah PERTAMA yang memang gagal:", True),
    ("1. tool       (B6 saja) agen ikut bekerja (sumber jawaban = agen/ulang) dan jawaban B5 v3 (parent) BENAR,", False),
    ("              tapi jawaban akhir salah. Artinya agen yang merusak.", False),
    ("2. prompt     urai_sistem salah: orang atau jabatan hasil urai beda dengan yang_benar (mis. 'Yudi' untuk 'Yudo',", False),
    ("              jabatan lain). Untuk klaim manual, bandingkan dengan isi klaim.", False),
    ("3. retrieval  bukti_utama_masuk_konteks = tidak. Dokumen kunci tidak pernah dibaca sistem.", False),
    ("4. adaptation bukti utama masuk konteks, TAPI di periode_terekstrak tidak ada periode orang+jabatan klaim dari", False),
    ("   /ekstraksi dokumen itu (tidak ada tanda ◀). adaptation = B5/B6 (LoRA), ekstraksi = B4 (tanpa LoRA).", False),
    ("5. source     sumber di korpus memang ambigu: tag_gold = tanggal_tidak_presisi / konflik / kasus_sulit.", False),
    ("6. reasoning  sisanya: periode yang benar sudah terekstrak, tapi aturan keputusan memilih/menggabungkan periode", False),
    ("              dengan salah (mis. periode orang lain, tanggal selesai hilang, tanggal tidak presisi).", False),
    ("", False),
    ("Isian", True),
    ("kategori_benar      : ya = tebakan script tepat; tidak = penyebab sebenarnya lain.", False),
    ("kategori_seharusnya : WAJIB kalau 'tidak'. Pilih dari drop-down. Kosongkan kalau 'ya'.", False),
    ("catatan             : WAJIB kalau 'tidak'. Boleh juga untuk 'ya' bila ada hal penting.", False),
    ("", False),
    ("Kesalahan script yang sering terjadi (cek ini!)", True),
    ("- Nama ejaan lain dianggap salah urai (prompt), padahal orangnya sama (mis. gelar, nama panggilan).", False),
    ("- Periode ada dan bertanda ◀, tapi jabatannya ditulis sedikit beda, sehingga script mengira tidak terekstrak.", False),
    ("- Tag gold 'tanggal_tidak_presisi' membuat script memilih source, padahal periode yang terekstrak salah (adaptation).", False),
    ("- Untuk klaim manual (M-...), script tidak tahu orang yang benar, jadi salah urai orang tidak tertangkap.", False),
    ("", False),
    ("Melihat isi dokumen:  .venv/bin/python src/cari_korpus.py --doc TKH-00148", False),
    ("Melihat jejak lengkap: buka runs/<sistem>_<himpunan>_run1.jsonl, cari claim_id (Cmd+F).", False),
    ("Setelah selesai: simpan, lalu  .venv/bin/python src/cek_analisis_error.py rekap", False),
    ("Panduan lengkap + contoh: docs/panduan_cek_analisis_error.md", False),
]

KOLOM = [("no", 5), ("sistem", 16), ("himpunan", 9), ("claim_id", 9), ("klaim", 34), ("as_of", 12), ("tipe", 14),
         ("gold", 13), ("prediksi", 13), ("alasan_sistem", 40), ("urai_sistem", 26), ("yang_benar", 26),
         ("bukti_utama", 26), ("bukti_utama_masuk_konteks", 14), ("periode_terekstrak", 60), ("agen_b6", 30),
         ("tag_gold", 14), ("kategori_otomatis", 13), ("rincian_otomatis", 16),
         ("kategori_benar", 12), ("kategori_seharusnya", 14), ("catatan", 36)]


def buat_lembar(timpa):
    from openpyxl import Workbook
    from openpyxl.formatting.rule import FormulaRule
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter
    from openpyxl.worksheet.datavalidation import DataValidation

    if LEMBAR.exists() and not timpa:
        sys.exit(f"{LEMBAR.name} sudah ada (mungkin sudah diisi). Tidak ditimpa. Pakai --timpa kalau memang mau dibuat ulang.")

    sampel = pd.read_csv(SAMPEL, dtype=str, keep_default_na=False)
    gold, judul = data_gold(), judul_dokumen()
    run = {(k, h): baca_run1(k, h) for k, h in set(zip(sampel.konfigurasi, sampel.himpunan))}
    parent = {h: baca_run1("b5v3", h) for h in set(sampel.himpunan)}

    wb = Workbook()
    ws = wb.active
    ws.title = "petunjuk"
    ws.column_dimensions["A"].width = 125
    for i, (teks, tebal) in enumerate(PETUNJUK, start=1):
        ws.cell(row=i, column=1, value=teks).font = Font(bold=tebal, size=13 if i == 1 else 11)

    ws = wb.create_sheet("cek")
    garis = Side(style="thin", color="BFBFBF")
    kotak = Border(left=garis, right=garis, top=garis, bottom=garis)
    n_isi = 3
    awal_isi = len(KOLOM) - n_isi + 1
    for j, (nama, lebar) in enumerate(KOLOM, start=1):
        sel = ws.cell(row=1, column=j, value=nama)
        sel.font = Font(bold=True, color="FFFFFF")
        warna = "2F5597" if j >= awal_isi else ("7F6000" if nama in ("kategori_otomatis", "rincian_otomatis") else "404040")
        sel.fill = PatternFill("solid", fgColor=warna)
        sel.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        sel.border = kotak
        ws.column_dimensions[get_column_letter(j)].width = lebar
    ws.row_dimensions[1].height = 32

    isi_biru = PatternFill("solid", fgColor="DDEBF7")
    isi_kuning = PatternFill("solid", fgColor="FFF2CC")
    for i, r in enumerate(sampel.itertuples(), start=2):
        h = run[(r.konfigurasi, r.himpunan)][r.claim_id]
        pb = parent[r.himpunan].get(r.claim_id)
        pb_teks = None
        if pb:
            v = (pb.get("output") or {}).get("verdict")
            pb_teks = f"{v} ({'BENAR' if v == r.gold else 'salah'})"
        jejak = susun_baris(r, h, gold[r.claim_id], pb_teks, judul)
        nilai = {"no": i - 1, "sistem": NAMA_SISTEM[r.konfigurasi], "himpunan": r.himpunan, "claim_id": r.claim_id,
                 "klaim": r.klaim, "as_of": r.as_of, "tipe": r.tipe, "gold": r.gold, "prediksi": r.prediksi,
                 "alasan_sistem": (h.get("output") or {}).get("alasan") or r.alasan_sistem, **jejak,
                 "kategori_otomatis": r.kategori, "rincian_otomatis": r.rincian or "-"}
        for j, (nama, _) in enumerate(KOLOM, start=1):
            sel = ws.cell(row=i, column=j, value=nilai.get(nama))
            sel.alignment = Alignment(vertical="top", wrap_text=True)
            sel.border = kotak
            if j >= awal_isi:
                sel.fill = isi_biru
            elif nama in ("kategori_otomatis", "rincian_otomatis"):
                sel.fill = isi_kuning
                sel.font = Font(bold=nama == "kategori_otomatis")
        baris_terpanjang = max(str(nilai.get(k) or "").count("\n") + 1 + len(str(nilai.get(k) or "")) // 70
                               for k in ("periode_terekstrak", "alasan_sistem", "agen_b6", "klaim"))
        ws.row_dimensions[i].height = min(320, max(75, 15 * baris_terpanjang))
    akhir = len(sampel) + 1
    kol_benar, kol_harus = get_column_letter(awal_isi), get_column_letter(awal_isi + 1)

    dv1 = DataValidation(type="list", formula1='"ya,tidak"', allow_blank=True, showErrorMessage=True,
                         errorTitle="Pilihan tidak valid", error="Pilih: ya atau tidak")
    dv2 = DataValidation(type="list", formula1='"' + ",".join(KATEGORI) + '"', allow_blank=True, showErrorMessage=True,
                         errorTitle="Pilihan tidak valid", error="Pilih salah satu kategori dari daftar")
    ws.add_data_validation(dv1)
    ws.add_data_validation(dv2)
    dv1.add(f"{kol_benar}2:{kol_benar}{akhir}")
    dv2.add(f"{kol_harus}2:{kol_harus}{akhir}")
    rentang = f"{kol_benar}2:{kol_benar}{akhir}"
    ws.conditional_formatting.add(rentang, FormulaRule(formula=[f'{kol_benar}2="ya"'], fill=PatternFill("solid", fgColor="E2EFDA")))
    ws.conditional_formatting.add(rentang, FormulaRule(formula=[f'{kol_benar}2="tidak"'], fill=PatternFill("solid", fgColor="FCE4E4")))
    ws.freeze_panes = "E2"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(KOLOM))}{akhir}"

    # ringkasan dengan rumus
    ws2 = wb.create_sheet("ringkasan")
    kol_otomatis = get_column_letter([k for k, _ in KOLOM].index("kategori_otomatis") + 1)
    for j, k in enumerate(["kategori otomatis", "jumlah sampel", "benar (ya)", "salah (tidak)", "belum diisi"], start=1):
        ws2.cell(row=1, column=j, value=k).font = Font(bold=True)
        ws2.column_dimensions[get_column_letter(j)].width = 18
    for i, k in enumerate(KATEGORI, start=2):
        dasar = f"cek!${kol_otomatis}$2:${kol_otomatis}${akhir},$A{i}"
        ws2.cell(row=i, column=1, value=k)
        ws2.cell(row=i, column=2, value=f"=COUNTIF(cek!${kol_otomatis}$2:${kol_otomatis}${akhir},$A{i})")
        ws2.cell(row=i, column=3, value=f'=COUNTIFS({dasar},cek!${kol_benar}$2:${kol_benar}${akhir},"ya")')
        ws2.cell(row=i, column=4, value=f'=COUNTIFS({dasar},cek!${kol_benar}$2:${kol_benar}${akhir},"tidak")')
        ws2.cell(row=i, column=5, value=f"=B{i}-C{i}-D{i}")
    ws2.cell(row=len(KATEGORI) + 3, column=1, value="Tabel akhir untuk laporan: .venv/bin/python src/cek_analisis_error.py rekap")

    wb.active = 1
    wb.save(LEMBAR)
    print(f"Sampel: {len(sampel)} jawaban salah")
    print(sampel.groupby(["konfigurasi", "himpunan"]).size().to_string())
    print(f"Tersimpan: {LEMBAR.relative_to(ROOT)}")


# ================================================================ rekap
def rekap(jalur):
    from openpyxl import load_workbook

    ws = load_workbook(jalur, read_only=True, data_only=True)["cek"]
    baris = list(ws.iter_rows(values_only=True))
    df = pd.DataFrame(baris[1:], columns=list(baris[0])).dropna(subset=["claim_id"])
    for kol in ("kategori_benar", "kategori_seharusnya", "catatan"):
        df[kol] = df[kol].fillna("").astype(str).str.strip()
    df["kategori_benar"] = df.kategori_benar.str.lower()
    df["kategori_seharusnya"] = df.kategori_seharusnya.str.lower()

    masalah = []
    for r in df.itertuples():
        if r.kategori_benar not in ("ya", "tidak"):
            masalah.append(f"no {r.no} ({r.claim_id}): kategori_benar kosong/tidak valid")
        elif r.kategori_benar == "tidak":
            if r.kategori_seharusnya not in KATEGORI:
                masalah.append(f"no {r.no} ({r.claim_id}): 'tidak' tapi kategori_seharusnya kosong/tidak valid")
            elif r.kategori_seharusnya == r.kategori_otomatis:
                masalah.append(f"no {r.no} ({r.claim_id}): 'tidak' tapi kategori_seharusnya sama dengan kategori_otomatis")
            if not r.catatan:
                masalah.append(f"no {r.no} ({r.claim_id}): 'tidak' tapi catatan kosong")
        elif r.kategori_seharusnya and r.kategori_seharusnya != r.kategori_otomatis:
            masalah.append(f"no {r.no} ({r.claim_id}): 'ya' tapi kategori_seharusnya diisi lain")
        harus = r.kategori_seharusnya if r.kategori_benar == "tidak" else r.kategori_otomatis
        if harus == "tool" and not r.sistem.startswith("B6"):
            masalah.append(f"no {r.no} ({r.claim_id}): kategori tool hanya untuk B6")
        if harus == "adaptation" and r.sistem.startswith("B4"):
            masalah.append(f"no {r.no} ({r.claim_id}): B4 tanpa LoRA -> pakai 'ekstraksi', bukan 'adaptation'")
        if harus == "ekstraksi" and not r.sistem.startswith("B4"):
            masalah.append(f"no {r.no} ({r.claim_id}): B5/B6 pakai 'adaptation', bukan 'ekstraksi'")

    print(f"Lembar: {jalur}\nBaris: {len(df)}")
    if masalah:
        print(f"\nBELUM LENGKAP: {len(masalah)} masalah")
        for m in masalah[:40]:
            print("  -", m)
        if len(masalah) > 40:
            print(f"  ... dan {len(masalah) - 40} lagi")
        print("\nRekap di bawah hanya sementara; tidak disimpan.")

    df["kategori_manual"] = df.kategori_seharusnya.where(df.kategori_benar == "tidak", df.kategori_otomatis)
    terisi = df[df.kategori_benar.isin(["ya", "tidak"])]

    tabel = []
    for k in KATEGORI:
        d = terisi[terisi.kategori_otomatis == k]
        if not len(d):
            continue
        tabel.append({"kategori_otomatis": k, "n_sampel": len(d), "n_benar": int((d.kategori_benar == "ya").sum()),
                      "presisi_pct": round(100 * (d.kategori_benar == "ya").mean(), 1),
                      "dipindah_ke": ", ".join(f"{a} {b}" for a, b in d[d.kategori_benar == "tidak"]
                                               .kategori_seharusnya.value_counts().items()) or "-"})
    tabel = pd.DataFrame(tabel)
    print("\nPresisi kategori otomatis (berapa persen tebakan script benar):")
    print(tabel.to_string(index=False))
    if len(terisi):
        print(f"\nTotal: {int((terisi.kategori_benar == 'ya').sum())}/{len(terisi)} benar "
              f"({100 * (terisi.kategori_benar == 'ya').mean():.1f}%)")
        print("\nMatriks otomatis (baris) vs manual (kolom):")
        print(pd.crosstab(terisi.kategori_otomatis, terisi.kategori_manual).to_string())
    if not masalah:
        tabel.to_csv(REKAP, index=False)
        df[["no", "sistem", "himpunan", "claim_id", "kategori_otomatis", "kategori_benar", "kategori_manual", "catatan"]] \
            .to_csv(REKAP.with_name("analisis_error_cek_manual_rincian.csv"), index=False)
        print(f"\nTersimpan: {REKAP.relative_to(ROOT)} dan analisis_error_cek_manual_rincian.csv")


def main():
    p = argparse.ArgumentParser(description="Lembar cek manual analisis error dan rekapnya.")
    sub = p.add_subparsers(dest="perintah", required=True)
    b = sub.add_parser("buat", help="buat lembar Excel dari analisis_error_sampel.csv")
    b.add_argument("--timpa", action="store_true", help="timpa lembar yang sudah ada (HATI-HATI: isian hilang)")
    r = sub.add_parser("rekap", help="hitung hasil dari lembar yang sudah diisi")
    r.add_argument("--lembar", type=Path, default=LEMBAR)
    args = p.parse_args()
    if args.perintah == "buat":
        buat_lembar(args.timpa)
    else:
        rekap(args.lembar.expanduser())


if __name__ == "__main__":
    main()
