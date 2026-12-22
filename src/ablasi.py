"""Tahap 5: ablation A1-A7, satu variabel per percobaan, di dev (dev dipakai untuk memilih konfigurasi; test tidak
disentuh). Acuan = B5 v3 (pipeline B4 + adapter b5_lora_v3), konfigurasi terbaik di dev dan parent B6.

  A1 retrieval dense saja                 (acuan: hybrid BM25+dense -> RRF -> reranker)
  A2 hybrid RRF tanpa reranker            (acuan: dengan reranker bge-reranker-v2-m3)
  A3 tanpa verifier tanggal               (acuan: tanggal hasil ekstraksi harus tertulis di chunk)
  A4 tanpa retry                          (acuan: retry <= 2x bila bukti belum cukup)
  A5 tanpa pemotongan oleh penerus        (acuan: masa jabatan tanpa tanggal selesai dipotong oleh mulai penerus,
                                           pedoman pasal 5.1)
  A6 analisis per slice klaim manual      (bebas / multi-hop / konflik) untuk B0-B6 - tanpa run baru
  A7 budget konteks: konteks awal 3 chunk (acuan: 6 chunk; ADR-002: batas konteks/budget token untuk model 1.5B)

Penyelarasan dengan dokumen tugas TBP (bagian 4.1), dibuat sesudah run A1-A7 di atas:
  TBP A1 chunking fixed vs heading-aware vs hierarchical -> A1H (heading-aware), A1R (hierarchical) di ablasi_chunking.py
  TBP A2 dense vs BM25 vs hybrid vs hybrid+rerank        -> evaluasi_retrieval.py (qrels identik) + run A1 (dense) dan
                                                            A2 (hybrid tanpa reranker) di atas sebagai dampak end-to-end
  TBP A3 tanpa vs dengan verifier                        -> A3 di atas (+ metrik unsupported claims / false refusal)
  TBP A4 tanpa vs dengan adapter pada parent B4          -> perbandingan run B4 vs B5 v3 (tanpa run baru)
  TBP A5 B6 tanpa vs dengan tool calling                 -> perbandingan run B5 v3 vs B6 (tanpa run baru)
  TBP A6 retrieval tetap vs adaptif per slice            -> A6T (tetap = tanpa retry, sama dengan A4 lama) di dev,
                                                            test, dan manual; acuan = B5 v3 (adaptif, retry <= 2x)
  TBP A7 dua level budget konteks                        -> A7 di atas
  A5 lama (tanpa pemotongan penerus) dilaporkan sebagai ablation tambahan.
  Rekap sesuai TBP: ablasi_tbp.py.

Variabel diubah lewat subkelas/penggantian fungsi modul b4 di proses ablation saja; src/b4.py tidak diedit.

Menjalankan:
    .venv/bin/python src/ablasi.py --ablasi A1 A2 A3 A4 A5 A7 --run 1 2 3
    .venv/bin/python src/ablasi.py --ablasi A6
    .venv/bin/python src/ablasi.py --ablasi A6T --himpunan test --run 1 2 3
"""
import argparse
import json
import statistics
import time
from datetime import timedelta
from pathlib import Path

import b4 as modul_b4
from b4 import B4, BATAS_DATA, urai_tanggal

ROOT = Path(__file__).resolve().parent.parent
ADAPTER = "checkpoints/b5_lora_v3"
KETERANGAN = {
    "A1": "retrieval dense saja (tanpa BM25, RRF, reranker)",
    "A2": "hybrid BM25+dense RRF tanpa reranker",
    "A3": "tanpa verifier tanggal (tanggal ekstraksi diterima apa adanya)",
    "A4": "tanpa retry (MAKS_RETRY=0)",
    "A5": "tanpa pemotongan masa jabatan oleh penerus (pasal 5.1 dimatikan)",
    "A7": "budget konteks: konteks awal 3 chunk (N_KONTEKS=3)",
    "A6T": "kebijakan retrieval tetap (tanpa retry, MAKS_RETRY=0) vs adaptif (acuan, retry <= 2x)",
}


def rentang_tanpa_penerus(p, semua, rev_waktu):
    """Seperti b4.rentang, tetapi selesai kosong TIDAK dipotong oleh mulai penerus."""
    m0, m1, _ = urai_tanggal(p["mulai"])
    if p["selesai"] and urai_tanggal(p["selesai"]):
        s0, s1, _ = urai_tanggal(p["selesai"])
        return m0, m1, s0, s1
    pasti = min(rev_waktu, BATAS_DATA) if rev_waktu else BATAS_DATA
    return m0, m1, max(pasti, m1), BATAS_DATA + timedelta(days=1)


def buat_sistem(ablasi, llm, retr):
    """Pasang satu perubahan; kembalikan objek B4 untuk ablation itu."""
    if ablasi in ("A1", "A2"):
        mode = "dense" if ablasi == "A1" else "hybrid"

        class B4Ablasi(B4):
            def _cari(self, kueri):
                if kueri not in self._cache:
                    self._cache[kueri] = self.retr.cari(kueri, mode, 30)
                return self._cache[kueri]
        return B4Ablasi(llm, retr)
    if ablasi == "A3":
        modul_b4.tanggal_tertulis = lambda iso, teks_chunk: iso if urai_tanggal(iso) else None
    elif ablasi in ("A4", "A6T"):
        modul_b4.MAKS_RETRY = 0
    elif ablasi == "A5":
        modul_b4.rentang = rentang_tanpa_penerus
    elif ablasi == "A7":
        modul_b4.N_KONTEKS = 3
    return B4(llm, retr)


