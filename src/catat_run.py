"""Pencatat run: satu file runs/<konfigurasi>_<himpunan>_run<k>.jsonl per run + file .meta.json.

Setiap baris jsonl = satu klaim, berisi jawaban mentah, output terurai, token, latensi, dan dokumen
yang diambil retrieval (urutan peringkat) supaya metrik retrieval bisa dihitung dari run yang sama.

Contoh pemakaian di sistem:
    with PencatatRun("b2", "dev", run=1, seed=1, versi_prompt="b2_v1", model="Qwen/Qwen2.5-1.5B-Instruct",
                     versi_index="idx-...") as log:
        for klaim in muat_input("dev").itertuples():
            ...
            log.tulis(klaim.claim_id, teks_mentah, token_masuk=.., token_keluar=.., latensi_detik=..,
                      diambil=["TKH-00001", ...])
"""
import json
import platform
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

from skema_output import urai_output

ROOT = Path(__file__).resolve().parent.parent
RUNS = ROOT / "runs"


def _git(*perintah):
    try:
        return subprocess.run(["git", *perintah], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return None


def _commit_git():
    """Commit HEAD + tanda bila src/ atau prompts/ punya perubahan yang belum di-commit saat run."""
    commit = _git("rev-parse", "--short", "HEAD")
    kotor = _git("status", "--porcelain", "--", "src", "prompts")
    return f"{commit}+belum_commit" if commit and kotor else commit


MODEL_HF = ["Qwen/Qwen2.5-1.5B-Instruct", "intfloat/multilingual-e5-base", "BAAI/bge-reranker-v2-m3"]


def revisi_model(daftar=MODEL_HF):
    """Revisi (commit hash Hugging Face) dan SHA-256 bobot tiap model dari cache lokal (ADR-002).

    SHA-256 diambil dari nama blob LFS yang dirujuk model.safetensors (Hugging Face menamai blob LFS dengan SHA-256
    isinya). Model yang tidak ada di cache dicatat None.
    """
    import os
    cache = Path(os.environ.get("HF_HUB_CACHE") or Path(os.environ.get("HF_HOME", Path.home() / ".cache" / "huggingface")) / "hub")
    hasil = {}
    for nama in daftar:
        folder = cache / f"models--{nama.replace('/', '--')}"
        try:
            rev = (folder / "refs" / "main").read_text().strip()
            bobot = folder / "snapshots" / rev / "model.safetensors"
            hasil[nama] = {"revisi": rev, "sha256_bobot": Path(os.readlink(bobot)).name if bobot.is_symlink() else None,
                           "jumlah_snapshot": len(list((folder / "snapshots").iterdir()))}
        except OSError:
            hasil[nama] = None
    return hasil


class PencatatRun:
    def __init__(self, konfigurasi, himpunan, run, seed, versi_prompt, model, versi_index=None,
                 parameter=None, timpa=False):
        self.nama = f"{konfigurasi}_{himpunan}_run{run}"
        self.jalur = RUNS / f"{self.nama}.jsonl"
        self.jalur_meta = RUNS / f"{self.nama}.meta.json"
        if self.jalur.exists() and not timpa:
            raise FileExistsError(f"{self.jalur.relative_to(ROOT)} sudah ada. Pakai nomor run lain atau timpa=True.")
        self.meta = {
            "konfigurasi": konfigurasi, "himpunan": himpunan, "run": run, "seed": seed,
            "versi_prompt": versi_prompt, "model": model, "versi_index": versi_index,
            "parameter": parameter or {}, "commit_git": _commit_git(),
            "revisi_model": revisi_model(),
            "python": platform.python_version(),
            "mulai": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }
        self._n = 0
        self._f = None
        self._t0 = None

    def __enter__(self):
        RUNS.mkdir(exist_ok=True)
        self._f = open(self.jalur, "w", encoding="utf-8")
        self._t0 = time.time()
        return self

    def tulis(self, claim_id, teks_mentah, token_masuk=None, token_keluar=None, latensi_detik=None,
              diambil=None, jejak=None):
        """Menulis satu jawaban. `diambil` = doc_id hasil retrieval berurutan; `jejak` = trace bebas (B4/B6)."""
        output, valid, masalah = urai_output(teks_mentah)
        baris = {
            "claim_id": claim_id, "output": output, "format_valid": valid, "masalah_format": masalah,
            "raw_output": teks_mentah, "token_masuk": token_masuk, "token_keluar": token_keluar,
            "latensi_detik": latensi_detik, "diambil": diambil or [], "jejak": jejak,
        }
        self._f.write(json.dumps(baris, ensure_ascii=False) + "\n")
        self._f.flush()
        self._n += 1
        return output

    def __exit__(self, jenis_error, *_):
        self._f.close()
        self.meta.update({"selesai": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                          "jumlah_klaim": self._n, "durasi_detik": round(time.time() - self._t0, 1),
                          "status": "gagal" if jenis_error else "selesai"})
        self.jalur_meta.write_text(json.dumps(self.meta, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        return False
