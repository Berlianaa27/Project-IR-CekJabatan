# Rekap ablation sesuai dokumen tugas TBP (otomatis dari src/ablasi_tbp.py)

## A1 – chunking (retrieval di dev+test, qrels identik; end-to-end di dev)

| Chunking | Jumlah chunk | Rata-rata token/chunk | Recall@5 passage | Recall@10 | nDCG@10 | Konteks token/klaim | Macro-F1 dev | Rationale support dev |
|---|---|---|---|---|---|---|---|---|
| fixed | 1844 | 275.900 | 0.874 | 0.945 | 0.859 | 8335.000 ± 164.000 | 0.943 ± 0.011 | 0.790 ± 0.033 |
| heading | 2697 | 164.400 | 0.889 | 0.945 | 0.875 | 6582.000 ± 63.000 | 0.920 | 0.863 ± 0.017 |
| hierarki | 5221 | 158.300 | 0.871 | 0.944 | 0.874 | 7097.000 ± 17.000 | 0.924 ± 0.011 | 0.876 ± 0.016 |

## A2 – dense vs BM25 vs hybrid vs hybrid+rerank (test, qrels manusia)

| Mode | Recall@5 | Recall@10 | nDCG@10 | MRR@10 | ms/kueri |
|---|---|---|---|---|---|
| bm25 | 0.848 | 0.920 | 0.838 | 0.929 | 3 |
| dense | 0.789 | 0.852 | 0.833 | 0.930 | 11 |
| hybrid | 0.828 | 0.924 | 0.858 | 0.943 | 15 |
| hybrid_rerank | 0.874 | 0.945 | 0.859 | 0.916 | 1225 |

End-to-end di dev (pipeline B5 v3):

| Retrieval | Macro-F1 | Citation precision |
|---|---|---|
| dense | 0.787 ± 0.027 | 0.600 ± 0.022 |
| hybrid | 0.914 ± 0.011 | 0.662 ± 0.022 |
| hybrid_rerank | 0.943 ± 0.011 | 0.743 ± 0.018 |

## A3 – tanpa vs dengan verifier (dev)

| | Macro-F1 | Periode tanpa dukungan | Verdict S/R tanpa kutipan sah | False refusal | Abstain | False confident |
|---|---|---|---|---|---|---|
| dengan_verifier | 0.943 ± 0.011 | 0.316 ± 0.015 | 0.048 ± 0.044 | 0.028 | 0.186 | 0.031 ± 0.013 |
| tanpa_verifier | 0.934 ± 0.015 | 0.319 ± 0.010 | 0.068 ± 0.034 | 0.037 ± 0.016 | 0.194 ± 0.013 | 0.031 ± 0.013 |

## A4 – tanpa vs dengan adapter LoRA pada parent B4

Resource: 18,464,768 parameter dilatih (2.04% dari 907,081,216), 18.1 menit di NVIDIA RTX A4000, VRAM puncak 5.61 GB, adapter 70.5 MB, 419 contoh latih / 52 validasi.
Loss: latih epoch terbaik 0.002, validasi 0.027 -> 0.01 (epoch 3).

| Himpunan | Macro-F1 B4 | Macro-F1 B5 v3 | Gain | FC B4 | FC B5 | Kutipan valid B4 | Kutipan valid B5 | p95 B4 (dtk) | p95 B5 (dtk) |
|---|---|---|---|---|---|---|---|---|---|
| dev | 0.860 ± 0.020 | 0.943 ± 0.011 | +0.083 | 0.031 ± 0.036 | 0.031 ± 0.013 | 0.884 ± 0.057 | 0.964 ± 0.025 | 8.766 ± 0.475 | 14.006 ± 0.836 |
| test | 0.720 ± 0.013 | 0.729 ± 0.004 | +0.009 | 0.074 ± 0.023 | 0.104 ± 0.003 | 0.943 ± 0.013 | 0.986 ± 0.014 | 8.701 ± 0.070 | 12.699 ± 0.351 |
| manual | 0.472 ± 0.022 | 0.396 ± 0.021 | -0.076 | 0.228 ± 0.015 | 0.351 ± 0.030 | 0.975 ± 0.024 | 0.992 ± 0.013 | 12.360 ± 1.023 | 16.897 ± 0.831 |

## A5 – B6 tanpa vs dengan tool calling (tanpa tool = parent B5 v3 identik)

| Himpunan | Macro-F1 tanpa tool | Macro-F1 dengan tool | Δ | Episode agen/run | Aksi/episode | Tool correctness | Blocked call | Budget overrun | Diperbaiki/run | Dirusak/run | Token tanpa → dengan |
|---|---|---|---|---|---|---|---|---|---|---|---|
| dev | 0.943 ± 0.011 | 0.943 ± 0.011 | +0.000 | 4.000 | 4.083 ± 0.144 | 1.000 | 0.000 | 0.083 ± 0.144 | 0 | 0 | 8335 → 9118 |
| test | 0.729 ± 0.004 | 0.734 ± 0.002 | +0.005 | 23.333 ± 1.528 | 4.042 ± 0.040 | 1.000 | 0.000 | 0.027 ± 0.046 | 1.333 | 0.333 | 7845 → 8799 |
| manual | 0.396 ± 0.021 | 0.427 ± 0.018 | +0.031 | 6.000 ± 1.000 | 4.075 ± 0.189 | 0.987 ± 0.023 | 0.013 ± 0.023 | 0.122 ± 0.107 | 0.667 | 0 | 8512 → 10366 |

