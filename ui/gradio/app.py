"""
Demo CekJabat versi CADANGAN (Gradio). Versi utama: ui/frontend + ui/backend.

Cara menjalankan (dari folder IR/):
    source .venv/bin/activate
    python ui/gradio/app.py
Lalu buka http://127.0.0.1:7860 di browser.

API otomatis: lihat tautan "Use via API" di bagian bawah halaman,
endpoint `/periksa` (input: klaim, as_of, konfigurasi).
"""

import html
import sys
from datetime import date, datetime
from pathlib import Path

import gradio as gr

# Pakai colokan sistem yang sama dengan versi utama (ui/backend/sistem.py)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from sistem import DAFTAR_KONFIGURASI, HARI_INI, SISTEM, info_dokumen, periksa_klaim

# Contoh klaim dari split TRAIN saja (bukan test), tanpa label.
CONTOH = [
    ["Sandiaga Uno menjabat sebagai Menteri Pariwisata dan Ekonomi Kreatif.", "2020-07-06", "B3"],
    ["Pramono Anung adalah Gubernur DKI Jakarta.", "2025-04-28", "B3"],
    ["Menteri Perdagangan dijabat oleh Pramono Anung.", "2014-08-30", "B3"],
    ["Zainal Arifin Paliwang adalah Gubernur Kalimantan Utara.", "2023-12-28", "B3"],
    ["Gubernur Jambi dijabat oleh Rusli Habibie.", "2026-08-03", "B3"],
]

WARNA = {
    "SUPPORTED": ("#1a7f37", "#e6f4ea", "✅ SUPPORTED", "Klaim didukung bukti di korpus"),
    "REFUTED": ("#c62828", "#fdecea", "❌ REFUTED", "Klaim dibantah bukti di korpus"),
    "NOT_ENOUGH_EVIDENCE": ("#5f6368", "#f1f3f4", "❔ NOT ENOUGH EVIDENCE", "Bukti di korpus tidak cukup"),
}

CSS = """
.kartu-vonis {border-radius: 12px; padding: 18px 20px; border-left: 8px solid;}
.kartu-vonis h2 {margin: 0 0 4px 0; font-size: 1.6em;}
.kartu-vonis p {margin: 2px 0;}
.bukti {border: 1px solid #e0e0e0; border-radius: 8px; padding: 10px 12px; margin: 6px 0;}
.bukti .kepala {font-weight: 600;}
.bukti blockquote {margin: 6px 0 0 0; padding-left: 10px; border-left: 3px solid #bbb; color: #333;}
.kecil {color: #666; font-size: 0.9em;}
"""


def pilihan_konfigurasi():
    """Label drop-down, mis. 'B3 – Hybrid ... (belum tersambung)'."""
    hasil = []
    for kode, nama in DAFTAR_KONFIGURASI.items():
        status = "" if kode in SISTEM else " (belum tersambung)"
        hasil.append((f"{kode} – {nama}{status}", kode))
    return hasil


def _ke_tanggal(nilai):
    """Terima nilai dari gr.DateTime (teks atau timestamp) -> 'YYYY-MM-DD'."""
    if nilai in (None, ""):
        raise gr.Error("Tanggal (as_of) wajib diisi.")
    if isinstance(nilai, (int, float)):
        return datetime.fromtimestamp(nilai).date().isoformat()
    try:
        return date.fromisoformat(str(nilai).strip()[:10]).isoformat()
    except ValueError:
        raise gr.Error("Format tanggal harus YYYY-MM-DD, mis. 2020-01-31.")


def _tanggal_indo(iso):
    bulan = ["Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli",
             "Agustus", "September", "Oktober", "November", "Desember"]
    d = date.fromisoformat(iso)
    return f"{d.day} {bulan[d.month - 1]} {d.year}"


