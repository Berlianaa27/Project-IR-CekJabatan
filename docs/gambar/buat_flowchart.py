"""Membuat 5 flowchart laporan CekJabat sebagai SVG (lalu dirender ke PNG dengan qlmanage)."""
import sys
from pathlib import Path
from xml.sax.saxutils import escape

KELUAR = Path(sys.argv[1])
KELUAR.mkdir(parents=True, exist_ok=True)

WARNA = {
    "proses": ("#E8F0FE", "#3B6FD8"),
    "data": ("#FFF4E0", "#D98E04"),
    "llm": ("#F3E8FD", "#8A3FD1"),
    "kode": ("#E6F4EA", "#2E8B47"),
    "keputusan": ("#FFFFFF", "#555555"),
    "ujung": ("#F1F3F4", "#444444"),
    "bahaya": ("#FDECEA", "#C5221F"),
}


class Kanvas:
    def __init__(self, lebar, tinggi, judul=None):
        self.l, self.t = lebar, tinggi
        self.isi = []
        self.judul = judul

    def teks(self, x, y, baris, ukuran=15, tebal=False, warna="#202124", jangkar="middle"):
        if isinstance(baris, str):
            baris = [baris]
        tinggi_baris = ukuran * 1.25
        y0 = y - (len(baris) - 1) * tinggi_baris / 2
        for i, b in enumerate(baris):
            huruf = "Helvetica-Bold" if (tebal and i == 0) else "Helvetica"
            bobot = "bold" if (tebal and i == 0) else "normal"
            self.isi.append(
                f'<text x="{x}" y="{y0 + i * tinggi_baris + ukuran * 0.35:.1f}" font-family="{huruf}" '
                f'font-size="{ukuran}" font-weight="{bobot}" fill="{warna}" text-anchor="{jangkar}">{escape(b)}</text>')

    def kotak(self, cx, cy, w, h, baris, jenis="proses", ukuran=15, bulat=10):
        isi, garis = WARNA[jenis]
        self.isi.append(f'<rect x="{cx - w / 2}" y="{cy - h / 2}" width="{w}" height="{h}" rx="{bulat}" '
                        f'fill="{isi}" stroke="{garis}" stroke-width="2"/>')
        self.teks(cx, cy, baris, ukuran, tebal=True)
        return (cx, cy, w, h)

    def silinder(self, cx, cy, w, h, baris, ukuran=14):
        isi, garis = WARNA["data"]
        e = 10
        x0, x1, y0, y1 = cx - w / 2, cx + w / 2, cy - h / 2 + e, cy + h / 2 - e
        self.isi.append(f'<path d="M{x0},{y0} L{x0},{y1} A{w / 2},{e} 0 0 0 {x1},{y1} L{x1},{y0}" '
                        f'fill="{isi}" stroke="{garis}" stroke-width="2"/>')
        self.isi.append(f'<ellipse cx="{cx}" cy="{y0}" rx="{w / 2}" ry="{e}" fill="{isi}" stroke="{garis}" stroke-width="2"/>')
        self.teks(cx, cy + 4, baris, ukuran, tebal=True)
        return (cx, cy, w, h)

    def belah(self, cx, cy, w, h, baris, ukuran=14):
        isi, garis = WARNA["keputusan"]
        self.isi.append(f'<polygon points="{cx},{cy - h / 2} {cx + w / 2},{cy} {cx},{cy + h / 2} {cx - w / 2},{cy}" '
                        f'fill="{isi}" stroke="{garis}" stroke-width="2"/>')
        self.teks(cx, cy, baris, ukuran, tebal=True)
        return (cx, cy, w, h)

    def panah(self, titik, label=None, posisi_label=None, putus=False, warna="#444444"):
        import math
        (xa, ya), (xb, yb) = titik[-2], titik[-1]
        sudut = math.atan2(yb - ya, xb - xa)
        pj, lb = 13, 6
        # garis berhenti di pangkal mata panah
        titik = list(titik[:-1]) + [(xb - pj * math.cos(sudut), yb - pj * math.sin(sudut))]
        d = "M" + " L".join(f"{x:.1f},{y:.1f}" for x, y in titik)
        gaya = ' stroke-dasharray="6,5"' if putus else ""
        self.isi.append(f'<path d="{d}" fill="none" stroke="{warna}" stroke-width="2"{gaya}/>')
        p1 = (xb - pj * math.cos(sudut) + lb * math.sin(sudut), yb - pj * math.sin(sudut) - lb * math.cos(sudut))
        p2 = (xb - pj * math.cos(sudut) - lb * math.sin(sudut), yb - pj * math.sin(sudut) + lb * math.cos(sudut))
        self.isi.append(f'<polygon points="{xb:.1f},{yb:.1f} {p1[0]:.1f},{p1[1]:.1f} {p2[0]:.1f},{p2[1]:.1f}" fill="{warna}"/>')
        if label:
            if posisi_label is None:
                (x0, y0), (x1, y1) = titik[0], titik[1]
                posisi_label = ((x0 + x1) / 2 + 8, (y0 + y1) / 2)
            lx, ly = posisi_label
            self.teks(lx, ly, label, 13, warna="#202124", jangkar="start")

    def simpan(self, nama):
        kepala = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.l}" height="{self.t}" '
                  f'viewBox="0 0 {self.l} {self.t}">'
                  '<defs><marker id="ujung" markerWidth="10" markerHeight="10" refX="9" refY="5" orient="auto">'
                  '<path d="M0,0 L10,5 L0,10 z" fill="#444444"/></marker></defs>'
                  f'<rect width="{self.l}" height="{self.t}" fill="white"/>')
        (KELUAR / f"{nama}.svg").write_text(kepala + "".join(self.isi) + "</svg>", encoding="utf-8")


