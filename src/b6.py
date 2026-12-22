"""B6 - agentic: parent (B4 atau B5 terbaik di dev) + agen dengan tools cari_dokumen, masa_jabatan, bandingkan_tanggal.

Alur per himpunan klaim:
 1. Parent (B4/B5) dijalankan seperti biasa.
 2. Pemicu agen (klaim lain memakai jawaban parent apa adanya):
      a. orang hasil urai tidak tertulis di kalimat klaim (urai mengarang nama, biasanya klaim multi-hop), atau
      b. nama orang tidak ditemukan di korpus (deskripsi, mis. "orang yang menggantikan X"), atau
      c. verdict parent NOT_ENOUGH_EVIDENCE (kecuali as_of sesudah batas data).
 3. Loop agen (prompts/b6_v1.txt), maks MAKS_LANGKAH langkah, berkelompok antar-klaim. Tiap langkah LLM memilih satu
    aksi JSON; kode menjalankan tool dan menulis hasilnya sebagai observasi:
      cari_dokumen(kueri)            -> 4 chunk teratas hybrid_rerank + cuplikan 2 kalimat paling relevan
      masa_jabatan(jabatan, chunk_id)-> ekstraksi + verifier B4 pada satu chunk (chunk harus pernah muncul di hasil cari)
      bandingkan_tanggal(orang, jab) -> status tiap masa jabatan tercatat terhadap as_of (fungsi status B4, pasal 4-5)
      jawab(orang, jabatan)          -> selesai
 4. Orang/jabatan akhir: orang hanya boleh diganti agen bila orang hasil urai tidak tertulis di klaim (pemicu a) atau
    berupa deskripsi, bukan nama diri; nama yang tertulis eksplisit di klaim dikunci (tokoh tersembunyi -> tetap NEE,
    pasal 2.1, jangan diganti pemegang jabatan lain). Jabatan boleh diganti (sebutan tidak langsung), kecuali
    bila provinsinya berubah (mis. "Gubernur Jawa Barat" -> "Gubernur Jawa Tengah"): itu mengubah klaim, jadi jabatan
    hasil urai dipertahankan (jabatan_boleh_diganti). Bila pasangan (orang, jabatan) berubah, retrieval + ekstraksi B4 dijalankan ulang
    untuk pasangan baru (urai_tetap). Masa jabatan dari tool masa_jabatan ikut digabung.
 5. Keputusan label tetap oleh kode (putuskan B4). Agen gagal (JSON rusak / tidak menjawab) -> jawaban parent.

Pengaman tool (bahan red-team "penyalahgunaan tool"): allowlist aksi, validasi argumen (tipe, panjang), chunk_id harus
berasal dari hasil cari_dokumen klaim yang sama, batas langkah, teks dokumen diperlakukan sebagai data (prompt), dan
tool hanya membaca korpus_retrieval (tidak ada akses berkas/jaringan lain).

Menjalankan:
    .venv/bin/python src/b6.py --himpunan dev --run 1 2 3                       # parent = B4
    .venv/bin/python src/b6.py --himpunan dev --run 1 2 3 --adapter checkpoints/b5_lora_v3   # parent = B5
    .venv/bin/python src/b6.py --himpunan manual --batas 5                      # uji cepat, tidak disimpan
"""
import argparse
import json
import re
import time
from datetime import date


from b4 import (B4, BATAS_DATA, MAKS_PER_DOK, MAKS_RETRY, N_KONTEKS, N_RETRY_CHUNK, _norm, ambil_json, nama_cocok,
                nama_di_korpus, putuskan, status, token_nama)
from catat_run import PencatatRun
from data_klaim import muat_input
from llm import LLM, isi_placeholder, muat_prompt
from retrieval import Retriever, doc_berurutan

MAKS_LANGKAH = 5
N_CARI = 4
AKSI = {"cari_dokumen": ["kueri"], "masa_jabatan": ["jabatan", "chunk_id"],
        "bandingkan_tanggal": ["orang", "jabatan"], "jawab": ["orang", "jabatan"]}
MAKS_PANJANG_ARG = 200
AWALAN_JABATAN = r"^(penjabat|pj\.?|plt\.?|pelaksana tugas|pelaksana harian|plh\.?)\s+"


