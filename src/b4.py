"""B4 - self-corrective RAG: urai klaim -> retrieval per unsur -> ekstrak masa jabatan -> verifier ->
skor kecukupan bukti -> retry (<= 2x) -> keputusan -> abstain.

Prinsip: LLM hanya MEMBACA (mengurai klaim dan mengekstrak tanggal dari potongan dokumen). Perbandingan
tanggal dan keputusan label dikerjakan kode (analisis error B3: 17/17 salah non-NEE terjadi walau bukti
sudah ada di konteks -> masalah penalaran tanggal, bukan retrieval).

Langkah per klaim:
 1. Urai klaim (prompts/b4_urai_v1.txt) -> orang, jabatan.
 2. Retrieval per unsur: kueri [klaim, "orang jabatan", "jabatan"] -> hybrid_rerank -> RRF -> maks 2 chunk/dokumen -> 6 chunk.
 3. Ekstrak masa jabatan per chunk (prompts/b4_ekstrak_v1.txt) -> daftar {orang, mulai, selesai, kutipan}.
 4. Verifier (kode): tanggal hasil ekstraksi harus tertulis di teks chunk; tanggal lengkap yang tidak tertulis
    diturunkan ke presisi tahun; tahun yang tidak tertulis -> masa jabatan dibuang. Jabatan "Wakil ..." dibuang
    bila jabatan target bukan wakil.
 5. Skor kecukupan: cukup bila ada masa jabatan orang yang diklaim, atau ada orang lain yang pasti menjabat pada
    as_of. Kalau belum cukup: retry dengan kueri lain (maks 2x, 4 chunk baru per retry).
 6. Keputusan (pedoman anotasi pasal 4-5) -> SUPPORTED / REFUTED / NOT_ENOUGH_EVIDENCE.

Menjalankan:
    .venv/bin/python src/b4.py --himpunan dev --run 1 2 3
    .venv/bin/python src/b4.py --himpunan dev --run 1 2 3 --adapter checkpoints/b5_lora_v1   # = B5 (QLoRA)
"""
import argparse
import json
import re
from datetime import date, timedelta

from catat_run import PencatatRun
from data_klaim import muat_input
from llm import LLM, isi_placeholder, muat_prompt
from retrieval import Retriever, doc_berurutan

BATAS_DATA = date(2026, 12, 13)
BULAN = ["Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli", "Agustus", "September", "Oktober",
         "November", "Desember"]
N_KONTEKS, N_RETRY_CHUNK, MAKS_RETRY, MAKS_PER_DOK = 6, 4, 2, 2
GELAR = {"dr", "drs", "h", "hj", "ir", "prof", "s", "m", "kh", "jenderal", "tni", "laksamana", "marsekal", "purn"}


# ================================================================ tanggal
def urai_tanggal(teks):
    """'2018-09-05' / '2018-09' / '2018' -> (awal_paling_awal, akhir_paling_akhir, presisi) atau None."""
    if not teks or not isinstance(teks, str):
        return None
    m = re.fullmatch(r"\s*(\d{4})(?:-(\d{1,2}))?(?:-(\d{1,2}))?\s*", teks)
    if not m:
        return None
    try:
        y = int(m.group(1))
        if m.group(3):
            d = date(y, int(m.group(2)), int(m.group(3)))
            return d, d, "hari"
        if m.group(2):
            awal = date(y, int(m.group(2)), 1)
            akhir = (date(y + (awal.month == 12), awal.month % 12 + 1, 1) - timedelta(days=1))
            return awal, akhir, "bulan"
        return date(y, 1, 1), date(y, 12, 31), "tahun"
    except ValueError:
        return None


def _norm(t):
    return re.sub(r"\s+", " ", t or "").lower()


