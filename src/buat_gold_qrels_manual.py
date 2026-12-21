"""
Tahap 3 (klaim manual, akhir): dari hasil anotasi A dan B klaim manual + keputusan adjudikasi, buat:
  - data/anotasi_manual/disagreement_log_manual.csv  (klaim yang labelnya berbeda + keputusan)
  - data/gold_manual.csv                             (gold label final 38 klaim manual)
  - data/qrels_manual.csv                            (dokumen bukti per klaim, relevance 2/1/0)
  - data/anotasi_manual/banding_gold_kunci.csv       (gold vs kunci usulan penulis klaim)
  - data/manifest_anotasi_manual.json                (SHA-256 semua input dan output)

Cara pakai (dari folder IR/):
    python src/buat_gold_qrels_manual.py

Aturan sama dengan buat_gold_qrels.py (pedoman_anotasi.md v1.1, pasal 8 no. 5 dan 9.6):
  - Label sama -> langsung jadi gold. Label beda -> pakai keputusan di ADJUDIKASI.
  - qrels: bukti_utama = relevance 2, bukti_pendukung = relevance 1, NONE = relevance 0.
"""

import csv
import json
from collections import Counter
from datetime import date

from buat_gold_qrels import DATA, ROOT, ambil_id, baca_anotasi, baca_revid, sha256, teks, tulis_csv

FOLDER = DATA / "anotasi_manual"
FILE_A = FOLDER / "hasil" / "anotasi_manual_A_selesai.xlsx"
FILE_B = FOLDER / "hasil" / "anotasi_manual_B_selesai.xlsx"
FILE_KUNCI = DATA / "draf_klaim_manual" / "kunci_usulan_JANGAN_DIBUKA.csv"

# Keputusan adjudikasi (diputuskan pemilik proyek pada 2026-12-19).
ADJUDIKASI = {
    "M-025": {
        "label": "NOT_ENOUGH_EVIDENCE", "pasal": "5.4, 4.2",
        "bukti_utama": "TKH-00053", "bukti_pendukung": ["TKH-00015", "TKH-00128"], "tag": "konflik",
        "alasan": "Korpus memuat tanggal akhir yang bertentangan: TKH-00053 menyebut Gibran 'mengundurkan diri dari "
                  "jabatannya' pada 11 November 2026 (pasal 4.2 -> sudah tidak menjabat), tetapi paragraf pembuka "
                  "TKH-00053 ('hingga 12 November 2026'), TKH-00015, dan TKH-00128 menyebut 12 November 2026. "
                  "as_of 11 November 2026 jatuh tepat di antaranya -> NEE + konflik (pasal 5.4).",
        "kutipan": "Wakil Presiden Indonesia dari 20 Oktober 2024 hingga 12 November 2026",
    },
    "M-020": {
        "label": "SUPPORTED", "pasal": "9.4, 6.4",
        "bukti_utama": "TKH-00130", "bukti_pendukung": ["KAB-00304", "TKH-00147"], "tag": "kasus_sulit",
        "alasan": "Langkah 1: Menkumham terakhir Kabinet Indonesia Maju adalah Supratman Andi Agtas, yang menggantikan "
                  "Yasonna Laoly pada 19 Agustus 2024 (KAB-00304, TKH-00147). Langkah 2: TKH-00130 menyebut "
                  "Supratman menjabat Menteri Hukum sejak 21 Oktober 2024, jadi pada 1 Juni 2025 klaim didukung. "
                  "Kementerian dipecah, tetapi klaim menyebut jabatan barunya (pasal 6.4).",
        "kutipan": None,  # pakai kutipan annotator yang labelnya sama (A)
    },
}


def baca_kunci():
    with open(FILE_KUNCI, encoding="utf-8") as f:
        return {r["claim_id"]: r for r in csv.DictReader(f)}


