"""Tahap 5: ablation A1 dokumen tugas TBP – chunking fixed vs heading-aware vs hierarchical.

Satu variabel diubah: cara memotong dokumen korpus menjadi unit retrieval/konteks. Model embedding (e5), BM25, RRF,
reranker, prompt, adapter (b5_lora_v3), dan budget 6 unit konteks sama dengan acuan B5 v3.

  fixed        : acuan (src/retrieval.py) – jendela 300 token e5, tumpang 50, tanpa memperhatikan struktur dokumen
  heading      : heading-aware – dokumen dipotong di batas bagian Wikipedia (== Judul ==); bagian > 300 token dipotong
                 lagi dengan jendela 300/50 di DALAM bagian itu; bagian < 40 token digabung ke bagian berikutnya.
                 Teks yang di-embed/di-rerank diberi awalan "judul artikel – judul bagian".
  hierarki     : hierarchical (small-to-big) – induk = bagian dokumen (jendela maks. 512 token, tumpang 64, di dalam
                 bagian); anak = jendela 128 token (tumpang 32) di dalam induk. Pencarian (BM25, dense, reranker)
                 dilakukan pada anak; hasilnya dinaikkan ke induknya (unik, urutan anak terbaik) sebagai unit konteks.

Catatan: adapter b5_lora_v3 dilatih dengan chunk fixed; A1 hanya mengganti chunking pada retrieval dan konteks.

Yang diukur:
  retrieval (tanpa LLM, kueri = teks klaim, mode hybrid_rerank, qrels identik): recall@5/10 dokumen, nDCG@10, MRR@10,
  passage_recall@k (kalimat bukti qrels relevansi 2 benar-benar termuat di salah satu dari k unit teratas),
  ukuran index (jumlah unit, rata-rata token per unit, ukuran embedding), panjang konteks (token per unit konteks);
  end-to-end (dev, 3 run): Macro-F1, rationale support (groundedness), token per klaim.

Menjalankan:
    .venv/bin/python src/ablasi_chunking.py --retrieval --himpunan dev test
    .venv/bin/python src/ablasi_chunking.py --run 1 2 3 --strategi heading hierarki
    .venv/bin/python src/ablasi_chunking.py --rekap
Hasil: runs/hasil/a1_chunking.json, run log runs/a1h_b5v3_dev_run*.jsonl dan runs/a1r_b5v3_dev_run*.jsonl
"""
import argparse
import hashlib
import json
import re
import statistics
import time
from pathlib import Path

import numpy as np

import retrieval as modul_retrieval
from retrieval import FOLDER_INDEX, KORPUS, Retriever, doc_berurutan

ROOT = Path(__file__).resolve().parent.parent
ADAPTER = "checkpoints/b5_lora_v3"
POLA_BAGIAN = re.compile(r"(?m)^(={2,5})\s*([^=\n]+?)\s*\1\s*$")
NAMA_KONF = {"heading": "a1h_b5v3", "hierarki": "a1r_b5v3", "fixed": "b5v3"}


def bagian_dokumen(teks):
    """[(awal, akhir, judul_bagian)] berdasarkan baris judul bagian Wikipedia. Teks pembuka = bagian ''."""
    batas = [(m.start(), m.end(), m.group(2).strip()) for m in POLA_BAGIAN.finditer(teks)]
    hasil, mulai, judul = [], 0, ""
    for a, b, j in batas:
        if teks[mulai:a].strip():
            hasil.append((mulai, a, judul))
        mulai, judul = b, j
    if teks[mulai:].strip():
        hasil.append((mulai, len(teks), judul))
    return hasil


def jendela(teks, awal, akhir, tok, ukuran, tumpang):
    """Jendela token di dalam teks[awal:akhir]; kembalikan offset karakter absolut."""
    potong = teks[awal:akhir]
    off = tok(potong, add_special_tokens=False, return_offsets_mapping=True)["offset_mapping"]
    if not off:
        return []
    hasil, m = [], 0
    while True:
        e = min(m + ukuran, len(off))
        hasil.append((awal + off[m][0], awal + off[e - 1][1]))
        if e == len(off):
            break
        m += ukuran - tumpang
    return hasil


def n_token(teks, tok):
    return len(tok(teks, add_special_tokens=False)["input_ids"])


