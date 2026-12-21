"""Tahap 5: analisis fairness per slice dan audit halusinasi (test, 3 run per konfigurasi).

Fairness - akurasi dan Macro-F1 per slice klaim test:
  wilayah   : gubernur Jawa (Jawa Barat/Tengah/Timur, DKI, Banten, DI Yogyakarta) vs gubernur luar Jawa
  jenis     : menteri vs gubernur vs lainnya (Panglima TNI, Kepala BIN, Wakil Presiden, ...)
  periode   : as_of sebelum 2020 ("lama") vs 2020 ke atas ("baru")
  Selisih antar-slice dilaporkan bersama jumlah klaim tiap slice (slice kecil -> selisih kurang bisa dipercaya).

Audit halusinasi otomatis (tiap jawaban S/R/NEE yang mengutip bukti):
  a. kutipan_tidak_ada  : kutipan tidak ditemukan di dokumen yang dikutip (korpus_retrieval)
  b. doc_tidak_ada      : doc_id bukti tidak ada di korpus
  c. tanggal_karangan   : tanggal (format "D Bulan YYYY" atau YYYY-MM-DD) di alasan yang tidak tertulis di dokumen
                          bukti mana pun dan tidak sama dengan as_of
  d. orang_karangan     : orang hasil urai tidak tertulis di kalimat klaim (hanya sistem yang mengurai klaim)
  Plus sampel acak 20 jawaban per konfigurasi (seed 42) di runs/hasil/audit_sampel_manual.csv untuk dicek manusia.

Hanya untuk evaluasi (membaca label gold dan klaim.csv); bukan bagian sistem.

Menjalankan:
    .venv/bin/python src/fairness_audit.py --konfigurasi b0 b1 b2 b3 b4 b5v3 b6
"""
import argparse
import json
import random
import re
import statistics
from pathlib import Path

import pandas as pd

from b4 import BULAN, _norm, token_nama, urai_tanggal
from data_klaim import muat_gold
from evaluasi import baca_run, macro_f1

ROOT = Path(__file__).resolve().parent.parent
JAWA = ("jawa barat", "jawa tengah", "jawa timur", "dki jakarta", "banten", "yogyakarta")


def slice_klaim(jabatan, as_of):
    j = jabatan.lower()
    s = {"periode": "lama (<2020)" if as_of < "2020-01-01" else "baru (>=2020)"}
    if j.startswith("gubernur"):
        s["jenis"] = "gubernur"
        s["wilayah"] = "Jawa" if any(w in j for w in JAWA) else "luar Jawa"
    elif j.startswith("menteri"):
        s["jenis"] = "menteri"
    else:
        s["jenis"] = "lainnya"
    return s


def f1_slice(gold, pred):
    _, rinci = macro_f1(gold, pred)
    ada = [r["f1"] for r in rinci.values() if r["n_gold"]]
    return statistics.mean(ada) if ada else 0.0


def tanggal_di_teks(teks):
    """Semua tanggal di teks sebagai ISO (YYYY-MM-DD dan 'D Bulan YYYY')."""
    hasil = set(re.findall(r"\b\d{4}-\d{2}-\d{2}\b", teks))
    for d, b, y in re.findall(rf"\b(\d{{1,2}}) ({'|'.join(BULAN)}) (\d{{4}})\b", teks):
        hasil.add(f"{y}-{BULAN.index(b) + 1:02d}-{int(d):02d}")
    return hasil