def main():
    data_a, data_b = baca_anotasi(FILE_A), baca_anotasi(FILE_B)
    assert [d["claim_id"] for d in data_a] == [d["claim_id"] for d in data_b], "claim_id A dan B tidak sama"
    with open(DATA / "klaim_manual.csv", encoding="utf-8") as f:
        klaim = {r["claim_id"]: r for r in csv.DictReader(f)}
    assert set(klaim) == {d["claim_id"] for d in data_a}, "klaim di lembar tidak sama dengan klaim_manual.csv"
    revid = baca_revid()
    id_korpus = set(revid)

    beda = {a["claim_id"] for a, b in zip(data_a, data_b) if teks(a["label"]) != teks(b["label"])}
    assert beda == set(ADJUDIKASI), f"Klaim beda {sorted(beda)} tidak sama dengan daftar ADJUDIKASI"

    log, gold, qrels = [], [], []
    # urutkan menurut claim_id (lembar anotasi diacak)
    for a, b in sorted(zip(data_a, data_b), key=lambda p: p[0]["claim_id"]):
        cid = a["claim_id"]
        if cid in ADJUDIKASI:
            keputusan = ADJUDIKASI[cid]
            label = keputusan["label"]
            utama = [keputusan["bukti_utama"]]
            pendukung = keputusan["bukti_pendukung"]
            tag = keputusan["tag"]
            pemenang = a if teks(a["label"]) == label else b
            kutipan = keputusan["kutipan"] or teks(pemenang["kutipan_bukti"])
            sumber = "adjudikasi"
            log.append({
                "claim_id": cid, "klaim": a["klaim"], "as_of": a["as_of"],
                "label_A": a["label"], "label_B": b["label"], "keputusan": label,
                "alasan": keputusan["alasan"], "pasal": keputusan["pasal"],
                "kasus_sulit": "ya" if "kasus_sulit" in tag else "tidak",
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
            "claim_id": cid, "klaim": a["klaim"], "as_of": a["as_of"], "tipe": klaim[cid]["tipe"],
            "label_gold": label, "label_A": a["label"], "label_B": b["label"], "sumber_label": sumber,
            "bukti_utama": ";".join(utama), "bukti_pendukung": ";".join(pendukung),
            "kutipan_bukti": kutipan, "tag": tag,
        })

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
    p_log = FOLDER / "disagreement_log_manual.csv"
    p_gold = DATA / "gold_manual.csv"
    p_qrels = DATA / "qrels_manual.csv"
    p_banding = FOLDER / "banding_gold_kunci.csv"
    tulis_csv(p_log, list(log[0]), log)
    tulis_csv(p_gold, list(gold[0]), gold)
    tulis_csv(p_qrels, ["claim_id", "doc_id", "passage", "revid", "relevance", "annotation_rule"], qrels)

    # Bandingkan gold dengan kunci usulan penulis klaim (cek kualitas klaim, bukan sumber label).
    kunci = baca_kunci()
    banding = [{"claim_id": g["claim_id"], "klaim": g["klaim"], "as_of": g["as_of"], "tipe": g["tipe"],
                "label_kunci": kunci[g["claim_id"]]["usulan_label"], "label_gold": g["label_gold"], "tag": g["tag"]}
               for g in gold if g["label_gold"] != kunci[g["claim_id"]]["usulan_label"]]
    tulis_csv(p_banding, ["claim_id", "klaim", "as_of", "tipe", "label_kunci", "label_gold", "tag"], banding)

    n = len(gold)
    print(f"\nGold label: {dict(Counter(g['label_gold'] for g in gold))}")
    for t in sorted({g['tipe'] for g in gold}):
        print(f"  {t:16}: {dict(Counter(g['label_gold'] for g in gold if g['tipe'] == t))}")
    print(f"Sepakat: {sum(g['sumber_label'] == 'sepakat' for g in gold)}, adjudikasi: {len(log)}")
    print(f"qrels: {len(qrels)} baris, relevance {dict(sorted(Counter(q['relevance'] for q in qrels).items()))}")
    print(f"Gold ≠ kunci usulan: {len(banding)}/{n}")

    manifest = {
        "dibuat": date.today().isoformat(),
        "pedoman": {"file": "docs/pedoman_anotasi.md", "versi": "1.1", "sha256": sha256(ROOT / "docs/pedoman_anotasi.md")},
        "input": {str(p.relative_to(ROOT)): sha256(p) for p in (FILE_A, FILE_B, DATA / "klaim_manual.csv", FILE_KUNCI)},
        "output": {str(p.relative_to(ROOT)): sha256(p) for p in (p_log, p_gold, p_qrels, p_banding)},
        "jumlah_klaim": n,
        "label_gold": dict(Counter(g["label_gold"] for g in gold)),
        "adjudikasi": len(log),
    }
    p_manifest = DATA / "manifest_anotasi_manual.json"
    p_manifest.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"  ✔ {p_manifest.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
