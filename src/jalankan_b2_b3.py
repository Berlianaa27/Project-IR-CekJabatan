"""Menjalankan B2 (dense RAG) dan B3 (hybrid BM25+dense -> RRF -> reranker + filter metadata).

    .venv/bin/python src/jalankan_b2_b3.py --konfigurasi b2 b3 --himpunan dev --run 1 2 3

B2: dense e5-base, chunk 300 token, top-5 chunk ke LLM.
B3: hybrid RRF -> rerank bge-reranker-v2-m3 (30 kandidat) -> filter metadata:
    (a) paling banyak MAKS_PER_DOK chunk dari satu dokumen, supaya artikel jabatan/kabinet/penerus ikut masuk;
    (b) setiap chunk diberi label jenis dan tanggal versi artikel (rev_waktu); chunk revisi lama ditandai
        "REVISI LAMA" (pedoman pasal 5.2).
B3v2 (penyelarasan dengan dokumen tugas TBP: "BM25 + dense + fusion + reranker + metadata filter"): B3 + saringan
    metadata sebelum memilih konteks, dari teks klaim dan as_of saja (tanpa label):
    (c) jenis dokumen sesuai jenis jabatan di klaim: gubernur -> tokoh/jabatan/pilkada/revisi_lama;
        menteri/kementerian -> tokoh/jabatan/kementerian/kabinet/revisi_lama; jabatan lain -> semua jenis;
    (d) waktu versi: chunk revisi lama yang rev_waktu-nya SEBELUM as_of dibuang (revisi lama hanya berlaku sampai
        rev_waktu-nya, pedoman pasal 5.2).
    Bila saringan menyisakan < top_k chunk, sisa diisi dari hasil tanpa saringan (urutan semula).
Retrieval deterministik, jadi dihitung sekali per himpunan lalu dipakai ulang untuk 3 run.
Kolom `diambil` di run = urutan dokumen dari 50 chunk teratas (untuk recall@k / nDCG@10).
"""
import argparse
import re

from catat_run import PencatatRun
from data_klaim import muat_input
from llm import LLM, isi_placeholder, muat_prompt
from retrieval import Retriever, doc_berurutan

KONFIG = {
    "b2": {"versi_prompt": "b2_v1", "mode": "dense", "top_k": 5, "maks_per_dok": None},
    "b3": {"versi_prompt": "b2_v1", "mode": "hybrid_rerank", "top_k": 5, "maks_per_dok": 2},
    "b3v2": {"versi_prompt": "b2_v1", "mode": "hybrid_rerank", "top_k": 5, "maks_per_dok": 2, "saring_metadata": True},
}
JENIS_GUBERNUR = {"tokoh", "jabatan", "pilkada", "revisi_lama"}
JENIS_MENTERI = {"tokoh", "jabatan", "kementerian", "kabinet", "revisi_lama"}


def saring_metadata(hasil, klaim, as_of, top_k):
    """Saringan metadata B3v2: jenis dokumen sesuai jenis jabatan + buang revisi lama yang sudah kedaluwarsa."""
    teks = klaim.lower()
    if re.search(r"\bgubernur\b", teks):
        boleh = JENIS_GUBERNUR
    elif re.search(r"\b(menteri|kementerian|menko)\b", teks):
        boleh = JENIS_MENTERI
    else:
        boleh = None
    lolos = [c for c in hasil if (boleh is None or c["jenis"] in boleh)
             and not (c["jenis"] == "revisi_lama" and c["rev_waktu"][:10] < as_of)]
    if len(lolos) < top_k:
        lolos += [c for c in hasil if c not in lolos]
    return lolos
N_PERINGKAT = 50


def pilih_konteks(hasil, top_k, maks_per_dok):
    """Mengambil top_k chunk; bila maks_per_dok diisi, lewati chunk dari dokumen yang sudah penuh."""
    terpilih, hitung = [], {}
    for c in hasil:
        if maks_per_dok and hitung.get(c["doc_id"], 0) >= maks_per_dok:
            continue
        terpilih.append(c)
        hitung[c["doc_id"]] = hitung.get(c["doc_id"], 0) + 1
        if len(terpilih) == top_k:
            break
    return terpilih


def format_dokumen(konteks):
    baris = []
    for i, c in enumerate(konteks, 1):
        jenis = "REVISI LAMA" if c["jenis"] == "revisi_lama" else c["jenis"]
        baris.append(f"[{i}] doc_id: {c['doc_id']} | {c['judul']} | jenis: {jenis} | versi artikel: {c['rev_waktu'][:10]}\n"
                     + " ".join(c["teks"].split()))
    return "\n\n".join(baris)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--konfigurasi", nargs="+", default=["b2", "b3"], choices=list(KONFIG))
    ap.add_argument("--himpunan", default="dev")
    ap.add_argument("--run", nargs="+", type=int, default=[1, 2, 3])
    ap.add_argument("--batch", type=int, default=8)
    ap.add_argument("--temperature", type=float, default=0.3)
    ap.add_argument("--timpa", action="store_true")
    args = ap.parse_args()

    klaim = muat_input(args.himpunan)
    retr = Retriever()
    llm = LLM()
    for konfig in args.konfigurasi:
        k_ = KONFIG[konfig]
        system, user = muat_prompt(k_["versi_prompt"])
        print(f"{konfig}: retrieval {k_['mode']} untuk {len(klaim)} klaim ...")
        data = []
        for k in klaim.itertuples():
            hasil = retr.cari(k.klaim, k_["mode"], N_PERINGKAT)
            if k_.get("saring_metadata"):
                hasil = saring_metadata(hasil, k.klaim, k.as_of, k_["top_k"])
            konteks = pilih_konteks(hasil, k_["top_k"], k_["maks_per_dok"])
            chat = llm.teks_chat(system, isi_placeholder(user, klaim=k.klaim, as_of=k.as_of,
                                                         dokumen=format_dokumen(konteks)))
            data.append((k.claim_id, chat, doc_berurutan(hasil), [c["chunk_id"] for c in konteks]))
        for run in args.run:
            param = {**k_, "temperature": args.temperature, "top_p": 0.9, "max_new_tokens": 512,
                     "batch": args.batch, "kueri": "teks klaim", "catatan_latensi": "latensi = waktu batch / ukuran batch (tanpa retrieval)"}
            with PencatatRun(konfig, args.himpunan, run, seed=run, versi_prompt=k_["versi_prompt"], model=llm.nama,
                             versi_index=retr.versi_index, parameter=param, timpa=args.timpa) as log:
                for a in range(0, len(data), args.batch):
                    potong = data[a:a + args.batch]
                    hasil = llm.hasilkan([d[1] for d in potong], temperature=args.temperature, seed=run * 100_000 + a,
                                          max_new_tokens=512)
                    for (cid, _, diambil, chunk), h in zip(potong, hasil):
                        log.tulis(cid, h["teks"], h["token_masuk"], h["token_keluar"], h["latensi_detik"],
                                  diambil=diambil, jejak={"chunk_ke_llm": chunk})
            print(f"Selesai: {log.jalur.name} ({log.meta['durasi_detik']} detik)")


if __name__ == "__main__":
    main()
