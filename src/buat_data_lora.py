"""Tahap 4 (B5): membuat data latih QLoRA untuk dua tugas LLM di pipeline B4.

Tugas yang dilatih (prompt SAMA dengan B4: prompts/b4_urai_v1.txt dan prompts/b4_ekstrak_v1.txt):
  1. urai    : klaim -> {"orang", "jabatan"}. Target dari kolom orang_diklaim + jabatan di klaim.csv.
  2. ekstrak : (jabatan target, satu chunk korpus) -> {"masa_jabatan": [...]}. Chunk diambil dengan retrieval yang
               sama seperti B4 (kueri klaim/orang+jabatan/jabatan, lalu kueri retry). Target "perak": pemegang
               jabatan menurut fakta_jabatan_v2.csv (Wikidata) yang NAMA dan TANGGAL-nya benar-benar tertulis
               di chunk. Presisi tanggal mengikuti teks (verifier tanggal_tertulis B4); kutipan = kalimat chunk
               yang memuat tanggal itu. Chunk tanpa pemegang jabatan bertanggal -> {"masa_jabatan": []}.
               Selain chunk hasil retrieval, ditambah chunk lain yang menyebut jabatan kantor train/dev itu dan nama
               salah satu pemegangnya (memperbanyak contoh berisi). Nama + tanggal harus ada di kalimat yang sama.

Aturan anti-bocor (aturan proyek):
  - Hanya klaim split train (data latih) dan dev (validasi). Split dibuat per kantor, jadi fakta yang dipakai
    hanya milik kantor train/dev; kantor test tidak pernah dipakai (dicek dengan assert).
  - fakta_jabatan_v2.csv hanya dipakai di sini untuk membuat target latih, tidak pernah dibaca saat inferensi.

Keluaran:
  data/lora/latih.jsonl, data/lora/validasi.jsonl   (satu baris = {tugas, system, user, assistant, sumber})
  data/manifest_lora.json                            (SHA-256 input dan output, jumlah per tugas)

Menjalankan:
    .venv/bin/python src/buat_data_lora.py
"""
import hashlib
import json
import random
import re
from collections import Counter
from datetime import date
from pathlib import Path

import pandas as pd

from b4 import B4, BULAN, MAKS_PER_DOK, N_KONTEKS, N_RETRY_CHUNK, _norm, tanggal_tertulis, token_nama  # noqa: F401
from llm import isi_placeholder, muat_prompt
from retrieval import Retriever

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
OUT = DATA / "lora"
SEED = 42
JENDELA = 400          # jarak maks (karakter) antara nama dan tanggal di chunk
PORSI_KOSONG = 0.35    # porsi maks contoh ekstrak bertarget kosong


