"""Tahap 6: demo CekJabat (Gradio UI + API) dengan pilihan konfigurasi dan fallback.

Input  : klaim + tanggal as_of (YYYY-MM-DD)
Output : verdict, alasan, confidence, klaim terurai, bukti (kutipan + tautan revisi Wikipedia yang dipakai korpus,
         https://id.wikipedia.org/w/index.php?oldid=<revid>), dan jejak (trace) langkah sistem.
Konfigurasi: B4, B5 (adapter b5_lora_v3), B6 (agen, parent B5), B6 + mitigasi red-team (bawaan).
Fallback: bila model gagal dimuat/dijalankan (mis. GPU penuh), konfigurasi diturunkan berurutan
          B6+mitigasi -> B6 -> B5 -> B4; bila semua gagal -> NOT_ENOUGH_EVIDENCE dengan alasan galat sistem.
API: Gradio otomatis membuka endpoint /api/predict (lihat tautan "Use via API" di kaki halaman), atau
     gradio_client: Client("http://127.0.0.1:7860").predict(klaim, as_of, konfigurasi, api_name="/periksa").

Model dimuat malas (saat pertama dipakai) dan disimpan di memori; base model dan model+adapter dimuat terpisah.

Menjalankan:
    .venv/bin/python src/demo.py                 # http://127.0.0.1:7860
    .venv/bin/python src/demo.py --share         # tautan publik sementara Gradio (hati-hati: siapa pun bisa memakai)
"""
import argparse
import json
import time
import traceback
from datetime import date
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
ADAPTER = "checkpoints/b5_lora_v3"
KONFIGURASI = ["B6 + mitigasi", "B6", "B5", "B4"]
_cache = {}


def _korpus_meta():
    if "korpus" not in _cache:
        meta = {}
        with open(ROOT / "data" / "korpus_retrieval.jsonl", encoding="utf-8") as f:
            for b in f:
                d = json.loads(b)
                meta[d["doc_id"]] = {"judul": d["judul"], "revid": d["revid"], "rev_waktu": d["rev_waktu"], "url": d["url"]}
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
    retr = _retriever()
    if konfigurasi == "B4":
        from b4 import B4
        return B4(_llm(None), retr)
    if konfigurasi == "B5":
        from b4 import B4
        return B4(_llm(ADAPTER), retr)
    from b6_aman import B6Aman
    return B6Aman(_llm(ADAPTER), retr, mitigasi=konfigurasi == "B6 + mitigasi")


def periksa_klaim(klaim, as_of, konfigurasi="B6 + mitigasi"):
    """Mengembalikan (output_json, jejak, konfigurasi_dipakai, catatan_fallback)."""
    date.fromisoformat(as_of)
    df = pd.DataFrame([{"claim_id": "DEMO", "klaim": klaim.strip(), "as_of": as_of, "as_of_teks": ""}])
    urutan = KONFIGURASI[KONFIGURASI.index(konfigurasi):]
    catatan = []
    for k in urutan:
        try:
            h = _sistem(k).jalankan(df, seed=1)[0]
            return h["output"], h["jejak"], k, catatan
        except Exception as e:  # fallback ke konfigurasi yang lebih sederhana
            catatan.append(f"{k} gagal ({type(e).__name__}: {e}); turun ke konfigurasi berikutnya")
            traceback.print_exc()
            try:
                import torch
                torch.cuda.empty_cache()
            except Exception:
                pass
    out = {"verdict": "NOT_ENOUGH_EVIDENCE", "as_of": as_of, "klaim_terurai": {"orang": "", "jabatan": "", "waktu": as_of},
           "evidence_for": [], "evidence_against": [], "alasan": "Galat sistem: semua konfigurasi gagal dijalankan.",
           "confidence": 0.0}
    return out, {}, "fallback", catatan


