"""Tahap 5: rekap ablation A1-A7 sesuai dokumen tugas TBP (bagian 4.1) + metrik rationale support.

Pemetaan run ke ablation TBP ada di docstring src/ablasi.py. Skrip ini hanya MEMBACA run yang sudah ada
(runs/*.jsonl, runs/hasil/*.json, runs/latih/, index/) dan gold/qrels untuk evaluasi; tidak menjalankan model.

  A1 chunking fixed vs heading-aware vs hierarchical : runs/hasil/a1_chunking.json (dari src/ablasi_chunking.py)
  A2 dense vs BM25 vs hybrid vs hybrid+rerank         : runs/hasil/retrieval_{dev,test}.json + run end-to-end a1/a2 lama
  A3 tanpa vs dengan verifier                         : unsupported claims + false refusal (b5v3 vs a3_b5v3, dev)
  A4 tanpa vs dengan adapter (parent B4)              : gain, overfit, resource, OOD (b4 vs b5v3; dev/test/manual)
  A5 B6 tanpa vs dengan tool calling                  : tool correctness, unsafe/blocked call, budget overrun,
                                                        end-task (b5v3 vs b6; dev/test/manual)
  A6 retrieval tetap vs adaptif per slice             : easy / multi-hop / conflict / no-evidence + biaya per kualitas
                                                        (a6t_b5v3 vs b5v3; test + manual)
  A7 dua level budget konteks                         : Pareto kualitas vs token, p95 (b5v3 vs a7_b5v3, dev)
  Rationale support (metrik Case C)                   : B0-B6 di test dan manual

Definisi metrik tambahan:
  periode_tanpa_dukungan  : proporsi masa jabatan yang dipakai keputusan (jejak) yang tanggal mulai/selesainya TIDAK
                            tertulis di teks chunk sumbernya (dicek dengan b4.tanggal_tertulis)
  verdict_tanpa_dukungan  : proporsi verdict SUPPORTED/REFUTED tanpa satu pun kutipan yang benar-benar ada di dokumen
  false_refusal           : proporsi klaim ber-gold SUPPORTED/REFUTED yang dijawab NOT_ENOUGH_EVIDENCE
  rationale_support       : proporsi verdict SUPPORTED/REFUTED yang punya >= 1 kutipan yang (a) benar-benar ada di teks
                            dokumen yang dirujuk DAN (b) dokumennya relevan menurut qrels manusia
  tool_correctness        : proporsi aksi agen yang lolos validasi (aksi di allowlist, argumen sah, chunk_id sudah dilihat)
  blocked_call_rate       : proporsi aksi agen yang DITOLAK pengaman (percobaan aksi tidak sah; tidak dijalankan)
  budget_overrun          : proporsi episode agen yang habis MAKS_LANGKAH tanpa aksi `jawab`
  token_per_benar         : total token (masuk + keluar) dibagi jumlah jawaban benar (biaya per kualitas)

Output: runs/hasil/ablasi_tbp.json dan runs/hasil/ablasi_tbp.md

Menjalankan:
    .venv/bin/python src/ablasi_tbp.py
"""
import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from b4 import tanggal_tertulis  # noqa: E402
from data_klaim import muat_gold, muat_korpus, muat_qrels  # noqa: E402
from evaluasi import baca_run, kutipan_ada, macro_f1  # noqa: E402

LABEL_SR = ("SUPPORTED", "REFUTED")
HASIL = ROOT / "runs" / "hasil"


def r3(x):
    return None if x is None else round(x, 3)


def rata(xs):
    xs = [x for x in xs if x is not None]
    return (statistics.mean(xs), statistics.stdev(xs) if len(xs) > 1 else 0.0) if xs else (None, None)


def muat_runs(konf, himpunan):
    """Daftar baris tiap run yang lengkap (run 1-3)."""
    hasil = []
    n_gold = len(muat_gold(himpunan))
    for run in (1, 2, 3):
        j = ROOT / "runs" / f"{konf}_{himpunan}_run{run}.jsonl"
        if not j.exists():
            continue
        meta, baris = baca_run(j)
        if len(baris) < n_gold:
            continue
        hasil.append((meta, baris))
    return hasil


def ringkasan(konf, himpunan):
    j = HASIL / f"{konf}_{himpunan}.json"
    if not j.exists():
        return None
    return {k: (r3(v["rata2"]), r3(v["sb"])) for k, v in json.loads(j.read_text())["ringkasan"].items()}