class RetrieverChunk(Retriever):
    """Retriever dengan strategi chunking lain; antarmuka cari() sama dengan Retriever."""

    def __init__(self, strategi, **kw):
        self.strategi = strategi
        super().__init__(**kw)

    def _muat_atau_bangun(self):
        self.konfig = {**self.konfig, "strategi": self.strategi}
        if self.strategi == "heading":
            self.konfig.update({"ukuran_chunk": 300, "tumpang": 50, "min_bagian": 40})
        else:
            self.konfig.update({"ukuran_induk": 512, "tumpang_induk": 64, "ukuran_anak": 128, "tumpang_anak": 32})
            self.konfig.pop("ukuran_chunk", None)
            self.konfig.pop("tumpang", None)
        self.versi_index = "idx-" + hashlib.sha256(json.dumps(self.konfig, sort_keys=True).encode()).hexdigest()[:10]
        folder = FOLDER_INDEX / self.versi_index
        if (folder / "embedding.npy").exists():
            self.chunk = [json.loads(b) for b in open(folder / "chunk.jsonl", encoding="utf-8")]
            self.emb = np.load(folder / "embedding.npy")
            if (folder / "induk.jsonl").exists():
                self.induk = [json.loads(b) for b in open(folder / "induk.jsonl", encoding="utf-8")]
        else:
            print(f"Membangun index {self.versi_index} ({self.strategi}) ...", flush=True)
            dokumen = [json.loads(b) for b in open(KORPUS, encoding="utf-8")]
            tok = self.embed.tokenizer
            self.chunk, self.induk = [], []
            for d in dokumen:
                teks = d["teks"]
                meta = {"doc_id": d["doc_id"], "judul": d["judul"], "jenis": d["jenis"], "rev_waktu": d["rev_waktu"],
                        "revid": d["revid"]}
                bagian = bagian_dokumen(teks)
                if self.strategi == "heading":
                    gabung, unit = None, []
                    for a, b, j in bagian:  # gabungkan bagian pendek ke bagian berikutnya
                        if gabung:
                            a, j = gabung[0], gabung[1] or j
                            gabung = None
                        if n_token(teks[a:b], tok) < self.konfig["min_bagian"] and (a, b) != bagian[-1][:2]:
                            gabung = (a, j)
                            continue
                        unit.append((a, b, j))
                    for a, b, j in unit:
                        for x, y in jendela(teks, a, b, tok, 300, 50):
                            self.chunk.append({"chunk_id": f"{d['doc_id']}#{sum(c['doc_id'] == d['doc_id'] for c in self.chunk)}",
                                               **meta, "bagian": j, "awal": x, "akhir": y, "teks": teks[x:y]})
                else:
                    for a, b, j in bagian:
                        for x, y in jendela(teks, a, b, tok, 512, 64):
                            i_induk = len(self.induk)
                            n_dok = sum(p["doc_id"] == d["doc_id"] for p in self.induk)
                            self.induk.append({"chunk_id": f"{d['doc_id']}#{n_dok}", **meta, "bagian": j,
                                               "awal": x, "akhir": y, "teks": teks[x:y]})
                            for u, v in jendela(teks, x, y, tok, 128, 32):
                                self.chunk.append({"chunk_id": f"{d['doc_id']}#{n_dok}.{u - x}", **meta, "bagian": j,
                                                   "induk": i_induk, "awal": u, "akhir": v, "teks": teks[u:v]})
            self.emb = self.embed.encode([f"passage: {self._teks_cari(c)}" for c in self.chunk], batch_size=32,
                                         normalize_embeddings=True, show_progress_bar=True,
                                         convert_to_numpy=True).astype("float32")
            folder.mkdir(parents=True, exist_ok=True)
            with open(folder / "chunk.jsonl", "w", encoding="utf-8") as f:
                for c in self.chunk:
                    f.write(json.dumps(c, ensure_ascii=False) + "\n")
            if self.induk:
                with open(folder / "induk.jsonl", "w", encoding="utf-8") as f:
                    for c in self.induk:
                        f.write(json.dumps(c, ensure_ascii=False) + "\n")
            np.save(folder / "embedding.npy", self.emb)
            (folder / "konfig.json").write_text(json.dumps({**self.konfig, "versi_index": self.versi_index,
                                                            "jumlah_chunk": len(self.chunk), "jumlah_induk": len(self.induk),
                                                            "jumlah_dokumen": len(dokumen)}, indent=2) + "\n")
            print(f"Index tersimpan: index/{self.versi_index} ({len(self.chunk)} unit cari, {len(self.induk)} induk)", flush=True)
        import faiss
        self.faiss = faiss.IndexFlatIP(self.emb.shape[1])
        self.faiss.add(self.emb)
        # BM25 dan reranker memakai teks dengan awalan judul artikel/bagian
        for c in self.chunk:
            c.setdefault("_cari", self._teks_cari(c))

    @staticmethod
    def _teks_cari(c):
        return f"{c['judul']} – {c['bagian']}. {c['teks']}" if c.get("bagian") else f"{c['judul']}. {c['teks']}"

    def cari(self, kueri, mode="hybrid_rerank", k=10, filter_jenis=None):
        hasil = super().cari(kueri, mode, k if self.strategi == "heading" else max(k * 4, 50), filter_jenis)
        if self.strategi == "heading":
            return hasil
        induk, urut = set(), []
        for h in hasil:
            i = h["induk"]
            if i in induk:
                continue
            induk.add(i)
            urut.append({**self.induk[i], "skor": h["skor"], "peringkat": len(urut) + 1})
            if len(urut) == k:
                break
        return urut


