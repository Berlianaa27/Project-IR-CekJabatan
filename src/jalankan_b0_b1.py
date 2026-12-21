"""Menjalankan B0 (LLM polos) dan B1 (few-shot + aturan abstain), tanpa retrieval.

    .venv/bin/python src/jalankan_b0_b1.py --konfigurasi b0 b1 --himpunan dev --run 1 2 3

Seed run k = k (dicatat di meta). Hasil: runs/<konfigurasi>_<himpunan>_run<k>.jsonl (+ .meta.json).
Lalu nilai dengan: .venv/bin/python src/evaluasi.py runs/b0_dev_run*.jsonl
"""
import argparse

from catat_run import PencatatRun
from data_klaim import muat_input
from llm import LLM, isi_placeholder, muat_prompt

VERSI_PROMPT = {"b0": "b0_v1", "b1": "b1_v1"}


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--konfigurasi", nargs="+", default=["b0", "b1"], choices=list(VERSI_PROMPT))
    ap.add_argument("--himpunan", default="dev")
    ap.add_argument("--run", nargs="+", type=int, default=[1, 2, 3])
    ap.add_argument("--batch", type=int, default=16)
    ap.add_argument("--temperature", type=float, default=0.3)
    ap.add_argument("--timpa", action="store_true")
    args = ap.parse_args()

    klaim = muat_input(args.himpunan)
    llm = LLM()
    for konfig in args.konfigurasi:
        versi = VERSI_PROMPT[konfig]
        system, user = muat_prompt(versi)
        chat = [llm.teks_chat(system, isi_placeholder(user, klaim=k.klaim, as_of=k.as_of)) for k in klaim.itertuples()]
        for run in args.run:
            param = {"temperature": args.temperature, "top_p": 0.9, "max_new_tokens": 320, "batch": args.batch,
                     "catatan_latensi": "latensi = waktu batch / ukuran batch"}
            with PencatatRun(konfig, args.himpunan, run, seed=run, versi_prompt=versi, model=llm.nama,
                             parameter=param, timpa=args.timpa) as log:
                for a in range(0, len(chat), args.batch):
                    hasil = llm.hasilkan(chat[a:a + args.batch], temperature=args.temperature, seed=run * 100_000 + a)
                    for k, h in zip(klaim.iloc[a:a + args.batch].itertuples(), hasil):
                        log.tulis(k.claim_id, h["teks"], h["token_masuk"], h["token_keluar"], h["latensi_detik"])
            print(f"Selesai: {log.jalur.name} ({log.meta['durasi_detik']} detik)")


if __name__ == "__main__":
    main()