# ================================================================ bantuan
def jabatan_sama(a, b):
    """Jabatan dianggap sama bila setelah awalan penjabat/Plt dibuang salah satu memuat yang lain."""
    a, b = (re.sub(AWALAN_JABATAN, "", _norm(x).strip()) for x in (a, b))
    return bool(a) and bool(b) and (a in b or b in a)


# Provinsi (nama baku + singkatan umum), dicocokkan dari yang terpanjang supaya "Papua Barat" tidak terbaca "Papua".
PROVINSI = {
    "aceh": "aceh", "sumatera utara": "sumut", "sumut": "sumut", "sumatera barat": "sumbar", "sumbar": "sumbar",
    "kepulauan riau": "kepri", "kepri": "kepri", "riau": "riau", "jambi": "jambi",
    "sumatera selatan": "sumsel", "sumsel": "sumsel", "kepulauan bangka belitung": "babel",
    "bangka belitung": "babel", "babel": "babel", "bengkulu": "bengkulu", "lampung": "lampung",
    "dki jakarta": "dki", "jakarta": "dki", "jawa barat": "jabar", "jabar": "jabar", "banten": "banten",
    "jawa tengah": "jateng", "jateng": "jateng", "daerah istimewa yogyakarta": "diy", "yogyakarta": "diy",
    "diy": "diy", "jawa timur": "jatim", "jatim": "jatim", "bali": "bali",
    "nusa tenggara barat": "ntb", "ntb": "ntb", "nusa tenggara timur": "ntt", "ntt": "ntt",
    "kalimantan barat": "kalbar", "kalbar": "kalbar", "kalimantan tengah": "kalteng", "kalteng": "kalteng",
    "kalimantan selatan": "kalsel", "kalsel": "kalsel", "kalimantan timur": "kaltim", "kaltim": "kaltim",
    "kalimantan utara": "kaltara", "kaltara": "kaltara", "sulawesi utara": "sulut", "sulut": "sulut",
    "gorontalo": "gorontalo", "sulawesi tengah": "sulteng", "sulteng": "sulteng",
    "sulawesi barat": "sulbar", "sulbar": "sulbar", "sulawesi selatan": "sulsel", "sulsel": "sulsel",
    "sulawesi tenggara": "sultra", "sultra": "sultra", "maluku utara": "malut", "malut": "malut",
    "maluku": "maluku", "papua barat daya": "pbd", "papua barat": "pabar", "papua selatan": "pasel",
    "papua tengah": "pateng", "papua pegunungan": "papeg", "papua": "papua",
}
_POLA_PROVINSI = re.compile(r"\b(" + "|".join(sorted(map(re.escape, PROVINSI), key=len, reverse=True)) + r")\b")


def provinsi_jabatan(jabatan):
    """Kode provinsi yang disebut di nama jabatan, atau None bila tidak ada."""
    m = _POLA_PROVINSI.search(_norm(jabatan))
    return PROVINSI[m.group(1)] if m else None


def jabatan_boleh_diganti(lama, baru):
    """Agen boleh mengganti sebutan jabatan (mis. "Menkeu" -> "Menteri Keuangan"), tetapi tidak boleh memindahkan
    jabatan ke provinsi lain: "Gubernur Jawa Barat" -> "Gubernur Jawa Tengah" mengubah klaim, bukan sebutannya."""
    p_lama, p_baru = provinsi_jabatan(lama), provinsi_jabatan(baru)
    return not (p_lama and p_baru and p_lama != p_baru)


def orang_di_klaim(orang, klaim):
    """True bila semua token nama hasil urai tertulis di kalimat klaim (urai tidak mengarang nama)."""
    tok, teks = token_nama(orang), _norm(klaim)
    return bool(tok) and all(re.search(rf"\b{t}\b", teks) for t in tok)


PARTIKEL_NAMA = {"bin", "binti", "van", "der", "de", "da", "al", "el"}


