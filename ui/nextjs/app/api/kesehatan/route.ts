// GET /api/kesehatan -> status backend (tersambung, mode langsung / putar ulang, konfigurasi tersedia).
import { connection } from "next/server";
import { ambilInfo } from "@/lib/server/backend";

export async function GET() {
  await connection(); // selalu saat permintaan, jangan di-prerender
  return Response.json(await ambilInfo());
}