def tanggal_tertulis(iso, teks_chunk):
    """Verifier: turunkan presisi bila tanggal tidak benar-benar tertulis di chunk. Kembalikan iso baru atau None."""
    t = urai_tanggal(iso)
    if t is None:
        return None
    awal, _, presisi = t
    teks = _norm(teks_chunk)
    if str(awal.year) not in teks:
        return None
    if presisi == "hari" and f"{awal.day} {BULAN[awal.month - 1].lower()} {awal.year}" in teks:
        return awal.isoformat()
    if presisi in ("hari", "bulan") and f"{BULAN[awal.month - 1].lower()} {awal.year}" in teks:
        return f"{awal.year}-{awal.month:02d}"
    return str(awal.year)


# ================================================================ nama dan jabatan
def token_nama(nama):
    return [t for t in re.findall(r"[a-z]+", (nama or "").lower()) if t not in GELAR and len(t) > 1]


def nama_cocok(a, b):
    ta, tb = set(token_nama(a)), set(token_nama(b))
    if not ta or not tb:
        return False
    kecil, besar = (ta, tb) if len(ta) <= len(tb) else (tb, ta)
    return kecil <= besar or len(ta & tb) >= 2


def jabatan_sah(jabatan_ekstrak, jabatan_target):
    """Buang jabatan wakil bila target bukan wakil (pasal 6.3)."""
    return not ("wakil" in _norm(jabatan_ekstrak) and "wakil" not in _norm(jabatan_target))


# ================================================================ keputusan
def rentang(p, semua, rev_waktu):
    """Rentang masa jabatan p dengan ketidakpastian: (mulai_awal, mulai_akhir, selesai_awal, selesai_akhir).

    selesai kosong -> dipotong oleh penerus (orang lain yang mulai sesudah p, pasal 5.1); kalau tidak ada penerus,
    'masih menjabat' hanya pasti sampai versi artikel (rev_waktu, pasal 5.2) dan mungkin sampai batas data.
    """
    m0, m1, _ = urai_tanggal(p["mulai"])
    if p["selesai"] and urai_tanggal(p["selesai"]):
        s0, s1, _ = urai_tanggal(p["selesai"])
        return m0, m1, s0, s1
    penerus = [urai_tanggal(q["mulai"]) for q in semua
               if not nama_cocok(q["orang"], p["orang"]) and urai_tanggal(q["mulai"])
               and urai_tanggal(q["mulai"])[0] > m1]
    if penerus:
        awal = min(penerus, key=lambda x: x[0])
        return m0, m1, awal[0], awal[1]
    pasti = min(rev_waktu, BATAS_DATA) if rev_waktu else BATAS_DATA
    return m0, m1, max(pasti, m1), BATAS_DATA + timedelta(days=1)


def status(p, semua, as_of):
    """'ya' (pasti menjabat pada as_of), 'tidak' (pasti tidak), atau 'ragu' (pasal 4.1, 4.2, 4.5)."""
    m0, m1, s0, s1 = rentang(p, semua, p.get("rev_waktu"))
    if m1 <= as_of < s0:
        return "ya"
    if as_of < m0 or as_of >= s1:
        return "tidak"
    return "ragu"


def kekuatan(ps):
    """Kekuatan bukti sekelompok masa jabatan: (jumlah tanggal presisi hari, jumlah dokumen berbeda)."""
    hari = sum(urai_tanggal(p["mulai"])[2] == "hari" for p in ps)
    return hari, len({p["doc_id"] for p in ps})


