"""Evaluasi retrieval saja (tanpa LLM): recall@k, nDCG@10, MRR@10 untuk keempat mode retrieval.

Kueri = teks klaim saja (tanpa as_of). Peringkat dokumen diambil dari 50 chunk teratas.

    .venv/bin/python src/evaluasi_retrieval.py --himpunan dev train
    .venv/bin/python src/evaluasi_retrieval.py --himpunan test     # hanya untuk laporan, jangan dipakai tuning

Catatan qrels: train/dev memakai qrels "perak" dari kolom bukti klaim.csv (otomatis);
test memakai qrels anotasi manusia (data/qrels.csv). Hasil: runs/hasil/retrieval_<himpunan>.json
"""
import argparse
import json
import time

from data_klaim import ROOT, muat_input, muat_qrels
from evaluasi import metrik_retrieval
from retrieval import MODE, Retriever, doc_berurutan

N_CHUNK = 50


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--himpunan", nargs="+", default=["dev"])
    ap.add_argument("--mode", nargs="+", default=MODE, choices=MODE)
    args = ap.parse_args()

    r = Retriever()
    print(f"versi_index {r.versi_index}: {len(r.chunk)} chunk, perangkat {r.perangkat}")
    for himpunan in args.himpunan:
        klaim = muat_input(himpunan)
        qrels = muat_qrels(himpunan)
        hasil = {"himpunan": himpunan, "versi_index": r.versi_index, "n_klaim": len(klaim),
                 "sumber_qrels": "anotasi_manusia" if himpunan in ("test", "manual", "test_semua") else "perak_otomatis",
                 "mode": {}}
        print(f"\n== {himpunan}: {len(klaim)} klaim, {len(qrels)} punya qrels ==")
        print(f"  {'mode':<14} {'R@1':>6} {'R@3':>6} {'R@5':>6} {'R@10':>6} {'R@20':>6} {'nDCG@10':>8} {'MRR@10':>7} {'ms/kueri':>9}")
        for mode in args.mode:
            t0 = time.time()
            peringkat = {k.claim_id: doc_berurutan(r.cari(k.klaim, mode, N_CHUNK)) for k in klaim.itertuples()}
            ms = (time.time() - t0) / len(klaim) * 1000
            m = metrik_retrieval(peringkat, qrels)
            m["ms_per_kueri"] = ms
            hasil["mode"][mode] = m
            print(f"  {mode:<14} {m['recall@1']:6.3f} {m['recall@3']:6.3f} {m['recall@5']:6.3f} {m['recall@10']:6.3f} "
                  f"{m['recall@20']:6.3f} {m['ndcg@10']:8.3f} {m['mrr@10']:7.3f} {ms:9.1f}")
        keluar = ROOT / "runs" / "hasil" / f"retrieval_{himpunan}.json"
        keluar.parent.mkdir(parents=True, exist_ok=True)
        keluar.write_text(json.dumps(hasil, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"  Tersimpan: {keluar.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
