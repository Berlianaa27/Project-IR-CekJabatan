"""Tahap 4 (B5): melatih adapter QLoRA untuk Qwen/Qwen2.5-1.5B-Instruct (ADR-002) dari data/lora/*.jsonl.

- Base model dimuat 4-bit (NF4, double quant, compute bf16); adapter LoRA di semua lapisan linear.
- Loss hanya dihitung pada token jawaban (assistant); prompt sistem/user di-mask.
- Validasi (data/lora/validasi.jsonl, dari split dev) tiap epoch; adapter dengan loss validasi terkecil disimpan.
- Log pelatihan (loss per langkah, loss validasi, waktu, GPU) disimpan di runs/latih/<nama>/ dan di-commit;
  bobot adapter disimpan di checkpoints/<nama>/ (tidak di-commit, SHA-256 dicatat di log).

Menjalankan:
    .venv/bin/python src/latih_lora.py --nama b5_lora_v1 --epoch 3 --batch 1 --akumulasi 16
    .venv/bin/python src/latih_lora.py --nama b5_lora_v2 --data data/lora_v2 --epoch 3 --batch 1 --akumulasi 16
"""
import argparse
import hashlib
import json
import math
import random
import subprocess
import time
from pathlib import Path

import torch
from peft import LoraConfig, get_peft_model, prepare_model_for_kbit_training
from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig, get_cosine_schedule_with_warmup

from llm import BASE_MODEL

ROOT = Path(__file__).resolve().parent.parent