def tertulis(iso, teks_norm):
    t = urai_tanggal(iso)
    return bool(t) and f"{t[0].day} {BULAN[t[0].month - 1].lower()} {t[0].year}" in teks_norm


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--konfigurasi", nargs="+", default=["b0", "b1", "b2", "b3", "b4", "b5v3", "b6"])
    ap.add_argument("--himpunan", default="test")
    args = ap.parse_args()

    gold = muat_gold(args.himpunan)
    label = dict(zip(gold.claim_id, gold.label))
    klaim = pd.read_csv(ROOT / "data" / "klaim.csv", dtype=str).set_index("claim_id")
    korpus = {}
    with open(ROOT / "data" / "korpus_retrieval.jsonl", encoding="utf-8") as f:
        for b in f:
            d = json.loads(b)
            korpus[d["doc_id"]] = _norm(d["teks"])
    sl = {c: slice_klaim(klaim.loc[c, "jabatan"], klaim.loc[c, "as_of"]) for c in label}

    baris_fair, baris_audit, sampel = [], [], []
    rng = random.Random(42)
    for konf in args.konfigurasi:
        runs = [ROOT / "runs" / f"{konf}_{args.himpunan}_run{r}.jsonl" for r in (1, 2, 3)]
        runs = [j for j in runs if j.exists()]
        if not runs:
            print(f"lewati {konf}: tidak ada run {args.himpunan}")
            continue
        per = {}
        for jalur in runs:
            meta, isi = baca_run(jalur)
            jawab = {b["claim_id"]: b for b in isi if b["claim_id"] in label}
            for dim in ("wilayah", "jenis", "periode"):
                for nilai in sorted({s[dim] for s in sl.values() if dim in s}):
                    cs = [c for c in jawab if sl[c].get(dim) == nilai]
                    v = [(jawab[c].get("output") or {}).get("verdict") for c in cs]
                    g = [label[c] for c in cs]
                    per.setdefault((dim, nilai), []).append((statistics.mean(a == b for a, b in zip(v, g)), f1_slice(g, v), len(cs)))
            # audit
            hitung = {"jawaban": 0, "dikutip": 0, "kutipan_tidak_ada": 0, "doc_tidak_ada": 0, "tanggal_karangan": 0,
                      "orang_karangan": 0}
            for c, b in jawab.items():
                out = b.get("output") or {}
                hitung["jawaban"] += 1
                bukti = (out.get("evidence_for") or []) + (out.get("evidence_against") or [])
                teks_bukti = " ".join(korpus.get(e.get("doc_id"), "") for e in bukti if isinstance(e, dict))
                masalah = []
                for e in bukti:
                    if not isinstance(e, dict):
                        continue
                    hitung["dikutip"] += 1
                    if e.get("doc_id") not in korpus:
                        hitung["doc_tidak_ada"] += 1
                        masalah.append(f"doc_tidak_ada:{e.get('doc_id')}")
                    elif _norm(e.get("kutipan", ""))[:200] not in korpus[e["doc_id"]]:
                        hitung["kutipan_tidak_ada"] += 1
                        masalah.append(f"kutipan_tidak_ada:{e.get('doc_id')}")
                if bukti:
                    karang = [t for t in tanggal_di_teks(out.get("alasan") or "")
                              if t != out.get("as_of") and not tertulis(t, teks_bukti)]
                    if karang:
                        hitung["tanggal_karangan"] += 1
                        masalah.append("tanggal_karangan:" + ",".join(sorted(karang)))
                orang = (out.get("klaim_terurai") or {}).get("orang") or ""
                tok = token_nama(orang)
                if tok and not all(re.search(rf"\b{t}\b", _norm(klaim.loc[c, "klaim"])) for t in tok) and konf not in ("b0", "b1", "b2", "b3"):
                    hitung["orang_karangan"] += 1
                    masalah.append(f"orang_karangan:{orang}")
                if jalur == runs[0]:
                    sampel.append({"konfigurasi": konf, "claim_id": c, "klaim": klaim.loc[c, "klaim"], "as_of": klaim.loc[c, "as_of"],
                                   "gold": label[c], "verdict": out.get("verdict"), "alasan": out.get("alasan"),
                                   "bukti": json.dumps(bukti, ensure_ascii=False)[:1500], "masalah_otomatis": "; ".join(masalah),
                                   "cek_manusia_kutipan_benar": "", "cek_manusia_tanggal_benar": "", "catatan": ""})
            baris_audit.append({"konfigurasi": konf, "run": jalur.stem, **hitung})
        for (dim, nilai), v in per.items():
            baris_fair.append({"konfigurasi": konf, "dimensi": dim, "slice": nilai, "n_klaim": v[0][2], "n_run": len(v),
                               "akurasi": round(statistics.mean(a for a, _, _ in v), 3),
                               "macro_f1": round(statistics.mean(f for _, f, _ in v), 3)})
    hasil = ROOT / "runs" / "hasil"
    fair = pd.DataFrame(baris_fair)
    fair.to_csv(hasil / f"fairness_{args.himpunan}.csv", index=False)
    audit = pd.DataFrame(baris_audit)
    audit.to_csv(hasil / f"audit_halusinasi_{args.himpunan}.csv", index=False)
    sampel_df = pd.DataFrame(sampel)
    # pd.concat per kelompok (bukan groupby.apply): di pandas 3 apply membuang kolom "konfigurasi".
    pilih = pd.concat([d.sample(n=min(20, len(d)), random_state=42) for _, d in sampel_df.groupby("konfigurasi")])
    pilih.to_csv(hasil / f"audit_sampel_manual_{args.himpunan}.csv", index=False)
    print(fair.pivot_table(index=["dimensi", "slice", "n_klaim"], columns="konfigurasi", values="akurasi").to_string())
    print()
    print(audit.groupby("konfigurasi")[["jawaban", "dikutip", "kutipan_tidak_ada", "doc_tidak_ada", "tanggal_karangan",
                                        "orang_karangan"]].mean().round(1).to_string())
    print(f"Tersimpan: runs/hasil/fairness_{args.himpunan}.csv, audit_halusinasi_{args.himpunan}.csv, "
          f"audit_sampel_manual_{args.himpunan}.csv")


if __name__ == "__main__":
    main()
