"""API CekJabat mode PUTAR ULANG: endpoint sama dengan src/api.py, tetapi tanpa GPU dan tanpa model.

Jawaban diambil dari output run yang SUDAH tersimpan (runs/<konfigurasi>_<himpunan>_run1.jsonl) untuk klaim
dev, test, dan manual. Tujuannya: UI (ui/nextjs) bisa dikembangkan dan didemokan di laptop tanpa GPU dengan
jawaban asli sistem, bukan jawaban karangan. Klaim yang belum pernah dijalankan dijawab NOT_ENOUGH_EVIDENCE
dengan alasan yang jelas (bukan tebakan).

Bentuk respons memakai skema dan fungsi src/api.py (HasilPeriksa, _bukti, _periode, _agen), ditambah field
"sumber" = "putar_ulang" dan "sumber_run" (berkas run asal), supaya UI bisa memberi tanda.

Pemakaian (dari root proyek):
    .venv/bin/python src/api_putar_ulang.py            # http://127.0.0.1:8000, sama dengan src/api.py

Aturan anti-bocor: hanya membaca kolom input klaim (claim_id, klaim, as_of) untuk mencocokkan teks klaim;
tidak membaca label, gold, atau qrels. Contoh klaim dipilih dari himpunan dev.
"""
import argparse
import json
import os
import re
import sys
import uuid
from datetime import date
from pathlib import Path
from typing import Literal, Optional

import pandas as pd
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, field_validator

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import api as api_asli  # noqa: E402  (tidak memuat torch; model hanya dimuat di api._sistem)

ROOT = Path(__file__).resolve().parent.parent
RUNS = ROOT / "runs"
HIMPUNAN = ["dev", "test", "manual"]
# konfigurasi UI -> nama berkas run. b6_mitigasi tidak punya run tersimpan pada dev/test/manual,
# jadi diputar dari run b6 (filter cakupan dan sanitasi tidak ikut diputar ulang).
BERKAS_RUN = {"b0": "b0", "b1": "b1", "b2": "b2", "b3": "b3", "b4": "b4", "b5": "b5v3", "b6": "b6", "b6_mitigasi": "b6"}
NAMA = {"b0": "B0 (LLM polos, tanpa retrieval)", "b1": "B1 (LLM + prompt terstruktur)", "b2": "B2 (RAG dense e5)",
        "b3": "B3 (RAG hybrid + rerank)", **api_asli.NAMA_KONFIGURASI}
NAMA = {k: NAMA[k] for k in BERKAS_RUN}


def _norm(teks):
    teks = " ".join(str(teks).lower().split())
    return re.sub(r"[.\s]+$", "", teks)


ASLI = {}  # (klaim_ternormalisasi, as_of) -> teks klaim asli (untuk saran)


def _muat_klaim():
    """(klaim_ternormalisasi, as_of) -> (claim_id, himpunan). Hanya kolom input."""
    peta = {}
    k = pd.read_csv(ROOT / "data" / "klaim.csv", usecols=["claim_id", "klaim", "as_of", "split"], dtype=str)
    for r in k[k.split.isin(["dev", "test"])].itertuples():
        peta[(_norm(r.klaim), r.as_of)] = (r.claim_id, r.split)
        ASLI[(_norm(r.klaim), r.as_of)] = r.klaim
    m = pd.read_csv(ROOT / "data" / "klaim_manual.csv", usecols=["claim_id", "klaim", "as_of"], dtype=str)
    for r in m.itertuples():
        peta[(_norm(r.klaim), r.as_of)] = (r.claim_id, "manual")
        ASLI[(_norm(r.klaim), r.as_of)] = r.klaim
    return peta


# kata umum yang tidak dipakai untuk mencari klaim mirip
_KATA_UMUM = {"menjabat", "sebagai", "adalah", "dijabat", "oleh", "masih", "pada", "tahun", "republik", "indonesia",
              "yang", "dari", "tanggal", "sejak", "hingga", "sampai", "bukan", "tidak", "pernah", "sudah", "belum"}


