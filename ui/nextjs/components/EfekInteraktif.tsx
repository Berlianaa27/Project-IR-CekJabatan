"use client";

// Efek glossy global yang halus: kilau tipis mengikuti kursor.
// Posisi kursor disimpan di --mx / --my pada elemen kaca, nav, bukti, dan tombol utama;
// CSS memakai nilai ini untuk sorotan cahaya yang lembut.
// Memakai event delegation di document, jadi berlaku juga untuk elemen yang dirender React belakangan.

import { useEffect } from "react";

export function EfekInteraktif() {
  useEffect(() => {
    const simpanPosisi = (el: HTMLElement, ev: PointerEvent) => {
      const r = el.getBoundingClientRect();
      el.style.setProperty("--mx", `${ev.clientX - r.left}px`);
      el.style.setProperty("--my", `${ev.clientY - r.top}px`);
    };

    const gerak = (ev: PointerEvent) => {
      const target = ev.target as HTMLElement | null;
      if (!target?.closest) return;
      const kecil = target.closest<HTMLElement>(".nav, .bukti, .tombol-utama");
      if (kecil) simpanPosisi(kecil, ev);
      const kaca = target.closest<HTMLElement>(".kaca");
      if (kaca) simpanPosisi(kaca, ev);
    };

    document.addEventListener("pointermove", gerak);
    return () => document.removeEventListener("pointermove", gerak);
  }, []);
  return null;
}
