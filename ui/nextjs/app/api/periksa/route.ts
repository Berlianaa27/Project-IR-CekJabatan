// POST /api/periksa -> diteruskan ke backend Python (src/api.py atau src/api_putar_ulang.py).
// Alamat backend tidak terlihat oleh browser dan CORS tidak perlu diatur.
import { periksaKeBackend, type IsiPeriksa } from "@/lib/server/backend";

export const maxDuration = 180; // satu klaim B6 bisa ±100 detik

export async function POST(request: Request) {
  let isi: IsiPeriksa;
  try {
    const b = await request.json();
    isi = { klaim: String(b.klaim ?? ""), as_of: String(b.as_of ?? ""), konfigurasi: b.konfigurasi || undefined };
  } catch {
    return Response.json({ detail: [{ loc: ["body"], msg: "Body harus JSON." }] }, { status: 422 });
  }
  const { status, body } = await periksaKeBackend(isi);
  return Response.json(body, { status });
}
