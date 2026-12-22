"use client";

// Hook dan fungsi bantu khusus browser.

import { useEffect, useRef, useState, useSyncExternalStore } from "react";

/** Nilai atribut data-* di <html> (diisi inline script di layout sebelum halaman digambar).
 *  Server dan hidrasi memakai nilai bawaan, lalu React membaca nilai asli tanpa galat hidrasi. */
export function useAtributHtml(nama: "tema" | "sidebar", bawaan: string): string {
  return useSyncExternalStore(
    (ubah) => {
      const pengamat = new MutationObserver(ubah);
      pengamat.observe(document.documentElement, { attributes: true, attributeFilter: [`data-${nama}`] });
      return () => pengamat.disconnect();
    },
    () => document.documentElement.dataset[nama] || bawaan,
    () => bawaan,
  );
}

export type KeadaanSidebar = "lebar" | "ringkas" | "sembunyi";

let sidebarTerakhir: Exclude<KeadaanSidebar, "sembunyi"> = "lebar";

export function aturSidebar(keadaan: KeadaanSidebar) {
  if (keadaan !== "sembunyi") sidebarTerakhir = keadaan;
  document.documentElement.dataset.sidebar = keadaan;
  localStorage.setItem("cekjabat_sidebar", keadaan);
}

export function munculkanSidebar() {
  aturSidebar(sidebarTerakhir);
}

export function alihSembunyiSidebar() {
  const kini = document.documentElement.dataset.sidebar;
  if (kini === "sembunyi") munculkanSidebar();
  else aturSidebar("sembunyi");
}

/** Angka yang "menghitung naik" dari 0 ke target saat target berubah. */
export function useHitungNaik(target: number | null, desimal = 0): string {
  const [nilai, setNilai] = useState<string>(target === null ? "–" : (0).toFixed(desimal));
  const bingkai = useRef<number>(0);
  useEffect(() => {
    if (target === null || !Number.isFinite(target)) {
      bingkai.current = requestAnimationFrame(() => setNilai("–"));
      return () => cancelAnimationFrame(bingkai.current);
    }
    const mulai = performance.now();
    const lama = 650;
    const langkah = (t: number) => {
      const p = Math.min(1, (t - mulai) / lama);
      const mudah = 1 - Math.pow(1 - p, 3);
      setNilai((target * mudah).toFixed(desimal));
      if (p < 1) bingkai.current = requestAnimationFrame(langkah);
    };
    bingkai.current = requestAnimationFrame(langkah);
    return () => cancelAnimationFrame(bingkai.current);
  }, [target, desimal]);
  return nilai;
}

/** Detik yang sudah berjalan selama `aktif` true (untuk status "Memeriksa… 23 dtk"). */
export function useDetikBerjalan(aktif: boolean): number {
  const [detik, setDetik] = useState(0);
  useEffect(() => {
    if (!aktif) return;
    const mulai = performance.now();
    const t = setInterval(() => setDetik(Math.floor((performance.now() - mulai) / 1000)), 250);
    return () => { clearInterval(t); setDetik(0); };
  }, [aktif]);
  return detik;
}
