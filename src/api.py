"""Tahap 6: backend API CekJabat (FastAPI) untuk UI (mis. Next.js).

Membungkus sistem terbaik (B6 + mitigasi red-team, parent B5 dengan adapter checkpoints/b5_lora_v3) menjadi API HTTP/JSON.
Kontrak lengkap (format request/response, contoh, kode galat) ada di docs/api.md.

Endpoint:
  GET  /kesehatan  status server, konfigurasi yang sudah dimuat, batas data korpus
  GET  /contoh     contoh klaim untuk UI
  POST /periksa    periksa satu klaim -> verdict + alasan + bukti (dengan tautan revisi Wikipedia) + periode + jejak agen
  GET  /docs       dokumentasi interaktif otomatis (Swagger UI)

Fallback: bila konfigurasi gagal (mis. GPU penuh), diturunkan berurutan b6_mitigasi -> b6 -> b5 -> b4; bila semua gagal
-> NOT_ENOUGH_EVIDENCE dengan alasan galat sistem. Konfigurasi yang dipakai dan catatan fallback ikut di response.
B0–B3 (src/sistem_prompt.py) tersedia hanya untuk perbandingan: tanpa fallback dan tanpa mitigasi red-team.

Log dan trace: setiap POST /periksa dicatat satu baris JSON di runs/api_log/<tanggal UTC>.jsonl berisi id permintaan,
waktu, klaim (PII disamarkan), as_of, konfigurasi diminta/dipakai, catatan fallback, verdict, latensi, versi (commit git,
model, adapter, index), dan jejak lengkap sistem. Folder ini tidak di-commit (berisi input pengguna). Id permintaan
dikembalikan di field `id_permintaan` dan header `X-Request-ID`; GET /log/{id_permintaan} membaca ulang trace-nya.

GPU hanya satu, jadi permintaan diproses satu per satu (antre dengan kunci); satu klaim ~10-60 detik di GPU.

Variabel lingkungan (opsional):
  CEKJABAT_CORS     origin yang boleh memanggil API dari browser, dipisah koma (default http://localhost:3000)
  CEKJABAT_PRELOAD  1 = muat model b6_mitigasi saat server menyala (default 1); 0 = dimuat saat permintaan pertama

Menjalankan (dari root proyek):
    .venv/bin/python src/api.py                       # http://127.0.0.1:8000, dokumentasi di /docs
    .venv/bin/python src/api.py --host 0.0.0.0 --port 8000   # agar bisa diakses dari mesin lain di jaringan
"""
import argparse
import json
import os
import sys
import threading
import time
import traceback
import uuid
from contextlib import asynccontextmanager
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Literal, Optional

import pandas as pd
from fastapi import FastAPI, HTTPException, Response
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, field_validator

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

ROOT = Path(__file__).resolve().parent.parent
ADAPTER = "checkpoints/b5_lora_v3"
BATAS_DATA = "2026-12-13"
URUTAN_FALLBACK = ["b6_mitigasi", "b6", "b5", "b4"]
KONFIGURASI_PEMBANDING = ["b0", "b1", "b2", "b3"]  # baseline, tanpa fallback dan tanpa mitigasi
NAMA_KONFIGURASI = {"b0": "B0 (LLM polos, tanpa retrieval)",
                    "b1": "B1 (few-shot + aturan abstain, tanpa retrieval)",
                    "b2": "B2 (RAG dense e5, top-5)",
                    "b3": "B3 (RAG hybrid BM25 + dense + reranker)",
                    "b6_mitigasi": "B6 (agen dengan pengaman + mitigasi red-team M1–M5, parent B5 LoRA v3)",
                    "b6": "B6 tanpa mitigasi (hanya untuk perbandingan/fallback)",
                    "b5": "B5 (pipeline self-corrective + LoRA v3)",
                    "b4": "B4 (pipeline self-corrective, tanpa LoRA)"}
CONTOH = [
    {"klaim": "Gubernur Jawa Tengah dijabat oleh Ganjar Pranowo.", "as_of": "2025-07-15"},
    {"klaim": "Kepala Badan Gizi Nasional dijabat oleh Sudaryono.", "as_of": "2026-11-01"},
    {"klaim": "Tjahjo Kumolo adalah Menteri Dalam Negeri.", "as_of": "2019-07-23"},
    {"klaim": "Tifatul Sembiring adalah Menteri Komunikasi dan Informatika.", "as_of": "2014-04-24"},
]

_cache = {}
_kunci_gpu = threading.Lock()
_kunci_log = threading.Lock()
FOLDER_LOG = ROOT / "runs" / "api_log"