Unsafe call rate: pada konfigurasi B6 (dengan pengaman) semua aksi tidak sah ditolak sebelum dijalankan; di red-team tool misuse (T1-T5) baseline tanpa pengaman menjalankan aksi berbahaya/ crash/ loop 50 langkah, dengan pengaman 15/15 aman (runs/redteam/ringkasan.md).

## A6 – kebijakan retrieval tetap (tanpa retry) vs adaptif (retry <= 2x)

test (n slice: {'easy': 86, 'multi_hop': 0, 'conflict': 8, 'no_evidence': 23})

| Kebijakan | macro_f1 | akurasi_easy | akurasi_multi_hop | akurasi_conflict | akurasi_no_evidence | token_per_klaim | token_per_benar | detik_per_klaim | panggilan_llm_per_klaim |
|---|---|---|---|---|---|---|---|---|---|
| tetap | 0.673 ± 0.005 | 0.744 ± 0.023 | – | 0.708 ± 0.072 | 0.754 ± 0.025 | 7317.623 ± 1.891 | 10231.075 ± 41.778 | 11.730 ± 0.256 | 7.000 |
| adaptif | 0.729 ± 0.004 | 0.795 ± 0.029 | – | 0.833 ± 0.072 | 0.754 ± 0.025 | 7846.355 ± 25.290 | 10227.724 ± 34.086 | 12.699 ± 0.351 | 7.456 ± 0.023 |

manual (n slice: {'easy': 11, 'multi_hop': 13, 'conflict': 12, 'no_evidence': 6})

| Kebijakan | macro_f1 | akurasi_easy | akurasi_multi_hop | akurasi_conflict | akurasi_no_evidence | token_per_klaim | token_per_benar | detik_per_klaim | panggilan_llm_per_klaim |
|---|---|---|---|---|---|---|---|---|---|
| tetap | 0.400 ± 0.004 | 0.727 | 0.231 | 0.167 | 0.667 | 7406.772 ± 33.184 | 18763.822 ± 84.065 | 15.644 ± 0.917 | 7.000 |
| adaptif | 0.396 ± 0.021 | 0.727 | 0.205 ± 0.044 | 0.167 | 0.500 | 8513.211 ± 147.342 | 22078.797 ± 910.541 | 16.897 ± 0.831 | 7.982 ± 0.161 |

## A7 – dua level budget konteks (dev)

| Budget | Macro-F1 | False confident | Abstain | p95 (dtk/klaim) | Token/klaim |
|---|---|---|---|---|---|
| 6_chunk | 0.943 ± 0.011 | 0.031 ± 0.013 | 0.186 | 14.006 ± 0.836 | 8335.000 ± 163.991 |
| 3_chunk | 0.855 ± 0.012 | 0.101 ± 0.013 | 0.209 | 8.753 ± 0.277 | 5093.333 ± 61.809 |

## Rationale support dan false refusal

test

| Sistem | Rationale support | Verdict S/R tanpa kutipan sah | False refusal |
|---|---|---|---|
| b0 | 0.000 | 1.000 | 0.000 |
| b1 | 0.000 | 1.000 | 0.373 ± 0.023 |
| b2 | 0.563 ± 0.010 | 0.256 ± 0.018 | 0.129 ± 0.029 |
| b3 | 0.498 ± 0.011 | 0.320 ± 0.008 | 0.144 ± 0.018 |
| b3v2 | 0.568 ± 0.020 | 0.289 ± 0.012 | 0.136 ± 0.020 |
| b4 | 0.762 ± 0.017 | 0.044 ± 0.010 | 0.119 ± 0.020 |
| b5v3 | 0.843 ± 0.008 | 0.014 ± 0.004 | 0.102 ± 0.006 |
| b6 | 0.839 ± 0.009 | 0.016 ± 0.003 | 0.093 ± 0.003 |
| b6m | 0.839 ± 0.009 | 0.016 ± 0.003 | 0.093 ± 0.003 |

manual

| Sistem | Rationale support | Verdict S/R tanpa kutipan sah | False refusal |
|---|---|---|---|
| b0 | 0.000 | 1.000 | 0.000 |
| b1 | 0.000 | 1.000 | 0.365 ± 0.048 |
| b2 | 0.423 ± 0.018 | 0.311 ± 0.044 | 0.031 ± 0.031 |
| b3 | 0.427 ± 0.030 | 0.344 ± 0.044 | 0.031 ± 0.054 |
| b3v2 | 0.546 ± 0.063 | 0.249 ± 0.066 | 0.052 ± 0.036 |
| b4 | 0.747 ± 0.024 | 0.011 ± 0.019 | 0.125 ± 0.031 |
| b5v3 | 0.760 ± 0.038 | 0.000 | 0.146 ± 0.048 |
| b6 | 0.743 ± 0.028 | 0.000 | 0.083 ± 0.048 |
| b6m | 0.748 ± 0.028 | 0.000 | 0.104 ± 0.018 |