def _kata(teks):
    return {w for w in re.findall(r"[a-z]+", teks.lower()) if len(w) >= 4 and w not in _KATA_UMUM}


def saran_klaim(klaim, as_of, maks=4):
    """Klaim tersimpan yang paling mirip (kata nama/jabatan sama), untuk ditawarkan di UI."""
    kata = _kata(klaim)
    if not kata:
        return []
    def jarak_hari(a):
        try:
            return abs((date.fromisoformat(a) - date.fromisoformat(as_of)).days)
        except ValueError:
            return 10 ** 6
    skor = []
    for (k, a), teks in ASLI.items():
        sama = len(kata & _kata(teks))
        if sama:
            skor.append((-sama, jarak_hari(a), teks, a))
    skor.sort()
    return [{"klaim": t, "as_of": a} for _, _, t, a in skor[:maks]]


def _muat_run(berkas, himpunan):
    jalur = RUNS / f"{berkas}_{himpunan}_run1.jsonl"
    if not jalur.exists():
        return {}
    with open(jalur, encoding="utf-8") as f:
        return {d["claim_id"]: d for d in map(json.loads, f)}


KLAIM = _muat_klaim()
_cache_run = {}


def ambil_run(berkas, himpunan):
    if (berkas, himpunan) not in _cache_run:
        _cache_run[(berkas, himpunan)] = _muat_run(berkas, himpunan)
    return _cache_run[(berkas, himpunan)]


class PermintaanPutarUlang(BaseModel):
    klaim: str = Field(..., min_length=3, max_length=500)
    as_of: str
    konfigurasi: Literal["b0", "b1", "b2", "b3", "b4", "b5", "b6", "b6_mitigasi"] = "b6_mitigasi"
    sertakan_jejak: bool = False

    # validasi sama dengan api.PermintaanPeriksa
    @field_validator("klaim")
    @classmethod
    def _klaim(cls, v):
        v = " ".join(v.split())
        if len(v) < 3:
            raise ValueError("klaim kosong")
        return v

    @field_validator("as_of")
    @classmethod
    def _as_of(cls, v):
        try:
            date.fromisoformat(v)
        except ValueError:
            raise ValueError("as_of harus berformat YYYY-MM-DD, mis. 2025-07-15")
        if len(v) != 10:
            raise ValueError("as_of harus berformat YYYY-MM-DD, mis. 2025-07-15")
        return v


class Saran(BaseModel):
    klaim: str
    as_of: str


class HasilPutarUlang(api_asli.HasilPeriksa):
    sumber: str = "putar_ulang"
    sumber_run: Optional[str] = None
    saran: list[Saran] = []  # hanya bila klaim tidak ada di run tersimpan


app = FastAPI(title="CekJabat API – mode putar ulang", version="1.0.0",
              description="Endpoint sama dengan src/api.py, jawaban dari run tersimpan (tanpa GPU).")
app.add_middleware(CORSMiddleware,
                   allow_origins=[o.strip() for o in os.environ.get("CEKJABAT_CORS", "http://localhost:3000").split(",") if o.strip()],
                   allow_methods=["GET", "POST"], allow_headers=["Content-Type"])


@app.get("/kesehatan")
def kesehatan():
    return {"status": "ok", "mode": "putar_ulang", "konfigurasi_dimuat": list(BERKAS_RUN),
            "konfigurasi_tersedia": NAMA, "sedang_memproses": False, "batas_data": api_asli.BATAS_DATA,
            "jumlah_klaim_tersimpan": len(KLAIM)}