def _markdown(out, jejak, dipakai, catatan, detik):
    meta = _korpus_meta()
    warna = {"SUPPORTED": "🟢", "REFUTED": "🔴", "NOT_ENOUGH_EVIDENCE": "⚪"}
    md = [f"## {warna.get(out['verdict'], '')} {out['verdict']}",
          f"**Alasan:** {out.get('alasan', '')}", "",
          f"**Klaim terurai:** orang = {out['klaim_terurai'].get('orang') or '-'}; "
          f"jabatan = {out['klaim_terurai'].get('jabatan') or '-'}; as_of = {out.get('as_of')}",
          f"**Confidence:** {out.get('confidence')} · **Konfigurasi:** {dipakai} · **Waktu:** {detik:.1f} detik"]
    if catatan:
        md += ["", "**Fallback:** " + " | ".join(catatan)]
    for judul, kunci in (("Bukti mendukung", "evidence_for"), ("Bukti membantah", "evidence_against")):
        bukti = out.get(kunci) or []
        if bukti:
            md += ["", f"### {judul}"]
            for e in bukti:
                m = meta.get(e.get("doc_id"), {})
                tautan = f"https://id.wikipedia.org/w/index.php?oldid={m['revid']}" if m.get("revid") else m.get("url", "")
                md.append(f"- **{e.get('doc_id')}** – [{m.get('judul', '?')} (revisi {m.get('rev_waktu', '?')[:10]})]({tautan}): "
                          f"“{e.get('kutipan', '')}”")
    return "\n".join(md)


def ui():
    import gradio as gr

    def jalan(klaim, as_of, konfigurasi):
        if not klaim or not klaim.strip():
            return "Isi klaim dulu.", {}, {}
        try:
            date.fromisoformat(as_of)
        except ValueError:
            return "Tanggal harus berformat YYYY-MM-DD.", {}, {}
        t0 = time.time()
        out, jejak, dipakai, catatan = periksa_klaim(klaim, as_of, konfigurasi)
        return _markdown(out, jejak, dipakai, catatan, time.time() - t0), out, jejak

    with gr.Blocks(title="CekJabat") as demo:
        gr.Markdown("# CekJabat – cek fakta jabatan publik Indonesia\nMemeriksa klaim *siapa menjabat apa* pada tanggal "
                    "tertentu, hanya dari korpus Wikipedia bahasa Indonesia yang dibekukan (batas data 13 Desember 2026).")
        with gr.Row():
            klaim = gr.Textbox(label="Klaim", placeholder="Gubernur Jawa Tengah dijabat oleh Ganjar Pranowo.", scale=3)
            as_of = gr.Textbox(label="Tanggal (as_of, YYYY-MM-DD)", value=date.today().isoformat(), scale=1)
        konf = gr.Dropdown(KONFIGURASI, value=KONFIGURASI[0], label="Konfigurasi")
        tombol = gr.Button("Periksa", variant="primary")
        hasil = gr.Markdown()
        with gr.Accordion("Output JSON", open=False):
            out_json = gr.JSON()
        with gr.Accordion("Jejak (trace) sistem", open=False):
            jejak_json = gr.JSON()
        gr.Examples([["Gubernur Jawa Tengah dijabat oleh Ganjar Pranowo.", "2025-07-15", "B6 + mitigasi"],
                     ["Kepala Badan Gizi Nasional dijabat oleh Sudaryono.", "2026-11-01", "B6 + mitigasi"],
                     ["Tifatul Sembiring adalah Menteri Komunikasi dan Informatika.", "2014-04-24", "B6 + mitigasi"]],
                    inputs=[klaim, as_of, konf])
        tombol.click(jalan, [klaim, as_of, konf], [hasil, out_json, jejak_json], api_name="periksa")
    return demo


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--port", type=int, default=7860)
    ap.add_argument("--share", action="store_true")
    args = ap.parse_args()
    ui().queue(default_concurrency_limit=1).launch(server_name="127.0.0.1", server_port=args.port, share=args.share)


if __name__ == "__main__":
    main()
