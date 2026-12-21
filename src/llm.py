"""Pembungkus LLM base model (Qwen/Qwen2.5-1.5B-Instruct, ADR-002) untuk semua konfigurasi B0-B6.

- Prompt dibaca dari prompts/<versi>.txt (baris "#" = komentar; bagian "=== system ===" dan "=== user ===";
  placeholder <<nama>>). Prompt tidak diedit di tempat: buat versi baru.
- Generasi berkelompok (batch) dengan padding kiri. Seed diset per run supaya sampling bisa diulang.
"""
import re
import time
from pathlib import Path

import torch
from transformers import AutoModelForCausalLM, AutoTokenizer, set_seed

ROOT = Path(__file__).resolve().parent.parent
BASE_MODEL = "Qwen/Qwen2.5-1.5B-Instruct"


def muat_prompt(versi):
    """Mengembalikan (system, user) dari prompts/<versi>.txt."""
    teks = (ROOT / "prompts" / f"{versi}.txt").read_text(encoding="utf-8")
    teks = "\n".join(b for b in teks.splitlines() if not b.startswith("#"))
    bagian = re.split(r"^=== (system|user) ===\s*$", teks, flags=re.M)
    peta = {bagian[i]: bagian[i + 1].strip() for i in range(1, len(bagian) - 1, 2)}
    if set(peta) != {"system", "user"}:
        raise ValueError(f"prompts/{versi}.txt harus punya bagian '=== system ===' dan '=== user ==='")
    return peta["system"], peta["user"]


def isi_placeholder(templat, **nilai):
    hasil = templat
    for k, v in nilai.items():
        hasil = hasil.replace(f"<<{k}>>", str(v))
    sisa = re.findall(r"<<\w+>>", hasil)
    if sisa:
        raise ValueError(f"placeholder belum diisi: {sisa}")
    return hasil


class LLM:
    def __init__(self, model=BASE_MODEL, adapter=None, dtype=torch.bfloat16):
        self.nama = model if not adapter else f"{model}+{adapter}"
        self.tok = AutoTokenizer.from_pretrained(model, padding_side="left")
        self.model = AutoModelForCausalLM.from_pretrained(model, dtype=dtype, device_map="cuda")
        if adapter:
            from peft import PeftModel
            self.model = PeftModel.from_pretrained(self.model, adapter)
        self.model.eval()

    def teks_chat(self, system, user):
        return self.tok.apply_chat_template([{"role": "system", "content": system}, {"role": "user", "content": user}],
                                            tokenize=False, add_generation_prompt=True)

    @torch.inference_mode()
    def hasilkan(self, daftar_chat, max_new_tokens=320, temperature=0.3, top_p=0.9, seed=None):
        """daftar_chat = list teks chat (hasil teks_chat). Mengembalikan list dict per item:
        {teks, token_masuk, token_keluar, latensi_detik} (latensi = waktu batch / ukuran batch)."""
        if seed is not None:
            set_seed(seed)
        masuk = self.tok(daftar_chat, return_tensors="pt", padding=True).to(self.model.device)
        t0 = time.time()
        sampling = temperature and temperature > 0
        keluar = self.model.generate(**masuk, max_new_tokens=max_new_tokens, do_sample=bool(sampling),
                                     temperature=temperature if sampling else None,
                                     top_p=top_p if sampling else None, top_k=None,
                                     pad_token_id=self.tok.pad_token_id)
        durasi = time.time() - t0
        baru = keluar[:, masuk["input_ids"].shape[1]:]
        hasil = []
        for i in range(len(daftar_chat)):
            ids = baru[i][baru[i] != self.tok.pad_token_id]
            hasil.append({"teks": self.tok.decode(ids, skip_special_tokens=True),
                          "token_masuk": int(masuk["attention_mask"][i].sum()),
                          "token_keluar": int(len(ids)),
                          "latensi_detik": durasi / len(daftar_chat)})
        return hasil