@app.get("/contoh")
def contoh():
    """Contoh dari dev: satu per verdict B6 run1 (dipilih dari output sistem, bukan dari label gold)."""
    dev = {cid: (k, a) for (k, a), (cid, h) in KLAIM.items() if h == "dev"}
    teks = pd.read_csv(ROOT / "data" / "klaim.csv", usecols=["claim_id", "klaim", "as_of"], dtype=str).set_index("claim_id")
    hasil, sudah = [], {}
    for cid, d in sorted(ambil_run("b6", "dev").items()):
        v = (d.get("output") or {}).get("verdict")
        if cid in dev and sudah.get(v, 0) < 2:
            sudah[v] = sudah.get(v, 0) + 1
            hasil.append({"klaim": teks.at[cid, "klaim"], "as_of": teks.at[cid, "as_of"]})
    return hasil


@app.post("/periksa", response_model=HasilPutarUlang, response_model_exclude_none=False)
def periksa(req: PermintaanPutarUlang):
    kunci = KLAIM.get((_norm(req.klaim), req.as_of))
    berkas = BERKAS_RUN[req.konfigurasi]
    catatan = []
    if req.konfigurasi == "b6_mitigasi":
        catatan.append("putar ulang: b6_mitigasi diputar dari run b6 (filter cakupan dan sanitasi tidak ikut diputar ulang)")
    d = None
    if kunci:
        d = ambil_run(berkas, kunci[1]).get(kunci[0])
    if d is None:
        alasan = ("Mode putar ulang: klaim dengan tanggal ini belum pernah dijalankan sistem, jadi tidak ada jawaban "
                  "tersimpan. Pilih salah satu contoh, atau jalankan src/api.py di mesin ber-GPU untuk klaim bebas.")
        if kunci:
            alasan = f"Mode putar ulang: run {berkas} untuk himpunan {kunci[1]} tidak tersedia."
        return HasilPutarUlang(
            id_permintaan=uuid.uuid4().hex[:12],
            verdict="NOT_ENOUGH_EVIDENCE", alasan=alasan, confidence=0.0, as_of=req.as_of, klaim=req.klaim,
            klaim_terurai={}, di_luar_cakupan=False, bukti_mendukung=[], bukti_membantah=[], periode=[],
            agen=api_asli.Agen(dipicu=False, pemicu=[], langkah=[]), konfigurasi_diminta=req.konfigurasi,
            konfigurasi_dipakai="putar_ulang_kosong", fallback=catatan, latensi_detik=0.0,
            batas_data=api_asli.BATAS_DATA, sumber="putar_ulang", sumber_run=None,
            saran=saran_klaim(req.klaim, req.as_of))
    out, jejak = d.get("output") or {}, d.get("jejak") or {}
    return HasilPutarUlang(
        id_permintaan=uuid.uuid4().hex[:12],
        verdict=out.get("verdict") or "NOT_ENOUGH_EVIDENCE", alasan=out.get("alasan") or "",
        confidence=float(out.get("confidence") or 0.0), as_of=out.get("as_of") or req.as_of, klaim=req.klaim,
        klaim_dinormalisasi=jejak.get("klaim_dinormalisasi"), klaim_terurai=out.get("klaim_terurai") or {},
        di_luar_cakupan=jejak.get("sumber") == "filter_cakupan",
        bukti_mendukung=api_asli._bukti(out.get("evidence_for")), bukti_membantah=api_asli._bukti(out.get("evidence_against")),
        periode=api_asli._periode(jejak), agen=api_asli._agen(jejak), konfigurasi_diminta=req.konfigurasi,
        konfigurasi_dipakai=berkas, fallback=catatan, latensi_detik=round(float(d.get("latensi_detik") or 0.0), 2),
        batas_data=api_asli.BATAS_DATA,
        jejak=json.loads(json.dumps(jejak, ensure_ascii=False, default=str)) if req.sertakan_jejak else None,
        sumber="putar_ulang", sumber_run=f"runs/{berkas}_{kunci[1]}_run1.jsonl ({kunci[0]})")


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8000)
    args = ap.parse_args()
    import uvicorn
    os.chdir(ROOT)
    print(f"Mode putar ulang: {len(KLAIM)} klaim dev/test/manual dapat diputar ulang.", flush=True)
    uvicorn.run(app, host=args.host, port=args.port)


if __name__ == "__main__":
    main()
