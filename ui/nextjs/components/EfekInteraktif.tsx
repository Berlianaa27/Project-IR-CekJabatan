"use client";

// Efek glossy global (sama dengan versi HTML lama):
//  a. Kilau mengikuti kursor  : posisi kursor disimpan di --mx / --my
//  b. Riak cahaya dari titik klik
//  c. Gelombang ala Dock Mac  : tombol di dalam elemen .gelombang mengembang di dekat kursor
// Memakai event delegation di document, jadi berlaku juga untuk elemen yang dirender React belakangan.

import { useEffect } from "react";

const PEMILIH_RIAK =
  ".kaca, .tombol-utama, .nav, .segmen button, .pemilih button, .contoh button, .tab-kecil button, .riwayat-item, .bukti";

function aturanGelombang(wadah: HTMLElement) {
  if (wadah.id === "nav-utama") {
    return document.documentElement.dataset.sidebar === "ringkas"
      ? { maks: 1.38, jangkau: 95, geser: 0 } // ikon saja: mengembang besar
      : { maks: 1.07, jangkau: 80, geser: 12 }; // dengan tulisan: mengembang + bergeser ke kanan
  }
  return { maks: 1.22, jangkau: 90, geser: -3 }; // tombol mendatar: mengembang + sedikit naik
}

function anak(wadah: HTMLElement): HTMLElement[] {
  return Array.from(wadah.querySelectorAll<HTMLElement>(":scope > button, :scope > a"));
}

export function resetGelombang(wadah: HTMLElement | null) {
  if (!wadah) return;
  anak(wadah).forEach((el) => {
    el.style.removeProperty("--skala");
    el.style.removeProperty("--geser-x");
    el.style.removeProperty("--geser-y");
    el.classList.remove("mengembang");
  });
}

export function EfekInteraktif() {
  useEffect(() => {
    const kurangiGerak = matchMedia("(prefers-reduced-motion: reduce)");
    let wadahAktif: HTMLElement | null = null;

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

      const wadah = target.closest<HTMLElement>(".gelombang");
      if (wadah !== wadahAktif) {
        resetGelombang(wadahAktif);
        wadahAktif = wadah;
      }
      if (!wadah || kurangiGerak.matches) return;
      const sumbuY = wadah.dataset.sumbu === "y";
      const { maks, jangkau, geser } = aturanGelombang(wadah);
      anak(wadah).forEach((el) => {
        const r = el.getBoundingClientRect();
        const pusat = sumbuY ? r.top + r.height / 2 : r.left + r.width / 2;
        const jarak = Math.abs((sumbuY ? ev.clientY : ev.clientX) - pusat);
        const halus = Math.sin((Math.max(0, 1 - jarak / jangkau) * Math.PI) / 2);
        el.style.setProperty("--skala", (1 + (maks - 1) * halus).toFixed(3));
        el.style.setProperty(sumbuY ? "--geser-x" : "--geser-y", `${(geser * halus).toFixed(1)}px`);
        el.classList.toggle("mengembang", halus > 0.05);
      });
    };

    const keluar = () => { resetGelombang(wadahAktif); wadahAktif = null; };

    const tekan = (ev: PointerEvent) => {
      const target = ev.target as HTMLElement | null;
      const el = target?.closest?.<HTMLElement>(PEMILIH_RIAK);
      if (!el || el.id === "sidebar" || target?.closest("textarea, input, select")) return;
      const r = el.getBoundingClientRect();
      const riak = document.createElement("span");
      riak.className = "riak";
      riak.style.left = `${ev.clientX - r.left}px`;
      riak.style.top = `${ev.clientY - r.top}px`;
      riak.style.setProperty("--besar", String(Math.ceil(Math.hypot(r.width, r.height) / 5)));
      el.appendChild(riak);
      riak.addEventListener("animationend", () => riak.remove());
    };

    document.addEventListener("pointermove", gerak);
    document.addEventListener("pointerdown", tekan);
    document.documentElement.addEventListener("pointerleave", keluar);
    return () => {
      document.removeEventListener("pointermove", gerak);
      document.removeEventListener("pointerdown", tekan);
      document.documentElement.removeEventListener("pointerleave", keluar);
    };
  }, []);
  return null;
}