# ---------------------------------------------------------------------------
# Tampilan hasil
# ---------------------------------------------------------------------------
def html_vonis(h):
    warna, latar, judul, ket = WARNA.get(h["verdict"], WARNA["NOT_ENOUGH_EVIDENCE"])
    tr = h.get("trace", {})
    mode = ("<span style='color:#b26a00'>⚠️ mode fallback</span>" if tr.get("mode") == "fallback"
            else "sistem asli")
    conf = h.get("confidence")
    conf_teks = f"{conf:.2f}" if isinstance(conf, (int, float)) else "–"
    return (f"<div class='kartu-vonis' style='background:{latar};border-color:{warna}'>"
            f"<h2 style='color:{warna}'>{judul}</h2><p>{ket}</p>"
            f"<p class='kecil'>Berlaku per <b>{_tanggal_indo(h['as_of'])}</b> · "
            f"konfigurasi <b>{html.escape(tr.get('konfigurasi', '?'))}</b> · {mode} · "
            f"confidence {conf_teks} · {tr.get('latensi_detik', '?')} detik</p></div>")


def html_terurai(h):
    k = h.get("klaim_terurai") or {}
    sel = lambda v: html.escape(str(v)) if v else "<i class='kecil'>tidak terbaca</i>"
    return ("<table style='width:100%'>"
            f"<tr><td><b>Orang</b></td><td>{sel(k.get('orang'))}</td></tr>"
            f"<tr><td><b>Jabatan</b></td><td>{sel(k.get('jabatan'))}</td></tr>"
            f"<tr><td><b>Waktu</b></td><td>{sel(k.get('waktu'))}</td></tr></table>"
            f"<p><b>Alasan:</b> {html.escape(h.get('alasan', ''))}</p>")


def html_daftar_bukti(daftar, kosong):
    if not daftar:
        return f"<p class='kecil'>{kosong}</p>"
    potong = []
    for b in daftar:
        info = info_dokumen(b.get("doc_id", ""))
        link = (f" · <a href='{info['link']}' target='_blank'>revisi {info['revid']}</a>"
                if info["link"] else "")
        skor = f" · skor {b['skor']}" if "skor" in b else ""
        potong.append(
            f"<div class='bukti'><div class='kepala'>{html.escape(b.get('doc_id', '?'))} – "
            f"{html.escape(info['judul'])}</div>"
            f"<div class='kecil'>{html.escape(info['jenis'])}{link}{skor}</div>"
            f"<blockquote>{html.escape(b.get('kutipan', ''))}</blockquote></div>")
    return "".join(potong)


def tampilkan(h):
    """Ubah dict hasil sistem menjadi isi komponen-komponen UI."""
    return (
        html_vonis(h),
        html_terurai(h),
        html_daftar_bukti(h.get("evidence_for"), "Tidak ada bukti yang mendukung."),
        html_daftar_bukti(h.get("evidence_against"), "Tidak ada bukti yang membantah."),
        html_daftar_bukti(h.get("dokumen_terkait"), "–"),
        h,
    )


def jalankan(klaim, as_of, konfigurasi):
    if not klaim or not klaim.strip():
        raise gr.Error("Klaim wajib diisi.")
    return tampilkan(periksa_klaim(klaim.strip(), _ke_tanggal(as_of), konfigurasi))


def bandingkan(klaim, as_of, konf_kiri, konf_kanan):
    if not klaim or not klaim.strip():
        raise gr.Error("Klaim wajib diisi.")
    tgl = _ke_tanggal(as_of)
    kiri = periksa_klaim(klaim.strip(), tgl, konf_kiri)
    kanan = periksa_klaim(klaim.strip(), tgl, konf_kanan)
    return (html_vonis(kiri), html_daftar_bukti(kiri.get("evidence_for", []) + kiri.get("evidence_against", []),
                                                "Tidak ada bukti dikutip."),
            html_vonis(kanan), html_daftar_bukti(kanan.get("evidence_for", []) + kanan.get("evidence_against", []),
                                                 "Tidak ada bukti dikutip."))


