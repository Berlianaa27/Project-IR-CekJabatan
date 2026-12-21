"""Pemuat klaim untuk sistem dan evaluasi.

Pemisahan penting (aturan anti-bocor proyek):
  - muat_input()  -> boleh dipakai SISTEM saat inferensi: hanya claim_id, klaim, as_of, as_of_teks.
  - muat_gold() dan muat_qrels() -> HANYA untuk evaluasi (src/evaluasi*.py), jangan dipanggil dari sistem.

Himpunan klaim:
  train, dev : data/klaim.csv (label otomatis Wikidata; qrels "perak" dari kolom bukti)
  test       : data/klaim.csv (input) + data/gold_test.csv (gold manusia) + data/qrels.csv
  manual     : data/klaim_manual.csv (+ data/gold_manual.csv dan data/qrels_manual.csv kalau sudah ada)
  test_semua : test + manual
"""
import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
LABEL = ["SUPPORTED", "REFUTED", "NOT_ENOUGH_EVIDENCE"]
HIMPUNAN = ["train", "dev", "test", "manual", "test_semua"]
KOLOM_INPUT = ["claim_id", "klaim", "as_of", "as_of_teks"]


def _cek(himpunan):
    if himpunan not in HIMPUNAN:
        raise ValueError(f"himpunan harus salah satu dari {HIMPUNAN}, bukan {himpunan!r}")


def muat_input(himpunan):
    """Klaim yang boleh dilihat sistem (tanpa label, tipe, bukti, atau orang benar)."""
    _cek(himpunan)
    if himpunan == "test_semua":
        return pd.concat([muat_input("test"), muat_input("manual")], ignore_index=True)
    if himpunan == "manual":
        return pd.read_csv(DATA / "klaim_manual.csv", usecols=KOLOM_INPUT, dtype=str)
    df = pd.read_csv(DATA / "klaim.csv", usecols=KOLOM_INPUT + ["split"], dtype=str)
    return df[df.split == himpunan].drop(columns="split").reset_index(drop=True)


def muat_gold(himpunan):
    """Label acuan + tipe untuk evaluasi. Kolom: claim_id, label, tipe, sumber_label."""
    _cek(himpunan)
    if himpunan == "test_semua":
        return pd.concat([muat_gold("test"), muat_gold("manual")], ignore_index=True)
    if himpunan == "manual":
        jalur = DATA / "gold_manual.csv"
        if not jalur.exists():
            raise FileNotFoundError("data/gold_manual.csv belum ada (anotasi klaim manual belum selesai).")
        gold = pd.read_csv(jalur, dtype=str)
        tipe = pd.read_csv(DATA / "klaim_manual.csv", usecols=["claim_id", "tipe"], dtype=str)
        out = gold[["claim_id", "label_gold"]].rename(columns={"label_gold": "label"}).merge(tipe, on="claim_id")
        out["sumber_label"] = "gold_manusia"
        return out
    klaim = pd.read_csv(DATA / "klaim.csv", usecols=["claim_id", "label", "tipe", "split"], dtype=str)
    klaim = klaim[klaim.split == himpunan].drop(columns="split")
    if himpunan == "test":
        gold = pd.read_csv(DATA / "gold_test.csv", usecols=["claim_id", "label_gold"], dtype=str)
        out = klaim.drop(columns="label").merge(gold, on="claim_id").rename(columns={"label_gold": "label"})
        assert len(out) == len(klaim), "gold_test.csv tidak cocok dengan klaim test"
        out["sumber_label"] = "gold_manusia"
    else:
        out = klaim.copy()
        out["sumber_label"] = "otomatis_wikidata"
    return out[["claim_id", "label", "tipe", "sumber_label"]].reset_index(drop=True)


def muat_qrels(himpunan):
    """Dokumen relevan per klaim: {claim_id: {doc_id: relevance}} (hanya relevance >= 1).

    test/manual: qrels hasil anotasi manusia (2 = bukti utama, 1 = pendukung).
    train/dev  : qrels "perak" dari kolom bukti klaim.csv (semua relevance 1) - untuk tuning saja.
    """
    _cek(himpunan)
    if himpunan == "test_semua":
        return {**muat_qrels("test"), **muat_qrels("manual")}
    if himpunan in ("test", "manual"):
        jalur = DATA / ("qrels.csv" if himpunan == "test" else "qrels_manual.csv")
        if not jalur.exists():
            raise FileNotFoundError(f"{jalur.relative_to(ROOT)} belum ada.")
        q = pd.read_csv(jalur, dtype={"claim_id": str, "doc_id": str})
        ids = set(muat_input(himpunan).claim_id)
        q = q[q.claim_id.isin(ids) & (q.relevance >= 1)]
        hasil = {}
        for r in q.itertuples():
            hasil.setdefault(r.claim_id, {})[r.doc_id] = max(int(r.relevance), hasil.get(r.claim_id, {}).get(r.doc_id, 0))
        return hasil
    k = pd.read_csv(DATA / "klaim.csv", usecols=["claim_id", "bukti", "split"], dtype=str)
    k = k[k.split == himpunan]
    return {r.claim_id: {d: 1 for d in json.loads(r.bukti)} for r in k.itertuples() if json.loads(r.bukti)}


def muat_korpus():
    """Dokumen korpus retrieval: {doc_id: dict}."""
    with open(DATA / "korpus_retrieval.jsonl", encoding="utf-8") as f:
        return {d["doc_id"]: d for d in map(json.loads, f)}