def bangun_retriever(strategi, perangkat=None):
    if strategi == "fixed":
        return Retriever(perangkat=perangkat)
    r = RetrieverChunk(strategi, perangkat=perangkat)
    # BM25 atas teks berawalan judul artikel + judul bagian (dense juga di-embed dengan awalan yang sama)
    from rank_bm25 import BM25Okapi
    r.bm25 = BM25Okapi([modul_retrieval.token_bm25(c["_cari"]) for c in r.chunk])
    return r


# ================================================================ evaluasi retrieval
def passage_ada(passage, teks):
    norm = lambda t: re.sub(r"\s+", " ", re.sub(r"[^\w\s]", " ", (t or "").lower())).strip()
    p, t = norm(passage), norm(teks)
    if not p:
        return False
    if p in t:
        return True
    kata = p.split()
    return len(kata) >= 8 and " ".join(kata[: len(kata) // 2]) in t  # potongan chunk bisa memotong kalimat bukti


def eval_retrieval(himpunan_daftar):
    import pandas as pd
    from data_klaim import muat_input, muat_qrels
    from evaluasi import metrik_retrieval
    hasil = {}
    for strategi in ("fixed", "heading", "hierarki"):
        r = bangun_retriever(strategi)
        tok = r.embed.tokenizer
        unit_konteks = r.induk if strategi == "hierarki" else r.chunk
        token_unit = [n_token(c["teks"], tok) for c in unit_konteks]
        info = {"versi_index": r.versi_index, "n_chunk": len(r.chunk), "n_unit_konteks": len(unit_konteks),
                "token_rata2_chunk": round(statistics.mean(token_unit), 1),
                "token_rata2_unit_cari": round(statistics.mean(n_token(c["teks"], tok) for c in r.chunk), 1),
                "embedding_mb": round(r.emb.nbytes / 2**20, 2)}
        for himpunan in himpunan_daftar:
            klaim = muat_input(himpunan)
            qrels = muat_qrels(himpunan)
            passage = {}
            if himpunan == "test":
                q = pd.read_csv(ROOT / "data" / "qrels.csv")
                for b in q[q.relevance == 2].itertuples():
                    if isinstance(b.passage, str) and b.passage.strip():
                        passage.setdefault(b.claim_id, []).append(b.passage)
            t0 = time.time()
            atas = {k.claim_id: r.cari(k.klaim, "hybrid_rerank", 50) for k in klaim.itertuples()}
            ms = 1000 * (time.time() - t0) / len(klaim)
            m = metrik_retrieval({c: doc_berurutan(v) for c, v in atas.items()}, qrels)
            info[himpunan] = {k: round(v, 3) for k, v in m.items() if k in ("recall@5", "recall@10", "ndcg@10", "mrr@10")}
            info[himpunan]["ms_per_kueri"] = round(ms, 1)
            if passage:
                for kk in (5, 10):
                    info[himpunan][f"passage_recall@{kk}"] = round(statistics.mean(
                        any(passage_ada(p, c["teks"]) for c in atas[cid][:kk] for p in ps)
                        for cid, ps in passage.items()), 3)
                info[himpunan]["n_klaim_passage"] = len(passage)
            print(strategi, himpunan, info[himpunan], flush=True)
        hasil[strategi] = info
        del r
        import gc
        import torch
        gc.collect()
        torch.cuda.empty_cache()
    return hasil


# ================================================================ end-to-end
def jalankan(strategi_daftar, run_daftar, himpunan):
    import importlib

    import b4 as modul_b4
    from catat_run import PencatatRun
    from data_klaim import muat_input
    from llm import LLM
    klaim = muat_input(himpunan)
    llm = LLM(adapter=ADAPTER)
    for strategi in strategi_daftar:
        retr = bangun_retriever(strategi)
        for run in run_daftar:
            importlib.reload(modul_b4)
            sistem = modul_b4.B4(llm, retr)
            param = {"ablasi": "A1 (TBP) chunking", "strategi": strategi, "keterangan": __doc__.split("\n\n")[1],
                     "acuan": "b5v3 (chunking fixed 300/50)", "adapter": ADAPTER, "temperature": sistem.temperature,
                     "n_konteks": modul_b4.N_KONTEKS, "maks_retry": modul_b4.MAKS_RETRY, "konfig_index": retr.konfig,
                     "prompt": ["b4_urai_v1", "b4_ekstrak_v1"],
                     "catatan_latensi": "latensi = durasi run / jumlah klaim (pipeline berkelompok)"}
            with PencatatRun(NAMA_KONF[strategi], himpunan, run, seed=run, versi_prompt="b4_urai_v1+b4_ekstrak_v1",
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
        del retr


def rekap():
    """Gabungkan hasil retrieval + end-to-end dev menjadi runs/hasil/a1_chunking.json."""
    from ablasi_tbp import metrik_dukungan, rata_metrik
    from data_klaim import muat_gold, muat_korpus, muat_qrels
    jalur = ROOT / "runs" / "hasil" / "a1_retrieval.json"
    ret = json.loads(jalur.read_text()) if jalur.exists() else {}
    gold, qrels, korpus = muat_gold("dev"), muat_qrels("dev"), muat_korpus()
    hasil = {}
    for strategi in ("fixed", "heading", "hierarki"):
        r = ret.get(strategi, {})
        konf = NAMA_KONF[strategi]
        ring = ROOT / "runs" / "hasil" / f"{konf}_dev.json"
        e2e = json.loads(ring.read_text())["ringkasan"] if ring.exists() else {}
        dukung = rata_metrik(konf, "dev", lambda b: metrik_dukungan(b, gold, qrels, korpus)) or {}
        t = r.get("test", {})
        hasil[strategi] = {"versi_index": r.get("versi_index"), "n_chunk": r.get("n_chunk"),
                           "n_unit_konteks": r.get("n_unit_konteks"), "token_rata2_chunk": r.get("token_rata2_chunk"),
                           "embedding_mb": r.get("embedding_mb"),
                           "recall@5": t.get("recall@5"), "recall@10": t.get("recall@10"), "ndcg@10": t.get("ndcg@10"),
                           "mrr@10": t.get("mrr@10"), "passage_recall@5": t.get("passage_recall@5"),
                           "passage_recall@10": t.get("passage_recall@10"), "ms_per_kueri": t.get("ms_per_kueri"),
                           "macro_f1_dev": (round(e2e["macro_f1"]["rata2"], 3), round(e2e["macro_f1"]["sb"], 3)) if e2e else None,
                           "token_konteks": (round(e2e["token_rata2"]["rata2"]), round(e2e["token_rata2"]["sb"])) if e2e else None,
                           "latensi_p95": round(e2e["latensi_p95"]["rata2"], 2) if e2e else None,
                           "rationale_support_dev": dukung.get("rationale_support"),
                           "dev_retrieval": r.get("dev")}
    keluar = ROOT / "runs" / "hasil" / "a1_chunking.json"
    keluar.write_text(json.dumps(hasil, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(hasil, indent=1, ensure_ascii=False))
    print(f"Tersimpan: {keluar.relative_to(ROOT)}")


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--retrieval", action="store_true", help="evaluasi retrieval ketiga strategi (tanpa LLM)")
    ap.add_argument("--himpunan", nargs="+", default=["dev", "test"])
    ap.add_argument("--run", nargs="+", type=int)
    ap.add_argument("--strategi", nargs="+", default=["heading", "hierarki"], choices=["heading", "hierarki"])
    ap.add_argument("--rekap", action="store_true")
    ap.add_argument("--bangun-index", action="store_true", help="hanya bangun index heading dan hierarki")
    ap.add_argument("--perangkat", default=None, help="cpu/cuda (default otomatis)")
    args = ap.parse_args()
    if args.bangun_index:
        for s in ("heading", "hierarki"):
            r = bangun_retriever(s, args.perangkat)
            print(s, r.versi_index, len(r.chunk), "unit cari", len(getattr(r, "induk", []) or []), "induk", flush=True)
    if args.retrieval:
        hasil = eval_retrieval(args.himpunan)
        jalur = ROOT / "runs" / "hasil" / "a1_retrieval.json"
        jalur.write_text(json.dumps(hasil, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"Tersimpan: {jalur.relative_to(ROOT)}")
    if args.run:
        jalankan(args.strategi, args.run, "dev")
    if args.rekap:
        rekap()


if __name__ == "__main__":
    main()