# ---------------------------------------------------------------------------
# Tata letak
# ---------------------------------------------------------------------------
def buat_demo():
    with gr.Blocks(title="CekJabat – Cek Fakta Jabatan Publik") as demo:
        gr.Markdown(
            "# 🏛️ CekJabat\n"
            "Cek fakta temporal: **apakah orang X menjabat Y pada tanggal tertentu?** "
            f"Jawaban hanya berdasar korpus Wikipedia bahasa Indonesia (data dibekukan "
            f"{_tanggal_indo(HARI_INI.isoformat())}).")

        with gr.Tab("Cek klaim"):
            with gr.Row():
                with gr.Column(scale=2):
                    klaim = gr.Textbox(label="Klaim", lines=2,
                                       placeholder="mis. Ridwan Kamil menjabat sebagai Gubernur Jawa Barat.")
                    with gr.Row():
                        as_of = gr.DateTime(label="Tanggal (as_of)", include_time=False, type="string")
                        konf = gr.Dropdown(pilihan_konfigurasi(), value="B3", label="Sistem")
                    tombol = gr.Button("Periksa", variant="primary")
                    gr.Examples(CONTOH, inputs=[klaim, as_of, konf], label="Contoh klaim (dari split train)")
                with gr.Column(scale=3):
                    out_vonis = gr.HTML()
                    out_terurai = gr.HTML(label="Klaim diurai")
            with gr.Row():
                with gr.Column():
                    gr.Markdown("### 👍 Bukti mendukung")
                    out_for = gr.HTML()
                with gr.Column():
                    gr.Markdown("### 👎 Bukti membantah")
                    out_against = gr.HTML()
            with gr.Accordion("Dokumen terkait (hasil pencarian)", open=False):
                out_terkait = gr.HTML()
            with gr.Accordion("Jejak proses (JSON lengkap)", open=False):
                out_json = gr.JSON()

            tombol.click(jalankan, [klaim, as_of, konf],
                         [out_vonis, out_terurai, out_for, out_against, out_terkait, out_json],
                         api_name="periksa")

        with gr.Tab("Bandingkan sistem"):
            gr.Markdown("Jalankan klaim yang sama di dua sistem, mis. **B0 vs B6**.")
            with gr.Row():
                b_klaim = gr.Textbox(label="Klaim", scale=3)
                b_as_of = gr.DateTime(label="Tanggal (as_of)", include_time=False, type="string", scale=1)
            with gr.Row():
                b_kiri = gr.Dropdown(pilihan_konfigurasi(), value="B0", label="Sistem kiri")
                b_kanan = gr.Dropdown(pilihan_konfigurasi(), value="B6", label="Sistem kanan")
            b_tombol = gr.Button("Bandingkan", variant="primary")
            with gr.Row():
                with gr.Column():
                    k_vonis, k_bukti = gr.HTML(), gr.HTML()
                with gr.Column():
                    n_vonis, n_bukti = gr.HTML(), gr.HTML()
            b_tombol.click(bandingkan, [b_klaim, b_as_of, b_kiri, b_kanan],
                           [k_vonis, k_bukti, n_vonis, n_bukti], api_name="bandingkan")

        with gr.Tab("Tentang"):
            gr.Markdown(
                "**Label**\n"
                "- ✅ **SUPPORTED** – korpus menunjukkan orang itu menjabat pada tanggal tersebut.\n"
                "- ❌ **REFUTED** – korpus menunjukkan orang itu tidak menjabat pada tanggal tersebut.\n"
                "- ❔ **NOT_ENOUGH_EVIDENCE** – korpus tidak cukup untuk memutuskan.\n\n"
                "**Sumber:** Wikipedia bahasa Indonesia (CC BY-SA 4.0), artikel terkini dan revisi lama. "
                "Setiap bukti diberi tautan ke revisi yang dipakai.\n\n"
                "**Mode fallback:** kalau sistem belum tersambung, error, atau terlalu lama, demo mencari "
                "dokumen terkait dengan BM25 lalu menjawab abstain (NOT_ENOUGH_EVIDENCE).\n\n"
                "**Log:** setiap permintaan dicatat di `runs/demo/log_<tanggal>.jsonl`.")
    return demo


if __name__ == "__main__":
    # Font seluruh UI: Plus Jakarta Sans (sama dengan UI Next.js).
    tema = gr.themes.Default(font=[gr.themes.GoogleFont("Plus Jakarta Sans"), "ui-sans-serif", "system-ui", "sans-serif"])
    buat_demo().launch(css=CSS, theme=tema)
