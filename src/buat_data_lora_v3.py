"""Tahap 4 (B5 v3): data latih QLoRA dengan rejection sampling (self-distillation terverifikasi).

Perbaikan dari v2 (src/buat_data_lora_v2.py, adapter b5_lora_v2 -> dev abstain 100%, adapter selalu menjawab
masa_jabatan kosong): di v2 jawaban yang SEMUA masa jabatannya dibuang verifikasi ikut menjadi target kosong, sehingga
39/44 contoh kosong memuat tanggal lengkap (mis. KAB-00304#5: "Supratman Andi Agtas menggantikan Yasonna Laoly").
v3:
  a. jawaban berisi yang semua masa jabatannya dibuang -> DITOLAK (alasan semua_dibuang), bukan target kosong;
  b. contoh kosong hanya dari chunk yang tidak menyebut satu pun nama pemegang kantor itu (negatif murni);
  c. keluaran mentah base model disimpan di index/lora_v3_mentah_<versi_index>.json (cache, tidak di-commit).

Deskripsi v2 (tetap berlaku untuk v3):

Masalah v1 (src/buat_data_lora.py): target ekstrak perak dari Wikidata sering menghilangkan pendahulu/penerus dan
menurunkan presisi tanggal ke tahun -> adapter b5_lora_v1 mengekstrak separuh masa jabatan B4 dan lebih banyak
tanggal tahun -> abstain naik (dev Macro-F1 0,760 vs B4 0,860).

v2: target = jawaban BASE MODEL sendiri (prompt b4_ekstrak_v1, sama seperti B4) pada pasangan (jabatan, chunk) train,
diverifikasi PER MASA JABATAN (versi pertama menolak seluruh jawaban bila satu periode salah -> hanya jawaban
1 periode yang lolos, padahal masalah v1 justru jumlah periode terlalu sedikit):
  1. JSON valid dengan kunci masa_jabatan (bila tidak: jawaban ditolak).
  2. Masa jabatan dipertahankan hanya bila: kutipan tertulis persis di chunk; mulai (dan selesai bila ada) tertulis
     di chunk dengan presisi yang sama (tanggal_tertulis tidak menurunkan presisi); bukan jabatan wakil (pasal 6.3);
     cocok dengan pemegang kantor itu di fakta_jabatan_v2.csv (nama cocok, tahun mulai sama, tahun selesai sama bila
     keduanya ada). Masa jabatan yang gagal dibuang dari target; duplikat (orang, mulai) dibuang.
  3. Jawaban ditolak bila masa jabatan yang tersisa melewatkan salah satu target perak v1 (orang + tahun mulai),
     agar model tidak belajar menghilangkan periode yang tanggalnya tertulis di chunk.
  4. Jawaban kosong hanya diterima bila target perak v1 juga kosong.
Percobaan: greedy dulu; yang ditolak dicoba sekali lagi dengan sampling (T=0,7). Yang tetap ditolak dibuang.
Contoh urai sama dengan v1 (target dari klaim.csv train).

Anti-bocor: hanya split train (latih) dan dev (validasi); fakta hanya untuk kantor train/dev; fakta tidak dibaca
saat inferensi.

Keluaran: data/lora_v3/latih.jsonl, data/lora_v3/validasi.jsonl, data/manifest_lora_v3.json

Menjalankan:
    .venv/bin/python src/buat_data_lora_v3.py
"""
import json
import random
from collections import Counter
from datetime import date
from pathlib import Path

import pandas as pd

from b4 import B4, _norm, ambil_json, jabatan_sah, nama_cocok, tanggal_tertulis
from buat_data_lora import PORSI_KOSONG, SEED, chunk_klaim, posisi_nama, sha256, target_ekstrak
from llm import LLM, isi_placeholder, muat_prompt
from retrieval import Retriever

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
OUT = DATA / "lora_v3"


def cek_periode(p, chunk, jabatan, pemegang):
    """Alasan pembuangan satu masa jabatan (str) atau None bila lolos."""
    if not isinstance(p, dict) or not p.get("orang") or not p.get("mulai"):
        return "isian"
    if not jabatan_sah(str(p.get("jabatan", "")), jabatan):
        return "wakil"
    kut = " ".join(str(p.get("kutipan") or "").split())
    if len(kut) < 15 or kut not in " ".join(chunk["teks"].split()):
        return "kutipan"
    if tanggal_tertulis(p["mulai"], chunk["teks"]) != p["mulai"]:
        return "mulai_tidak_tertulis"
    if p.get("selesai") and tanggal_tertulis(p["selesai"], chunk["teks"]) != p["selesai"]:
        return "selesai_tidak_tertulis"
    cocok = [r for r in pemegang.itertuples() if nama_cocok(r.orangLabel, p["orang"])
             and r.mulai[:4] == str(p["mulai"])[:4]]
    if not cocok:
        return "tidak_cocok_fakta"
    if p.get("selesai") and all(r.selesai and r.selesai[:4] != str(p["selesai"])[:4] for r in cocok):
        return "selesai_beda_fakta"
    return None


