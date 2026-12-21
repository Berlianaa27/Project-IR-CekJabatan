"""Retrieval untuk B2/B3: chunking, BM25, dense (multilingual-e5-base), hybrid RRF, reranker bge.

Hanya membaca data/korpus_retrieval.jsonl (aturan anti-bocor).

Mode `cari()`:
  bm25           : BM25Okapi atas token huruf kecil
  dense          : e5-base, "query: ..." vs "passage: <judul>. <chunk>", cosine (FAISS inner product)
  hybrid         : Reciprocal Rank Fusion (k=60) dari top-N BM25 dan top-N dense          (B3 tanpa reranker)
  hybrid_rerank  : hybrid lalu top-M di-rerank dengan BAAI/bge-reranker-v2-m3              (B3)

Index (chunk + embedding) disimpan di index/<versi_index>/ dan dibangun ulang otomatis bila korpus atau
konfigurasi chunking berubah. versi_index dicatat di setiap run (src/catat_run.py).

Bangun index dan coba satu kueri:
    .venv/bin/python src/retrieval.py "Ganjar Pranowo Gubernur Jawa Tengah" --mode hybrid_rerank
"""
import argparse
import hashlib
import json
import re
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
KORPUS = ROOT / "data" / "korpus_retrieval.jsonl"
FOLDER_INDEX = ROOT / "index"
MODEL_EMBED = "intfloat/multilingual-e5-base"
MODEL_RERANK = "BAAI/bge-reranker-v2-m3"
MODE = ["bm25", "dense", "hybrid", "hybrid_rerank"]


def token_bm25(teks):
    return re.findall(r"\w+", teks.lower())


def sha256_file(jalur):
    return hashlib.sha256(Path(jalur).read_bytes()).hexdigest()


def potong_dokumen(teks, tokenizer, ukuran, tumpang):
    """Memotong teks menjadi jendela `ukuran` token (tokenizer e5) dengan `tumpang` token tumpang-tindih.

    Batas potongan diambil dari offset karakter, jadi teks chunk = potongan asli dokumen (bukan hasil decode).
    """
    offset = tokenizer(teks, add_special_tokens=False, return_offsets_mapping=True)["offset_mapping"]
    if not offset:
        return []
    potongan, mulai = [], 0
    langkah = ukuran - tumpang
    while True:
        akhir = min(mulai + ukuran, len(offset))
        potongan.append((offset[mulai][0], offset[akhir - 1][1]))
        if akhir == len(offset):
            break
        mulai += langkah
    return potongan


