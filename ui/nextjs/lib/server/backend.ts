// HANYA untuk server (route handler). Jangan di-import dari komponen "use client".
//
// Tugas:
//  1. Meneruskan permintaan ke backend Python (src/api.py di mesin ber-GPU, atau src/api_putar_ulang.py).
//  2. Fallback: bila backend mati, terlalu lama, atau galat 5xx, jawab NOT_ENOUGH_EVIDENCE (abstain),
//     demo tidak pernah crash.
//  3. Log dan trace: setiap permintaan dicatat ke runs/demo/log_<tanggal>.jsonl (tidak di-commit).

import { appendFile, mkdir } from "node:fs/promises";
import path from "node:path";
import type { ContohKlaim, HasilPeriksa, InfoSistem } from "@/lib/jenis";
import { BATAS_DATA_BAWAAN, KONFIGURASI_BAWAAN } from "@/lib/format";

export const ALAMAT_API = (process.env.CEKJABAT_API_URL || "http://127.0.0.1:8000").replace(/\/$/, "");
const BATAS_WAKTU_MS = Number(process.env.CEKJABAT_TIMEOUT_MS || 180_000);
const FOLDER_LOG = process.env.CEKJABAT_LOG_DIR || path.resolve(process.cwd(), "..", "..", "runs", "demo");

// Contoh cadangan bila backend tidak bisa dihubungi (sama dengan CONTOH di src/api.py).
const CONTOH_CADANGAN: ContohKlaim[] = [
  { klaim: "Gubernur Jawa Tengah dijabat oleh Ganjar Pranowo.", as_of: "2025-07-15" },
  { klaim: "Kepala Badan Gizi Nasional dijabat oleh Sudaryono.", as_of: "2026-11-01" },
  { klaim: "Tjahjo Kumolo adalah Menteri Dalam Negeri.", as_of: "2019-07-23" },
];

export interface IsiPeriksa {
  klaim: string;
  as_of: string;
  konfigurasi?: string;
  sertakan_jejak?: boolean;
}