def verifikasi(obj, chunk, jabatan, pemegang, perak):
    """(target, alasan_tolak, alasan_buang): target = daftar masa jabatan yang lolos, atau None bila ditolak."""
    if not isinstance(obj, dict) or not isinstance(obj.get("masa_jabatan"), list):
        return None, "json", []
    simpan, buang, sudah = [], [], set()
    for p in obj["masa_jabatan"]:
        a = cek_periode(p, chunk, jabatan, pemegang)
        if a is None and (_norm(str(p["orang"])), str(p["mulai"])) in sudah:
            a = "duplikat"
        if a:
            buang.append(a)
            continue
        sudah.add((_norm(str(p["orang"])), str(p["mulai"])))
        simpan.append({k: p.get(k) for k in ("orang", "jabatan", "mulai", "selesai", "kutipan")})
    if obj["masa_jabatan"] and not simpan:
        return None, "semua_dibuang", buang
    for q in perak:
        if not any(nama_cocok(q["orang"], p["orang"]) and str(p["mulai"])[:4] == q["mulai"][:4] for p in simpan):
            return None, ("kosong_padahal_ada" if not obj["masa_jabatan"] else "melewatkan_perak"), buang
    return simpan, None, buang


def main():
    random.seed(SEED)
    klaim = pd.read_csv(DATA / "klaim.csv", dtype=str).fillna("")
    fakta = pd.read_csv(DATA / "fakta_jabatan_v2.csv", dtype=str).fillna("")
    kantor = {s: set(klaim[klaim.split == s].kantor) for s in ("train", "dev", "test")}
    assert not (kantor["train"] & kantor["test"]) and not (kantor["dev"] & kantor["test"]), "kantor bocor ke test"

    p_urai, p_ekstrak = muat_prompt("b4_urai_v1"), muat_prompt("b4_ekstrak_v1")
    retr = Retriever()
    llm = LLM()
    b4 = B4(llm, retr, temperature=0.0, batch=16)
    cache = json.loads((ROOT / "index" / f"lora_chunk_{retr.versi_index}.json").read_text())
    jalur_mentah = ROOT / "index" / f"lora_v3_mentah_{retr.versi_index}.json"
    mentah = json.loads(jalur_mentah.read_text()) if jalur_mentah.exists() else {}
    OUT.mkdir(parents=True, exist_ok=True)
    ringkasan = {}
    for split, nama_file in (("train", "latih.jsonl"), ("dev", "validasi.jsonl")):
        sub = klaim[klaim.split == split]
        jabatan_kantor = sub.groupby("kantor").jabatan.agg(lambda s: Counter(s).most_common(1)[0][0]).to_dict()
        # pasangan (kantor, chunk) sama dengan v1: chunk retrieval B4 + chunk tambahan yang menyebut jabatan & pemegang
        pasangan, sudah = [], set()
        for k in sub.itertuples():
            for c in chunk_klaim(b4, k, cache):
                if (k.kantor, c["chunk_id"]) not in sudah:
                    sudah.add((k.kantor, c["chunk_id"]))
                    pasangan.append((k.kantor, c))
        for kantor_id, jab in jabatan_kantor.items():
            pemegang = fakta[fakta.qid_jabatan == kantor_id]
            for c in retr.chunk:
                if (kantor_id, c["chunk_id"]) in sudah:
                    continue
                teks_n = _norm(c["judul"] + " " + c["teks"])
                if _norm(jab) in teks_n and any(posisi_nama(o, teks_n) for o in pemegang.orangLabel):
                    sudah.add((kantor_id, c["chunk_id"]))
                    pasangan.append((kantor_id, c))
        # target perak v1 sebagai pembanding (pasangan ambigu dibuang seperti v1)
        item = []
        for kantor_id, c in pasangan:
            perak = target_ekstrak(jabatan_kantor[kantor_id], c, fakta[fakta.qid_jabatan == kantor_id])
            if perak is not None:
                item.append({"kantor": kantor_id, "jabatan": jabatan_kantor[kantor_id], "chunk": c, "perak": perak,
                             "user": isi_placeholder(p_ekstrak[1], jabatan=jabatan_kantor[kantor_id], doc_id=c["doc_id"],
                                                     judul=c["judul"], dokumen=" ".join(c["teks"].split()))})
        print(f"{split}: {len(item)} pasangan (jabatan, chunk) diekstrak base model ...", flush=True)
        alasan, diterima, dibuang = Counter(), {}, Counter()
        for percobaan, suhu in enumerate((0.0, 0.7)):
            sisa = [i for i in range(len(item)) if i not in diterima]
            b4.temperature = suhu
            kunci = f"{split}|{percobaan}"
            if kunci not in mentah:
                mentah[kunci] = [h["teks"] for h in b4._llm([item[i]["user"] for i in sisa], p_ekstrak,
                                                            seed=SEED + percobaan, max_new_tokens=400)]
                jalur_mentah.write_text(json.dumps(mentah, ensure_ascii=False))
            hasil = [{"teks": t} for t in mentah[kunci]]
            for i, h in zip(sisa, hasil):
                it = item[i]
                obj = ambil_json(h["teks"])
                tgt, a, buang = verifikasi(obj, it["chunk"], it["jabatan"], fakta[fakta.qid_jabatan == it["kantor"]],
                                           it["perak"])
                if tgt is not None:
                    diterima[i] = {"masa_jabatan": tgt}
                    dibuang.update(buang)
                elif percobaan == 1:
                    alasan[a] += 1
            print(f"  percobaan {percobaan + 1} (T={suhu}): diterima {len(diterima)}/{len(item)}", flush=True)

        baris = [{"tugas": "urai", "system": p_urai[0], "user": isi_placeholder(p_urai[1], klaim=k.klaim),
                  "assistant": json.dumps({"orang": k.orang_diklaim, "jabatan": k.jabatan}, ensure_ascii=False),
                  "sumber": k.claim_id} for k in sub.drop_duplicates("klaim").itertuples()]
        isi, kosong = [], []
        for i, tgt in diterima.items():
            it = item[i]
            b = {"tugas": "ekstrak", "system": p_ekstrak[0], "user": it["user"],
                 "assistant": json.dumps(tgt, ensure_ascii=False), "sumber": f"{it['kantor']}|{it['chunk']['chunk_id']}"}
            if tgt["masa_jabatan"]:
                isi.append(b)
            elif not any(posisi_nama(o, _norm(it["chunk"]["judul"] + " " + it["chunk"]["teks"]))
                         for o in fakta[fakta.qid_jabatan == it["kantor"]].orangLabel):
                kosong.append(b)  # negatif murni: tidak ada nama pemegang kantor ini di chunk
        n_kosong = min(len(kosong), int(len(isi) * PORSI_KOSONG / (1 - PORSI_KOSONG)))
        baris += isi + random.sample(kosong, n_kosong)
        random.shuffle(baris)
        jalur = OUT / nama_file
        with open(jalur, "w", encoding="utf-8") as f:
            for b in baris:
                f.write(json.dumps(b, ensure_ascii=False) + "\n")
        n_periode = Counter(len(json.loads(b["assistant"])["masa_jabatan"]) for b in isi)
        presisi = Counter(len(p["mulai"]) for b in isi for p in json.loads(b["assistant"])["masa_jabatan"])
        ringkasan[split] = {"file": str(jalur.relative_to(ROOT)), "n": len(baris), "urai": sum(b["tugas"] == "urai" for b in baris),
                            "pasangan_diekstrak": len(item), "diterima": len(diterima), "ekstrak_berisi": len(isi),
                            "ekstrak_kosong": n_kosong, "ekstrak_kosong_tersedia": len(kosong),
                            "periode_per_contoh": dict(sorted(n_periode.items())),
                            "presisi_mulai": {"hari": presisi[10], "bulan": presisi[7], "tahun": presisi[4]},
                            "alasan_ditolak": dict(alasan.most_common()),
                            "periode_dibuang_dari_jawaban_diterima": dict(dibuang.most_common())}
        print(f"{split}: {ringkasan[split]}", flush=True)

    manifest = {
        "dibuat": date.today().isoformat(),
        "keterangan": "Data latih QLoRA B5 v3 (perbaikan v2: semua_dibuang ditolak, kosong hanya negatif murni): rejection sampling jawaban base model (prompt b4_ekstrak_v1) yang lolos "
                      "verifikasi per masa jabatan (teks chunk + fakta kantor train/dev). Hanya split train (latih) dan dev (validasi).",
        "base_model": llm.nama, "seed": SEED, "suhu_percobaan": [0.0, 0.7], "porsi_kosong_maks": PORSI_KOSONG,
        "prompt": ["b4_urai_v1", "b4_ekstrak_v1"],
        "input": {f"data/{n}": sha256(DATA / n) for n in ("klaim.csv", "fakta_jabatan_v2.csv", "korpus_retrieval.jsonl")},
        "output": {v["file"]: sha256(ROOT / v["file"]) for v in ringkasan.values()},
        "ringkasan": ringkasan,
    }
    (DATA / "manifest_lora_v3.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print("Tersimpan: data/manifest_lora_v3.json")


if __name__ == "__main__":
    main()