def sha256(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def muat(jalur, tok, maks_token):
    """Tokenisasi: input_ids = prompt chat + jawaban + <|im_end|>; labels = -100 untuk bagian prompt."""
    hasil, potong = [], 0
    for baris in open(jalur, encoding="utf-8"):
        b = json.loads(baris)
        prompt = tok.apply_chat_template([{"role": "system", "content": b["system"]},
                                          {"role": "user", "content": b["user"]}],
                                         tokenize=False, add_generation_prompt=True)
        ids_p = tok(prompt, add_special_tokens=False)["input_ids"]
        ids_j = tok(b["assistant"] + "<|im_end|>\n", add_special_tokens=False)["input_ids"]
        if len(ids_p) + len(ids_j) > maks_token:
            potong += 1
            continue
        hasil.append({"input_ids": ids_p + ids_j, "labels": [-100] * len(ids_p) + ids_j, "tugas": b["tugas"]})
    return hasil, potong


def kelompok(data, ukuran, pad_id, acak):
    """Batch dengan padding kanan; diurutkan kasar menurut panjang supaya padding sedikit."""
    idx = list(range(len(data)))
    if acak:
        random.shuffle(idx)
        blok = [sorted(idx[i:i + ukuran * 16], key=lambda j: len(data[j]["input_ids"]))
                for i in range(0, len(idx), ukuran * 16)]
        batch = [b[i:i + ukuran] for b in blok for i in range(0, len(b), ukuran)]
        random.shuffle(batch)
    else:
        batch = [idx[i:i + ukuran] for i in range(0, len(idx), ukuran)]
    for b in batch:
        n = max(len(data[j]["input_ids"]) for j in b)
        ids = torch.full((len(b), n), pad_id)
        lab = torch.full((len(b), n), -100)
        mask = torch.zeros((len(b), n), dtype=torch.long)
        for r, j in enumerate(b):
            L = len(data[j]["input_ids"])
            ids[r, :L] = torch.tensor(data[j]["input_ids"])
            lab[r, :L] = torch.tensor(data[j]["labels"])
            mask[r, :L] = 1
        yield ids, lab, mask


@torch.no_grad()
def loss_validasi(model, data, pad_id, ukuran):
    model.eval()
    total, n_tok = 0.0, 0
    for ids, lab, mask in kelompok(data, ukuran, pad_id, acak=False):
        ids, lab, mask = ids.cuda(), lab.cuda(), mask.cuda()
        out = model(input_ids=ids, attention_mask=mask, labels=lab)
        k = int((lab[:, 1:] != -100).sum())
        total += out.loss.item() * k
        n_tok += k
    model.train()
    return total / n_tok


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--nama", default="b5_lora_v1")
    ap.add_argument("--epoch", type=int, default=2)
    ap.add_argument("--lr", type=float, default=2e-4)
    ap.add_argument("--r", type=int, default=16)
    ap.add_argument("--alpha", type=int, default=32)
    ap.add_argument("--dropout", type=float, default=0.05)
    ap.add_argument("--batch", type=int, default=4)
    ap.add_argument("--akumulasi", type=int, default=4)
    ap.add_argument("--maks_token", type=int, default=2048)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--data", default="data/lora", help="folder berisi latih.jsonl dan validasi.jsonl")
    args = ap.parse_args()

    random.seed(args.seed)
    torch.manual_seed(args.seed)
    folder_log = ROOT / "runs" / "latih" / args.nama
    folder_ckpt = ROOT / "checkpoints" / args.nama
    if folder_log.exists():
        raise SystemExit(f"{folder_log.relative_to(ROOT)} sudah ada; pakai --nama lain (log tidak ditimpa).")
    folder_log.mkdir(parents=True)

    tok = AutoTokenizer.from_pretrained(BASE_MODEL)
    latih, potong_l = muat(ROOT / args.data / "latih.jsonl", tok, args.maks_token)
    validasi, potong_v = muat(ROOT / args.data / "validasi.jsonl", tok, args.maks_token)
    print(f"Data latih {len(latih)} (dipotong {potong_l}), validasi {len(validasi)} (dipotong {potong_v})")

    kuant = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4", bnb_4bit_use_double_quant=True,
                               bnb_4bit_compute_dtype=torch.bfloat16)
    model = AutoModelForCausalLM.from_pretrained(BASE_MODEL, quantization_config=kuant, device_map="cuda",
                                                 dtype=torch.bfloat16)
    model = prepare_model_for_kbit_training(model, use_gradient_checkpointing=True)
    lora = LoraConfig(r=args.r, lora_alpha=args.alpha, lora_dropout=args.dropout, bias="none", task_type="CAUSAL_LM",
                      target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"])
    model = get_peft_model(model, lora)
    n_latih = sum(p.numel() for p in model.parameters() if p.requires_grad)
    n_total = sum(p.numel() for p in model.parameters())
    print(f"Parameter dilatih: {n_latih:,} ({n_latih / n_total:.2%})")

    langkah_per_epoch = math.ceil(math.ceil(len(latih) / args.batch) / args.akumulasi)
    total_langkah = langkah_per_epoch * args.epoch
    opt = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad], lr=args.lr, weight_decay=0.0)
    jadwal = get_cosine_schedule_with_warmup(opt, max(1, int(0.05 * total_langkah)), total_langkah)
    pad_id = tok.pad_token_id

    log = open(folder_log / "log.jsonl", "w", encoding="utf-8")
    v0 = loss_validasi(model, validasi, pad_id, args.batch)
    print(f"Loss validasi awal (base model): {v0:.4f}")
    log.write(json.dumps({"epoch": 0, "langkah": 0, "loss_validasi": v0}) + "\n")
    terbaik, t0, langkah = float("inf"), time.time(), 0
    model.train()
    for ep in range(1, args.epoch + 1):
        akum, jumlah_loss = 0, 0.0
        for ids, lab, mask in kelompok(latih, args.batch, pad_id, acak=True):
            out = model(input_ids=ids.cuda(), attention_mask=mask.cuda(), labels=lab.cuda())
            (out.loss / args.akumulasi).backward()
            jumlah_loss += out.loss.item()
            akum += 1
            if akum % args.akumulasi == 0:
                torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
                opt.step()
                jadwal.step()
                opt.zero_grad()
                langkah += 1
                rata = jumlah_loss / args.akumulasi
                jumlah_loss = 0.0
                log.write(json.dumps({"epoch": ep, "langkah": langkah, "loss_latih": rata,
                                      "lr": jadwal.get_last_lr()[0], "detik": round(time.time() - t0, 1)}) + "\n")
                if langkah % 10 == 0:
                    print(f"  epoch {ep} langkah {langkah}/{total_langkah} loss {rata:.4f} ({time.time() - t0:.0f} dtk)")
        if akum % args.akumulasi:
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            opt.step()
            jadwal.step()
            opt.zero_grad()
        v = loss_validasi(model, validasi, pad_id, args.batch)
        print(f"Epoch {ep}: loss validasi {v:.4f}")
        log.write(json.dumps({"epoch": ep, "langkah": langkah, "loss_validasi": v}) + "\n")
        log.flush()
        if v < terbaik:
            terbaik = v
            model.save_pretrained(folder_ckpt)
            tok.save_pretrained(folder_ckpt)
            (folder_ckpt / "epoch_terbaik.txt").write_text(str(ep))
    log.close()

    commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    kotor = subprocess.run(["git", "status", "--porcelain", "src", "prompts", args.data], cwd=ROOT,
                           capture_output=True, text=True).stdout.strip()
    info = {
        "nama": args.nama, "base_model": BASE_MODEL, "metode": "QLoRA (4-bit NF4, double quant, compute bf16)",
        "parameter": vars(args), "parameter_dilatih": n_latih, "parameter_total": n_total,
        "data": {"latih": len(latih), "validasi": len(validasi), "dipotong_latih": potong_l, "dipotong_validasi": potong_v,
                 "folder": args.data, "sha256_latih": sha256(ROOT / args.data / "latih.jsonl"),
                 "sha256_validasi": sha256(ROOT / args.data / "validasi.jsonl")},
        "loss_validasi_awal": v0, "loss_validasi_terbaik": terbaik,
        "epoch_terbaik": int((folder_ckpt / "epoch_terbaik.txt").read_text()),
        "durasi_detik": round(time.time() - t0, 1), "langkah": langkah,
        "gpu": torch.cuda.get_device_name(0), "vram_puncak_gb": round(torch.cuda.max_memory_allocated() / 1e9, 2),
        "adapter": {"folder": str(folder_ckpt.relative_to(ROOT)),
                    "sha256_safetensors": sha256(folder_ckpt / "adapter_model.safetensors")},
        "commit_git": commit + ("+belum_commit" if kotor else ""),
        "versi_paket": {m.__name__: m.__version__ for m in (torch, __import__("transformers"), __import__("peft"),
                                                             __import__("bitsandbytes"))},
    }
    (folder_log / "info.json").write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Selesai. Adapter: {folder_ckpt.relative_to(ROOT)} | log: {folder_log.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
