"""
Colokan sistem untuk demo CekJabat.

Demo hanya memanggil satu fungsi: `periksa_klaim(klaim, as_of, konfigurasi)`.
Hasilnya selalu berformat JSON wajib (tutorial Tahap 4):

    {"verdict": "SUPPORTED" | "REFUTED" | "NOT_ENOUGH_EVIDENCE",
     "as_of": "YYYY-MM-DD",
     "klaim_terurai": {"orang": ..., "jabatan": ..., "waktu": ...},
     "evidence_for":     [{"doc_id": ..., "kutipan": ...}],
     "evidence_against": [{"doc_id": ..., "kutipan": ...}],
     "alasan": "...", "confidence": 0.0–1.0}

CARA MENYAMBUNGKAN SISTEM B0–B6 (untuk temanmu):
    Isi kamus SISTEM di bawah dengan fungsi yang menerima (klaim, as_of) dan
    mengembalikan dict berformat di atas. Contoh:

        from sistem_b3 import jalankan as jalankan_b3
        SISTEM["B3"] = jalankan_b3

    Konfigurasi yang belum diisi otomatis memakai FALLBACK (pencarian BM25 di
    korpus + abstain). Kalau sistem error, terlalu lama, atau outputnya tidak
    sesuai format, demo juga pindah ke FALLBACK, jadi demo tidak pernah crash.

Aturan anti-bocor: file ini HANYA membaca data/korpus_retrieval.jsonl.
"""

import json
import math
import os
import re
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, TimeoutError as BatasWaktuHabis
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
KORPUS = ROOT / "data" / "korpus_retrieval.jsonl"
FOLDER_LOG = ROOT / "runs" / "demo"
HARI_INI = date(2026, 12, 13)          # tanggal pembekuan data (aturan proyek)
BATAS_WAKTU_DETIK = 300                 # sistem lebih lama dari ini -> fallback (B6 bisa ±100 detik + antre GPU)
LABEL_SAH = {"SUPPORTED", "REFUTED", "NOT_ENOUGH_EVIDENCE"}

DAFTAR_KONFIGURASI = {
    "B0": "LLM polos (tanpa bukti)",
    "B1": "Prompt terstruktur + few-shot",
    "B2": "RAG dense (e5)",
    "B3": "Hybrid BM25 + dense + reranker",
    "B4": "Self-corrective",
    "B5": "B4 + LoRA",
    "B6": "Agentic + tools",
}

# Kode sistem -> fungsi (klaim, as_of). Yang tidak ada di sini memakai fallback.
SISTEM = {}

# B4–B6 disambungkan ke sistem asli di src/ (lihat sambungan.py). B0–B3 masih fallback.
# Matikan dengan CEKJABAT_SISTEM_ASLI=0 (mis. di laptop tanpa GPU) untuk demo fallback saja.
if os.environ.get("CEKJABAT_SISTEM_ASLI", "1") == "1":
    try:
        from sambungan import sambungkan
        sambungkan(SISTEM)
    except Exception as e:  # noqa: BLE001 – demo tetap jalan dengan fallback
        print(f"[sistem] sistem asli tidak bisa disambungkan ({type(e).__name__}: {e}); semua memakai fallback.")


# ---------------------------------------------------------------------------
# Korpus dan pencarian BM25 sederhana (untuk fallback)
# ---------------------------------------------------------------------------
def _token(teks):
    return re.findall(r"\w+", teks.lower())


class IndeksBM25:
    """BM25 per paragraf, cukup untuk mencari dokumen terkait tanpa library tambahan."""

    def __init__(self, k1=1.5, b=0.75):
        self.dokumen = {}
        self.potongan = []          # (doc_id, teks paragraf)
        with open(KORPUS, encoding="utf-8") as f:
            for baris in f:
                d = json.loads(baris)
                self.dokumen[d["doc_id"]] = d
                for par in re.split(r"\n+", d["teks"]):
                    par = par.strip()
                    if len(par) > 40 and not par.startswith("=="):
                        self.potongan.append((d["doc_id"], par))
        self.k1, self.b = k1, b
        self.tf = [Counter(_token(self.dokumen[d_id]["judul"] + " " + par))
                   for d_id, par in self.potongan]
        self.panjang = [sum(t.values()) for t in self.tf]
        self.rata = sum(self.panjang) / len(self.panjang)
        df = Counter(k for t in self.tf for k in t)
        n = len(self.tf)
        self.idf = {k: math.log(1 + (n - v + 0.5) / (v + 0.5)) for k, v in df.items()}

    def cari(self, kueri, k=5):
        kata = [w for w in _token(kueri) if w in self.idf]
        skor = []
        for i, tf in enumerate(self.tf):
            s = 0.0
            for w in kata:
                f = tf.get(w, 0)
                if f:
                    s += self.idf[w] * f * (self.k1 + 1) / (
                        f + self.k1 * (1 - self.b + self.b * self.panjang[i] / self.rata))
            if s > 0:
                skor.append((s, i))
        skor.sort(reverse=True)
        hasil, sudah = [], set()
        for s, i in skor:
            doc_id, par = self.potongan[i]
            if doc_id in sudah:
                continue
            sudah.add(doc_id)
            hasil.append({"doc_id": doc_id, "skor": round(s, 2), "kutipan": _kalimat_terbaik(par, kata)})
            if len(hasil) == k:
                break
        return hasil