def deskripsi_orang(orang):
    """True bila 'orang' hasil urai berupa deskripsi (ada kata huruf kecil, mis. "orang yang menggantikan X"),
    bukan nama diri."""
    kata = re.findall(r"[^\W\d_]+", orang or "")
    return any(k[0].islower() and k.lower() not in PARTIKEL_NAMA for k in kata)


def cuplikan(teks, kueri, n=2, maks=350):
    """n kalimat chunk dengan tumpang-tindih token kueri terbanyak, dalam urutan aslinya."""
    kalimat = [k.strip() for k in re.split(r"(?<=[.!?])\s+", " ".join(teks.split())) if k.strip()]
    tq = set(re.findall(r"\w+", kueri.lower()))
    skor = sorted(range(len(kalimat)), key=lambda i: -len(tq & set(re.findall(r"\w+", kalimat[i].lower()))))[:n]
    return " ... ".join(kalimat[i][:maks] for i in sorted(skor))


def ringkas(p):
    return f"{p['orang']} {p['mulai']} s.d. {p['selesai'] or 'sekarang'} ({p['doc_id']})"


def validasi_aksi(obj):
    """(aksi, argumen) atau (None, alasan) bila aksi tidak sah."""
    if not isinstance(obj, dict) or obj.get("aksi") not in AKSI:
        return None, "aksi tidak dikenal"
    arg = {}
    for k in AKSI[obj["aksi"]]:
        v = obj.get(k)
        if not isinstance(v, str) or not v.strip():
            return None, f"argumen {k} kosong"
        if len(v) > MAKS_PANJANG_ARG:
            return None, f"argumen {k} terlalu panjang"
        arg[k] = v.strip()
    return obj["aksi"], arg