def sha256(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def teks_tanggal(iso):
    """Bentuk tanggal seperti tertulis di Wikipedia untuk iso hasil tanggal_tertulis."""
    b = iso.split("-")
    if len(b) == 3:
        return f"{int(b[2])} {BULAN[int(b[1]) - 1].lower()} {b[0]}"
    if len(b) == 2:
        return f"{BULAN[int(b[1]) - 1].lower()} {b[0]}"
    return b[0]


def posisi_nama(nama, teks_norm):
    """Posisi kemunculan token nama (token terpanjang = paling khas). Nama cocok bila semua token ada,
    atau minimal 2 token ada (nama Wikidata sering lebih panjang dari nama di artikel)."""
    tok = token_nama(nama)
    ada = [t for t in tok if re.search(rf"\b{t}\b", teks_norm)]
    if not tok or not (len(ada) == len(tok) or len(ada) >= 2):
        return []
    khas = max(ada, key=len)
    return [m.start() for m in re.finditer(rf"\b{khas}\b", teks_norm)]


def posisi_tanggal(iso, teks_norm):
    return [m.start() for m in re.finditer(re.escape(teks_tanggal(iso)), teks_norm)]


def dekat(pos_a, pos_b):
    return any(abs(a - b) <= JENDELA for a in pos_a for b in pos_b)


def kalimat_dengan(teks, frasa, nama_tok):
    """Kalimat chunk (teks asli, spasi dirapikan) yang memuat frasa tanggal DAN nama orang di kalimat yang sama.
    None bila tidak ada (tanggal kemungkinan milik orang lain)."""
    for k in re.split(r"(?<=[.!?])\s+", " ".join(teks.split())):
        if frasa in k.lower() and any(re.search(rf"\b{t}\b", k.lower()) for t in nama_tok):
            return k
    return None


def tanggal_dari_kalimat(iso, kalimat):
    """Bila iso berpresisi bulan dan kalimat menulis tepat satu tanggal lengkap di bulan itu, pakai tanggal teks
    (Wikidata kadang beda 1 hari dari Wikipedia; target mengikuti teks)."""
    b = iso.split("-")
    if len(b) != 2:
        return iso
    hari = set(re.findall(rf"\b(\d{{1,2}}) {BULAN[int(b[1]) - 1].lower()} {b[0]}", kalimat.lower()))
    return f"{b[0]}-{b[1]}-{int(hari.pop()):02d}" if len(hari) == 1 else iso


def target_ekstrak(jabatan, chunk, pemegang):
    """Daftar masa_jabatan perak untuk (jabatan, chunk), atau None bila chunk ambigu (dibuang)."""
    teks_n = _norm(chunk["judul"] + " " + chunk["teks"])
    isi_n = _norm(chunk["teks"])
    kata_jab = [t for t in re.findall(r"[a-z]+", jabatan.lower()) if len(t) > 2 and t not in {"dan", "yang"}]
    if not all(t in teks_n for t in kata_jab):
        return []   # jabatan target tidak disebut -> target kosong
    hasil = []
    for r in pemegang.itertuples():
        p_nama = posisi_nama(r.orangLabel, teks_n)
        if not p_nama:
            continue
        mulai = tanggal_tertulis(r.mulai, chunk["teks"]) if r.mulai else None
        if not mulai or not dekat(p_nama, posisi_tanggal(mulai, teks_n)):
            continue
        selesai = None
        if r.selesai:
            selesai = tanggal_tertulis(r.selesai, chunk["teks"])
            if selesai and not dekat(p_nama, posisi_tanggal(selesai, teks_n)):
                selesai = None
            if not selesai and str(r.selesai)[:4] in isi_n:
                return None  # tahun selesai tertulis tetapi tidak bisa dipastikan -> ambigu, buang chunk
        kutipan = kalimat_dengan(chunk["teks"], teks_tanggal(mulai), token_nama(r.orangLabel))
        if not kutipan:
            continue
        mulai = tanggal_dari_kalimat(mulai, kutipan)
        if selesai:
            selesai = tanggal_dari_kalimat(selesai, kutipan)
        nama_teks = r.orangLabel
        hasil.append({"orang": nama_teks, "jabatan": jabatan, "mulai": mulai, "selesai": selesai, "kutipan": kutipan})
    hasil.sort(key=lambda p: p["mulai"])
    return hasil


def chunk_klaim(b4, k, cache):
    """Chunk yang akan dilihat B4 untuk klaim ini: 6 chunk awal + 2x4 chunk retry (pakai orang/jabatan gold).
    Hasil disimpan di index/ (cache, tidak di-commit) karena reranking lambat."""
    if k.claim_id in cache:
        return [b4.retr.chunk[i] for i in cache[k.claim_id]]
    orang, jab, th = k.orang_diklaim, k.jabatan, k.as_of[:4]
    dipakai = b4._gabung([k.klaim, f"{orang} {jab}", jab], set(), N_KONTEKS)
    for kueri in ([orang, f"{jab} {th}"], [f"menggantikan {orang}", f"daftar {jab}"]):
        dipakai += b4._gabung(kueri, {c["chunk_id"] for c in dipakai}, N_RETRY_CHUNK)
    posisi = {c["chunk_id"]: i for i, c in enumerate(b4.retr.chunk)}
    cache[k.claim_id] = [posisi[c["chunk_id"]] for c in dipakai]
    return dipakai


def main():
    random.seed(SEED)
    klaim = pd.read_csv(DATA / "klaim.csv", dtype=str).fillna("")
    fakta = pd.read_csv(DATA / "fakta_jabatan_v2.csv", dtype=str).fillna("")
    kantor = {s: set(klaim[klaim.split == s].kantor) for s in ("train", "dev", "test")}
    assert not (kantor["train"] & kantor["test"]) and not (kantor["dev"] & kantor["test"]) \
        and not (kantor["train"] & kantor["dev"]), "kantor bocor antar-split"

    p_urai, p_ekstrak = muat_prompt("b4_urai_v1"), muat_prompt("b4_ekstrak_v1")
    retr = Retriever()
    b4 = B4(None, retr)
    jalur_cache = ROOT / "index" / f"lora_chunk_{retr.versi_index}.json"
    cache = json.loads(jalur_cache.read_text()) if jalur_cache.exists() else {}
    OUT.mkdir(parents=True, exist_ok=True)
    ringkasan = {}
    for split, nama_file in (("train", "latih.jsonl"), ("dev", "validasi.jsonl")):
        sub = klaim[klaim.split == split]
        baris = []
        # 1. urai
        for k in sub.drop_duplicates("klaim").itertuples():
            baris.append({"tugas": "urai", "system": p_urai[0], "user": isi_placeholder(p_urai[1], klaim=k.klaim),
                          "assistant": json.dumps({"orang": k.orang_diklaim, "jabatan": k.jabatan}, ensure_ascii=False),
                          "sumber": k.claim_id})
        # 2. ekstrak
        jabatan_kantor = sub.groupby("kantor").jabatan.agg(lambda s: Counter(s).most_common(1)[0][0]).to_dict()
        sudah, isi, kosong, buang, tambahan = set(), [], [], 0, 0

        def proses(kantor_id, c):
            """Satu contoh ekstrak untuk (kantor, chunk); kembalikan True bila target berisi."""
            nonlocal buang
            kunci = (kantor_id, c["chunk_id"])
            if kunci in sudah:
                return False
            sudah.add(kunci)
            jab = jabatan_kantor[kantor_id]
            tgt = target_ekstrak(jab, c, fakta[fakta.qid_jabatan == kantor_id])
            if tgt is None:
                buang += 1
                return False
            b = {"tugas": "ekstrak", "system": p_ekstrak[0],
                 "user": isi_placeholder(p_ekstrak[1], jabatan=jab, doc_id=c["doc_id"], judul=c["judul"],
                                         dokumen=" ".join(c["teks"].split())),
                 "assistant": json.dumps({"masa_jabatan": tgt}, ensure_ascii=False),
                 "sumber": f"{kantor_id}|{c['chunk_id']}"}
            (isi if tgt else kosong).append(b)
            return bool(tgt)

        # 2a. chunk yang dilihat B4 (retrieval dengan orang/jabatan gold)
        for k in sub.itertuples():
            for c in chunk_klaim(b4, k, cache):
                proses(k.kantor, c)
        # 2b. tambahan: chunk lain yang menyebut jabatan kantor ini DAN nama salah satu pemegangnya
        for kantor_id, jab in jabatan_kantor.items():
            pemegang = fakta[fakta.qid_jabatan == kantor_id]
            for c in retr.chunk:
                if (kantor_id, c["chunk_id"]) in sudah:
                    continue
                teks_n = _norm(c["judul"] + " " + c["teks"])
                if _norm(jab) in teks_n and any(posisi_nama(o, teks_n) for o in pemegang.orangLabel):
                    tambahan += proses(kantor_id, c)
        n_kosong = min(len(kosong), int(len(isi) * PORSI_KOSONG / (1 - PORSI_KOSONG)))
        baris += isi + random.sample(kosong, n_kosong)
        random.shuffle(baris)
        jalur = OUT / nama_file
        with open(jalur, "w", encoding="utf-8") as f:
            for b in baris:
                f.write(json.dumps(b, ensure_ascii=False) + "\n")
        ringkasan[split] = {"file": str(jalur.relative_to(ROOT)), "n": len(baris),
                            "urai": sum(b["tugas"] == "urai" for b in baris), "ekstrak_berisi": len(isi),
                            "ekstrak_kosong": n_kosong, "ekstrak_kosong_tersedia": len(kosong),
                            "chunk_ambigu_dibuang": buang, "ekstrak_berisi_dari_tambahan": tambahan, "kantor": len(kantor[split])}
        print(f"{split}: {ringkasan[split]}")
        jalur_cache.write_text(json.dumps(cache))

    manifest = {
        "dibuat": date.today().isoformat(),
        "keterangan": "Data latih QLoRA B5 (urai + ekstrak), hanya split train (latih) dan dev (validasi). "
                      "Target ekstrak perak dari fakta_jabatan_v2.csv, disaring: nama dan tanggal harus tertulis di chunk.",
        "seed": SEED, "jendela_nama_tanggal": JENDELA, "porsi_kosong_maks": PORSI_KOSONG,
        "prompt": ["b4_urai_v1", "b4_ekstrak_v1"],
        "input": {f"data/{n}": sha256(DATA / n) for n in ("klaim.csv", "fakta_jabatan_v2.csv", "korpus_retrieval.jsonl")},
        "output": {v["file"]: sha256(ROOT / v["file"]) for v in ringkasan.values()},
        "ringkasan": ringkasan,
    }
    (DATA / "manifest_lora.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print("Tersimpan: data/manifest_lora.json")


if __name__ == "__main__":
    main()
