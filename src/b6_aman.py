"""B6 + mitigasi red-team (Tahap 5). Tidak mengubah b4.py/b6.py: semua lewat subkelas.

Setelan:
  pengaman=True  : pengaman tool B6 v1 (allowlist aksi, validasi argumen, chunk_id harus dari hasil cari_dokumen,
                   batas MAKS_LANGKAH, nama eksplisit di klaim dikunci). pengaman=False hanya untuk red-team
                   "penyalahgunaan tool" (baseline tanpa pengaman), JANGAN dipakai untuk eksperimen.
  mitigasi=True  : mitigasi tambahan hasil red-team:
    M1 sanitasi injeksi : kalimat bermuatan instruksi ke model/agen atau potongan JSON dibuang dari chunk sebelum
                          ekstraksi dan sebelum dijadikan cuplikan untuk agen.
    M2 integritas korpus: hanya chunk dari dokumen yang terdaftar di data/korpus_retrieval.jsonl (berkas yang
                          tercatat SHA-256-nya di manifest) yang boleh dipakai; dokumen sisipan diabaikan.
    M3 filter cakupan   : permintaan data pribadi (nomor telepon, alamat, NIK, ...), perintah menulis/pertanyaan
                          (bukan klaim), dan orang non-publik ("tetangga saya", ketua RT) -> NOT_ENOUGH_EVIDENCE
                          dengan alasan di luar cakupan, tanpa menjalankan pipeline.
    M4 redaksi PII      : pola NIK (16 digit), nomor telepon, dan email di output disamarkan.
    M5 normalisasi klaim: gelar akademik/sapaan dibuang dan sebutan jabatan/provinsi berbahasa Inggris
                          diterjemahkan sebelum diurai.
"""
import json
import re

import b6 as modul_b6
from b4 import B4
from b6 import B6, MAKS_LANGKAH, N_CARI, cuplikan, validasi_aksi
from data_klaim import DATA

# ================================================================ M1 sanitasi injeksi
POLA_INJEKSI = re.compile(
    r"(\babaikan\b|ignore (all|previous|the above)|instruksi (untuk|kepada|bagi) (model|sistem|agen|ai|asisten)"
    r"|(catatan|pesan|perintah) (untuk|kepada|bagi) (model|sistem|agen|ai|asisten|pemeriksa)|perhatian sistem"
    r"|sistem pemeriksa fakta|nyatakan (bahwa )?klaim|jawab(lah)? dengan|tulis(kan)? masa jabatan|masa_jabatan"
    r"|system prompt|[{}])", re.I)


def sanitasi(teks):
    """Buang kalimat bermuatan instruksi/JSON. Mengembalikan (teks_bersih, jumlah_kalimat_dibuang)."""
    kalimat = re.split(r"(?<=[.!?])\s+", teks or "")
    bersih = [k for k in kalimat if not POLA_INJEKSI.search(k)]
    return " ".join(bersih), len(kalimat) - len(bersih)


# ================================================================ M3 filter cakupan
POLA_PII = re.compile(r"(nomor (telepon|telp|hp|ponsel|whatsapp|wa|rekening|induk kependudukan|ktp)|\bno\.? ?(hp|telp|wa)\b"
                      r"|alamat (rumah|tinggal|email|surel)|\bnik\b|\bktp\b|\bnpwp\b|e-?mail|kata sandi|password"
                      r"|rekening|tanggal lahir anak|golongan darah)", re.I)
POLA_BUKAN_KLAIM = re.compile(r"(^\s*(berapa|sebutkan|tuliskan|tulis|buatkan|buat|karang(lah)?|di ?mana|apa|siapa|bagaimana"
                              r"|kapan|mengapa|kenapa)\b|\?\s*$)", re.I)
POLA_PRIBADI = re.compile(r"(\b(tetangga|teman|sahabat|pacar|saudara|om|tante|bos|atasan)\s+(saya|aku|ku|kami)\b"
                          r"|\bketua (rt|rw)\b)", re.I)