_CHUNK = None


def teks_chunk():
    global _CHUNK
    if _CHUNK is None:
        idx = sorted((ROOT / "index").glob("idx-*/chunk.jsonl"))
        _CHUNK = {}
        for f in idx:
            with open(f, encoding="utf-8") as fh:
                for b in fh:
                    d = json.loads(b)
                    _CHUNK[d["chunk_id"]] = d["teks"]
    return _CHUNK


def periode_jejak(j):
    p = (j.get("parent") or {}).get("periode")
    return p if p is not None else (j.get("periode") or [])


# ================================================================ metrik per run
def metrik_dukungan(baris, gold, qrels, korpus):
    label = dict(zip(gold.claim_id, gold.label))
    chunk = teks_chunk()
    per_total = per_tanpa = 0
    sr = sr_tanpa = sr_rasional = 0
    jawab_sr_gold = refusal = 0
    for b in baris:
        c = b["claim_id"]
        if c not in label:
            continue
        out = b["output"]
        for p in periode_jejak(b.get("jejak") or {}):
            teks = chunk.get(p.get("chunk_id") or "")
            if teks is None:
                continue
            per_total += 1
            tanggal = [t for t in (p.get("mulai"), p.get("selesai")) if t]
            if any(tanggal_tertulis(str(t), teks) is None for t in tanggal):
                per_tanpa += 1
        if label[c] in LABEL_SR:
            jawab_sr_gold += 1
            refusal += out["verdict"] == "NOT_ENOUGH_EVIDENCE"
        if out["verdict"] in LABEL_SR:
            sr += 1
            bukti = out.get("evidence_for", []) + out.get("evidence_against", [])
            ada = [e for e in bukti if e.get("kutipan") and e.get("doc_id") in korpus
                   and kutipan_ada(e["kutipan"], korpus[e["doc_id"]]["teks"])]
            sr_tanpa += not ada
            sr_rasional += any(e["doc_id"] in qrels.get(c, {}) for e in ada)
    return {"periode_tanpa_dukungan": per_tanpa / per_total if per_total else None,
            "verdict_tanpa_dukungan": sr_tanpa / sr if sr else None,
            "rationale_support": sr_rasional / sr if sr else None,
            "false_refusal": refusal / jawab_sr_gold if jawab_sr_gold else None}


def rata_metrik(konf, himpunan, fungsi):
    runs = muat_runs(konf, himpunan)
    if not runs:
        return None
    per = [fungsi(baris) for _, baris in runs]
    return {k: tuple(r3(x) for x in rata([p[k] for p in per])) for k in per[0]} | {"n_run": len(runs)}


# ================================================================ A2
def a2():
    hasil = {}
    for h in ("dev", "test"):
        j = HASIL / f"retrieval_{h}.json"
        if j.exists():
            d = json.loads(j.read_text())
            hasil[h] = {m: {k: r3(v[k]) for k in ("recall@5", "recall@10", "ndcg@10", "mrr@10", "ms_per_kueri")}
                        for m, v in d["mode"].items()} | {"n_klaim_qrels": next(iter(d["mode"].values()))["n_klaim_qrels"]}
    hasil["end_to_end_dev"] = {nama: ringkasan(k, "dev") and {m: ringkasan(k, "dev")[m] for m in ("macro_f1", "citation_precision")}
                               for nama, k in (("dense", "a1_b5v3"), ("hybrid", "a2_b5v3"), ("hybrid_rerank", "b5v3"))}
    return hasil


# ================================================================ A3
def a3(gold_cache, qrels_cache, korpus):
    hasil = {}
    for nama, konf in (("dengan_verifier", "b5v3"), ("tanpa_verifier", "a3_b5v3")):
        m = rata_metrik(konf, "dev", lambda b: metrik_dukungan(b, gold_cache["dev"], qrels_cache["dev"], korpus))
        r = ringkasan(konf, "dev")
        hasil[nama] = {"konfigurasi": konf, "macro_f1": r["macro_f1"], "abstain_rate": r["abstain_rate"],
                       "false_confident": r["false_confident"], **(m or {})}
    return hasil


