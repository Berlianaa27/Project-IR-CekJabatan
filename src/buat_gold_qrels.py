"""
Tahap 3 (akhir): dari hasil anotasi A dan B + keputusan adjudikasi, buat:
  - data/anotasi/disagreement_log.csv   (klaim yang labelnya berbeda + keputusan)
  - data/gold_test.csv                  (gold label final 199 klaim test)
  - data/qrels.csv                      (dokumen bukti per klaim, relevance 2/1/0)
  - data/anotasi/banding_gold_otomatis.csv (gold vs label otomatis Wikidata)
  - data/manifest_anotasi.json          (SHA-256 semua input dan output)

Cara pakai (dari folder IR/):
    python src/buat_gold_qrels.py

Aturan (pedoman_anotasi.md v1.0, bagian 8 no. 5):
  - Label sama -> langsung jadi gold. Label beda -> pakai keputusan di ADJUDIKASI.
  - qrels: bukti_utama = relevance 2, bukti_pendukung = relevance 1, NONE = relevance 0.
    Untuk klaim yang disepakati, bukti A dan B digabung (union).
    Untuk klaim hasil adjudikasi, bukti diambil dari keputusan adjudikasi.
"""

import csv
import hashlib
import json
import warnings
from collections import Counter
from datetime import date
from pathlib import Path

import openpyxl

warnings.filterwarnings("ignore", category=UserWarning, module="openpyxl")

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
FILE_A = DATA / "anotasi" / "hasil" / "anotasi_A_selesai.xlsx"
FILE_B = DATA / "anotasi" / "hasil" / "anotasi_B_selesai.xlsx"

# Keputusan adjudikasi (disepakati A dan B pada 2026-12-18).
ADJUDIKASI = {
    "C-00020": {
        "label": "SUPPORTED", "pasal": "4.2, 4.5",
        "bukti_utama": "TKH-00051", "bukti_pendukung": ["TKH-00140"], "tag": "",
        "alasan": "TKH-00051 hanya menyebut periode 2009–2014, tetapi TKH-00140 menyebut penerusnya "
                  "(Tjahjo Kumolo) menjabat Mendagri mulai 27 Oktober 2014, jadi pada 16 September 2014 "
                  "Gamawan masih menjabat (sama dengan pola latihan no. 4).",
    },
    "C-00153": {
        "label": "SUPPORTED", "pasal": "4.1, 4.2, 4.5",
        "bukti_utama": "TKH-00008", "bukti_pendukung": ["TKH-00115", "TKH-00004"], "tag": "",
        "alasan": "TKH-00115: Airlangga menggantikan Saleh Husin pada 27 Juli 2016; TKH-00004: Agus Gumiwang "
                  "menjabat Menteri Perindustrian mulai 23 Oktober 2019. as_of 25 Agustus 2019 ada di antaranya.",
    },
    "C-00356": {
        "label": "NOT_ENOUGH_EVIDENCE", "pasal": "4.5, 2.1",
        "bukti_utama": "TKH-00105", "bukti_pendukung": ["PIL-00231"], "tag": "tanggal_tidak_presisi",
        "alasan": "Korpus hanya menyebut 'sejak 2018 sampai 2023'; tanggal selesai Ridwan Kamil dan tanggal mulai "
                  "Pj penggantinya tidak ada di korpus, sedangkan as_of jatuh di tahun pergantian 2023.",
    },
    "C-00386": {
        "label": "SUPPORTED", "pasal": "4.1, 4.2, 4.5",
        "bukti_utama": "TKH-00115", "bukti_pendukung": ["TKH-00008", "TKH-00004"], "tag": "",
        "alasan": "TKH-00115: Airlangga menjabat mulai 27 Juli 2016; TKH-00004: penerusnya mulai 23 Oktober 2019. "
                  "as_of 17 Februari 2019 ada di antaranya.",
    },
    "C-00552": {
        "label": "NOT_ENOUGH_EVIDENCE", "pasal": "4.5, 2.1, 6.1",
        "bukti_utama": "PIL-00231", "bukti_pendukung": [], "tag": "tanggal_tidak_presisi",
        "alasan": "PIL-00231 hanya menyebut Bey ditunjuk sebagai Pj Gubernur 'hingga 2024 jika diperpanjang' tanpa "
                  "tanggal mulai/selesai; as_of 26 Mei 2024 tidak bisa dipastikan.",
    },
}


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def ambil_id(nilai):
    """Isian drop-down berbentuk 'TKH-00140 | Tjahjo Kumolo' -> 'TKH-00140'."""
    return str(nilai or "").split("|")[0].strip()