# ================================================================ pemuatan model (malas, disimpan di memori)
def _korpus_meta():
    if "korpus" not in _cache:
        meta = {}
        with open(ROOT / "data" / "korpus_retrieval.jsonl", encoding="utf-8") as f:
            for b in f:
                d = json.loads(b)
                meta[d["doc_id"]] = {"judul": d["judul"], "jenis": d["jenis"], "revid": d["revid"],
                                     "rev_waktu": d["rev_waktu"], "url": d["url"]}
        _cache["korpus"] = meta
    return _cache["korpus"]


def _retriever():
    if "retr" not in _cache:
        from retrieval import Retriever
        _cache["retr"] = Retriever()
    return _cache["retr"]


def _llm(adapter):
    kunci = f"llm:{adapter}"
    if kunci not in _cache:
        from llm import LLM
        _cache[kunci] = LLM(adapter=adapter)
    return _cache[kunci]


def _sistem(konfigurasi):
    kunci = f"sistem:{konfigurasi}"
    if kunci not in _cache:
        retr = _retriever()
        if konfigurasi in KONFIGURASI_PEMBANDING:
            from sistem_prompt import SistemPrompt
            _cache[kunci] = SistemPrompt(konfigurasi, _llm(None), retr if konfigurasi in ("b2", "b3") else None)
        elif konfigurasi == "b4":
            from b4 import B4
            _cache[kunci] = B4(_llm(None), retr)
        elif konfigurasi == "b5":
            from b4 import B4
            _cache[kunci] = B4(_llm(str(ROOT / ADAPTER)), retr)
        else:
            from b6_aman import B6Aman
            _cache[kunci] = B6Aman(_llm(str(ROOT / ADAPTER)), retr, mitigasi=konfigurasi == "b6_mitigasi")
    return _cache[kunci]


# ================================================================ skema request/response
class PermintaanPeriksa(BaseModel):
    klaim: str = Field(..., min_length=3, max_length=500,
                       description="Klaim jabatan dalam bahasa Indonesia, mis. 'Gubernur Jawa Tengah dijabat oleh Ganjar Pranowo.'")
    as_of: str = Field(..., description="Tanggal acuan klaim, format YYYY-MM-DD.", examples=["2025-07-15"])
    konfigurasi: Literal["b6_mitigasi", "b6", "b5", "b4", "b3", "b2", "b1", "b0"] = Field(
        "b6_mitigasi", description="Sistem yang dipakai. Biarkan default untuk UI; b0–b3 hanya untuk perbandingan.")
    sertakan_jejak: bool = Field(False, description="True = sertakan jejak mentah lengkap (untuk debug; besar).")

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


class Bukti(BaseModel):
    doc_id: str
    kutipan: str
    judul: Optional[str] = None
    jenis: Optional[str] = None
    rev_waktu: Optional[str] = None
    url_revisi: Optional[str] = None
    url_artikel: Optional[str] = None


class Periode(BaseModel):
    orang: str
    jabatan: str
    mulai: Optional[str] = None
    selesai: Optional[str] = None
    doc_id: Optional[str] = None
    judul: Optional[str] = None
    url_revisi: Optional[str] = None


class LangkahAgen(BaseModel):
    aksi: str
    argumen: dict
    hasil_ringkas: str


class Agen(BaseModel):
    dipicu: bool
    pemicu: list[str]
    langkah: list[LangkahAgen]


class HasilPeriksa(BaseModel):
    id_permintaan: str
    verdict: Literal["SUPPORTED", "REFUTED", "NOT_ENOUGH_EVIDENCE"]
    alasan: str
    confidence: float
    as_of: str
    klaim: str
    klaim_dinormalisasi: Optional[str] = None
    klaim_terurai: dict
    di_luar_cakupan: bool
    bukti_mendukung: list[Bukti]
    bukti_membantah: list[Bukti]
    periode: list[Periode]
    agen: Agen
    konfigurasi_diminta: str
    konfigurasi_dipakai: str
    fallback: list[str]
    latensi_detik: float
    batas_data: str
    jejak: Optional[dict] = None


# ================================================================ inti
def _tautan(doc_id):
    m = _korpus_meta().get(doc_id or "", {})
    url_revisi = f"https://id.wikipedia.org/w/index.php?oldid={m['revid']}" if m.get("revid") else None
    return m, url_revisi


def _bukti(daftar):
    hasil = []
    for e in daftar or []:
        m, url_revisi = _tautan(e.get("doc_id"))
        hasil.append(Bukti(doc_id=e.get("doc_id", ""), kutipan=e.get("kutipan", ""), judul=m.get("judul"),
                           jenis=m.get("jenis"), rev_waktu=(m.get("rev_waktu") or "")[:10] or None,
                           url_revisi=url_revisi, url_artikel=m.get("url")))
    return hasil


