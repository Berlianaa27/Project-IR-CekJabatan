"""Menghitung metrik dari satu atau beberapa run (runs/*.jsonl) satu konfigurasi.

Cara pakai (dari folder proyek):
    .venv/bin/python src/evaluasi.py runs/b0_dev_run1.jsonl runs/b0_dev_run2.jsonl runs/b0_dev_run3.jsonl

Hasil dicetak dan disimpan ke runs/hasil/<konfigurasi>_<himpunan>.json (rata-rata ± simpangan baku
antar-run, plus nilai tiap run).

Definisi metrik:
  macro_f1, akurasi          : terhadap label acuan (gold manusia untuk test/manual; otomatis untuk dev)
  akurasi_temporal           : akurasi khusus tipe `sudah_tidak_menjabat`
  abstain_rate               : proporsi verdict NOT_ENOUGH_EVIDENCE
  false_confident            : proporsi klaim dengan verdict SUPPORTED/REFUTED yang SALAH dan confidence >= 0,8
  format_valid               : proporsi output yang lolos skema JSON (src/skema_output.py)
  recall@k, ndcg@10, mrr@10  : dari kolom `diambil` (doc_id berurutan) terhadap qrels; hanya klaim yang punya qrels
  citation_precision         : proporsi doc_id yang dikutip (evidence_for + evidence_against) yang relevan di qrels
  kutipan_valid              : proporsi kutipan yang benar-benar ada di teks dokumen yang dirujuk (audit halusinasi)
  latensi_p50/p95            : detik per klaim
"""
import argparse
import json
import math
import re
import statistics
import sys
from collections import Counter
from pathlib import Path

from data_klaim import LABEL, ROOT, muat_gold, muat_korpus, muat_qrels
from skema_output import urai_output

AMBANG_YAKIN = 0.8


# ---------------------------------------------------------------- metrik label
def macro_f1(gold, pred):
    """Macro-F1 atas tiga label + rincian per label."""
    rinci = {}
    for l in LABEL:
        tp = sum(g == l and p == l for g, p in zip(gold, pred))
        fp = sum(g != l and p == l for g, p in zip(gold, pred))
        fn = sum(g == l and p != l for g, p in zip(gold, pred))
        pr = tp / (tp + fp) if tp + fp else 0.0
        rc = tp / (tp + fn) if tp + fn else 0.0
        rinci[l] = {"precision": pr, "recall": rc, "f1": 2 * pr * rc / (pr + rc) if pr + rc else 0.0,
                    "n_gold": tp + fn}
    return statistics.mean(r["f1"] for r in rinci.values()), rinci


# ---------------------------------------------------------------- metrik retrieval
def _unik(daftar):
    return list(dict.fromkeys(daftar))


def recall_at(diambil, relevan, k):
    return len(set(_unik(diambil)[:k]) & set(relevan)) / len(relevan)


def ndcg_at(diambil, relevan, k=10):
    """nDCG bertingkat: relevan = {doc_id: relevance}."""
    dcg = sum((2 ** relevan.get(d, 0) - 1) / math.log2(i + 2) for i, d in enumerate(_unik(diambil)[:k]))
    ideal = sorted(relevan.values(), reverse=True)[:k]
    idcg = sum((2 ** r - 1) / math.log2(i + 2) for i, r in enumerate(ideal))
    return dcg / idcg if idcg else 0.0


def mrr_at(diambil, relevan, k=10):
    for i, d in enumerate(_unik(diambil)[:k]):
        if d in relevan:
            return 1 / (i + 1)
    return 0.0


def metrik_retrieval(peringkat, qrels, daftar_k=(1, 3, 5, 10, 20)):
    """peringkat = {claim_id: [doc_id, ...]}; hanya klaim yang punya qrels yang dihitung."""
    ids = [c for c in peringkat if c in qrels]
    if not ids:
        return {}
    hasil = {f"recall@{k}": statistics.mean(recall_at(peringkat[c], qrels[c], k) for c in ids) for k in daftar_k}
    hasil["ndcg@10"] = statistics.mean(ndcg_at(peringkat[c], qrels[c]) for c in ids)
    hasil["mrr@10"] = statistics.mean(mrr_at(peringkat[c], qrels[c]) for c in ids)
    hasil["n_klaim_qrels"] = len(ids)
    return hasil


# ---------------------------------------------------------------- audit kutipan
def _norm(teks):
    return re.sub(r"\s+", " ", teks).strip().lower()


def kutipan_ada(kutipan, teks_dok):
    """Kutipan sah bila setiap potongannya (dipisah … atau ...) yang >= 10 karakter ada di teks dokumen."""
    potongan = [p for p in re.split(r"…|\.\.\.", _norm(kutipan)) if len(p.strip()) >= 10]
    return bool(potongan) and all(p.strip() in _norm(teks_dok) for p in potongan)


# ---------------------------------------------------------------- satu run
def baca_run(jalur):
    jalur = Path(jalur)
    meta = json.loads(jalur.with_suffix("").with_suffix(".meta.json").read_text(encoding="utf-8")) \
        if jalur.with_suffix("").with_suffix(".meta.json").exists() else {}
    baris = [json.loads(b) for b in jalur.read_text(encoding="utf-8").splitlines() if b.strip()]
    return meta, baris