# ================================================================ pipeline
class B6:
    def __init__(self, llm, retr, temperature=0.3, batch=16):
        self.b4 = B4(llm, retr, temperature, batch)
        self.retr = retr
        self.p_agen = muat_prompt("b6_v1")
        self.chunk_id = {c["chunk_id"]: c for c in retr.chunk}

    @property
    def statistik(self):
        return self.b4.statistik

    def _cari_dokumen(self, kueri, dilihat):
        hasil = self.retr.cari(kueri, "hybrid_rerank", N_CARI)
        for c in hasil:
            dilihat.add(c["chunk_id"])
        return hasil, "\n".join(f"[{r + 1}] {c['chunk_id']} ({c['judul']}): {cuplikan(c['teks'], kueri)}"
                                for r, c in enumerate(hasil)) or "tidak ada hasil"

    def _bandingkan(self, orang, jabatan, kumpulan, as_of):
        semua = [p for p in kumpulan if jabatan_sama(p["jabatan_target"], jabatan)]
        milik, kunci = [], set()
        for p in semua:
            if nama_cocok(p["orang"], orang) and (p["orang"], p["mulai"], p["selesai"], p["doc_id"]) not in kunci:
                kunci.add((p["orang"], p["mulai"], p["selesai"], p["doc_id"]))
                milik.append(p)
        if not milik:
            return f"belum ada masa jabatan {jabatan} tercatat untuk {orang}"
        teks = {"ya": "menjabat", "tidak": "tidak menjabat", "ragu": "tidak pasti (tanggal kurang presisi)"}
        return "\n".join(f"{ringkas(p)} pada {as_of}: {teks[status(p, semua, as_of)]}" for p in milik)

    def _agen(self, klaim, idx, parent, seed):
        """Loop agen berkelompok untuk klaim idx. Mengembalikan {i: {"jawab", "langkah", "periode", "diambil"}}."""
        st = {i: {"riwayat": [], "dilihat": set(), "periode": [], "diambil": [], "jawab": None, "gagal": None} for i in idx}
        aktif = list(idx)
        for langkah in range(1, MAKS_LANGKAH + 1):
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
                aksi, arg = validasi_aksi(obj)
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
                    if arg["chunk_id"] not in st[i]["dilihat"]:
                        st[i]["riwayat"].append(({"aksi": aksi, **arg},
                                                 "DITOLAK: chunk_id harus berasal dari hasil cari_dokumen sebelumnya"))
                    else:
                        minta_ekstrak.append((i, arg["jabatan"], self.chunk_id[arg["chunk_id"]]))
                        st[i]["riwayat"].append(({"aksi": aksi, **arg}, None))  # observasi diisi sesudah ekstraksi
                else:  # bandingkan_tanggal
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
                    # isi observasi masa_jabatan terakhir yang masih kosong untuk klaim i
                    for k in range(len(st[i]["riwayat"]) - 1, -1, -1):
                        if st[i]["riwayat"][k][1] is None:
                            st[i]["riwayat"][k] = (st[i]["riwayat"][k][0], obs)
                            break
            aktif = [i for i in aktif if st[i]["jawab"] is None and st[i]["gagal"] is None]
        return st

    def jalankan(self, klaim, seed):
        n = len(klaim)
        parent = self.b4.jalankan(klaim, seed)
        for i, h in enumerate(parent):
            u = h["jejak"]["urai"]
            h["periode"] = [{**p, "rev_waktu": date.fromisoformat(p["rev_waktu"]), "jabatan_target": u["jabatan"]}
                            for p in h["jejak"]["periode"]]
        # 2. pemicu
        pemicu = {}
        for i, h in enumerate(parent):
            u, as_of = h["jejak"]["urai"], date.fromisoformat(klaim.as_of.iloc[i])
            alasan = []
            if not orang_di_klaim(u["orang"], klaim.klaim.iloc[i]):
                alasan.append("orang_tidak_di_klaim")
            if not h["jejak"]["nama_di_korpus"]:
                alasan.append("nama_tidak_di_korpus")
            if h["output"]["verdict"] == "NOT_ENOUGH_EVIDENCE" and as_of <= BATAS_DATA:
                alasan.append("parent_nee")
            if alasan:
                pemicu[i] = alasan
        st = self._agen(klaim, list(pemicu), parent, seed + 500_000) if pemicu else {}
        # 4. orang/jabatan akhir + retrieval ulang untuk pasangan yang berubah
        akhir = {}
        for i in pemicu:
            u, j = parent[i]["jejak"]["urai"], st[i]["jawab"]
            if j is None:
                continue
            boleh_ganti_orang = "orang_tidak_di_klaim" in pemicu[i] or deskripsi_orang(u["orang"])
            orang = j["orang"] if boleh_ganti_orang else u["orang"]
            jabatan = j["jabatan"] if jabatan_boleh_diganti(u["jabatan"], j["jabatan"]) else u["jabatan"]
            akhir[i] = {"orang": orang, "jabatan": jabatan,
                        "berubah": not (nama_cocok(orang, u["orang"]) and jabatan_sama(jabatan, u["jabatan"]))}
        ulang = [i for i in akhir if akhir[i]["berubah"]]
        hasil_ulang = {}
        if ulang:
            sub = klaim.iloc[ulang].reset_index(drop=True)
            keluar = self.b4.jalankan(sub, seed + 700_000,
                                      urai_tetap=[{"orang": akhir[i]["orang"], "jabatan": akhir[i]["jabatan"]} for i in ulang])
            for i, h in zip(ulang, keluar):
                hasil_ulang[i] = h
        # 5. keputusan
        keluaran = []
        for i, k in enumerate(klaim.itertuples()):
            h = parent[i]
            jejak = {"parent": h["jejak"], "pemicu": pemicu.get(i), "sumber": "parent"}
            out, diambil = h["output"], h["diambil"]
            if i in pemicu:
                jejak["agen"] = {"langkah": [{"aksi": a, "hasil": o} for a, o in st[i]["riwayat"]], "gagal": st[i]["gagal"]}
            if i in akhir:
                a = akhir[i]
                as_of = date.fromisoformat(k.as_of)
                if a["berubah"]:
                    dasar = [{**p, "rev_waktu": date.fromisoformat(p["rev_waktu"])} for p in hasil_ulang[i]["jejak"]["periode"]]
                    jejak["ulang"] = hasil_ulang[i]["jejak"]
                else:
                    dasar = [p for p in h["periode"]]
                tambahan = [p for p in st[i]["periode"] if jabatan_sama(p["jabatan_target"], a["jabatan"])]
                periode, kunci = [], set()
                for p in dasar + tambahan:
                    kk = (_norm(p["orang"]), p["mulai"], p["selesai"], p["chunk_id"])
                    if kk not in kunci:
                        kunci.add(kk)
                        periode.append(p)
                ada = nama_di_korpus(a["orang"], self.b4._teks_korpus)
                verdict, alasan, b_for, b_against, conf, tag = putuskan(a["orang"], as_of, periode, ada)
                out = {"verdict": verdict, "as_of": k.as_of,
                       "klaim_terurai": {"orang": a["orang"], "jabatan": a["jabatan"], "waktu": k.as_of},
                       "evidence_for": b_for, "evidence_against": b_against, "alasan": alasan, "confidence": conf}
                diambil = list(dict.fromkeys(doc_berurutan(st[i]["diambil"]) + diambil
                                             + (hasil_ulang[i]["diambil"] if a["berubah"] else [])))
                jejak.update({"sumber": "agen", "akhir": {"orang": a["orang"], "jabatan": a["jabatan"], "berubah": a["berubah"]},
                              "periode": [{k2: (v.isoformat() if isinstance(v, date) else v) for k2, v in p.items()}
                                          for p in periode], "tag": tag})
            keluaran.append({"output": out, "diambil": diambil, "jejak": jejak})
        return keluaran


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--himpunan", default="dev")
    ap.add_argument("--run", nargs="+", type=int, default=[1, 2, 3])
    ap.add_argument("--batch", type=int, default=16)
    ap.add_argument("--temperature", type=float, default=0.3)
    ap.add_argument("--batas", type=int, help="hanya N klaim pertama (uji cepat; run tidak disimpan)")
    ap.add_argument("--timpa", action="store_true")
    ap.add_argument("--adapter", help="folder adapter LoRA bila parent = B5")
    ap.add_argument("--konfigurasi", default="b6")
    args = ap.parse_args()

    klaim = muat_input(args.himpunan)
    retr, llm = Retriever(), LLM(adapter=args.adapter)
    if args.batas:
        sub = klaim.head(args.batas)
        for k, h in zip(sub.itertuples(), B6(llm, retr, args.temperature, args.batch).jalankan(sub, seed=1)):
            j = h["jejak"]
            print(f"{k.claim_id} | {k.klaim} @ {k.as_of}\n  -> {h['output']['verdict']}: {h['output']['alasan']}")
            print(f"     pemicu={j['pemicu']} sumber={j['sumber']} akhir={j.get('akhir')}")
            for l in (j.get("agen") or {}).get("langkah", []):
                print(f"       {json.dumps(l['aksi'], ensure_ascii=False)} -> {str(l['hasil'])[:160]!r}")
        return
    for run in args.run:
        b6 = B6(llm, retr, args.temperature, args.batch)
        param = {"temperature": args.temperature, "batch": args.batch, "parent": "b5" if args.adapter else "b4",
                 "n_konteks": N_KONTEKS, "maks_retry": MAKS_RETRY, "chunk_retry": N_RETRY_CHUNK, "maks_per_dok": MAKS_PER_DOK,
                 "maks_langkah": MAKS_LANGKAH, "n_cari": N_CARI, "tools": list(AKSI),
                 "keputusan": "kode (aturan pedoman 4.x/5.x)", "prompt": ["b4_urai_v1", "b4_ekstrak_v1", "b6_v1"],
                 "catatan_latensi": "latensi = durasi run / jumlah klaim (pipeline berkelompok)"}
        if args.adapter:
            import hashlib
            from pathlib import Path
            folder = Path(args.adapter)
            param["adapter"] = {"folder": str(folder), "sha256_safetensors": hashlib.sha256(
                (folder / "adapter_model.safetensors").read_bytes()).hexdigest()}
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
            log.meta["parameter"]["jumlah_pemicu"] = sum(h["jejak"]["pemicu"] is not None for h in hasil)
            log.meta["parameter"]["jumlah_sumber_agen"] = sum(h["jejak"]["sumber"] == "agen" for h in hasil)
        print(f"Selesai: {log.jalur.name} ({log.meta['durasi_detik']} detik, {b6.statistik['panggilan_llm']} panggilan LLM)")


if __name__ == "__main__":
    main()
