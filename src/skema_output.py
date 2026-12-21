"""Skema output wajib semua konfigurasi B0-B6 (tutorial Tahap 4) dan pengurai jawaban LLM.

Contoh output sah:
{"verdict": "REFUTED", "as_of": "2025-05-26",
 "klaim_terurai": {"orang": "Ganjar Pranowo", "jabatan": "Gubernur Jawa Tengah", "waktu": "2025-05-26"},
 "evidence_for": [], "evidence_against": [{"doc_id": "TKH-00057", "kutipan": "...hingga 5 September 2023..."}],
 "alasan": "Masa jabatan berakhir sebelum tanggal klaim.", "confidence": 0.86}

Jawaban yang tidak bisa diurai atau tidak sah TIDAK dibuang: verdict-nya dianggap NOT_ENOUGH_EVIDENCE
(abstain paksa), dan format_valid=False dicatat supaya tingkat format rusak ikut dilaporkan.
"""
import json
import re

LABEL = ["SUPPORTED", "REFUTED", "NOT_ENOUGH_EVIDENCE"]
VERDICT_CADANGAN = "NOT_ENOUGH_EVIDENCE"


def _ambil_json(teks):
    """Mengambil objek JSON pertama yang punya kunci "verdict" (boleh dibungkus ```json ... ```).

    Objek dalam (mis. {"doc_id": ..., "kutipan": ...}) dari jawaban yang terpotong TIDAK diterima.
    """
    teks = re.sub(r"```(?:json)?", "", teks)
    awal = teks.find("{")
    while awal != -1:
        kedalaman = 0
        for i in range(awal, len(teks)):
            if teks[i] == "{":
                kedalaman += 1
            elif teks[i] == "}":
                kedalaman -= 1
                if kedalaman == 0:
                    try:
                        obj = json.loads(teks[awal:i + 1])
                    except json.JSONDecodeError:
                        break
                    if isinstance(obj, dict) and "verdict" in obj:
                        return obj
                    break
        awal = teks.find("{", awal + 1)
    return None


def _daftar_bukti(nilai, masalah, nama):
    if nilai is None:
        return []
    if not isinstance(nilai, list):
        masalah.append(f"{nama} bukan list")
        return []
    hasil = []
    for e in nilai:
        if isinstance(e, dict) and isinstance(e.get("doc_id"), str):
            hasil.append({"doc_id": e["doc_id"].strip(), "kutipan": str(e.get("kutipan") or "").strip()})
        else:
            masalah.append(f"isi {nama} tidak berbentuk {{doc_id, kutipan}}")
    return hasil


def urai_output(teks_mentah):
    """Mengurai jawaban mentah -> (output_bersih, format_valid, daftar_masalah)."""
    masalah = []
    obj = _ambil_json(teks_mentah or "")
    if obj is None:
        # Cadangan (JSON terpotong/rusak): ambil nilai "verdict" bila ada, kalau tidak cari kata label di teks.
        m = re.search(r'"verdict"\s*:\s*"([A-Z_]+)"', teks_mentah or "")
        ketemu = [m.group(1)] if m and m.group(1) in LABEL else [l for l in LABEL if l in (teks_mentah or "")]
        verdict = ketemu[0] if len(ketemu) == 1 else VERDICT_CADANGAN
        return ({"verdict": verdict, "as_of": None, "klaim_terurai": {}, "evidence_for": [],
                 "evidence_against": [], "alasan": "", "confidence": None},
                False, ["tidak ada JSON utuh yang bisa diurai"])

    verdict = str(obj.get("verdict", "")).strip().upper()
    if verdict not in LABEL:
        masalah.append(f"verdict tidak sah: {obj.get('verdict')!r}")
        verdict = VERDICT_CADANGAN
    conf = obj.get("confidence")
    try:
        conf = float(conf)
        if not 0 <= conf <= 1:
            masalah.append("confidence di luar 0-1")
            conf = min(max(conf, 0.0), 1.0)
    except (TypeError, ValueError):
        masalah.append("confidence tidak ada/bukan angka")
        conf = None
    terurai = obj.get("klaim_terurai")
    if not isinstance(terurai, dict):
        masalah.append("klaim_terurai bukan objek")
        terurai = {}
    for kunci in ("orang", "jabatan", "waktu"):
        if kunci not in terurai:
            masalah.append(f"klaim_terurai.{kunci} tidak ada")
    if "as_of" not in obj:
        masalah.append("as_of tidak ada")
    keluaran = {
        "verdict": verdict,
        "as_of": obj.get("as_of"),
        "klaim_terurai": terurai,
        "evidence_for": _daftar_bukti(obj.get("evidence_for"), masalah, "evidence_for"),
        "evidence_against": _daftar_bukti(obj.get("evidence_against"), masalah, "evidence_against"),
        "alasan": str(obj.get("alasan") or ""),
        "confidence": conf,
    }
    return keluaran, not masalah, masalah
