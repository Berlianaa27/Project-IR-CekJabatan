// GET /api/contoh -> contoh klaim dari backend (cadangan bila backend mati).
import { connection } from "next/server";
import { ambilContoh } from "@/lib/server/backend";

export async function GET() {
  await connection();
  return Response.json(await ambilContoh());
}