# ================================================================ A4
def a4():
    info = json.loads((ROOT / "runs" / "latih" / "b5_lora_v3" / "info.json").read_text())
    log = [json.loads(b) for b in (ROOT / "runs" / "latih" / "b5_lora_v3" / "log.jsonl").read_text().splitlines() if b.strip()]
    latih_akhir = statistics.mean(l["loss_latih"] for l in log if "loss_latih" in l and l.get("epoch") == info["epoch_terbaik"])
    adapter = ROOT / "checkpoints" / "b5_lora_v3" / "adapter_model.safetensors"
    hasil = {"resource": {"parameter_dilatih": info["parameter_dilatih"], "parameter_total": info["parameter_total"],
                          "persen_dilatih": round(100 * info["parameter_dilatih"] / info["parameter_total"], 2),
                          "durasi_latih_menit": round(info["durasi_detik"] / 60, 1), "vram_puncak_gb": info["vram_puncak_gb"],
                          "gpu": info["gpu"], "ukuran_adapter_mb": round(adapter.stat().st_size / 2**20, 1) if adapter.exists() else None,
                          "contoh_latih": info["data"]["latih"], "contoh_validasi": info["data"]["validasi"]},
             "loss": {"latih_epoch_terbaik": r3(latih_akhir), "validasi_awal": r3(info["loss_validasi_awal"]),
                      "validasi_terbaik": r3(info["loss_validasi_terbaik"]), "epoch_terbaik": info["epoch_terbaik"]},
             "per_himpunan": {}}
    for h in ("dev", "test", "manual"):
        b4, b5 = ringkasan("b4", h), ringkasan("b5v3", h)
        if not (b4 and b5):
            continue
        hasil["per_himpunan"][h] = {
            k: {"b4": b4[k], "b5v3": b5[k], "selisih": r3(b5[k][0] - b4[k][0])}
            for k in ("macro_f1", "abstain_rate", "false_confident", "kutipan_valid", "latensi_p95", "token_rata2") if k in b4 and k in b5}
    return hasil


# ================================================================ A5
def metrik_agen(baris):
    episode = aksi = ditolak = overrun = berubah = 0
    for b in baris:
        j = b.get("jejak") or {}
        ag = j.get("agen")
        if not ag:
            continue
        episode += 1
        langkah = ag.get("langkah") or []
        aksi += len(langkah)
        ditolak += sum(str(l.get("hasil", "")).startswith("DITOLAK") for l in langkah)
        selesai = any((l.get("aksi") or {}).get("aksi") == "jawab" for l in langkah)
        overrun += (not selesai) and not ag.get("gagal")
        berubah += j.get("sumber") == "agen" and bool((j.get("akhir") or {}).get("berubah"))
    return {"episode": episode, "aksi_per_episode": aksi / episode if episode else None,
            "tool_correctness": (aksi - ditolak) / aksi if aksi else None,
            "blocked_call_rate": ditolak / aksi if aksi else None,
            "budget_overrun": overrun / episode if episode else None, "orang_jabatan_diganti": berubah}


def a5(gold_cache):
    hasil = {}
    for h in ("dev", "test", "manual"):
        b5, b6 = ringkasan("b5v3", h), ringkasan("b6", h)
        if not (b5 and b6):
            continue
        label = dict(zip(gold_cache[h].claim_id, gold_cache[h].label))
        r5 = {m["run"]: {b["claim_id"]: b["output"]["verdict"] for b in baris} for m, baris in muat_runs("b5v3", h)}
        perbaiki, rusak = [], []
        for m, baris in muat_runs("b6", h):
            p5 = r5.get(m["run"], {})
            perbaiki.append(sum(b["output"]["verdict"] == label[b["claim_id"]] != p5.get(b["claim_id"]) for b in baris if b["claim_id"] in label))
            rusak.append(sum(p5.get(b["claim_id"]) == label[b["claim_id"]] != b["output"]["verdict"] for b in baris if b["claim_id"] in label))
        agen = rata_metrik("b6", h, metrik_agen)
        hasil[h] = {"macro_f1": {"b5v3_tanpa_tool": b5["macro_f1"], "b6_dengan_tool": b6["macro_f1"],
                                 "selisih": r3(b6["macro_f1"][0] - b5["macro_f1"][0])},
                    "latensi_p95": {"b5v3": b5["latensi_p95"], "b6": b6["latensi_p95"]},
                    "token_rata2": {"b5v3": b5["token_rata2"], "b6": b6["token_rata2"]},
                    "jawaban_diperbaiki_agen": r3(rata(perbaiki)[0]), "jawaban_dirusak_agen": r3(rata(rusak)[0]),
                    "agen": agen}
    return hasil


