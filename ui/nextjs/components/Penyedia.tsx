"use client";

// Data bersama semua halaman: status backend, contoh klaim, riwayat, isian form, hasil terakhir.
// Disimpan di context supaya tidak hilang saat pindah halaman.

import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import type { ContohKlaim, HasilPeriksa, InfoSistem, ItemRiwayat } from "@/lib/jenis";
import { BATAS_DATA_BAWAAN, KONFIGURASI_BAWAAN } from "@/lib/format";

const KUNCI_RIWAYAT = "cekjabat_riwayat";
const BATAS_RIWAYAT = 20;

export interface Isian {
  klaim: string;
  as_of: string;
  konfigurasi: string;
}

interface NilaiPenyedia {
  info: InfoSistem | null;
  muatUlangInfo: () => void;
  contoh: ContohKlaim[];
  riwayat: ItemRiwayat[];
  tambahRiwayat: (r: Omit<ItemRiwayat, "waktu">) => void;
  hapusRiwayat: () => void;
  isian: Isian;
  setIsian: (i: Partial<Isian>) => void;
  hasilTerakhir: HasilPeriksa | null;
  setHasilTerakhir: (h: HasilPeriksa | null) => void;
}

const Konteks = createContext<NilaiPenyedia | null>(null);

export function usePenyedia(): NilaiPenyedia {
  const k = useContext(Konteks);
  if (!k) throw new Error("usePenyedia harus dipakai di dalam <Penyedia>");
  return k;
}

export function Penyedia({ children }: { children: React.ReactNode }) {
  const [info, setInfo] = useState<InfoSistem | null>(null);
  const [contoh, setContoh] = useState<ContohKlaim[]>([]);
  const [riwayat, setRiwayat] = useState<ItemRiwayat[]>([]);
  const [isian, setIsianPenuh] = useState<Isian>({ klaim: "", as_of: BATAS_DATA_BAWAAN, konfigurasi: "b6_mitigasi" });
  const [hasilTerakhir, setHasilTerakhir] = useState<HasilPeriksa | null>(null);

  const muatUlangInfo = useCallback(() => {
    fetch(`${process.env.NEXT_PUBLIC_BASE_PATH ?? ""}/api/kesehatan`, { cache: "no-store" })
      .then((r) => r.json())
      .then((d: InfoSistem) => {
        setInfo(d);
        // pastikan konfigurasi terpilih tersedia di backend ini
        setIsianPenuh((i) => (d.konfigurasi[i.konfigurasi] ? i
          : { ...i, konfigurasi: Object.keys(d.konfigurasi).includes("b6_mitigasi") ? "b6_mitigasi" : Object.keys(d.konfigurasi)[0] }));
      })
      .catch(() => setInfo({
        tersambung: false, mode: "tidak_tersambung", konfigurasi: KONFIGURASI_BAWAAN, konfigurasi_dimuat: [],
        sedang_memproses: false, batas_data: BATAS_DATA_BAWAAN, alamat_api: "?", galat: "route /api/kesehatan gagal",
      }));
  }, []);

  useEffect(() => {
    muatUlangInfo();
    fetch(`${process.env.NEXT_PUBLIC_BASE_PATH ?? ""}/api/contoh`).then((r) => r.json()).then(setContoh).catch(() => setContoh([]));
    // riwayat dibaca setelah hidrasi (server tidak punya localStorage)
    queueMicrotask(() => {
      try {
        setRiwayat(JSON.parse(localStorage.getItem(KUNCI_RIWAYAT) || "[]"));
      } catch {
        setRiwayat([]);
      }
    });
    // status backend dicek ulang tiap 30 detik (mis. GPU sedang memproses)
    const t = setInterval(muatUlangInfo, 30_000);
    return () => clearInterval(t);
  }, [muatUlangInfo]);

  const tambahRiwayat = useCallback((r: Omit<ItemRiwayat, "waktu">) => {
    setRiwayat((lama) => {
      const baru = [{ ...r, waktu: new Date().toISOString() }, ...lama].slice(0, BATAS_RIWAYAT);
      localStorage.setItem(KUNCI_RIWAYAT, JSON.stringify(baru));
      return baru;
    });
  }, []);

  const hapusRiwayat = useCallback(() => {
    localStorage.removeItem(KUNCI_RIWAYAT);
    setRiwayat([]);
  }, []);

  const setIsian = useCallback((i: Partial<Isian>) => setIsianPenuh((lama) => ({ ...lama, ...i })), []);

  const nilai = useMemo(() => ({
    info, muatUlangInfo, contoh, riwayat, tambahRiwayat, hapusRiwayat, isian, setIsian, hasilTerakhir, setHasilTerakhir,
  }), [info, muatUlangInfo, contoh, riwayat, tambahRiwayat, hapusRiwayat, isian, setIsian, hasilTerakhir]);

  return <Konteks.Provider value={nilai}>{children}</Konteks.Provider>;
}