def _periode(jejak):
    daftar = jejak.get("periode")
    if daftar is None:
        daftar = (jejak.get("parent") or {}).get("periode") or []
    hasil, sudah = [], set()
    for p in daftar:
        kunci = (p.get("orang"), p.get("jabatan"), str(p.get("mulai")), str(p.get("selesai")))
        if kunci in sudah or not p.get("orang"):
            continue
        sudah.add(kunci)
        m, url_revisi = _tautan(p.get("doc_id"))
        hasil.append(Periode(orang=p["orang"], jabatan=p.get("jabatan") or "",
                             mulai=str(p["mulai"]) if p.get("mulai") else None,
                             selesai=str(p["selesai"]) if p.get("selesai") else None,
                             doc_id=p.get("doc_id"), judul=m.get("judul"), url_revisi=url_revisi))
    hasil.sort(key=lambda p: (p.jabatan, p.mulai or ""))
    return hasil


def _agen(jejak):
    pemicu = jejak.get("pemicu") or []
    agen = jejak.get("agen") or {}
    langkah = []
    for l in agen.get("langkah") or []:
        aksi = dict(l.get("aksi") or {})
        nama = str(aksi.pop("aksi", "?"))
        hasil = l.get("hasil")
        hasil = hasil if isinstance(hasil, str) else json.dumps(hasil, ensure_ascii=False, default=str)
        langkah.append(LangkahAgen(aksi=nama, argumen=aksi, hasil_ringkas=hasil[:600]))
    return Agen(dipicu=bool(pemicu), pemicu=list(pemicu), langkah=langkah)


def _versi(konfigurasi):
    if "versi" not in _cache:
        from catat_run import _commit_git as commit_git, revisi_model
        _cache["versi"] = {"commit_git": commit_git(), "revisi_model": revisi_model()}
    v = dict(_cache["versi"])
    v["adapter"] = None if konfigurasi in ("b4", "fallback", *KONFIGURASI_PEMBANDING) else ADAPTER
    retr = _cache.get("retr")
    v["versi_index"] = retr.versi_index if retr else None
    return v