function tanggalLokal(d: Date): string {
  const p = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`;
}

export async function tulisLog(baris: Record<string, unknown>): Promise<void> {
  try {
    const sekarang = new Date();
    await mkdir(FOLDER_LOG, { recursive: true });
    const isi = JSON.stringify({ waktu: sekarang.toISOString(), ...baris }) + "\n";
    await appendFile(path.join(FOLDER_LOG, `log_${tanggalLokal(sekarang)}.jsonl`), isi, "utf8");
  } catch (e) {
    // log gagal tidak boleh menggagalkan demo
    console.error("Gagal menulis log demo:", e);
  }
}

export function buatFallback(isi: IsiPeriksa, sebab: string, latensi: number): HasilPeriksa {
  return {
    verdict: "NOT_ENOUGH_EVIDENCE",
    alasan: `Sistem pemeriksa tidak dapat dipakai saat ini (${sebab}). Demo memilih abstain daripada menebak.`,
    confidence: 0,
    as_of: isi.as_of,
    klaim: isi.klaim,
    klaim_dinormalisasi: null,
    klaim_terurai: {},
    di_luar_cakupan: false,
    bukti_mendukung: [],
    bukti_membantah: [],
    periode: [],
    agen: { dipicu: false, pemicu: [], langkah: [] },
    konfigurasi_diminta: isi.konfigurasi || "b6_mitigasi",
    konfigurasi_dipakai: "fallback",
    fallback: [`fallback UI: ${sebab}`],
    latensi_detik: Math.round(latensi * 100) / 100,
    batas_data: BATAS_DATA_BAWAAN,
    jejak: null,
    sumber: "fallback_ui",
    sumber_run: null,
  };
}

/** Hasil: { status, body }. status 422 diteruskan apa adanya (pesan validasi); galat lain -> fallback 200. */
export async function periksaKeBackend(isi: IsiPeriksa): Promise<{ status: number; body: unknown }> {
  const t0 = performance.now();
  const idLog = crypto.randomUUID();
  const detik = () => (performance.now() - t0) / 1000;
  let status = 0;
  let sebab = "";
  try {
    const res = await fetch(`${ALAMAT_API}/periksa`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(isi),
      signal: AbortSignal.timeout(BATAS_WAKTU_MS),
      cache: "no-store",
    });
    status = res.status;
    const teks = await res.text();
    if (res.status === 422) {
      await tulisLog({ id_log: idLog, klaim: isi.klaim, as_of: isi.as_of, konfigurasi_diminta: isi.konfigurasi,
        status_http: 422, sumber: "validasi", latensi_detik: detik() });
      return { status: 422, body: JSON.parse(teks) };
    }
    if (res.ok) {
      const hasil = JSON.parse(teks) as HasilPeriksa;
      hasil.sumber = hasil.sumber || "langsung";
      await tulisLog({
        id_log: idLog, klaim: isi.klaim, as_of: isi.as_of, konfigurasi_diminta: isi.konfigurasi,
        konfigurasi_dipakai: hasil.konfigurasi_dipakai, verdict: hasil.verdict, confidence: hasil.confidence,
        sumber: hasil.sumber, sumber_run: hasil.sumber_run ?? null, fallback: hasil.fallback,
        jumlah_bukti: hasil.bukti_mendukung.length + hasil.bukti_membantah.length,
        langkah_agen: hasil.agen?.langkah?.length ?? 0, latensi_backend_detik: hasil.latensi_detik,
        latensi_detik: detik(), status_http: status, alamat_api: ALAMAT_API,
      });
      return { status: 200, body: { ...hasil, id_log: idLog } };
    }
    sebab = `backend menjawab HTTP ${res.status}`;
  } catch (e) {
    const nama = e instanceof Error ? e.name : "Error";
    sebab = nama === "TimeoutError" ? `backend tidak menjawab dalam ${BATAS_WAKTU_MS / 1000} detik`
      : `backend tidak dapat dihubungi di ${ALAMAT_API}`;
  }
  const hasil = buatFallback(isi, sebab, detik());
  await tulisLog({ id_log: idLog, klaim: isi.klaim, as_of: isi.as_of, konfigurasi_diminta: isi.konfigurasi,
    konfigurasi_dipakai: "fallback", verdict: hasil.verdict, sumber: "fallback_ui", fallback: hasil.fallback,
    latensi_detik: detik(), status_http: status || null, alamat_api: ALAMAT_API });
  return { status: 200, body: { ...hasil, id_log: idLog } };
}

export async function ambilInfo(): Promise<InfoSistem> {
  try {
    const res = await fetch(`${ALAMAT_API}/kesehatan`, { signal: AbortSignal.timeout(4000), cache: "no-store" });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const k = await res.json();
    return {
      tersambung: true,
      mode: k.mode === "putar_ulang" ? "putar_ulang" : "langsung",
      konfigurasi: k.konfigurasi_tersedia || KONFIGURASI_BAWAAN,
      konfigurasi_dimuat: k.konfigurasi_dimuat || [],
      sedang_memproses: Boolean(k.sedang_memproses),
      batas_data: k.batas_data || BATAS_DATA_BAWAAN,
      alamat_api: ALAMAT_API,
    };
  } catch (e) {
    return {
      tersambung: false, mode: "tidak_tersambung", konfigurasi: KONFIGURASI_BAWAAN, konfigurasi_dimuat: [],
      sedang_memproses: false, batas_data: BATAS_DATA_BAWAAN, alamat_api: ALAMAT_API,
      galat: e instanceof Error ? e.message : String(e),
    };
  }
}

export async function ambilContoh(): Promise<ContohKlaim[]> {
  try {
    const res = await fetch(`${ALAMAT_API}/contoh`, { signal: AbortSignal.timeout(4000), cache: "no-store" });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const d = await res.json();
    return Array.isArray(d) && d.length ? d : CONTOH_CADANGAN;
  } catch {
    return CONTOH_CADANGAN;
  }
}