def a6():
    """Akurasi dan Macro-F1 per slice klaim manual untuk semua sistem yang punya run manual."""
    import pandas as pd
    from data_klaim import muat_gold
    from evaluasi import baca_run, macro_f1
    gold = muat_gold("manual")
    tipe, label = dict(zip(gold.claim_id, gold.tipe)), dict(zip(gold.claim_id, gold.label))
    baris = []
    for jalur in sorted((ROOT / "runs").glob("*_manual_run1.jsonl")):
        konf = jalur.name.replace("_manual_run1.jsonl", "")
        per = {}
        for run in (1, 2, 3):
            j = ROOT / "runs" / f"{konf}_manual_run{run}.jsonl"
            if not j.exists():
                continue
            meta, isi = baca_run(j)
            jawab = {b["claim_id"]: (b.get("output") or {}).get("verdict") for b in isi}
            if not meta.get("selesai") and len(jawab) < len(label):  # run belum selesai -> lewati
                continue
            for t in sorted(set(tipe.values())):
                cs = [c for c in jawab if tipe.get(c) == t]
                _, rinci = macro_f1([label[c] for c in cs], [jawab[c] for c in cs])
                # Macro-F1 slice: rata-rata F1 atas label yang muncul di gold slice itu saja
                f1 = statistics.mean(r["f1"] for r in rinci.values() if r["n_gold"]) if cs else 0.0
                per.setdefault(t, []).append((statistics.mean(jawab[c] == label[c] for c in cs), f1))
        for t, v in per.items():
            baris.append({"konfigurasi": konf, "slice": t, "n_run": len(v), "n_klaim": sum(1 for c in tipe if tipe[c] == t),
                          "akurasi": round(statistics.mean(a for a, _ in v), 3),
                          "macro_f1": round(statistics.mean(f for _, f in v), 3)})
    df = pd.DataFrame(baris)
    jalur = ROOT / "runs" / "hasil" / "a6_slice_manual.csv"
    df.to_csv(jalur, index=False)
    print(df.pivot(index="konfigurasi", columns="slice", values="akurasi").to_string())
    print(f"Tersimpan: {jalur.relative_to(ROOT)}")


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--ablasi", nargs="+", required=True, choices=["A1", "A2", "A3", "A4", "A5", "A6", "A6T", "A7"])
    ap.add_argument("--run", nargs="+", type=int, default=[1, 2, 3])
    ap.add_argument("--himpunan", default="dev")
    ap.add_argument("--adapter", default=ADAPTER)
    args = ap.parse_args()
    if "A6" in args.ablasi:
        a6()
    lain = [a for a in args.ablasi if a != "A6"]
    if not lain:
        return
    import importlib
    from catat_run import PencatatRun
    from data_klaim import muat_input
    from llm import LLM
    from retrieval import Retriever
    klaim = muat_input(args.himpunan)
    retr, llm = Retriever(), LLM(adapter=args.adapter)
    for ablasi in lain:
        for run in args.run:
            importlib.reload(modul_b4)  # pulihkan semua variabel modul sebelum memasang satu perubahan
            globals()["B4"] = modul_b4.B4
            sistem = buat_sistem(ablasi, llm, retr)
            param = {"ablasi": ablasi, "keterangan": KETERANGAN[ablasi], "acuan": "b5v3 (B4 + adapter b5_lora_v3)",
                     "adapter": args.adapter, "temperature": sistem.temperature, "n_konteks": modul_b4.N_KONTEKS,
                     "maks_retry": modul_b4.MAKS_RETRY, "prompt": ["b4_urai_v1", "b4_ekstrak_v1"],
                     "catatan_latensi": "latensi = durasi run / jumlah klaim (pipeline berkelompok)"}
            with PencatatRun(f"{ablasi.lower()}_b5v3", args.himpunan, run, seed=run, versi_prompt="b4_urai_v1+b4_ekstrak_v1",
                             model=llm.nama, versi_index=retr.versi_index, parameter=param) as log:
                t0 = time.time()
                hasil = sistem.jalankan(klaim, seed=run * 100_000)
                lat = (time.time() - t0) / len(klaim)
                tok_in = sistem.statistik["token_masuk"] // len(klaim)
                tok_out = sistem.statistik["token_keluar"] // len(klaim)
                for k, h in zip(klaim.itertuples(), hasil):
                    log.tulis(k.claim_id, json.dumps(h["output"], ensure_ascii=False), tok_in, tok_out, lat,
                              diambil=h["diambil"], jejak=h["jejak"])
                log.meta["parameter"]["statistik_llm"] = sistem.statistik
            print(f"Selesai: {log.jalur.name} ({log.meta['durasi_detik']} detik)", flush=True)


if __name__ == "__main__":
    main()