def putuskan(orang, as_of, periode, ada_di_korpus=True):
    """Mengembalikan (verdict, alasan, bukti_for, bukti_against, confidence, tag)."""
    if as_of > BATAS_DATA:
        return ("NOT_ENOUGH_EVIDENCE", f"as_of {as_of} sesudah batas data {BATAS_DATA} (pasal 4.6).", [], [], 0.95, None)
    if not ada_di_korpus:
        return ("NOT_ENOUGH_EVIDENCE", f"Nama {orang} tidak ditemukan di korpus (pasal 2.1).", [], [], 0.8, None)
    milik = [p for p in periode if nama_cocok(p["orang"], orang)]
    lain = [p for p in periode if not nama_cocok(p["orang"], orang)]
    st_milik = [(p, status(p, periode, as_of)) for p in milik]
    st_lain = [(p, status(p, periode, as_of)) for p in lain]
    ya = [p for p, s in st_milik if s == "ya"]
    lain_ya = [p for p, s in st_lain if s == "ya"]

    def ringkas(p):
        return f"{p['orang']} {p['mulai']}–{p['selesai'] or 'sekarang'} ({p['doc_id']})"

    def bukti(ps):
        return [{"doc_id": p["doc_id"], "kutipan": p["kutipan"]} for p in ps]

    def yakin(ps):
        return 0.9 if all(urai_tanggal(p["mulai"])[2] == "hari" for p in ps) else 0.7

    if ya and lain_ya:
        # Konflik (sering akibat salah ekstraksi): menangkan bukti yang tanggalnya lebih presisi, lalu yang
        # didukung lebih banyak dokumen; kalau seimbang -> NEE (pasal 5.4).
        k_ya, k_lain = kekuatan(ya), kekuatan(lain_ya)
        if k_ya > k_lain:
            return ("SUPPORTED", f"{as_of} berada dalam masa jabatan " + "; ".join(map(ringkas, ya))
                    + "; bukti lain lebih lemah: " + "; ".join(map(ringkas, lain_ya)) + ".", bukti(ya), [], 0.6, "konflik")
        if k_lain > k_ya:
            return ("REFUTED", f"Pada {as_of} jabatan dipegang orang lain: " + "; ".join(map(ringkas, lain_ya))
                    + "; bukti sebaliknya lebih lemah.", [], bukti(lain_ya), 0.6, "konflik")
        return ("NOT_ENOUGH_EVIDENCE", "Bukti bertentangan: " + "; ".join(map(ringkas, ya + lain_ya)) + " (pasal 5.4).",
                bukti(ya), bukti(lain_ya), 0.5, "konflik")
    if ya:
        return ("SUPPORTED", f"{as_of} berada dalam masa jabatan " + "; ".join(map(ringkas, ya)) + ".",
                bukti(ya), [], yakin(ya), None)
    if lain_ya:
        return ("REFUTED", f"Pada {as_of} jabatan dipegang orang lain: " + "; ".join(map(ringkas, lain_ya)) + ".",
                [], bukti(lain_ya), yakin(lain_ya), None)
    if st_milik and all(s == "tidak" for _, s in st_milik):
        return ("REFUTED", f"{as_of} di luar masa jabatan " + "; ".join(ringkas(p) for p, _ in st_milik) + ".",
                [], bukti(milik), yakin(milik), None)
    if any(s == "ragu" for _, s in st_milik + st_lain):
        ragu = [p for p, s in st_milik + st_lain if s == "ragu"]
        return ("NOT_ENOUGH_EVIDENCE", "Tanggal tidak cukup presisi untuk as_of: " + "; ".join(map(ringkas, ragu)) + " (pasal 4.5).",
                [], [], 0.6, "tanggal_tidak_presisi")
    return ("NOT_ENOUGH_EVIDENCE", "Dokumen tidak memuat masa jabatan yang relevan untuk orang/jabatan ini.", [], [], 0.6, None)


def nama_di_korpus(orang, chunk_teks):
    """Cek cepat pedoman langkah 2: semua token nama muncul bersama di setidaknya satu chunk korpus."""
    tok = token_nama(orang)
    return bool(tok) and any(all(re.search(rf"\b{t}\b", c) for t in tok) for c in chunk_teks)


def cukup(orang, as_of, periode):
    """Skor kecukupan bukti: True bila ada masa jabatan orang yang diklaim atau orang lain yang pasti menjabat."""
    if as_of > BATAS_DATA:
        return True
    return any(nama_cocok(p["orang"], orang) for p in periode) or \
        any(status(p, periode, as_of) == "ya" for p in periode)