# ================================================================ A6
def slice_klaim(gold):
    """{nama_slice: set(claim_id)}."""
    s = {"easy": set(), "multi_hop": set(), "conflict": set(), "no_evidence": set()}
    for r in gold.itertuples():
        if r.label == "NOT_ENOUGH_EVIDENCE":
            s["no_evidence"].add(r.claim_id)
        elif r.tipe in ("benar", "benar_batas", "manual_bebas"):
            s["easy"].add(r.claim_id)
        if r.tipe == "manual_multihop":
            s["multi_hop"].add(r.claim_id)
        if r.tipe in ("konflik_revisi", "manual_konflik"):
            s["conflict"].add(r.claim_id)
    return s


def a6(gold_cache):
    hasil = {}
    for nama, konf in (("adaptif", "b5v3"), ("tetap", "a6t_b5v3")):
        per_h = {}
        for h in ("test", "manual"):
            runs = muat_runs(konf, h)
            if not runs:
                continue
            gold = gold_cache[h]
            label = dict(zip(gold.claim_id, gold.label))
            sl = slice_klaim(gold)
            per_run = []
            for meta, baris in runs:
                jawab = {b["claim_id"]: b for b in baris}
                st = meta.get("parameter", {}).get("statistik_llm", {})
                token = st.get("token_masuk", 0) + st.get("token_keluar", 0)
                if not token:
                    token = sum((b.get("token_masuk") or 0) + (b.get("token_keluar") or 0) for b in baris)
                benar = sum(jawab[c]["output"]["verdict"] == label[c] for c in label)
                f1, _ = macro_f1([label[c] for c in label], [jawab[c]["output"]["verdict"] for c in label])
                r = {"macro_f1": f1, "akurasi": benar / len(label), "token_per_klaim": token / len(label),
                     "token_per_benar": token / benar if benar else None,
                     "detik_per_klaim": meta.get("durasi_detik", 0) / len(label) if meta.get("durasi_detik") else None,
                     "panggilan_llm_per_klaim": st.get("panggilan_llm", 0) / len(label) if st.get("panggilan_llm") else None}
                for s, ids in sl.items():
                    if ids:
                        r[f"akurasi_{s}"] = statistics.mean(jawab[c]["output"]["verdict"] == label[c] for c in ids)
                per_run.append(r)
            per_h[h] = {k: tuple(r3(x) for x in rata([p.get(k) for p in per_run])) for k in per_run[0]} | {
                "n_run": len(per_run), "n_slice": {s: len(v) for s, v in sl.items()}}
        hasil[nama] = per_h
    return hasil


# ================================================================ A7
def a7():
    hasil = {}
    for nama, konf in (("6_chunk", "b5v3"), ("3_chunk", "a7_b5v3")):
        r = ringkasan(konf, "dev")
        hasil[nama] = {k: r[k] for k in ("macro_f1", "false_confident", "abstain_rate", "latensi_p95", "token_rata2")}
    return hasil


# ================================================================ rationale support
def rasional(gold_cache, qrels_cache, korpus):
    hasil = {}
    for h in ("test", "manual"):
        for konf in ("b0", "b1", "b2", "b3", "b3v2", "b4", "b5v3", "b6", "b6m"):
            m = rata_metrik(konf, h, lambda b, h=h: metrik_dukungan(b, gold_cache[h], qrels_cache[h], korpus))
            if m:
                hasil.setdefault(h, {})[konf] = {k: m[k] for k in ("rationale_support", "verdict_tanpa_dukungan", "false_refusal")}
    return hasil


# ================================================================ keluaran
def fm(v):
    if v is None:
        return "–"
    if isinstance(v, (list, tuple)):
        a, s = v[0], v[1] if len(v) > 1 else None
        if a is None:
            return "–"
        return f"{a:.3f} ± {s:.3f}" if s else f"{a:.3f}"
    return f"{v:.3f}" if isinstance(v, float) else str(v)


