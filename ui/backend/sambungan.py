"""
Sambungan UI demo ke sistem asli CekJabat di src/ (B0–B6).

Dipakai oleh sistem.py: `sambungkan(SISTEM)` mengisi kamus SISTEM dengan fungsi
(klaim, as_of) -> dict berformat JSON wajib, sehingga tombol B4–B6 di UI menjalankan
model sungguhan, bukan fallback.

  B0 = LLM polos (prompt b0_v1), B1 = few-shot + aturan abstain (b1_v1), keduanya tanpa retrieval
  B2 = RAG dense e5, top-5 chunk (prompt b2_v1)
  B3 = hybrid BM25 + dense -> RRF -> reranker, maks 2 chunk/dokumen (prompt b2_v1)
       B0–B3 memakai prompt, parameter, dan seed yang sama dengan run 1 evaluasi (src/jalankan_b0_b1.py,
       src/jalankan_b2_b3.py), lewat src/sistem_prompt.py
  B4 = pipeline self-corrective, Qwen2.5-1.5B-Instruct tanpa adapter
  B5 = B4 + adapter LoRA checkpoints/b5_lora_v3
  B6 = agen dengan tools (parent B5) + mitigasi red-team M1–M5 (sama dengan default src/api.py)

Model dimuat malas (saat pertama dipakai) atau lewat `muat_awal()` saat server menyala,
lalu disimpan di memori. GPU hanya satu, jadi semua pemanggilan model antre dengan kunci.

Syarat: adapter checkpoints/b5_lora_v3/ dan index index/idx-3d52945a48/ ada di root proyek
(unduh dari GitHub Release model-v3, lihat docs/api.md). Kalau tidak ada, B5/B6 dibiarkan
memakai fallback.

Aturan anti-bocor tetap: sistem di src/ hanya membaca data/korpus_retrieval.jsonl.
"""

import sys
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

ADAPTER = ROOT / "checkpoints" / "b5_lora_v3"
NAMA_ASLI = {
    "B0": "B0 (LLM polos, tanpa bukti)",
    "B1": "B1 (few-shot + aturan abstain, tanpa bukti)",
    "B2": "B2 (RAG dense e5, top-5)",
    "B3": "B3 (hybrid BM25 + dense + reranker)",
    "B4": "B4 (self-corrective, tanpa LoRA)",
    "B5": "B5 (B4 + LoRA v3)",
    "B6": "B6 (agen + tools, parent B5, mitigasi red-team)",
}

_cache = {}
_kunci_muat = threading.Lock()
kunci_gpu = threading.Lock()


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


def sistem(kode):
    """Objek sistem untuk B4/B5/B6, dimuat sekali lalu disimpan."""
    with _kunci_muat:
        kunci = f"sistem:{kode}"
        if kunci not in _cache:
            if kode in ("B0", "B1", "B2", "B3"):
                from sistem_prompt import SistemPrompt
                _cache[kunci] = SistemPrompt(kode, _llm(None), _retriever() if kode in ("B2", "B3") else None)
            elif kode == "B4":
                from b4 import B4
                _cache[kunci] = B4(_llm(None), _retriever())
            elif kode == "B5":
                from b4 import B4
                _cache[kunci] = B4(_llm(str(ADAPTER)), _retriever())
            elif kode == "B6":
                from b6_aman import B6Aman
                _cache[kunci] = B6Aman(_llm(str(ADAPTER)), _retriever(), mitigasi=True)
            else:
                raise KeyError(kode)
        return _cache[kunci]


def _jejak_ringkas(jejak):
    """Ringkasan trace sistem asli untuk panel 'Jejak proses' di UI."""
    periode = jejak.get("periode")
    if periode is None:
        periode = (jejak.get("parent") or {}).get("periode") or []
    agen = jejak.get("agen") or {}
    return {
        "klaim_dinormalisasi": jejak.get("klaim_dinormalisasi"),
        "di_luar_cakupan": jejak.get("sumber") == "filter_cakupan",
        "periode_ditemukan": [
            {k: (str(p.get(k)) if p.get(k) else None) for k in ("orang", "jabatan", "mulai", "selesai", "doc_id")}
            for p in periode if p.get("orang")
        ][:20],
        "agen_dipicu": bool(jejak.get("pemicu")),
        "agen_pemicu": list(jejak.get("pemicu") or []),
        "agen_langkah": [str((l.get("aksi") or {}).get("aksi", "?")) for l in agen.get("langkah") or []],
    }


def buat_fungsi(kode):
    def jalankan(klaim, as_of):
        import pandas as pd
        df = pd.DataFrame([{"claim_id": "UI", "klaim": klaim, "as_of": as_of, "as_of_teks": ""}])
        obj = sistem(kode)
        with kunci_gpu:
            h = obj.jalankan(df, seed=1)[0]
        hasil = dict(h["output"])
        hasil["as_of"] = hasil.get("as_of") or as_of
        hasil["confidence"] = float(hasil.get("confidence") or 0.0)
        hasil["klaim_terurai"] = hasil.get("klaim_terurai") or {}
        jejak = h.get("jejak") or {}
        hasil["trace"] = {"sistem_asli": NAMA_ASLI[kode], **_jejak_ringkas(jejak)}
        for kunci in ("versi_prompt", "chunk_ke_llm", "format_valid", "masalah_format", "teks_mentah"):
            if kunci in jejak:
                hasil["trace"][kunci] = jejak[kunci]
        return hasil
    jalankan.__name__ = f"jalankan_{kode.lower()}"
    return jalankan


def sambungkan(kamus):
    """Isi kamus SISTEM. Kembalikan daftar kode yang tersambung."""
    kode = ["B0", "B1", "B2", "B3", "B4"]
    if (ADAPTER / "adapter_model.safetensors").exists():
        kode += ["B5", "B6"]
    else:
        print(f"[sambungan] adapter {ADAPTER} tidak ada: B5/B6 memakai fallback "
              "(unduh dari GitHub Release model-v3).", flush=True)
    for k in kode:
        kamus[k] = buat_fungsi(k)
    return kode


def muat_awal(kode=("B6", "B4")):
    """Muat model saat server menyala supaya permintaan pertama tidak lama."""
    for k in kode:
        try:
            sistem(k)
            print(f"[sambungan] {NAMA_ASLI[k]} siap", flush=True)
        except Exception as e:  # noqa: BLE001 – kalau gagal, tombolnya tetap jatuh ke fallback saat dipakai
            print(f"[sambungan] gagal memuat {k}: {type(e).__name__}: {e}", flush=True)
