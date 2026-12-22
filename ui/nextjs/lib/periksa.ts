// Memanggil route handler /api/periksa dari browser.
// Route handler selalu menjawab (fallback bila backend mati); galat hanya untuk isian tidak valid (422).

import type { HasilPeriksa } from "@/lib/jenis";

export async function periksaKlaim(klaim: string, as_of: string, konfigurasi: string): Promise<HasilPeriksa> {
  const r = await fetch(`${process.env.NEXT_PUBLIC_BASE_PATH ?? ""}/api/periksa`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ klaim, as_of, konfigurasi }),
  });
  const data = await r.json().catch(() => null);
  if (!r.ok) {
    const detail = data?.detail;
    const pesan = Array.isArray(detail)
      ? detail.map((d: { msg?: string }) => d.msg).filter(Boolean).join("; ")
      : typeof detail === "string" ? detail : `HTTP ${r.status}`;
    throw new Error(`Isian tidak valid: ${pesan}`);
  }
  return data as HasilPeriksa;
}