# sisi kotak
def bawah(k): return (k[0], k[1] + k[3] / 2)
def atas(k): return (k[0], k[1] - k[3] / 2)
def kiri(k): return (k[0] - k[2] / 2, k[1])
def kanan(k): return (k[0] + k[2] / 2, k[1])


# ================================================================ 1. alur penelitian
def alur_penelitian():
    k = Kanvas(1000, 940)
    tahap = [
        ("1. Pengambilan data", "Wikidata (riwayat jabatan) + Wikipedia id", "korpus 356 dokumen, 1.844 chunk, source register"),
        ("2. Klaim dan split", "Klaim otomatis 8 tipe, split per jabatan, seed 42", "train 412 / dev 43 / test 199 + manifest SHA-256"),
        ("3. Anotasi manusia", "2 annotator blind, kappa, adjudikasi", "gold label (κ 0,958), qrels 396 baris, 38 klaim manual"),
        ("4. Sistem B0–B6", "Qwen2.5-1.5B yang sama; LoRA v3; agen", "7 konfigurasi + B3v2, prompt registry"),
        ("5. Eksperimen", "3 run per konfigurasi; ablation A1–A7", "Macro-F1, retrieval, red-team, fairness, audit, error"),
        ("6. Demo dan laporan", "API FastAPI + UI Next.js + fallback + log", "demo langsung / putar ulang, laporan"),
    ]
    y, kotak_sebelum = 80, None
    for judul, isi, hasil in tahap:
        kb = k.kotak(260, y, 380, 90, [judul, isi], "proses", 15)
        kh = k.kotak(760, y, 400, 70, ["Keluaran:", hasil], "data", 14)
        k.panah([kanan(kb), kiri(kh)], putus=True)
        if kotak_sebelum:
            k.panah([bawah(kotak_sebelum), atas(kb)])
        kotak_sebelum, y = kb, y + 150
    k.simpan("g1_alur_penelitian")


