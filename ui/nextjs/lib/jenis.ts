// Tipe data respons API CekJabat (kontrak: docs/api.md, backend: src/api.py).
// Field "sumber" dan "sumber_run" hanya ada di mode putar ulang (src/api_putar_ulang.py)
// atau saat route handler Next.js memberi fallback.

export type Verdict = "SUPPORTED" | "REFUTED" | "NOT_ENOUGH_EVIDENCE";

export interface Bukti {
  doc_id: string;
  kutipan: string;
  judul: string | null;
  jenis: string | null;
  rev_waktu: string | null;
  url_revisi: string | null;
  url_artikel: string | null;
}

export interface Periode {
  orang: string;
  jabatan: string;
  mulai: string | null; // YYYY-MM-DD | YYYY-MM | YYYY
  selesai: string | null; // null = tidak tertulis
  doc_id: string | null;
  judul: string | null;
  url_revisi: string | null;
}

export interface LangkahAgen {
  aksi: string;
  argumen: Record<string, unknown>;
  hasil_ringkas: string;
}

export interface HasilPeriksa {
  verdict: Verdict;
  alasan: string;
  confidence: number;
  as_of: string;
  klaim: string;
  klaim_dinormalisasi: string | null;
  klaim_terurai: { orang?: string; jabatan?: string; waktu?: string };
  di_luar_cakupan: boolean;
  bukti_mendukung: Bukti[];
  bukti_membantah: Bukti[];
  periode: Periode[];
  agen: { dipicu: boolean; pemicu: string[]; langkah: LangkahAgen[] };
  konfigurasi_diminta: string;
  konfigurasi_dipakai: string;
  fallback: string[];
  latensi_detik: number;
  batas_data: string;
  jejak: Record<string, unknown> | null;
  // tambahan (opsional)
  sumber?: "langsung" | "putar_ulang" | "fallback_ui";
  sumber_run?: string | null;
  id_log?: string; // id baris di runs/demo/log_<tanggal>.jsonl
  saran?: ContohKlaim[]; // putar ulang: klaim tersimpan yang mirip (bila klaim tidak ditemukan)
}

export interface InfoSistem {
  tersambung: boolean;
  mode: "langsung" | "putar_ulang" | "tidak_tersambung";
  konfigurasi: Record<string, string>; // kode -> nama
  konfigurasi_dimuat: string[];
  sedang_memproses: boolean;
  batas_data: string;
  alamat_api: string;
  galat?: string;
}

export interface ContohKlaim {
  klaim: string;
  as_of: string;
}

export interface ItemRiwayat {
  klaim: string;
  as_of: string;
  konfigurasi: string;
  verdict: Verdict | "BERBEDA";
  waktu: string;
}