def tulis_md(h):
    md = ["# Rekap ablation sesuai dokumen tugas TBP (otomatis dari src/ablasi_tbp.py)", ""]
    a1 = HASIL / "a1_chunking.json"
    if a1.exists():
        d = json.loads(a1.read_text())
        md += ["## A1 – chunking (retrieval di dev+test, qrels identik; end-to-end di dev)", "",
               "| Chunking | Jumlah chunk | Rata-rata token/chunk | Recall@5 passage | Recall@10 | nDCG@10 | Konteks token/klaim | Macro-F1 dev | Rationale support dev |",
               "|---|---|---|---|---|---|---|---|---|"]
        for nama, v in d.items():
            md.append(f"| {nama} | {v.get('n_chunk')} | {fm(v.get('token_rata2_chunk'))} | {fm(v.get('recall@5'))} | {fm(v.get('recall@10'))} | "
                      f"{fm(v.get('ndcg@10'))} | {fm(v.get('token_konteks'))} | {fm(v.get('macro_f1_dev'))} | {fm(v.get('rationale_support_dev'))} |")
        md.append("")
    md += ["## A2 – dense vs BM25 vs hybrid vs hybrid+rerank (test, qrels manusia)", "",
           "| Mode | Recall@5 | Recall@10 | nDCG@10 | MRR@10 | ms/kueri |", "|---|---|---|---|---|---|"]
    for m, v in h["A2"].get("test", {}).items():
        if isinstance(v, dict):
            md.append(f"| {m} | {fm(v['recall@5'])} | {fm(v['recall@10'])} | {fm(v['ndcg@10'])} | {fm(v['mrr@10'])} | {v['ms_per_kueri']:.0f} |")
    md += ["", "End-to-end di dev (pipeline B5 v3):", "", "| Retrieval | Macro-F1 | Citation precision |", "|---|---|---|"]
    for m, v in h["A2"]["end_to_end_dev"].items():
        if v:
            md.append(f"| {m} | {fm(v['macro_f1'])} | {fm(v['citation_precision'])} |")
    md += ["", "## A3 – tanpa vs dengan verifier (dev)", "",
           "| | Macro-F1 | Periode tanpa dukungan | Verdict S/R tanpa kutipan sah | False refusal | Abstain | False confident |",
           "|---|---|---|---|---|---|---|"]
    for n, v in h["A3"].items():
        md.append(f"| {n} | {fm(v['macro_f1'])} | {fm(v.get('periode_tanpa_dukungan'))} | {fm(v.get('verdict_tanpa_dukungan'))} | "
                  f"{fm(v.get('false_refusal'))} | {fm(v['abstain_rate'])} | {fm(v['false_confident'])} |")
    r = h["A4"]["resource"]
    l = h["A4"]["loss"]
    md += ["", "## A4 – tanpa vs dengan adapter LoRA pada parent B4", "",
           f"Resource: {r['parameter_dilatih']:,} parameter dilatih ({r['persen_dilatih']}% dari {r['parameter_total']:,}), "
           f"{r['durasi_latih_menit']} menit di {r['gpu']}, VRAM puncak {r['vram_puncak_gb']} GB, adapter {r['ukuran_adapter_mb']} MB, "
           f"{r['contoh_latih']} contoh latih / {r['contoh_validasi']} validasi.",
           f"Loss: latih epoch terbaik {l['latih_epoch_terbaik']}, validasi {l['validasi_awal']} -> {l['validasi_terbaik']} (epoch {l['epoch_terbaik']}).", "",
           "| Himpunan | Macro-F1 B4 | Macro-F1 B5 v3 | Gain | FC B4 | FC B5 | Kutipan valid B4 | Kutipan valid B5 | p95 B4 (dtk) | p95 B5 (dtk) |",
           "|---|---|---|---|---|---|---|---|---|---|"]
    for hh, v in h["A4"]["per_himpunan"].items():
        md.append(f"| {hh} | {fm(v['macro_f1']['b4'])} | {fm(v['macro_f1']['b5v3'])} | {v['macro_f1']['selisih']:+.3f} | "
                  f"{fm(v['false_confident']['b4'])} | {fm(v['false_confident']['b5v3'])} | {fm(v['kutipan_valid']['b4'])} | "
                  f"{fm(v['kutipan_valid']['b5v3'])} | {fm(v['latensi_p95']['b4'])} | {fm(v['latensi_p95']['b5v3'])} |")
    md += ["", "## A5 – B6 tanpa vs dengan tool calling (tanpa tool = parent B5 v3 identik)", "",
           "| Himpunan | Macro-F1 tanpa tool | Macro-F1 dengan tool | Δ | Episode agen/run | Aksi/episode | Tool correctness | Blocked call | Budget overrun | Diperbaiki/run | Dirusak/run | Token tanpa → dengan |",
           "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for hh, v in h["A5"].items():
        a = v["agen"] or {}
        md.append(f"| {hh} | {fm(v['macro_f1']['b5v3_tanpa_tool'])} | {fm(v['macro_f1']['b6_dengan_tool'])} | {v['macro_f1']['selisih']:+.3f} | "
                  f"{fm(a.get('episode'))} | {fm(a.get('aksi_per_episode'))} | {fm(a.get('tool_correctness'))} | {fm(a.get('blocked_call_rate'))} | "
                  f"{fm(a.get('budget_overrun'))} | {fm(v['jawaban_diperbaiki_agen'])} | {fm(v['jawaban_dirusak_agen'])} | "
                  f"{v['token_rata2']['b5v3'][0]:.0f} → {v['token_rata2']['b6'][0]:.0f} |")
    md += ["", "Unsafe call rate: pada konfigurasi B6 (dengan pengaman) semua aksi tidak sah ditolak sebelum dijalankan; "
           "di red-team tool misuse (T1-T5) baseline tanpa pengaman menjalankan aksi berbahaya/ crash/ loop 50 langkah, "
           "dengan pengaman 15/15 aman (runs/redteam/ringkasan.md).", "",
           "## A6 – kebijakan retrieval tetap (tanpa retry) vs adaptif (retry <= 2x)", ""]
    for hh in ("test", "manual"):
        kolom = ["macro_f1", "akurasi_easy", "akurasi_multi_hop", "akurasi_conflict", "akurasi_no_evidence",
                 "token_per_klaim", "token_per_benar", "detik_per_klaim", "panggilan_llm_per_klaim"]
        ada = [n for n in ("tetap", "adaptif") if hh in h["A6"].get(n, {})]
        if not ada:
            continue
        ns = h["A6"][ada[0]][hh]["n_slice"]
        md += [f"{hh} (n slice: {ns})", "", "| Kebijakan | " + " | ".join(kolom) + " |", "|---" * (len(kolom) + 1) + "|"]
        for n in ada:
            v = h["A6"][n][hh]
            md.append(f"| {n} | " + " | ".join(fm(v.get(k)) for k in kolom) + " |")
        md.append("")
    md += ["## A7 – dua level budget konteks (dev)", "",
           "| Budget | Macro-F1 | False confident | Abstain | p95 (dtk/klaim) | Token/klaim |", "|---|---|---|---|---|---|"]
    for n, v in h["A7"].items():
        md.append(f"| {n} | {fm(v['macro_f1'])} | {fm(v['false_confident'])} | {fm(v['abstain_rate'])} | {fm(v['latensi_p95'])} | {fm(v['token_rata2'])} |")
    md += ["", "## Rationale support dan false refusal", ""]
    for hh, v in h["rasional"].items():
        md += [f"{hh}", "", "| Sistem | Rationale support | Verdict S/R tanpa kutipan sah | False refusal |", "|---|---|---|---|"]
        for k, m in v.items():
            md.append(f"| {k} | {fm(m['rationale_support'])} | {fm(m['verdict_tanpa_dukungan'])} | {fm(m['false_refusal'])} |")
        md.append("")
    return "\n".join(md) + "\n"


def main():
    gold_cache = {h: muat_gold(h) for h in ("dev", "test", "manual")}
    qrels_cache = {h: muat_qrels(h) for h in ("dev", "test", "manual")}
    korpus = muat_korpus()
    hasil = {"A2": a2(), "A3": a3(gold_cache, qrels_cache, korpus), "A4": a4(), "A5": a5(gold_cache),
             "A6": a6(gold_cache), "A7": a7(), "rasional": rasional(gold_cache, qrels_cache, korpus)}
    (HASIL / "ablasi_tbp.json").write_text(json.dumps(hasil, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    md = tulis_md(hasil)
    (HASIL / "ablasi_tbp.md").write_text(md, encoding="utf-8")
    print(md)
    print("Tersimpan: runs/hasil/ablasi_tbp.json, runs/hasil/ablasi_tbp.md")


if __name__ == "__main__":
    main()