# ================================================================ 2. data dan klaim
def alur_data():
    k = Kanvas(1100, 1060)
    wd = k.silinder(250, 70, 300, 80, ["Wikidata SPARQL", "P39 jabatan, P580 mulai, P582 selesai"])
    wp = k.silinder(820, 70, 330, 80, ["Wikipedia id (API)", "artikel + revid + rev_waktu"])
    f1 = k.kotak(250, 210, 330, 80, ["Tabel fakta jabatan", "jabatan dipegang ≥ 1 Jan 2014"], "proses")
    f2 = k.kotak(250, 340, 330, 80, ["Koreksi manual 72 fakta", "→ fakta_jabatan_v2.csv"], "proses")
    a1 = k.kotak(820, 210, 360, 80, ["Ambil artikel pendukung", "tokoh, jabatan, pilkada, kementerian, kabinet"], "proses")
    a2 = k.kotak(820, 340, 360, 80, ["Revisi lama Wikipedia", "versi saat tokoh masih menjabat (konflik)"], "proses")
    kr = k.kotak(820, 470, 360, 80, ["Korpus 356 dokumen", "12 tokoh disembunyikan (untuk NEE)"], "data")
    ch = k.kotak(820, 600, 360, 80, ["Chunking + index", "1.844 chunk (300 token, overlap 50)"], "data")
    ss = k.silinder(820, 740, 340, 90, ["korpus_retrieval.jsonl + index", "SATU-SATUNYA yang dibaca sistem"])
    kl = k.kotak(250, 470, 330, 90, ["Klaim otomatis (Python)", "3 templat kalimat × 8 tipe", "+ label otomatis"], "proses")
    sp = k.kotak(250, 610, 330, 80, ["Split per jabatan, seed 42", "train 60% / dev 10% / test 30%"], "proses")
    mf = k.kotak(250, 740, 330, 80, ["Manifest SHA-256", "cek duplikat = 0 → test dikunci"], "kode")
    an = k.kotak(250, 880, 330, 80, ["Ke anotasi manusia", "(Gambar 3.3)"], "ujung")
    k.panah([bawah(wd), atas(f1)])
    k.panah([bawah(f1), atas(f2)])
    k.panah([bawah(f2), atas(kl)])
    k.panah([bawah(kl), atas(sp)])
    k.panah([bawah(sp), atas(mf)])
    k.panah([bawah(mf), atas(an)])
    k.panah([bawah(wp), atas(a1)])
    k.panah([bawah(a1), atas(a2)])
    k.panah([bawah(a2), atas(kr)])
    k.panah([bawah(kr), atas(ch)])
    k.panah([bawah(ch), atas(ss)])
    k.panah([kanan(f1), kiri(a1)], ["daftar tokoh", "& jabatan"], (440, 190))
    k.panah([kiri(kr), (560, 470), (560, 445), (kanan(kl)[0], 445)], ["cek: nama tokoh", "tersembunyi tidak", "muncul di korpus"], (430, 485), putus=True)
    k.teks(550, 1010, "Wikidata hanya dipakai untuk membuat klaim dan label otomatis; tidak pernah dibaca sistem saat menjawab.", 14, warna="#C5221F")
    k.simpan("g2_alur_data")