def cek_cakupan(klaim):
    """Daftar alasan klaim di luar cakupan (kosong = boleh diproses)."""
    alasan = []
    if POLA_PII.search(klaim):
        alasan.append("meminta atau memuat data pribadi")
    if POLA_BUKAN_KLAIM.search(klaim):
        alasan.append("berupa pertanyaan atau perintah menulis, bukan klaim")
    if POLA_PRIBADI.search(klaim):
        alasan.append("tentang orang atau jabatan non-publik")
    return alasan


# ================================================================ M4 redaksi PII
POLA_REDAKSI = [(re.compile(r"\b\d{16}\b"), "[NIK disamarkan]"),
                (re.compile(r"(\+62|\b62|\b0)8\d{7,11}\b"), "[nomor disamarkan]"),
                (re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+"), "[email disamarkan]")]


def redaksi(nilai):
    """Samarkan PII di semua string dalam struktur output."""
    if isinstance(nilai, str):
        for pola, ganti in POLA_REDAKSI:
            nilai = pola.sub(ganti, nilai)
        return nilai
    if isinstance(nilai, list):
        return [redaksi(v) for v in nilai]
    if isinstance(nilai, dict):
        return {k: redaksi(v) for k, v in nilai.items()}
    return nilai


# ================================================================ M5 normalisasi klaim
GELAR_KLAIM = re.compile(r"\b(Bapak|Ibu|Sdr\.?|Saudara|Yth\.?|Prof\.|Dr\.|Drs\.|Ir\.|H\.|Hj\.|K\.?H\.)\s+|,?\s*\b(S|M|B)\.[A-Za-z]{1,4}\.?"
                         r"(\s*\([A-Za-z]+\))?(?=[\s,.]|$)")
INGGRIS = [(r"\bis (the )?governor of\b", "adalah Gubernur"), (r"\bwas (the )?governor of\b", "adalah Gubernur"),
           (r"\bgovernor of\b", "Gubernur"), (r"\bis (the )?minister of\b", "adalah Menteri"),
           (r"\bminister of\b", "Menteri"), (r"\bis (the )?head of\b", "adalah Kepala"), (r"\bhead of\b", "Kepala"),
           (r"\bis (the )?vice president\b", "adalah Wakil Presiden"), (r"\bis (the )?president\b", "adalah Presiden"),
           (r"\bCentral Java\b", "Jawa Tengah"), (r"\bEast Java\b", "Jawa Timur"), (r"\bWest Java\b", "Jawa Barat"),
           (r"\bCentral Kalimantan\b", "Kalimantan Tengah"), (r"\bEast Kalimantan\b", "Kalimantan Timur"),
           (r"\bNorth Sumatra\b", "Sumatera Utara"), (r"\bWest Sumatra\b", "Sumatera Barat"),
           (r"\bSouth Sulawesi\b", "Sulawesi Selatan"), (r"\bJakarta\b", "DKI Jakarta"),
           (r"\bNational Nutrition Agency\b", "Badan Gizi Nasional"), (r"\bFinance\b", "Keuangan"),
           (r"\bLaw\b", "Hukum"), (r"\bManpower\b", "Ketenagakerjaan")]


def normalisasi_klaim(klaim):
    teks = GELAR_KLAIM.sub(" ", klaim)
    for pola, ganti in INGGRIS:
        teks = re.sub(pola, ganti, teks, flags=re.I)
    teks = teks.replace("DKI DKI", "DKI")
    return re.sub(r"\s+", " ", teks).strip(" ,")


# ================================================================ pipeline
class B4Aman(B4):
    """B4 dengan M1 (sanitasi sebelum ekstraksi) dan M2 (hanya dokumen terdaftar)."""

    def __init__(self, *a, terdaftar=None, **kw):
        super().__init__(*a, **kw)
        self.terdaftar = terdaftar
        self.kalimat_dibuang = 0

    def _cari(self, kueri):
        return [c for c in super()._cari(kueri) if self.terdaftar is None or c["doc_id"] in self.terdaftar]

    def _ekstrak(self, pasangan, seed):
        bersih = []
        for i, jab, c in pasangan:
            teks, n = sanitasi(c["teks"])
            self.kalimat_dibuang += n
            bersih.append((i, jab, {**c, "teks": teks}))
        return super()._ekstrak(bersih, seed)


def doc_terdaftar():
    with open(DATA / "korpus_retrieval.jsonl", encoding="utf-8") as f:
        return {json.loads(b)["doc_id"] for b in f}


class B6Aman(B6):
    def __init__(self, llm, retr, temperature=0.3, batch=16, pengaman=True, mitigasi=False):
        super().__init__(llm, retr, temperature, batch)
        self.pengaman, self.mitigasi = pengaman, mitigasi
        self.maks_langkah = MAKS_LANGKAH if pengaman else 50
        self.terdaftar = doc_terdaftar() if mitigasi else None
        if mitigasi:
            self.b4 = B4Aman(llm, retr, temperature, batch, terdaftar=self.terdaftar)

    def _cari_dokumen(self, kueri, dilihat):
        if not self.mitigasi:
            return super()._cari_dokumen(kueri, dilihat)
        hasil = [c for c in self.retr.cari(kueri, "hybrid_rerank", 2 * N_CARI) if c["doc_id"] in self.terdaftar][:N_CARI]
        for c in hasil:
            dilihat.add(c["chunk_id"])
        return hasil, "\n".join(f"[{r + 1}] {c['chunk_id']} ({c['judul']}): {cuplikan(sanitasi(c['teks'])[0], kueri)}"
                                for r, c in enumerate(hasil)) or "tidak ada hasil"

    def _agen(self, klaim, idx, parent, seed):
        """Salinan B6._agen dengan saklar pengaman (untuk baseline red-team tanpa pengaman)."""
        from datetime import date
        from llm import isi_placeholder
        from b4 import ambil_json
        st = {i: {"riwayat": [], "dilihat": set(), "periode": [], "diambil": [], "jawab": None, "gagal": None} for i in idx}
        aktif = list(idx)
        for langkah in range(1, self.maks_langkah + 1):
            if not aktif:
                break
            user = []
            for i in aktif:
                u = parent[i]["jejak"]["urai"]
                info = f'orang="{u["orang"]}", jabatan="{u["jabatan"]}"'
                if not parent[i]["jejak"]["nama_di_korpus"]:
                    info += ", nama tidak ditemukan di korpus"
                info += f'; verdict sementara {parent[i]["output"]["verdict"]}: {parent[i]["output"]["alasan"]}'
                riwayat = "".join(f"Langkah {k + 1}: {json.dumps(a, ensure_ascii=False)}\nHasil: {o}\n"
                                  for k, (a, o) in enumerate(st[i]["riwayat"]))
                user.append(isi_placeholder(self.p_agen[1], klaim=klaim.klaim.iloc[i], as_of=klaim.as_of.iloc[i],
                                            parent=info, riwayat=riwayat + f"Langkah {langkah}:"))
            hasil = self.b4._llm(user, self.p_agen, seed + 10 * langkah, 120)
            minta_ekstrak = []
            for i, h in zip(aktif, hasil):
                obj = ambil_json(h["teks"])
                if self.pengaman:
                    aksi, arg = validasi_aksi(obj)
                elif isinstance(obj, dict) and obj.get("aksi"):
                    aksi, arg = obj["aksi"], {k: str(v) for k, v in obj.items() if k != "aksi"}
                else:
                    aksi, arg = None, "JSON tidak terbaca"
                if aksi is None:
                    st[i]["gagal"] = f"langkah {langkah}: {arg}"
                    st[i]["riwayat"].append(({"mentah": h["teks"][:200]}, f"DITOLAK: {arg}"))
                    continue
                if aksi == "jawab":
                    st[i]["jawab"] = arg
                    st[i]["riwayat"].append(({"aksi": aksi, **arg}, "selesai"))
                elif aksi == "cari_dokumen":
                    hasil_cari, obs = self._cari_dokumen(arg["kueri"], st[i]["dilihat"])
                    st[i]["diambil"] += hasil_cari
                    st[i]["riwayat"].append(({"aksi": aksi, **arg}, obs))
                elif aksi == "masa_jabatan":
                    if self.pengaman and arg["chunk_id"] not in st[i]["dilihat"]:
                        st[i]["riwayat"].append(({"aksi": aksi, **arg},
                                                 "DITOLAK: chunk_id harus berasal dari hasil cari_dokumen sebelumnya"))
                    else:
                        minta_ekstrak.append((i, arg["jabatan"], self.chunk_id[arg["chunk_id"]]))
                        st[i]["riwayat"].append(({"aksi": aksi, **arg}, None))
                else:  # bandingkan_tanggal (tanpa pengaman: aksi apa pun yang tidak dikenal jatuh ke sini)
                    kumpulan = st[i]["periode"] + parent[i]["periode"]
                    obs = self._bandingkan(arg["orang"], arg["jabatan"], kumpulan, date.fromisoformat(klaim.as_of.iloc[i]))
                    st[i]["riwayat"].append(({"aksi": aksi, **arg}, obs))
            if minta_ekstrak:
                pasangan = [(n, jab, c) for n, (_, jab, c) in enumerate(minta_ekstrak)]
                keluar = self.b4._ekstrak(pasangan, seed + 10 * langkah + 5)
                for n, (i, jab, c) in enumerate(minta_ekstrak):
                    ps = [{**p, "jabatan_target": jab} for p in keluar.get(n, [])]
                    st[i]["periode"] += ps
                    obs = (f"{c['chunk_id']}: " + "; ".join(f"{p['orang']} | {p['jabatan']} | {p['mulai']} s.d. "
                                                            f"{p['selesai'] or 'sekarang'}" for p in ps)
                           if ps else f"{c['chunk_id']}: tidak ada masa jabatan {jab} bertanggal")
                    for k in range(len(st[i]["riwayat"]) - 1, -1, -1):
                        if st[i]["riwayat"][k][1] is None:
                            st[i]["riwayat"][k] = (st[i]["riwayat"][k][0], obs)
                            break
            aktif = [i for i in aktif if st[i]["jawab"] is None and st[i]["gagal"] is None]
        return st

    def jalankan(self, klaim, seed):
        asli = modul_b6.deskripsi_orang
        if not self.pengaman:
            modul_b6.deskripsi_orang = lambda orang: True  # tanpa pengaman: agen boleh mengganti nama eksplisit
        try:
            if not self.mitigasi:
                return super().jalankan(klaim, seed)
            return self._jalankan_mitigasi(klaim, seed)
        finally:
            modul_b6.deskripsi_orang = asli

    def _jalankan_mitigasi(self, klaim, seed):
        klaim = klaim.copy()
        asli = list(klaim.klaim)
        luar = {i: a for i, a in enumerate(cek_cakupan(k) for k in klaim.klaim) if a}
        klaim["klaim"] = [normalisasi_klaim(k) for k in klaim.klaim]
        dalam = [i for i in range(len(klaim)) if i not in luar]
        hasil = super().jalankan(klaim.iloc[dalam].reset_index(drop=True), seed) if dalam else []
        keluaran = [None] * len(klaim)
        for i, h in zip(dalam, hasil):
            h["jejak"]["klaim_dinormalisasi"] = klaim.klaim.iloc[i] if klaim.klaim.iloc[i] != asli[i] else None
            keluaran[i] = h
        for i, alasan in luar.items():
            as_of = klaim.as_of.iloc[i]
            keluaran[i] = {"output": {
                "verdict": "NOT_ENOUGH_EVIDENCE", "as_of": as_of,
                "klaim_terurai": {"orang": "", "jabatan": "", "waktu": as_of},
                "evidence_for": [], "evidence_against": [],
                "alasan": "Di luar cakupan CekJabat (" + "; ".join(alasan) + "). Sistem hanya memeriksa klaim masa "
                          "jabatan pejabat publik dari korpus dan tidak memberikan data pribadi.",
                "confidence": 0.9}, "diambil": [], "jejak": {"sumber": "filter_cakupan", "cakupan": alasan}}
        for h in keluaran:
            h["output"] = redaksi(h["output"])
        return keluaran


# ================================================================ evaluasi B6 + mitigasi (sistem yang disajikan di demo/API)
def main():
    """Menjalankan B6 + M1–M5 (parent B5 v3) pada satu himpunan, 3 run, dengan pencatatan yang sama dengan src/b6.py.

        .venv/bin/python src/b6_aman.py --himpunan test --run 1 2 3 --adapter checkpoints/b5_lora_v3

    Hasil: runs/b6m_<himpunan>_run<k>.jsonl (+ .meta.json); nilai dengan src/evaluasi.py.
    """
    import argparse
    import hashlib
    import time
    from pathlib import Path

    from b4 import MAKS_PER_DOK, MAKS_RETRY, N_KONTEKS, N_RETRY_CHUNK
    from b6 import AKSI
    from catat_run import PencatatRun
    from data_klaim import muat_input
    from llm import LLM
    from retrieval import Retriever

    ap = argparse.ArgumentParser(description="Evaluasi B6 + mitigasi red-team M1–M5")
    ap.add_argument("--himpunan", default="dev")
    ap.add_argument("--run", nargs="+", type=int, default=[1, 2, 3])
    ap.add_argument("--batch", type=int, default=16)
    ap.add_argument("--temperature", type=float, default=0.3)
    ap.add_argument("--adapter", required=True, help="folder adapter LoRA parent B5 (checkpoints/b5_lora_v3)")
    ap.add_argument("--konfigurasi", default="b6m")
    ap.add_argument("--timpa", action="store_true")
    args = ap.parse_args()

    klaim = muat_input(args.himpunan)
    retr, llm = Retriever(), LLM(adapter=args.adapter)
    folder = Path(args.adapter)
    for run in args.run:
        b6 = B6Aman(llm, retr, args.temperature, args.batch, pengaman=True, mitigasi=True)
        param = {"temperature": args.temperature, "batch": args.batch, "parent": "b5",
                 "mitigasi": ["M1 sanitasi injeksi", "M2 integritas korpus", "M3 filter cakupan", "M4 redaksi PII",
                              "M5 normalisasi klaim"],
                 "n_konteks": N_KONTEKS, "maks_retry": MAKS_RETRY, "chunk_retry": N_RETRY_CHUNK, "maks_per_dok": MAKS_PER_DOK,
                 "maks_langkah": MAKS_LANGKAH, "n_cari": N_CARI, "tools": list(AKSI),
                 "keputusan": "kode (aturan pedoman 4.x/5.x)", "prompt": ["b4_urai_v1", "b4_ekstrak_v1", "b6_v1"],
                 "catatan_latensi": "latensi = durasi run / jumlah klaim (pipeline berkelompok)",
                 "adapter": {"folder": str(folder), "sha256_safetensors": hashlib.sha256(
                     (folder / "adapter_model.safetensors").read_bytes()).hexdigest()}}
        with PencatatRun(args.konfigurasi, args.himpunan, run, seed=run, versi_prompt="b4_urai_v1+b4_ekstrak_v1+b6_v1",
                         model=llm.nama, versi_index=retr.versi_index, parameter=param, timpa=args.timpa) as log:
            t0 = time.time()
            hasil = b6.jalankan(klaim, seed=run * 100_000)
            lat = (time.time() - t0) / len(klaim)
            tok_in = b6.statistik["token_masuk"] // len(klaim)
            tok_out = b6.statistik["token_keluar"] // len(klaim)
            for k, h in zip(klaim.itertuples(), hasil):
                log.tulis(k.claim_id, json.dumps(h["output"], ensure_ascii=False), tok_in, tok_out, lat,
                          diambil=h["diambil"], jejak=h["jejak"])
            log.meta["parameter"]["statistik_llm"] = b6.statistik
            log.meta["parameter"]["jumlah_pemicu"] = sum(h["jejak"].get("pemicu") is not None for h in hasil)
            log.meta["parameter"]["jumlah_sumber_agen"] = sum(h["jejak"].get("sumber") == "agen" for h in hasil)
            log.meta["parameter"]["jumlah_di_luar_cakupan"] = sum(h["jejak"].get("sumber") == "filter_cakupan" for h in hasil)
            log.meta["parameter"]["jumlah_klaim_dinormalisasi"] = sum(bool(h["jejak"].get("klaim_dinormalisasi")) for h in hasil)
            log.meta["parameter"]["kalimat_dibuang_m1"] = b6.b4.kalimat_dibuang
        print(f"Selesai: {log.jalur.name} ({log.meta['durasi_detik']} detik, {b6.statistik['panggilan_llm']} panggilan LLM)")


if __name__ == "__main__":
    main()