class Retriever:
    def __init__(self, ukuran_chunk=300, tumpang=50, perangkat=None, n_kandidat=100, n_rerank=30, rrf_k=60):
        self.konfig = {"ukuran_chunk": ukuran_chunk, "tumpang": tumpang, "model_embed": MODEL_EMBED,
                       "korpus_sha256": sha256_file(KORPUS)}
        self.versi_index = "idx-" + hashlib.sha256(json.dumps(self.konfig, sort_keys=True).encode()).hexdigest()[:10]
        self.n_kandidat, self.n_rerank, self.rrf_k = n_kandidat, n_rerank, rrf_k
        import torch
        self.perangkat = perangkat or ("cuda" if torch.cuda.is_available() else "cpu")
        self._embed = None
        self._rerank = None
        self._muat_atau_bangun()
        from rank_bm25 import BM25Okapi
        self.bm25 = BM25Okapi([token_bm25(c["judul"] + " " + c["teks"]) for c in self.chunk])

    # ------------------------------------------------------------ model (dimuat saat dibutuhkan)
    @property
    def embed(self):
        if self._embed is None:
            from sentence_transformers import SentenceTransformer
            self._embed = SentenceTransformer(MODEL_EMBED, device=self.perangkat)
        return self._embed

    @property
    def rerank(self):
        if self._rerank is None:
            from sentence_transformers import CrossEncoder
            self._rerank = CrossEncoder(MODEL_RERANK, device=self.perangkat, max_length=512)
        return self._rerank

    # ------------------------------------------------------------ index
    def _muat_atau_bangun(self):
        folder = FOLDER_INDEX / self.versi_index
        if (folder / "embedding.npy").exists():
            self.chunk = [json.loads(b) for b in open(folder / "chunk.jsonl", encoding="utf-8")]
            self.emb = np.load(folder / "embedding.npy")
        else:
            print(f"Membangun index {self.versi_index} ...")
            with open(KORPUS, encoding="utf-8") as f:
                dokumen = [json.loads(b) for b in f]
            tok = self.embed.tokenizer
            self.chunk = []
            for d in dokumen:
                for i, (a, b) in enumerate(potong_dokumen(d["teks"], tok, self.konfig["ukuran_chunk"],
                                                          self.konfig["tumpang"])):
                    self.chunk.append({"chunk_id": f"{d['doc_id']}#{i}", "doc_id": d["doc_id"], "judul": d["judul"],
                                       "jenis": d["jenis"], "rev_waktu": d["rev_waktu"], "revid": d["revid"],
                                       "awal": a, "akhir": b, "teks": d["teks"][a:b]})
            self.emb = self.embed.encode([f"passage: {c['judul']}. {c['teks']}" for c in self.chunk],
                                         batch_size=32, normalize_embeddings=True, show_progress_bar=True,
                                         convert_to_numpy=True).astype("float32")
            folder.mkdir(parents=True, exist_ok=True)
            with open(folder / "chunk.jsonl", "w", encoding="utf-8") as f:
                for c in self.chunk:
                    f.write(json.dumps(c, ensure_ascii=False) + "\n")
            np.save(folder / "embedding.npy", self.emb)
            (folder / "konfig.json").write_text(json.dumps({**self.konfig, "versi_index": self.versi_index,
                                                            "jumlah_chunk": len(self.chunk),
                                                            "jumlah_dokumen": len(dokumen)}, indent=2) + "\n")
            print(f"Index tersimpan: {folder.relative_to(ROOT)} ({len(self.chunk)} chunk dari {len(dokumen)} dokumen)")
        import faiss
        self.faiss = faiss.IndexFlatIP(self.emb.shape[1])
        self.faiss.add(self.emb)

    # ------------------------------------------------------------ pencarian
    def _bm25(self, kueri, n):
        skor = self.bm25.get_scores(token_bm25(kueri))
        urut = np.argsort(-skor)[:n]
        return [(int(i), float(skor[i])) for i in urut]

    def _dense(self, kueri, n):
        q = self.embed.encode([f"query: {kueri}"], normalize_embeddings=True, convert_to_numpy=True).astype("float32")
        skor, idx = self.faiss.search(q, n)
        return [(int(i), float(s)) for i, s in zip(idx[0], skor[0])]

    def _rrf(self, *daftar):
        skor = {}
        for hasil in daftar:
            for peringkat, (i, _) in enumerate(hasil):
                skor[i] = skor.get(i, 0.0) + 1 / (self.rrf_k + peringkat + 1)
        return sorted(skor.items(), key=lambda x: -x[1])

    def cari(self, kueri, mode="hybrid_rerank", k=10, filter_jenis=None):
        """Mengembalikan k chunk teratas: list dict (chunk + skor + peringkat)."""
        if mode not in MODE:
            raise ValueError(f"mode harus salah satu dari {MODE}")
        n = self.n_kandidat
        if mode == "bm25":
            hasil = self._bm25(kueri, n)
        elif mode == "dense":
            hasil = self._dense(kueri, n)
        else:
            hasil = self._rrf(self._bm25(kueri, n), self._dense(kueri, n))
        if filter_jenis:
            hasil = [(i, s) for i, s in hasil if self.chunk[i]["jenis"] in filter_jenis]
        if mode == "hybrid_rerank":
            calon = hasil[:self.n_rerank]
            skor = self.rerank.predict([(kueri, f"{self.chunk[i]['judul']}. {self.chunk[i]['teks']}") for i, _ in calon],
                                       batch_size=16, show_progress_bar=False)
            # top-M diurutkan ulang; sisanya tetap di belakang dengan urutan hybrid (skor reranker tidak ada)
            hasil = sorted(zip([i for i, _ in calon], map(float, skor)), key=lambda x: -x[1]) \
                + [(i, float("-inf")) for i, _ in hasil[self.n_rerank:]]
        return [{**self.chunk[i], "skor": s, "peringkat": r + 1} for r, (i, s) in enumerate(hasil[:k])]


def doc_berurutan(hasil_chunk):
    """Urutan doc_id unik dari daftar chunk (peringkat dokumen = peringkat chunk terbaiknya)."""
    return list(dict.fromkeys(c["doc_id"] for c in hasil_chunk))


def main():
    ap = argparse.ArgumentParser(description="Bangun index dan coba satu kueri.")
    ap.add_argument("kueri")
    ap.add_argument("--mode", default="hybrid_rerank", choices=MODE)
    ap.add_argument("-k", type=int, default=5)
    args = ap.parse_args()
    r = Retriever()
    print(f"versi_index: {r.versi_index}, {len(r.chunk)} chunk, perangkat {r.perangkat}")
    for c in r.cari(args.kueri, args.mode, args.k):
        print(f"{c['peringkat']:>2}. [{c['chunk_id']}] {c['judul']} ({c['jenis']})  skor {c['skor']:.4f}")
        print("    " + c["teks"][:200].replace("\n", " ") + " …")


if __name__ == "__main__":
    main()