def _kalimat_terbaik(paragraf, kata):
    """Pilih kalimat di paragraf yang paling banyak memuat kata kueri."""
    kalimat = re.split(r"(?<=[.!?])\s+", paragraf)
    terbaik = max(kalimat, key=lambda k: sum(w in _token(k) for w in set(kata)))
    return terbaik[:400]


_indeks = None


def indeks():
    global _indeks
    if _indeks is None:
        _indeks = IndeksBM25()
    return _indeks


def info_dokumen(doc_id):
    """Judul, jenis, revid, dan link revisi Wikipedia untuk satu doc_id."""
    d = indeks().dokumen.get(doc_id)
    if d is None:
        return {"judul": "?", "jenis": "?", "revid": "", "link": ""}
    return {"judul": d["judul"], "jenis": d["jenis"], "revid": d["revid"], "rev_waktu": d["rev_waktu"],
            "link": f"https://id.wikipedia.org/w/index.php?oldid={d['revid']}"}


# ---------------------------------------------------------------------------
# Urai klaim (heuristik 3 pola template; sistem asli boleh mengganti)
# ---------------------------------------------------------------------------
POLA_KLAIM = [
    re.compile(r"^(?P<jabatan>.+?) dijabat oleh (?P<orang>.+?)\.?$", re.I),
    re.compile(r"^(?P<orang>.+?) menjabat (?:sebagai )?(?P<jabatan>.+?)\.?$", re.I),
    re.compile(r"^(?P<orang>.+?) adalah (?P<jabatan>.+?)\.?$", re.I),
]


def urai_klaim(klaim, as_of):
    for pola in POLA_KLAIM:
        m = pola.match(klaim.strip())
        if m:
            return {"orang": m["orang"].strip(), "jabatan": m["jabatan"].strip(), "waktu": as_of}
    return {"orang": None, "jabatan": None, "waktu": as_of}


# ---------------------------------------------------------------------------
# Fallback: cari dokumen terkait, lalu abstain
# ---------------------------------------------------------------------------
def fallback(klaim, as_of, sebab):
    terurai = urai_klaim(klaim, as_of)
    dokumen_terkait = indeks().cari(klaim, k=5)
    alasan = f"Mode fallback ({sebab}). Sistem tidak menilai bukti, jadi menjawab abstain."
    if date.fromisoformat(as_of) > HARI_INI:
        alasan += f" Catatan: tanggal {as_of} sesudah batas data ({HARI_INI.isoformat()})."
    return {
        "verdict": "NOT_ENOUGH_EVIDENCE",
        "as_of": as_of,
        "klaim_terurai": terurai,
        "evidence_for": [],
        "evidence_against": [],
        "alasan": alasan,
        "confidence": 0.0,
        "dokumen_terkait": dokumen_terkait,
    }


def _cek_format(hasil):
    """Kembalikan pesan kesalahan kalau output sistem tidak sesuai format wajib, None kalau benar."""
    if not isinstance(hasil, dict):
        return "output bukan dict"
    if hasil.get("verdict") not in LABEL_SAH:
        return f"verdict tidak sah: {hasil.get('verdict')!r}"
    for k in ("evidence_for", "evidence_against"):
        if not isinstance(hasil.get(k, []), list):
            return f"{k} bukan list"
    return None


_pelaksana = ThreadPoolExecutor(max_workers=2)


def periksa_klaim(klaim, as_of, konfigurasi="B3"):
    """Panggil sistem terpilih; kalau gagal pakai fallback. Selalu mencatat log."""
    mulai = time.perf_counter()
    trace = {"konfigurasi": konfigurasi, "mode": "sistem", "error": None}
    fungsi = SISTEM.get(konfigurasi)

    if fungsi is None:
        trace["mode"] = "fallback"
        hasil = fallback(klaim, as_of, f"{konfigurasi} belum tersambung")
    else:
        try:
            hasil = _pelaksana.submit(fungsi, klaim, as_of).result(timeout=BATAS_WAKTU_DETIK)
            salah = _cek_format(hasil)
            if salah:
                raise ValueError(salah)
        except BatasWaktuHabis:
            trace.update(mode="fallback", error=f"lebih dari {BATAS_WAKTU_DETIK} detik")
            hasil = fallback(klaim, as_of, f"{konfigurasi} terlalu lama")
        except Exception as e:  # noqa: BLE001 – demo tidak boleh crash
            trace.update(mode="fallback", error=f"{type(e).__name__}: {e}")
            hasil = fallback(klaim, as_of, f"{konfigurasi} error")

    trace["latensi_detik"] = round(time.perf_counter() - mulai, 3)
    hasil["trace"] = {**hasil.get("trace", {}), **trace}
    _tulis_log(klaim, as_of, konfigurasi, hasil)
    return hasil


def _tulis_log(klaim, as_of, konfigurasi, hasil):
    FOLDER_LOG.mkdir(parents=True, exist_ok=True)
    catatan = {"waktu": datetime.now().isoformat(timespec="seconds"), "klaim": klaim,
               "as_of": as_of, "konfigurasi": konfigurasi, "hasil": hasil}
    with open(FOLDER_LOG / f"log_{date.today().isoformat()}.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(catatan, ensure_ascii=False) + "\n")