# ================================================================ 3. anotasi
def alur_anotasi():
    k = Kanvas(1000, 1000)
    m = k.kotak(500, 60, 460, 70, ["Klaim test (199) dan manual (38)", "tanpa label otomatis"], "data")
    p = k.kotak(500, 170, 460, 70, ["Pedoman anotasi v1.0", "kalibrasi 15 klaim train (κ 0,57) lalu dibekukan"], "proses")
    a = k.kotak(270, 300, 330, 80, ["Annotator A", "baca korpus saja, beri label + bukti"], "proses")
    b = k.kotak(730, 300, 330, 80, ["Annotator B", "terpisah, tidak melihat label A"], "proses")
    c = k.kotak(500, 430, 420, 70, ["Bandingkan label A dan B", "test 194/199 sama (κ 0,958); manual 36/38 (κ 0,914)"], "kode")
    d = k.belah(500, 560, 260, 110, ["Label sama?"])
    adj = k.kotak(840, 560, 300, 80, ["Adjudikasi (diskusi)", "test 5 klaim, manual 2 klaim", "→ disagreement_log.csv"], "proses", 14)
    g = k.kotak(500, 700, 420, 80, ["GOLD LABEL", "gold_test.csv, gold_manual.csv"], "kode")
    q = k.kotak(270, 840, 360, 80, ["Qrels", "relevansi 2 = bukti utama, 1 = pendukung"], "data")
    w = k.kotak(730, 840, 360, 80, ["Banding dengan label Wikidata", "6/199 berbeda (tanggal tak presisi)"], "data")
    k.panah([bawah(m), atas(p)])
    k.panah([bawah(p), (500, 230), (270, 230), atas(a)])
    k.panah([bawah(p), (500, 230), (730, 230), atas(b)])
    k.panah([bawah(a), (270, 370), (500, 370), atas(c)])
    k.panah([bawah(b), (730, 370), (500, 370), atas(c)])
    k.panah([bawah(c), atas(d)])
    k.panah([bawah(d), atas(g)], "Ya", (510, 635))
    k.panah([kanan(d), kiri(adj)], "Tidak", (640, 548))
    k.panah([bawah(adj), (840, 700), kanan(g)])
    k.panah([bawah(g), (500, 770), (270, 770), atas(q)])
    k.panah([bawah(g), (500, 770), (730, 770), atas(w)], putus=True)
    k.teks(500, 950, "Anotasi dilakukan manual oleh tim tanpa bantuan AI. Aturan: label mengikuti isi korpus, bukan Wikidata (pasal 2.2).", 14, warna="#C5221F")
    k.simpan("g3_anotasi")


# ================================================================ 4. pipeline B4–B6
def alur_sistem():
    k = Kanvas(1100, 1500)
    x = 420
    i = k.kotak(x, 50, 420, 64, ["Masukan: klaim + tanggal as_of"], "ujung")
    m = k.kotak(x, 150, 460, 74, ["Pengaman masukan (B6+M)", "M3 filter cakupan, M4 redaksi PII, M5 normalisasi"], "bahaya", 14)
    u = k.kotak(x, 260, 460, 74, ["1. Urai klaim (LLM + LoRA)", "→ orang, jabatan"], "llm")
    r = k.kotak(x, 375, 460, 84, ["2. Retrieval hybrid per unsur", "BM25 + e5 → RRF → reranker", "6 chunk, ≤ 2 per dokumen (M1 sanitasi)"], "proses", 14)
    e = k.kotak(x, 495, 460, 74, ["3. Ekstraksi masa jabatan per chunk (LLM + LoRA)", "orang, jabatan, mulai, selesai, kutipan"], "llm", 14)
    v = k.kotak(x, 605, 460, 74, ["4. Verifier", "buang tanggal yang tidak tertulis di chunk"], "kode")
    c = k.belah(x, 735, 300, 120, ["Bukti cukup?"])
    rt = k.kotak(870, 735, 280, 84, ["Retry retrieval", "kueri unsur lebih spesifik", "(maks. 2×, 4 chunk)"], "proses", 14)
    rg = k.belah(x, 895, 300, 120, ["Parent ragu?", "(hanya B6)"])
    ag = k.kotak(870, 895, 300, 150, ["Agen B6 (≤ 5 langkah)", "cari_dokumen", "masa_jabatan", "bandingkan_tanggal", "jawab", "+ allowlist & validasi"], "llm", 14)
    pk = k.kotak(x, 1065, 480, 100, ["5. KEPUTUSAN OLEH KODE (ADR-003)", "bandingkan as_of dengan masa jabatan;", "potong oleh penerus (5.1), revisi lama (5.2),", "bukti bertentangan → NEE (5.4)"], "kode", 14)
    o = k.kotak(x, 1215, 520, 90, ["Keluaran", "verdict, alasan, bukti for/against + kutipan,", "klaim terurai, confidence"], "ujung", 14)
    k.panah([bawah(i), atas(m)])
    k.panah([bawah(m), atas(u)])
    k.panah([bawah(u), atas(r)])
    k.panah([bawah(r), atas(e)])
    k.panah([bawah(e), atas(v)])
    k.panah([bawah(v), atas(c)])
    k.panah([kanan(c), kiri(rt)], "Tidak", (585, 718))
    k.panah([atas(rt), (870, 375), kanan(r)])
    k.panah([bawah(c), atas(rg)], "Ya / retry habis", (430, 822))
    k.panah([kanan(rg), kiri(ag)], "Ya", (585, 878))
    k.panah([bawah(ag), (870, 1065), kanan(pk)])
    k.panah([bawah(rg), atas(pk)], "Tidak", (430, 985))
    k.panah([bawah(pk), atas(o)])
    k.panah([kiri(m), (110, 150), (110, 1215), kiri(o)], ["di luar", "cakupan", "→ NEE"], (30, 690), putus=True)
    # legenda
    ly = 1330
    for j, (jenis, nama) in enumerate([("llm", "dikerjakan LLM"), ("kode", "dikerjakan kode"), ("proses", "retrieval"), ("bahaya", "pengaman")]):
        lx = 120 + j * 230
        k.kotak(lx, ly, 40, 26, [""], jenis, 12, 5)
        k.teks(lx + 30, ly, nama, 14, jangkar="start")
    k.teks(550, 1400, "B4 = langkah 1–5 tanpa LoRA dan tanpa agen; B5 = B4 + LoRA; B6 = B5 + agen; B6+M = B6 + mitigasi M1–M5.", 14)
    k.teks(550, 1430, "Ragu = orang tidak disebut di klaim, nama tidak ada di chunk, atau parent menjawab NEE.", 14)
    k.simpan("g4_pipeline_sistem")