def nilai_run(baris, gold, qrels, korpus):
    # Selalu urai ulang raw_output dengan pengurai terbaru, supaya semua run dinilai dengan aturan yang sama.
    for b in baris:
        b["output"], b["format_valid"], b["masalah_format"] = urai_output(b["raw_output"])
    acuan = dict(zip(gold.claim_id, gold.label))
    tipe = dict(zip(gold.claim_id, gold.tipe))
    jawab = {b["claim_id"]: b for b in baris}
    hilang = [c for c in acuan if c not in jawab]
    if hilang:
        sys.exit(f"Run tidak lengkap: {len(hilang)} klaim tidak dijawab, mis. {hilang[:5]}")
    ids = list(acuan)
    g = [acuan[c] for c in ids]
    p = [jawab[c]["output"]["verdict"] for c in ids]
    f1, rinci = macro_f1(g, p)
    hasil = {"n": len(ids), "macro_f1": f1, "akurasi": statistics.mean(a == b for a, b in zip(g, p))}

    temporal = [c for c in ids if tipe[c] == "sudah_tidak_menjabat"]
    if temporal:
        hasil["akurasi_temporal"] = statistics.mean(acuan[c] == jawab[c]["output"]["verdict"] for c in temporal)
    hasil["abstain_rate"] = statistics.mean(v == "NOT_ENOUGH_EVIDENCE" for v in p)
    hasil["false_confident"] = statistics.mean(
        jawab[c]["output"]["verdict"] != acuan[c] and jawab[c]["output"]["verdict"] != "NOT_ENOUGH_EVIDENCE"
        and (jawab[c]["output"]["confidence"] or 0) >= AMBANG_YAKIN for c in ids)
    hasil["format_valid"] = statistics.mean(jawab[c]["format_valid"] for c in ids)

    peringkat = {c: jawab[c]["diambil"] for c in ids if jawab[c]["diambil"]}
    hasil.update(metrik_retrieval(peringkat, qrels))

    dikutip = relevan = kutipan_total = kutipan_sah = 0
    for c in ids:
        out = jawab[c]["output"]
        for e in out["evidence_for"] + out["evidence_against"]:
            dikutip += 1
            relevan += e["doc_id"] in qrels.get(c, {})
            if e["kutipan"]:
                kutipan_total += 1
                kutipan_sah += e["doc_id"] in korpus and kutipan_ada(e["kutipan"], korpus[e["doc_id"]]["teks"])
    hasil["n_dikutip"] = dikutip
    if dikutip:
        hasil["citation_precision"] = relevan / dikutip
    if kutipan_total:
        hasil["kutipan_valid"] = kutipan_sah / kutipan_total

    lat = [jawab[c]["latensi_detik"] for c in ids if jawab[c]["latensi_detik"] is not None]
    if lat:
        lat.sort()
        hasil["latensi_p50"] = statistics.median(lat)
        hasil["latensi_p95"] = lat[min(len(lat) - 1, math.ceil(0.95 * len(lat)) - 1)]
    tok = [jawab[c]["token_masuk"] + jawab[c]["token_keluar"] for c in ids
           if jawab[c]["token_masuk"] is not None and jawab[c]["token_keluar"] is not None]
    if tok:
        hasil["token_rata2"] = statistics.mean(tok)

    per_tipe = {}
    for t in sorted(set(tipe[c] for c in ids)):
        cs = [c for c in ids if tipe[c] == t]
        per_tipe[t] = {"n": len(cs), "akurasi": statistics.mean(acuan[c] == jawab[c]["output"]["verdict"] for c in cs)}
    hasil["per_label"] = rinci
    hasil["per_tipe"] = per_tipe
    hasil["matriks_kebingungan"] = {f"{a}->{b}": n for (a, b), n in sorted(Counter(zip(g, p)).items())}
    return hasil


def rangkum(daftar_hasil):
    """Rata-rata ± simpangan baku untuk metrik angka di tingkat atas."""
    kunci = [k for k, v in daftar_hasil[0].items() if isinstance(v, (int, float))]
    return {k: {"rata2": statistics.mean(h[k] for h in daftar_hasil if k in h),
                "sb": statistics.stdev([h[k] for h in daftar_hasil if k in h]) if len(daftar_hasil) > 1 else 0.0}
            for k in kunci}


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("run", nargs="+", help="file runs/*.jsonl (satu konfigurasi, beberapa run)")
    args = ap.parse_args()

    metas, hasil = [], []
    korpus = muat_korpus()
    for jalur in args.run:
        meta, baris = baca_run(jalur)
        metas.append(meta)
        himpunan = meta.get("himpunan")
        if not himpunan:
            sys.exit(f"{jalur}: file .meta.json tidak ada atau tidak menyebut himpunan.")
        hasil.append(nilai_run(baris, muat_gold(himpunan), muat_qrels(himpunan), korpus))
    if len({(m["konfigurasi"], m["himpunan"]) for m in metas}) != 1:
        sys.exit("Semua run harus dari konfigurasi dan himpunan yang sama.")

    ringkas = rangkum(hasil)
    konfig, himpunan = metas[0]["konfigurasi"], metas[0]["himpunan"]
    print(f"\n== {konfig} | {himpunan} | {len(hasil)} run ==")
    for k, v in ringkas.items():
        print(f"  {k:<20} {v['rata2']:.4f} ± {v['sb']:.4f}")
    print("  akurasi per tipe (run 1):", {t: round(v["akurasi"], 3) for t, v in hasil[0]["per_tipe"].items()})

    keluar = ROOT / "runs" / "hasil" / f"{konfig}_{himpunan}.json"
    keluar.parent.mkdir(parents=True, exist_ok=True)
    keluar.write_text(json.dumps({"konfigurasi": konfig, "himpunan": himpunan, "run": args.run,
                                  "meta": metas, "ringkasan": ringkas, "per_run": hasil},
                                 indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Tersimpan: {keluar.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
