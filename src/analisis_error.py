"""Tahap 5: analisis penyebab error (retrieval, reasoning, tool, source, prompt, adaptation).

Setiap jawaban salah (verdict != label gold) di run yang sudah ada dimasukkan ke SATU kategori, diperiksa berurutan:
  1. tool       : (hanya B6) agen dipicu dan jawaban parent (B5 v3, seed sama) BENAR tetapi jawaban akhir salah
  2. prompt     : penguraian klaim (prompt b4_urai) salah: orang hasil urai tidak cocok dengan orang di klaim,
                  atau jabatan hasil urai bukan jabatan klaim
  3. retrieval  : dokumen bukti utama (qrels relevansi 2) tidak ada di antara dokumen yang diambil
  4. adaptation : bukti utama terambil tetapi ekstraksi masa jabatan (LLM; adapter LoRA untuk B5/B6) tidak menghasilkan
                  periode untuk orang+jabatan klaim dari dokumen itu. Untuk B4 (tanpa LoRA) kategori ini dinamai
                  "ekstraksi" dan dihitung sebagai kegagalan model/prompt ekstraksi
  5. source     : gold bertanda tanggal_tidak_presisi / konflik / kasus_sulit (sumber di korpus ambigu atau
                  tanggalnya tidak lengkap)
  6. reasoning  : sisanya: periode yang benar sudah terekstrak tetapi aturan keputusan/penggabungan periode
                  menghasilkan verdict salah (mis. tanggal tidak presisi, periode penerus, pilihan bukti)

Ini analisis SETELAH inferensi (boleh membaca gold, qrels, klaim.csv); tidak dipakai sistem.
Kategorisasi heuristik: sampel per kategori ditulis untuk dicek manual.

Output: runs/hasil/analisis_error.csv (ringkasan) dan runs/hasil/analisis_error_sampel.csv (contoh per kategori).

Menjalankan:
    .venv/bin/python src/analisis_error.py
"""
import json
import random
import re
from pathlib import Path

import pandas as pd

from b4 import nama_cocok
from b6 import jabatan_sama

ROOT = Path(__file__).resolve().parent.parent
KATEGORI = ["tool", "prompt", "retrieval", "adaptation", "ekstraksi", "source", "reasoning"]
SUMBER_AMBIGU = {"tanggal_tidak_presisi", "konflik", "kasus_sulit"}


def baca_run(konf, himpunan, run):
    f = ROOT / "runs" / f"{konf}_{himpunan}_run{run}.jsonl"
    if not f.exists():
        return None
    return {d["claim_id"]: d for d in (json.loads(b) for b in open(f, encoding="utf-8"))}


def gold(himpunan):
    if himpunan == "test":
        g = pd.read_csv(ROOT / "data" / "gold_test.csv")
        k = pd.read_csv(ROOT / "data" / "klaim.csv")[["claim_id", "orang_diklaim", "jabatan", "tipe", "selesai"]]
        g = g.merge(k, on="claim_id", how="left")
    else:
        g = pd.read_csv(ROOT / "data" / "gold_manual.csv")
        k = pd.read_csv(ROOT / "data" / "klaim_manual.csv")[["claim_id", "jabatan"]]
        g = g.merge(k, on="claim_id", how="left")
        g["orang_diklaim"] = None
        g["selesai"] = None
    return g.set_index("claim_id")


def doc_utama(nilai):
    if not isinstance(nilai, str) or not nilai.strip():
        return set()
    return {d for d in re.split(r"[;,\s]+", nilai) if re.match(r"^[A-Z]{3}-\d{5}$", d)}


def periode_parent(j):
    p = (j.get("parent") or {}).get("periode")
    return p if p is not None else j.get("periode") or []


def urai(j):
    return (j.get("parent") or {}).get("urai") or j.get("urai") or {}


def doc_konteks(j):
    """Dokumen yang benar-benar masuk konteks LLM (chunk tiap putaran parent + cuplikan agen)."""
    d = {c["chunk_id"].split("#")[0] for p in (j.get("parent") or j).get("putaran", []) for c in p.get("chunk", [])}
    for l in ((j.get("agen") or {}).get("langkah") or []):
        d |= set(re.findall(r"\b([A-Z]{3}-\d{5})#", str(l.get("hasil", ""))))
    return d


def rincian(h, g):
    """Rincian untuk kategori reasoning."""
    alasan = h["output"].get("alasan", "")
    if "tidak cukup presisi" in alasan:
        return "tanggal_tidak_presisi"
    selesai_g = g.get("selesai")
    if isinstance(selesai_g, str) and selesai_g and "sekarang" in alasan:
        return "tanggal_selesai_tidak_terekstrak"
    if "dipegang orang lain" in alasan or "penerus" in alasan:
        return "orang_lain_dipilih"
    if "Bukti bertentangan" in alasan:
        return "dianggap_bukti_bertentangan"
    if "tidak ditemukan di korpus" in alasan:
        return "nama_tidak_ditemukan_di_chunk"
    if "di luar masa jabatan" in alasan or "berada dalam masa jabatan" in alasan:
        return "periode_salah_dipilih"
    return "lain"


