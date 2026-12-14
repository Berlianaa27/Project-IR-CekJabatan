"""Alat bantu annotator: mencari bukti di data/korpus_retrieval.jsonl.

Hanya membaca korpus_retrieval.jsonl (tidak membaca klaim.csv, fakta, atau gold).

Contoh:
    python src/cari_korpus.py "Idham Azis"                 # dokumen yang menyebut nama ini
    python src/cari_korpus.py "Idham Azis" Kapolri          # semua kata kunci harus ada
    python src/cari_korpus.py --doc TKH-00061               # tampilkan satu dokumen utuh
    python src/cari_korpus.py "Gubernur Aceh" --maks 20     # tampilkan lebih banyak hasil
"""
import argparse
import json
import re
from pathlib import Path

KORPUS = Path(__file__).resolve().parent.parent / "data" / "korpus_retrieval.jsonl"


def muat_korpus():
    """Membaca semua dokumen korpus retrieval."""
    with open(KORPUS, encoding="utf-8") as f:
        return [json.loads(baris) for baris in f]


def kepala(dok):
    """Satu baris identitas dokumen."""
    return (f"[{dok['doc_id']}] {dok['judul']}  (jenis: {dok['jenis']}, "
            f"rev_waktu: {dok['rev_waktu']}, revid: {dok['revid']})")


def potongan(teks, pola, konteks):
    """Mengambil potongan teks di sekitar setiap kecocokan pola."""
    hasil = []
    for m in pola.finditer(teks):
        a, b = max(0, m.start() - konteks), min(len(teks), m.end() + konteks)
        hasil.append(("…" if a > 0 else "") + teks[a:b].replace("\n", " ") + ("…" if b < len(teks) else ""))
    return hasil


def main():
    p = argparse.ArgumentParser(description="Cari bukti di korpus_retrieval.jsonl")
    p.add_argument("kata_kunci", nargs="*", help="kata kunci (semua harus ada di dokumen)")
    p.add_argument("--doc", help="tampilkan satu dokumen utuh berdasarkan doc_id")
    p.add_argument("--maks", type=int, default=10, help="jumlah dokumen maksimal yang ditampilkan")
    p.add_argument("--konteks", type=int, default=150, help="jumlah karakter di kiri-kanan kecocokan")
    p.add_argument("--potongan", type=int, default=3, help="jumlah potongan per dokumen")
    arg = p.parse_args()

    korpus = muat_korpus()

    if arg.doc:
        dok = next((d for d in korpus if d["doc_id"] == arg.doc), None)
        if dok is None:
            print(f"doc_id {arg.doc} tidak ditemukan.")
            return
        print(kepala(dok))
        print(dok["url"])
        print("-" * 80)
        print(dok["teks"])
        return

    if not arg.kata_kunci:
        p.error("isi kata kunci atau --doc")

    pola_semua = [re.compile(re.escape(k), re.IGNORECASE) for k in arg.kata_kunci]
    cocok = [d for d in korpus
             if all(pl.search(d["judul"] + " " + d["teks"]) for pl in pola_semua)]
    print(f"{len(cocok)} dokumen cocok untuk: {' + '.join(arg.kata_kunci)}\n")

    for dok in cocok[:arg.maks]:
        print(kepala(dok))
        for s in potongan(dok["teks"], pola_semua[0], arg.konteks)[:arg.potongan]:
            print("   ", s)
        print()
    if len(cocok) > arg.maks:
        print(f"... {len(cocok) - arg.maks} dokumen lain tidak ditampilkan (pakai --maks).")


if __name__ == "__main__":
    main()
