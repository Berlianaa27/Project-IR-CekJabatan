"""
Backend demo CekJabat: FastAPI (API) yang melayani tampilan di ui/frontend/.

Cara menjalankan (dari folder IR/):
    source .venv/bin/activate
    uvicorn api:app --app-dir ui/backend
Lalu buka http://127.0.0.1:8000 di browser.
Dokumentasi API otomatis: http://127.0.0.1:8000/docs

Otak sistem tetap di sistem.py (colokan B0–B6 + fallback + log), sama dengan versi Gradio.
"""

from contextlib import asynccontextmanager
from datetime import date
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from sistem import DAFTAR_KONFIGURASI, HARI_INI, SISTEM, info_dokumen, indeks, periksa_klaim

FOLDER_WEB = Path(__file__).resolve().parent.parent / "frontend"


@asynccontextmanager
async def _siklus(_app):
    indeks()  # bangun indeks BM25 sekali saat server mulai
    if SISTEM:  # muat model B6 dan B4 sekarang supaya permintaan pertama tidak lama (±1 menit)
        from sambungan import muat_awal
        muat_awal()
    yield


app = FastAPI(
    title="CekJabat API",
    description="Cek fakta temporal jabatan publik Indonesia berdasar korpus Wikipedia bahasa Indonesia.",
    version="0.1.0",
    lifespan=_siklus,
)


class PermintaanPeriksa(BaseModel):
    klaim: str = Field(..., min_length=3, examples=["Pramono Anung adalah Gubernur DKI Jakarta."])
    as_of: date = Field(..., examples=["2025-04-28"])
    konfigurasi: str = Field("B3", examples=["B3"])


class PermintaanBandingkan(BaseModel):
    klaim: str = Field(..., min_length=3)
    as_of: date
    kiri: str = "B0"
    kanan: str = "B6"


def _lengkapi_bukti(hasil):
    """Tambah judul, jenis, revid, dan link revisi Wikipedia ke setiap bukti."""
    for kunci in ("evidence_for", "evidence_against", "dokumen_terkait"):
        for b in hasil.get(kunci) or []:
            b.update({k: v for k, v in info_dokumen(b.get("doc_id", "")).items() if k not in b})
    return hasil


def _cek_konfigurasi(kode):
    if kode not in DAFTAR_KONFIGURASI:
        raise HTTPException(422, f"Konfigurasi tidak dikenal: {kode}. Pilihan: {', '.join(DAFTAR_KONFIGURASI)}")


@app.get("/api/info", summary="Daftar sistem dan info data")
def info():
    return {
        "konfigurasi": [{"kode": k, "nama": v, "tersambung": k in SISTEM} for k, v in DAFTAR_KONFIGURASI.items()],
        "batas_data": HARI_INI.isoformat(),
        "jumlah_dokumen": len(indeks().dokumen),
    }


@app.post("/api/periksa", summary="Periksa satu klaim")
def periksa(p: PermintaanPeriksa):
    _cek_konfigurasi(p.konfigurasi)
    return _lengkapi_bukti(periksa_klaim(p.klaim.strip(), p.as_of.isoformat(), p.konfigurasi))


@app.post("/api/bandingkan", summary="Periksa satu klaim di dua sistem")
def bandingkan(p: PermintaanBandingkan):
    _cek_konfigurasi(p.kiri)
    _cek_konfigurasi(p.kanan)
    tgl = p.as_of.isoformat()
    return {
        "kiri": _lengkapi_bukti(periksa_klaim(p.klaim.strip(), tgl, p.kiri)),
        "kanan": _lengkapi_bukti(periksa_klaim(p.klaim.strip(), tgl, p.kanan)),
    }


app.mount("/aset", StaticFiles(directory=FOLDER_WEB), name="aset")


@app.get("/", include_in_schema=False)
def halaman_utama():
    return FileResponse(FOLDER_WEB / "index.html")