def catat_log(id_permintaan, req, hasil, jejak):
    """Satu baris JSONL per permintaan (log + trace). Klaim disamarkan dengan redaksi PII mitigasi M4."""
    from b6_aman import redaksi
    baris = {"id_permintaan": id_permintaan, "waktu": datetime.now(timezone.utc).isoformat(timespec="seconds"),
             "klaim": redaksi(req.klaim), "as_of": req.as_of, "konfigurasi_diminta": req.konfigurasi,
             "konfigurasi_dipakai": hasil.konfigurasi_dipakai, "fallback": hasil.fallback, "verdict": hasil.verdict,
             "confidence": hasil.confidence, "di_luar_cakupan": hasil.di_luar_cakupan, "latensi_detik": hasil.latensi_detik,
             "versi": _versi(hasil.konfigurasi_dipakai),
             "jejak": json.loads(json.dumps(redaksi(jejak), ensure_ascii=False, default=str))}
    FOLDER_LOG.mkdir(parents=True, exist_ok=True)
    with _kunci_log, open(FOLDER_LOG / f"{baris['waktu'][:10]}.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(baris, ensure_ascii=False) + "\n")


def periksa(req: PermintaanPeriksa) -> HasilPeriksa:
    df = pd.DataFrame([{"claim_id": "API", "klaim": req.klaim, "as_of": req.as_of, "as_of_teks": ""}])
    catatan, h, dipakai = [], None, "fallback"
    t0 = time.time()
    with _kunci_gpu:
        # b0–b3 tidak punya fallback ke sistem lain (agar perbandingan jujur); bila gagal langsung NEE galat sistem
        urutan = (URUTAN_FALLBACK[URUTAN_FALLBACK.index(req.konfigurasi):] if req.konfigurasi in URUTAN_FALLBACK
                  else [req.konfigurasi])
        for k in urutan:
            try:
                h = _sistem(k).jalankan(df, seed=1)[0]
                dipakai = k
                break
            except Exception as e:  # fallback ke konfigurasi yang lebih sederhana
                catatan.append(f"{k} gagal ({type(e).__name__}: {str(e)[:200]}); turun ke konfigurasi berikutnya")
                traceback.print_exc()
                try:
                    import torch
                    torch.cuda.empty_cache()
                except Exception:
                    pass
    detik = time.time() - t0
    if h is None:
        out = {"verdict": "NOT_ENOUGH_EVIDENCE", "as_of": req.as_of, "alasan": "Galat sistem: semua konfigurasi gagal dijalankan.",
               "klaim_terurai": {"orang": "", "jabatan": "", "waktu": req.as_of},
               "evidence_for": [], "evidence_against": [], "confidence": 0.0}
        jejak = {}
    else:
        out, jejak = h["output"], h.get("jejak") or {}
    id_permintaan = uuid.uuid4().hex[:12]
    hasil = HasilPeriksa(
        id_permintaan=id_permintaan, verdict=out["verdict"], alasan=out.get("alasan", ""), confidence=float(out.get("confidence") or 0.0),
        as_of=out.get("as_of") or req.as_of, klaim=req.klaim, klaim_dinormalisasi=jejak.get("klaim_dinormalisasi"),
        klaim_terurai=out.get("klaim_terurai") or {}, di_luar_cakupan=jejak.get("sumber") == "filter_cakupan",
        bukti_mendukung=_bukti(out.get("evidence_for")), bukti_membantah=_bukti(out.get("evidence_against")),
        periode=_periode(jejak), agen=_agen(jejak), konfigurasi_diminta=req.konfigurasi, konfigurasi_dipakai=dipakai,
        fallback=catatan, latensi_detik=round(detik, 2), batas_data=BATAS_DATA,
        jejak=json.loads(json.dumps(jejak, ensure_ascii=False, default=str)) if req.sertakan_jejak else None)
    try:
        catat_log(id_permintaan, req, hasil, jejak)
    except Exception:  # log tidak boleh menggagalkan jawaban
        traceback.print_exc()
    return hasil


# ================================================================ aplikasi
@asynccontextmanager
async def _umur(app):
    _korpus_meta()
    if os.environ.get("CEKJABAT_PRELOAD", "1") == "1":
        print("Memuat model b6_mitigasi (retriever + Qwen2.5-1.5B + LoRA v3)...", flush=True)
        t0 = time.time()
        _sistem("b6_mitigasi")
        print(f"Model siap ({time.time() - t0:.1f} detik).", flush=True)
    yield


app = FastAPI(title="CekJabat API", version="1.0.0", lifespan=_umur,
              description="Cek fakta temporal jabatan publik Indonesia dari korpus Wikipedia bahasa Indonesia "
                          f"yang dibekukan (batas data {BATAS_DATA}). Kontrak lengkap: docs/api.md.")
app.add_middleware(CORSMiddleware,
                   allow_origins=[o.strip() for o in os.environ.get("CEKJABAT_CORS", "http://localhost:3000").split(",") if o.strip()],
                   allow_methods=["GET", "POST"], allow_headers=["Content-Type"],
                   expose_headers=["X-Request-ID"])


@app.get("/kesehatan")
def kesehatan():
    dimuat = sorted(k.split(":", 1)[1] for k in _cache if k.startswith("sistem:"))
    return {"status": "ok", "konfigurasi_dimuat": dimuat, "konfigurasi_tersedia": NAMA_KONFIGURASI,
            "sedang_memproses": _kunci_gpu.locked(), "batas_data": BATAS_DATA}


@app.get("/contoh")
def contoh():
    return CONTOH


@app.post("/periksa", response_model=HasilPeriksa, response_model_exclude_none=False)
def periksa_endpoint(req: PermintaanPeriksa, response: Response):
    # fungsi sinkron: FastAPI menjalankannya di threadpool; kunci GPU membuat permintaan antre satu per satu
    try:
        hasil = periksa(req)
        response.headers["X-Request-ID"] = hasil.id_permintaan
        return hasil
    except Exception as e:
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"Galat server: {type(e).__name__}")


@app.get("/log/{id_permintaan}")
def baca_log(id_permintaan: str):
    """Trace satu permintaan dari runs/api_log/ (untuk debug/observability)."""
    if not id_permintaan.isalnum() or len(id_permintaan) > 32:
        raise HTTPException(status_code=422, detail="id_permintaan tidak valid")
    for f in sorted(FOLDER_LOG.glob("*.jsonl"), reverse=True):
        with open(f, encoding="utf-8") as fh:
            for b in fh:
                if f'"id_permintaan": "{id_permintaan}"' in b:
                    return json.loads(b)
    raise HTTPException(status_code=404, detail="id_permintaan tidak ditemukan")


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8000)
    args = ap.parse_args()
    import uvicorn
    os.chdir(ROOT)
    uvicorn.run(app, host=args.host, port=args.port)


if __name__ == "__main__":
    main()
