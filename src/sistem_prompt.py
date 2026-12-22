"""
B0–B3 untuk satu klaim (dipakai API dan UI): satu panggilan LLM dengan prompt registry.

  B0 = LLM polos (prompt b0_v1), B1 = few-shot + aturan abstain (b1_v1), keduanya tanpa retrieval
  B2 = RAG dense e5, top-5 chunk (prompt b2_v1)
  B3 = hybrid BM25 + dense -> RRF -> reranker, maks 2 chunk/dokumen (prompt b2_v1)

Prompt, parameter, dan seed sama dengan run evaluasi (src/jalankan_b0_b1.py, src/jalankan_b2_b3.py):
temperature 0.3, seed = seed_run * 100000, maks token 320 (B0/B1) atau 512 (B2/B3).
Output mentah LLM diurai dengan src/skema_output.py. B0–B3 tidak memakai mitigasi red-team.

Aturan anti-bocor tetap: retriever hanya membaca data/korpus_retrieval.jsonl.
"""


class SistemPrompt:
    """Antarmuka sama dengan B4/B6: jalankan(df, seed) -> [{"output": ..., "jejak": ...}] (hanya baris pertama df)."""

    def __init__(self, kode, llm, retriever=None):
        from llm import muat_prompt
        self.kode = kode.lower()
        self.llm = llm
        if self.kode in ("b0", "b1"):
            from jalankan_b0_b1 import VERSI_PROMPT
            self.versi, self.konfig, self.retr = VERSI_PROMPT[self.kode], None, None
        elif self.kode in ("b2", "b3"):
            from jalankan_b2_b3 import KONFIG
            if retriever is None:
                raise ValueError(f"{kode} butuh retriever")
            self.konfig = KONFIG[self.kode]
            self.versi, self.retr = self.konfig["versi_prompt"], retriever
        else:
            raise KeyError(kode)
        self.system, self.user = muat_prompt(self.versi)

    def jalankan(self, df, seed=1):
        from llm import isi_placeholder
        from skema_output import urai_output
        k = df.iloc[0]
        isi = {"klaim": k["klaim"], "as_of": k["as_of"]}
        jejak = {"versi_prompt": self.versi}
        maks_token = 320
        if self.konfig:
            from jalankan_b2_b3 import N_PERINGKAT, format_dokumen, pilih_konteks
            hasil = self.retr.cari(k["klaim"], self.konfig["mode"], N_PERINGKAT)
            konteks = pilih_konteks(hasil, self.konfig["top_k"], self.konfig["maks_per_dok"])
            isi["dokumen"] = format_dokumen(konteks)
            jejak["chunk_ke_llm"] = [c["chunk_id"] for c in konteks]
            maks_token = 512
        chat = self.llm.teks_chat(self.system, isi_placeholder(self.user, **isi))
        h = self.llm.hasilkan([chat], temperature=0.3, seed=seed * 100_000, max_new_tokens=maks_token)[0]
        keluaran, valid, masalah = urai_output(h["teks"])
        jejak.update(format_valid=valid, masalah_format=masalah[:5], teks_mentah=h["teks"][:1500])
        return [{"output": keluaran, "jejak": jejak}]