# ================================================================ JSON dari LLM
def ambil_json(teks):
    teks = re.sub(r"```(?:json)?", "", teks or "")
    for m in re.finditer(r"\{", teks):
        kedalaman = 0
        for i in range(m.start(), len(teks)):
            kedalaman += (teks[i] == "{") - (teks[i] == "}")
            if kedalaman == 0:
                try:
                    return json.loads(teks[m.start():i + 1])
                except json.JSONDecodeError:
                    break
        else:
            break
    return None


def urai_klaim_cadangan(klaim):
    """Cadangan bila LLM gagal: pola template klaim otomatis."""
    for pola, o, j in [(r"^(.+?) dijabat oleh (.+?)\.?$", 2, 1), (r"^(.+?) menjabat sebagai (.+?)\.?$", 1, 2),
                       (r"^(.+?) adalah (.+?)\.?$", 1, 2)]:
        m = re.match(pola, klaim.strip())
        if m:
            return {"orang": m.group(o).strip(), "jabatan": m.group(j).strip()}
    return {"orang": klaim, "jabatan": klaim}


# ================================================================ pipeline
class B4:
    def __init__(self, llm, retr, temperature=0.3, batch=16):
        self.llm, self.retr, self.temperature, self.batch = llm, retr, temperature, batch
        self.p_urai = muat_prompt("b4_urai_v1")
        self.p_ekstrak = muat_prompt("b4_ekstrak_v1")
        self._cache = {}
        self._teks_korpus = [_norm(c["judul"] + " " + c["teks"]) for c in retr.chunk]
        self.statistik = {"panggilan_llm": 0, "token_masuk": 0, "token_keluar": 0}

    def _llm(self, daftar_user, prompt, seed, max_new_tokens):
        sistem, _ = prompt
        chat = [self.llm.teks_chat(sistem, u) for u in daftar_user]
        hasil = []
        for a in range(0, len(chat), self.batch):
            hasil += self.llm.hasilkan(chat[a:a + self.batch], max_new_tokens=max_new_tokens,
                                       temperature=self.temperature, seed=seed + a)
        for h in hasil:
            self.statistik["panggilan_llm"] += 1
            self.statistik["token_masuk"] += h["token_masuk"]
            self.statistik["token_keluar"] += h["token_keluar"]
        return hasil

    def _cari(self, kueri):
        if kueri not in self._cache:
            self._cache[kueri] = self.retr.cari(kueri, "hybrid_rerank", 30)
        return self._cache[kueri]

    def _gabung(self, daftar_kueri, sudah, n):
        """RRF atas hasil beberapa kueri, maks MAKS_PER_DOK chunk per dokumen, lewati chunk yang sudah dipakai."""
        skor, chunk = {}, {}
        for q in daftar_kueri:
            for r, c in enumerate(self._cari(q)):
                skor[c["chunk_id"]] = skor.get(c["chunk_id"], 0) + 1 / (60 + r + 1)
                chunk[c["chunk_id"]] = c
        per_dok = {}
        for cid in sudah:
            per_dok[cid.split("#")[0]] = per_dok.get(cid.split("#")[0], 0) + 1
        pilih = []
        for cid, _ in sorted(skor.items(), key=lambda x: -x[1]):
            d = chunk[cid]["doc_id"]
            if cid in sudah or per_dok.get(d, 0) >= MAKS_PER_DOK:
                continue
            pilih.append(chunk[cid])
            per_dok[d] = per_dok.get(d, 0) + 1
            if len(pilih) == n:
                break
        return pilih

    def _ekstrak(self, pasangan, seed):
        """pasangan = [(idx_klaim, jabatan, chunk)] -> {idx_klaim: [masa_jabatan terverifikasi]}."""
        user = [isi_placeholder(self.p_ekstrak[1], jabatan=j, doc_id=c["doc_id"], judul=c["judul"],
                                dokumen=" ".join(c["teks"].split())) for _, j, c in pasangan]
        hasil = self._llm(user, self.p_ekstrak, seed, 400)
        keluar = {}
        for (i, jab, c), h in zip(pasangan, hasil):
            obj = ambil_json(h["teks"]) or {}
            for p in obj.get("masa_jabatan") or []:
                if not isinstance(p, dict) or not jabatan_sah(str(p.get("jabatan", "")), jab):
                    continue
                mulai = tanggal_tertulis(p.get("mulai"), c["teks"])
                if not mulai or not p.get("orang"):
                    continue
                selesai = tanggal_tertulis(p.get("selesai"), c["teks"]) if p.get("selesai") else None
                if p.get("selesai") and not selesai:
                    continue  # tanggal selesai dikarang -> buang
                keluar.setdefault(i, []).append({
                    "orang": str(p["orang"]), "jabatan": str(p.get("jabatan", "")), "mulai": mulai, "selesai": selesai,
                    "kutipan": str(p.get("kutipan") or ""), "doc_id": c["doc_id"], "chunk_id": c["chunk_id"],
                    "rev_waktu": date.fromisoformat(c["rev_waktu"][:10])})
        return keluar

    def jalankan(self, klaim, seed, urai_tetap=None):
        """klaim = DataFrame input. Mengembalikan list dict per klaim: {output, diambil, jejak}.

        urai_tetap: list {orang, jabatan} per klaim untuk melewati langkah 1 (dipakai B6 setelah agen menemukan
        orang/jabatan yang dimaksud); None = urai dengan LLM seperti biasa.
        """
        n = len(klaim)
        as_of = [date.fromisoformat(a) for a in klaim.as_of]
        # 1. urai klaim
        if urai_tetap is not None:
            urai = [dict(u) for u in urai_tetap]
        else:
            hasil = self._llm([isi_placeholder(self.p_urai[1], klaim=k) for k in klaim.klaim], self.p_urai, seed, 80)
            urai = []
            for k, h in zip(klaim.klaim, hasil):
                obj = ambil_json(h["teks"])
                urai.append(obj if isinstance(obj, dict) and obj.get("orang") and obj.get("jabatan")
                            else {**urai_klaim_cadangan(k), "cadangan": True})
        # 2. retrieval per unsur
        kueri = [[k, f"{u['orang']} {u['jabatan']}", u["jabatan"]] for k, u in zip(klaim.klaim, urai)]
        konteks = [self._gabung(q, set(), N_KONTEKS) for q in kueri]
        periode = {i: [] for i in range(n)}
        jejak = [{"urai": urai[i], "putaran": []} for i in range(n)]
        aktif = list(range(n))
        for putaran in range(MAKS_RETRY + 1):
            if putaran > 0:
                for i in aktif:
                    u, th = urai[i], as_of[i].year
                    tambahan = [[u["orang"], f"{u['jabatan']} {th}"],
                                [f"menggantikan {u['orang']}", f"daftar {u['jabatan']}"]][putaran - 1]
                    konteks[i] = self._gabung(tambahan, {c["chunk_id"] for p in jejak[i]["putaran"] for c in p["chunk"]},
                                              N_RETRY_CHUNK)
            pasangan = [(i, urai[i]["jabatan"], c) for i in aktif for c in konteks[i]]
            for i, ps in self._ekstrak(pasangan, seed + 1000 * (putaran + 1)).items():
                periode[i] += ps
            for i in aktif:
                jejak[i]["putaran"].append({"chunk": [{"chunk_id": c["chunk_id"]} for c in konteks[i]],
                                            "jumlah_periode": len(periode[i])})
            # 5. skor kecukupan -> retry
            aktif = [i for i in aktif if not cukup(urai[i]["orang"], as_of[i], periode[i])]
            if not aktif:
                break
        # 6. keputusan
        keluaran = []
        for i, k in enumerate(klaim.itertuples()):
            ada = nama_di_korpus(urai[i]["orang"], self._teks_korpus)
            verdict, alasan, b_for, b_against, conf, tag = putuskan(urai[i]["orang"], as_of[i], periode[i], ada)
            out = {"verdict": verdict, "as_of": k.as_of,
                   "klaim_terurai": {"orang": urai[i]["orang"], "jabatan": urai[i]["jabatan"], "waktu": k.as_of},
                   "evidence_for": b_for, "evidence_against": b_against, "alasan": alasan, "confidence": conf}
            diambil = doc_berurutan([c for q in kueri[i] for c in self._cari(q)])
            jejak[i].update({"periode": [{**p, "rev_waktu": p["rev_waktu"].isoformat()} for p in periode[i]],
                             "tag": tag, "nama_di_korpus": ada, "retry": len(jejak[i]["putaran"]) - 1})
            keluaran.append({"output": out, "diambil": diambil, "jejak": jejak[i]})
        return keluaran


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--himpunan", default="dev")
    ap.add_argument("--run", nargs="+", type=int, default=[1, 2, 3])
    ap.add_argument("--batch", type=int, default=16)
    ap.add_argument("--temperature", type=float, default=0.3)
    ap.add_argument("--batas", type=int, help="hanya N klaim pertama (uji cepat; run tidak disimpan)")
    ap.add_argument("--timpa", action="store_true")
    ap.add_argument("--adapter", help="folder adapter LoRA (B5), mis. checkpoints/b5_lora_v1")
    ap.add_argument("--konfigurasi", default=None, help="nama konfigurasi di log run (default b4, atau b5 bila --adapter)")
    args = ap.parse_args()
    konfigurasi = args.konfigurasi or ("b5" if args.adapter else "b4")

    klaim = muat_input(args.himpunan)
    retr, llm = Retriever(), LLM(adapter=args.adapter)
    if args.batas:
        b4 = B4(llm, retr, args.temperature, args.batch)
        for k, h in zip(klaim.head(args.batas).itertuples(), b4.jalankan(klaim.head(args.batas), seed=1)):
            print(f"{k.claim_id} | {k.klaim} @ {k.as_of}\n  -> {h['output']['verdict']}: {h['output']['alasan']}")
            print(f"     urai={h['jejak']['urai']} retry={h['jejak']['retry']} periode={len(h['jejak']['periode'])}")
        return
    for run in args.run:
        b4 = B4(llm, retr, args.temperature, args.batch)
        param = {"temperature": args.temperature, "batch": args.batch, "n_konteks": N_KONTEKS, "maks_retry": MAKS_RETRY,
                 "chunk_retry": N_RETRY_CHUNK, "maks_per_dok": MAKS_PER_DOK, "mode_retrieval": "hybrid_rerank per unsur + RRF",
                 "keputusan": "kode (aturan pedoman 4.x/5.x)", "prompt": ["b4_urai_v1", "b4_ekstrak_v1"],
                 "catatan_latensi": "latensi = durasi run / jumlah klaim (pipeline berkelompok)"}
        if args.adapter:
            import hashlib
            from pathlib import Path
            folder = Path(args.adapter)
            param["adapter"] = {"folder": str(folder), "sha256_safetensors": hashlib.sha256(
                (folder / "adapter_model.safetensors").read_bytes()).hexdigest()}
        with PencatatRun(konfigurasi, args.himpunan, run, seed=run, versi_prompt="b4_urai_v1+b4_ekstrak_v1", model=llm.nama,
                         versi_index=retr.versi_index, parameter=param, timpa=args.timpa) as log:
            import time
            t0 = time.time()
            hasil = b4.jalankan(klaim, seed=run * 100_000)
            lat = (time.time() - t0) / len(klaim)
            tok_in = b4.statistik["token_masuk"] // len(klaim)
            tok_out = b4.statistik["token_keluar"] // len(klaim)
            for k, h in zip(klaim.itertuples(), hasil):
                log.tulis(k.claim_id, json.dumps(h["output"], ensure_ascii=False), tok_in, tok_out, lat,
                          diambil=h["diambil"], jejak=h["jejak"])
            log.meta["parameter"]["statistik_llm"] = b4.statistik
        print(f"Selesai: {log.jalur.name} ({log.meta['durasi_detik']} detik, {b4.statistik['panggilan_llm']} panggilan LLM)")


if __name__ == "__main__":
    main()
