"""Catatan retrospektif revisi model untuk run yang dibuat sebelum catat_run.py mencatat revisi_model (ADR-002).

Sejak commit yang menambahkan revisi_model ke catat_run.py, setiap file meta run memuat revisi (commit hash Hugging
Face) dan SHA-256 bobot model. Run sebelumnya hanya mencatat nama model. Skrip ini menulis
runs/manifest_revisi_model.json berisi:
  - revisi + SHA-256 bobot + waktu unduh snapshot tiap model dari cache Hugging Face lokal;
  - SHA-256 tiap adapter LoRA di checkpoints/;
  - daftar run tanpa revisi_model beserta waktu mulainya;
  - bukti bahwa revisi itu yang dipakai: tiap model hanya punya SATU snapshot di cache dan snapshot itu diunduh
    sebelum run pertama, sehingga tidak ada revisi lain yang mungkin termuat (from_pretrained tanpa argumen revision
    memakai snapshot refs/main ini).

File meta run lama tidak diubah.

Menjalankan:
    .venv/bin/python src/catat_revisi_model.py
"""
import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path

from catat_run import revisi_model

ROOT = Path(__file__).resolve().parent.parent


def main():
    cache = Path(os.environ.get("HF_HUB_CACHE") or Path(os.environ.get("HF_HOME", Path.home() / ".cache" / "huggingface")) / "hub")
    model = revisi_model()
    for nama, info in model.items():
        if info:
            snap = cache / f"models--{nama.replace('/', '--')}" / "snapshots" / info["revisi"]
            info["snapshot_diunduh"] = datetime.fromtimestamp(snap.stat().st_mtime, timezone.utc).isoformat(timespec="seconds")
    adapter = {}
    for f in sorted((ROOT / "checkpoints").glob("*/adapter_model.safetensors")):
        adapter[str(f.parent.relative_to(ROOT))] = hashlib.sha256(f.read_bytes()).hexdigest()
    run_lama = []
    for m in sorted((ROOT / "runs").rglob("*.meta.json")):
        meta = json.loads(m.read_text(encoding="utf-8"))
        if "revisi_model" not in meta:
            run_lama.append({"meta": str(m.relative_to(ROOT)), "mulai": meta.get("mulai"), "model": meta.get("model")})
    pertama = min(r["mulai"] for r in run_lama) if run_lama else None
    unduh_terakhir = max(i["snapshot_diunduh"] for i in model.values() if i)
    satu_snapshot = all(i and i["jumlah_snapshot"] == 1 for i in model.values())
    manifest = {
        "dibuat": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "keterangan": "Catatan retrospektif revisi model (ADR-002) untuk run yang meta-nya belum memuat revisi_model.",
        "model": model,
        "adapter_lora_sha256": adapter,
        "bukti": {
            "satu_snapshot_per_model": satu_snapshot,
            "snapshot_terakhir_diunduh": unduh_terakhir,
            "run_lama_pertama_mulai": pertama,
            "semua_snapshot_sebelum_run_pertama": bool(pertama) and unduh_terakhir < pertama,
            "cara": "from_pretrained tanpa argumen revision memuat refs/main; cache hanya berisi satu snapshot per model; "
                    "SHA-256 bobot = nama blob LFS (diverifikasi dengan sha256sum).",
        },
        "run_tanpa_revisi_model": run_lama,
    }
    jalur = ROOT / "runs" / "manifest_revisi_model.json"
    jalur.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Tersimpan: {jalur.relative_to(ROOT)} ({len(run_lama)} run lama; bukti: satu snapshot={satu_snapshot}, "
          f"snapshot sebelum run pertama={manifest['bukti']['semua_snapshot_sebelum_run_pertama']})")


if __name__ == "__main__":
    main()