def kategori(cid, h, g, parent_benar):
    j = h.get("jejak") or {}
    if parent_benar is not None and j.get("sumber") in ("agen", "ulang") and parent_benar:
        return "tool"
    u = urai(j)
    orang_g, jabatan_g = g.get("orang_diklaim"), g.get("jabatan")
    if isinstance(orang_g, str) and orang_g and not nama_cocok(u.get("orang"), orang_g):
        return "prompt"
    if isinstance(jabatan_g, str) and jabatan_g and u.get("jabatan") and not jabatan_sama(u.get("jabatan"), jabatan_g):
        return "prompt"
    utama = doc_utama(g.get("bukti_utama"))
    if utama and not (utama & doc_konteks(j)):
        return "retrieval"
    if utama:
        ada = [p for p in periode_parent(j) if p.get("doc_id") in utama
               and (not isinstance(jabatan_g, str) or jabatan_sama(p.get("jabatan") or "", jabatan_g))]
        if not ada:
            return "adaptation" if h.get("_lora") else "ekstraksi"
    if isinstance(g.get("tag"), str) and g["tag"] in SUMBER_AMBIGU:
        return "source"
    return "reasoning"


def analisis(konf, himpunan, lora, pembanding=None):
    g = gold(himpunan)
    baris, sampel = [], []
    for run in (1, 2, 3):
        hasil = baca_run(konf, himpunan, run)
        if hasil is None:
            continue
        parent = baca_run(pembanding, himpunan, run) if pembanding else None
        for cid, h in hasil.items():
            if cid not in g.index:
                continue
            gg = g.loc[cid]
            pred = h["output"]["verdict"]
            if pred == gg["label_gold"]:
                continue
            h["_lora"] = lora
            pb = None
            if parent is not None and cid in parent:
                pb = parent[cid]["output"]["verdict"] == gg["label_gold"]
            k = kategori(cid, h, gg, pb)
            baris.append({"konfigurasi": konf, "himpunan": himpunan, "run": run, "claim_id": cid, "kategori": k,
                          "rincian": rincian(h, gg) if k == "reasoning" else "",
                          "gold": gg["label_gold"], "prediksi": pred, "tipe": gg.get("tipe", ""),
                          "alasan_sistem": h["output"].get("alasan", "")[:300]})
    df = pd.DataFrame(baris)
    if not df.empty:
        rng = random.Random(42)
        for k, grup in df[df.run == 1].groupby("kategori"):
            for _, r in grup.sample(min(3, len(grup)), random_state=rng.randint(0, 10**6)).iterrows():
                gg = g.loc[r.claim_id]
                sampel.append({**r.to_dict(), "klaim": gg["klaim"], "as_of": gg["as_of"],
                               "bukti_utama": gg.get("bukti_utama"), "cek_manual": ""})
    return df, sampel


def main():
    semua, sampel = [], []
    for konf, lora, pembanding in (("b4", False, None), ("b5v3", True, None), ("b6", True, "b5v3")):
        for himpunan in ("test", "manual"):
            df, s = analisis(konf, himpunan, lora, pembanding)
            semua.append(df)
            sampel += s
    df = pd.concat(semua, ignore_index=True)
    ring = (df.groupby(["konfigurasi", "himpunan", "kategori"]).size() / 3).rename("salah_per_run").reset_index()
    tabel = ring.pivot_table(index=["konfigurasi", "himpunan"], columns="kategori", values="salah_per_run",
                             fill_value=0).reindex(columns=[k for k in KATEGORI if k in set(ring.kategori)])
    tabel["total"] = tabel.sum(axis=1)
    print("Rata-rata jumlah jawaban salah per run, per kategori penyebab:")
    print(tabel.round(1).to_string())
    keluar = ROOT / "runs" / "hasil"
    tabel.round(2).reset_index().to_csv(keluar / "analisis_error.csv", index=False)
    pd.DataFrame(sampel).to_csv(keluar / "analisis_error_sampel.csv", index=False)
    rin = df[df.kategori == "reasoning"].groupby(["konfigurasi", "himpunan", "rincian"]).size() / 3
    print("\nRincian reasoning (salah per run):")
    print(rin.round(1).to_string())
    rin.round(2).rename("salah_per_run").reset_index().to_csv(keluar / "analisis_error_rincian_reasoning.csv", index=False)
    print("Tersimpan: runs/hasil/analisis_error.csv, runs/hasil/analisis_error_sampel.csv")


if __name__ == "__main__":
    main()