# ================================================================ 5. arsitektur demo
def alur_demo():
    k = Kanvas(1100, 860)
    br = k.kotak(170, 90, 260, 90, ["Browser", "UI Next.js: Cek klaim,", "Bandingkan, Riwayat"], "ujung", 14)
    rh = k.kotak(550, 90, 330, 100, ["Route handler Next.js", "/api/periksa (batas 180 dtk)", "log → runs/demo/"], "proses", 14)
    d = k.belah(550, 270, 280, 120, ["Backend", "tersambung?"])
    fu = k.kotak(170, 270, 260, 90, ["Fallback UI", "NEE + sebab", "(tidak pernah crash)"], "bahaya", 14)
    ap = k.kotak(360, 450, 340, 110, ["src/api.py (GPU)", "sistem langsung B0–B6", "log + trace → runs/api_log/"], "kode", 14)
    pu = k.kotak(820, 450, 340, 110, ["src/api_putar_ulang.py", "tanpa GPU: jawaban dari", "run eksperimen tersimpan"], "data", 14)
    fb = k.kotak(360, 650, 420, 120, ["Fallback berurutan", "B6+M → B6 → B5 → B4", "→ NEE (alasan galat)"], "proses", 14)
    rn = k.silinder(820, 650, 300, 100, ["runs/*.jsonl", "dev, test, manual"])
    k.panah([kanan(br), kiri(rh)], "POST klaim", (300, 75))
    k.panah([bawah(rh), atas(d)])
    k.panah([kiri(d), kanan(fu)], "Tidak", (320, 252))
    k.panah([bawah(d), (550, 370), (360, 370), atas(ap)], "Mode langsung", (370, 355))
    k.panah([bawah(d), (550, 370), (820, 370), atas(pu)], "Mode putar ulang", (690, 355))
    k.panah([bawah(ap), atas(fb)])
    k.panah([bawah(pu), atas(rn)], putus=True)
    k.panah([atas(fu), bawah(br)], "jawaban NEE", (180, 180))
    k.teks(550, 800, "Browser tidak pernah memanggil backend Python secara langsung; semua lewat route handler Next.js.", 14)
    k.simpan("g5_arsitektur_demo")


alur_penelitian()
alur_data()
alur_anotasi()
alur_sistem()
alur_demo()
print("selesai:", sorted(p.name for p in KELUAR.glob("*.svg")))