def teks(nilai):
    return str(nilai or "").strip()


def baca_anotasi(path):
    wb = openpyxl.load_workbook(path, read_only=True)
    baris = list(wb["anotasi"].iter_rows(values_only=True))
    kolom = list(baris[0])
    wb.close()
    return [dict(zip(kolom, b)) for b in baris[1:] if b and b[0]]


def baca_revid():
    """doc_id -> revid, dari source_register (artikel terkini + revisi lama)."""
    revid = {}
    for nama in ("source_register.csv", "source_register_revisi.csv"):
        with open(DATA / nama, encoding="utf-8") as f:
            for r in csv.DictReader(f):
                revid[r["doc_id"]] = r["revid"]
    return revid


def tulis_csv(path, kolom, baris):
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=kolom)
        w.writeheader()
        w.writerows(baris)
    print(f"  ✔ {path.relative_to(ROOT)}  ({len(baris)} baris)")


def main():
    data_a, data_b = baca_anotasi(FILE_A), baca_anotasi(FILE_B)
    assert [d["claim_id"] for d in data_a] == [d["claim_id"] for d in data_b], "claim_id A dan B tidak sama"
    revid = baca_revid()
    id_korpus = set(revid)

    beda = {a["claim_id"] for a, b in zip(data_a, data_b) if teks(a["label"]) != teks(b["label"])}
    assert beda == set(ADJUDIKASI), f"Klaim beda {sorted(beda)} tidak sama dengan daftar ADJUDIKASI"

    log, gold, qrels = [], [], []
    for a, b in zip(data_a, data_b):
        cid = a["claim_id"]
        if cid in ADJUDIKASI:
            keputusan = ADJUDIKASI[cid]
            label = keputusan["label"]
            utama = [keputusan["bukti_utama"]]
            pendukung = keputusan["bukti_pendukung"]
            tag = keputusan["tag"]
            # kutipan diambil dari annotator yang labelnya sama dengan keputusan
            pemenang = a if teks(a["label"]) == label else b
            kutipan = teks(pemenang["kutipan_bukti"])
            sumber = "adjudikasi"
            log.append({
                "claim_id": cid, "klaim": a["klaim"], "as_of": a["as_of"],
                "label_A": a["label"], "label_B": b["label"], "keputusan": label,
                "alasan": keputusan["alasan"], "pasal": keputusan["pasal"], "kasus_sulit": "tidak",
            })
            aturan_2 = f"adjudikasi; pasal {keputusan['pasal']}"
        else:
            label = teks(a["label"])
            utama = []
            for d in (a, b):
                x = ambil_id(d["bukti_utama"])
                if x and x != "NONE" and x not in utama:
                    utama.append(x)
            pendukung = []
            for d in (a, b):
                for k in ("bukti_pendukung_1", "bukti_pendukung_2"):
                    x = ambil_id(d[k])
                    if x and x != "NONE" and x not in utama and x not in pendukung:
                        pendukung.append(x)
            tag = ";".join(sorted({teks(d["tag"]) for d in (a, b) if teks(d["tag"])}))
            kutipan = teks(a["kutipan_bukti"]) or teks(b["kutipan_bukti"])
            sumber = "sepakat"
            aturan_2 = "bukti utama (A/B sepakat)"

        for x in utama + pendukung:
            assert x in id_korpus, f"{cid}: doc_id {x} tidak ada di korpus"

        gold.append({
            "claim_id": cid, "klaim": a["klaim"], "as_of": a["as_of"], "label_gold": label,
            "label_A": a["label"], "label_B": b["label"], "sumber_label": sumber,
            "bukti_utama": ";".join(utama), "bukti_pendukung": ";".join(pendukung),
            "kutipan_bukti": kutipan, "tag": tag,
        })

        # qrels: satu baris per pasangan klaim–dokumen
        if not utama and not pendukung:
            qrels.append({"claim_id": cid, "doc_id": "NONE", "passage": "", "revid": "",
                          "relevance": 0, "annotation_rule": "unanswerable: bukti tidak ada di korpus"})
        for i, x in enumerate(utama):
            qrels.append({"claim_id": cid, "doc_id": x, "passage": kutipan if i == 0 else "",
                          "revid": revid[x], "relevance": 2, "annotation_rule": aturan_2})
        for x in pendukung:
            qrels.append({"claim_id": cid, "doc_id": x, "passage": "", "revid": revid[x],
                          "relevance": 1, "annotation_rule": "pendukung"})

    print("Menulis file:")
    p_log = DATA / "anotasi" / "disagreement_log.csv"
    p_gold = DATA / "gold_test.csv"
    p_qrels = DATA / "qrels.csv"
    p_banding = DATA / "anotasi" / "banding_gold_otomatis.csv"
    tulis_csv(p_log, list(log[0]), log)
    tulis_csv(p_gold, list(gold[0]), gold)
    tulis_csv(p_qrels, ["claim_id", "doc_id", "passage", "revid", "relevance", "annotation_rule"], qrels)

    # Bandingkan gold dengan label otomatis Wikidata (tutorial Tahap 3 langkah 6).
    with open(DATA / "test_gold_otomatis.csv", encoding="utf-8") as f:
        otomatis = {r["claim_id"]: r for r in csv.DictReader(f)}
    banding = []
    for g in gold:
        o = otomatis[g["claim_id"]]
        if g["label_gold"] != o["label"]:
            banding.append({"claim_id": g["claim_id"], "klaim": g["klaim"], "as_of": g["as_of"],
                            "label_otomatis": o["label"], "label_gold": g["label_gold"],
                            "tipe": o["tipe"], "tag": g["tag"]})
    tulis_csv(p_banding, ["claim_id", "klaim", "as_of", "label_otomatis", "label_gold", "tipe", "tag"], banding)

    n = len(gold)
    print(f"\nGold label: {dict(Counter(g['label_gold'] for g in gold))}")
    print(f"Sepakat: {sum(g['sumber_label'] == 'sepakat' for g in gold)}, adjudikasi: {len(log)}")
    print(f"qrels: {len(qrels)} baris, relevance {dict(sorted(Counter(q['relevance'] for q in qrels).items()))}")
    print(f"Gold ≠ label otomatis Wikidata: {len(banding)}/{n} ({len(banding) / n:.1%})")
    print("  pola:", dict(Counter(f"{b['label_otomatis']} -> {b['label_gold']}" for b in banding)))

    manifest = {
        "dibuat": date.today().isoformat(),
        "pedoman": {"file": "docs/pedoman_anotasi.md", "versi": "1.0", "sha256": sha256(ROOT / "docs/pedoman_anotasi.md")},
        "input": {str(p.relative_to(ROOT)): sha256(p) for p in (FILE_A, FILE_B, DATA / "anotasi_test.csv")},
        "output": {str(p.relative_to(ROOT)): sha256(p) for p in (p_log, p_gold, p_qrels, p_banding)},
        "jumlah_klaim": n,
        "label_gold": dict(Counter(g["label_gold"] for g in gold)),
        "adjudikasi": len(log),
    }
    p_manifest = DATA / "manifest_anotasi.json"
    p_manifest.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"  ✔ {p_manifest.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
