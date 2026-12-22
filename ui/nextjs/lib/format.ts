// Fungsi bantu tampilan (aman dipakai di server maupun browser).

export const BATAS_DATA_BAWAAN = "2026-12-13";

export const KONFIGURASI_BAWAAN: Record<string, string> = {
  b6_mitigasi: "B6 (agen dengan pengaman + mitigasi red-team M1–M5, parent B5 LoRA v3)",
  b5: "B5 (pipeline self-corrective + LoRA v3)",
  b4: "B4 (pipeline self-corrective, tanpa LoRA)",
};

/** Urutan tampil tombol konfigurasi: B0 … B6. B6 yang ditampilkan adalah b6_mitigasi (B6 + mitigasi
 *  red-team); b6 tanpa mitigasi disembunyikan bila b6_mitigasi tersedia, agar tidak ada dua tombol "B6". */
export function urutkanKonfigurasi(kode: string[]): string[] {
  const urut = ["b0", "b1", "b2", "b3", "b4", "b5", "b6", "b6_mitigasi"];
  const tampil = kode.includes("b6_mitigasi") ? kode.filter((k) => k !== "b6") : kode;
  return [...tampil].sort((a, b) => urut.indexOf(a) - urut.indexOf(b));
}

/** Label pendek di tombol: b6_mitigasi -> "B6", b6 (hanya muncul saat fallback) -> "B6 tanpa mitigasi", b5 -> "B5". */
export function labelPendek(kode: string): string {
  if (kode === "b6_mitigasi") return "B6";
  if (kode === "b6") return "B6 tanpa mitigasi";
  return kode.toUpperCase();
}

export const TEKS_VONIS: Record<string, [string, string]> = {
  SUPPORTED: ["✅ Supported", "Klaim didukung bukti di korpus."],
  REFUTED: ["❌ Refuted", "Klaim dibantah bukti di korpus."],
  NOT_ENOUGH_EVIDENCE: ["❔ Not enough evidence", "Bukti di korpus tidak cukup, sistem memilih tidak menebak."],
};

const BULAN = ["Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli",
  "Agustus", "September", "Oktober", "November", "Desember"];

/** "2019-07-23" -> "23 Juli 2019"; "2019-07" -> "Juli 2019"; "2019" -> "2019". */
export function tanggalIndo(iso: string | null | undefined): string {
  if (!iso) return "–";
  const [t, b, h] = iso.split("-").map(Number);
  if (!b) return String(t);
  if (!h) return `${BULAN[b - 1]} ${t}`;
  return `${h} ${BULAN[b - 1]} ${t}`;
}

/** Tanggal (YYYY, YYYY-MM, YYYY-MM-DD) -> tahun pecahan, mis. 2019-07-01 -> 2019.5.
 *  ujung = "awal" atau "akhir" menentukan tanggal mana yang dipakai bila presisinya kurang. */
export function keTahun(teks: string, ujung: "awal" | "akhir"): number | null {
  const m = /^(\d{4})(?:-(\d{1,2}))?(?:-(\d{1,2}))?/.exec(teks.trim());
  if (!m) return null;
  const t = Number(m[1]);
  if (!m[2]) return ujung === "awal" ? t : t + 0.999;
  const b = Number(m[2]) - 1;
  if (!m[3]) return t + (ujung === "awal" ? b : b + 0.999) / 12;
  return t + b / 12 + (Number(m[3]) - 1) / 365;
}

export function persen(x: number | null | undefined): number {
  return typeof x === "number" && Number.isFinite(x) ? Math.round(x * 100) : 0;
}

export function sumberJawaban(h: { sumber?: string; konfigurasi_dipakai: string }): "langsung" | "putar_ulang" | "fallback" {
  if (h.sumber === "fallback_ui" || h.konfigurasi_dipakai === "fallback") return "fallback";
  if (h.sumber === "putar_ulang") return "putar_ulang";
  return "langsung";
}

/** Mode putar ulang, tetapi klaim ini tidak ada di run tersimpan: bukan vonis sistem. */
export function tanpaJawabanTersimpan(h: { konfigurasi_dipakai: string }): boolean {
  return h.konfigurasi_dipakai === "putar_ulang_kosong";
}

export const LABEL_SUMBER = {
  langsung: "sistem langsung",
  putar_ulang: "putar ulang (run tersimpan)",
  fallback: "fallback",
} as const;
