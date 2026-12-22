"use client";

// Kerangka semua halaman: latar, sidebar (lebar / ringkas / jatuh), topbar (status, jam, saklar tema), footer.

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useLayoutEffect, useState } from "react";
import { EfekInteraktif, resetGelombang } from "@/components/EfekInteraktif";
import { usePenyedia } from "@/components/Penyedia";
import { tanggalIndo } from "@/lib/format";
import { alihSembunyiSidebar, aturSidebar, munculkanSidebar, useAtributHtml } from "@/lib/klien";

const MENU = [
  { href: "/", judul: "Cek klaim", ikon: <><circle cx="11" cy="11" r="7" /><path d="m20 20-3.5-3.5" /></> },
  { href: "/bandingkan", judul: "Bandingkan sistem", ikon: <><rect x="3" y="4" width="7" height="16" rx="2" /><rect x="14" y="4" width="7" height="16" rx="2" /></> },
  { href: "/riwayat", judul: "Riwayat", ikon: <><path d="M3 12a9 9 0 1 0 3-6.7L3 8" /><path d="M3 3v5h5M12 7v5l3 2" /></> },
];

function judulHalaman(path: string) {
  if (path.startsWith("/bandingkan")) return "Bandingkan sistem";
  if (path.startsWith("/riwayat")) return "Riwayat";
  if (path.startsWith("/tentang")) return "Tentang";
  return "Cek klaim";
}

function Jam() {
  const [teks, setTeks] = useState("");
  useEffect(() => {
    const perbarui = () => {
      const s = new Date();
      setTeks(s.toLocaleDateString("id-ID", { weekday: "short", day: "numeric", month: "short" }) +
        " · " + s.toLocaleTimeString("id-ID", { hour: "2-digit", minute: "2-digit" }));
    };
    perbarui();
    const t = setInterval(perbarui, 30_000);
    return () => clearInterval(t);
  }, []);
  return <span>{teks}</span>;
}

function SaklarTema() {
  const tema = useAtributHtml("tema", "terang");

  // Mode dev: React Strict Mode bisa menghapus atribut yang dipasang inline script; pasang lagi.
  useLayoutEffect(() => {
    const el = document.documentElement;
    if (!el.dataset.tema) {
      el.dataset.tema = localStorage.getItem("cekjabat_tema") ||
        (matchMedia("(prefers-color-scheme: dark)").matches ? "gelap" : "terang");
    }
    if (!el.dataset.sidebar) el.dataset.sidebar = localStorage.getItem("cekjabat_sidebar") || "lebar";
  }, []);

  function ganti(ev: React.MouseEvent<HTMLButtonElement>) {
    const akar = document.documentElement;
    const baru = akar.dataset.tema === "gelap" ? "terang" : "gelap";
    const terapkan = () => {
      akar.dataset.tema = baru;
      localStorage.setItem("cekjabat_tema", baru);
    };
    // lingkaran tema menyebar dari saklar
    const r = ev.currentTarget.getBoundingClientRect();
    akar.style.setProperty("--tx", `${r.left + r.width / 2}px`);
    akar.style.setProperty("--ty", `${r.top + r.height / 2}px`);
    const dok = document as Document & { startViewTransition?: (cb: () => void) => unknown };
    if (dok.startViewTransition && !matchMedia("(prefers-reduced-motion: reduce)").matches) dok.startViewTransition(terapkan);
    else terapkan();
  }

  return (
    <button className="saklar-tema kaca-tipis" role="switch" aria-checked={tema === "gelap"} aria-label="Mode gelap" onClick={ganti}>
      <span className="saklar-ikon matahari"><svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="4" /><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" /></svg></span>
      <span className="saklar-ikon bulan"><svg viewBox="0 0 24 24"><path d="M20 14.5A8 8 0 0 1 9.5 4 8 8 0 1 0 20 14.5Z" /></svg></span>
      <span className="saklar-kenop" />
    </button>
  );
}

function StatusSistem() {
  const { info } = usePenyedia();
  if (!info) return <div className="status kaca-tipis"><span className="titik" />memeriksa backend…</div>;
  if (!info.tersambung) {
    return <div className="status kaca-tipis" title={`${info.alamat_api}: ${info.galat ?? ""}`}><span className="titik merah-nyala" />backend tidak tersambung · mode fallback</div>;
  }
  if (info.mode === "putar_ulang") {
    return <div className="status kaca-tipis" title={info.alamat_api}><span className="titik biru-nyala" />mode putar ulang · run tersimpan</div>;
  }
  return (
    <div className="status kaca-tipis" title={info.alamat_api}>
      <span className="titik hijau-nyala" />
      {info.sedang_memproses ? "sistem sedang memproses klaim lain…" : `sistem langsung · ${info.konfigurasi_dimuat.length ? "model dimuat" : "model dimuat saat dipakai"}`}
    </div>
  );
}

export function Shell({ children }: { children: React.ReactNode }) {
  const path = usePathname();
  const { riwayat, info } = usePenyedia();
  const sidebar = useAtributHtml("sidebar", "lebar");

  // pintasan keyboard Cmd/Ctrl + B: jatuhkan / naikkan sidebar
  useEffect(() => {
    const tombol = (ev: KeyboardEvent) => {
      if ((ev.metaKey || ev.ctrlKey) && ev.key.toLowerCase() === "b") {
        ev.preventDefault();
        alihSembunyiSidebar();
      }
    };
    document.addEventListener("keydown", tombol);
    return () => document.removeEventListener("keydown", tombol);
  }, []);

  // ganti keadaan sidebar -> gelombang di menu direset
  useEffect(() => { resetGelombang(document.getElementById("nav-utama")); }, [sidebar]);

  const bukaMenu = () => { if (sidebar === "ringkas") aturSidebar("lebar"); };

  return (
    <>
      <EfekInteraktif />
      <div className="latar" aria-hidden="true">
        <span className="gumpal g1" /><span className="gumpal g2" /><span className="gumpal g3" /><span className="gumpal g4" />
      </div>

      <aside className="sidebar kaca" id="sidebar">
        <div className="logo">
          <div className="logo-ikon"><svg viewBox="0 0 24 24"><path d="M12 2 3 6v2h18V6l-9-4ZM5 10v7M9.5 10v7M14.5 10v7M19 10v7M3 21h18M4 19h16" /></svg></div>
          <div className="teks-nav"><b>CekJabat</b><small>Cek fakta temporal</small></div>
        </div>

        <nav className="gelombang" data-sumbu="y" id="nav-utama">
          <p className="nav-judul">Utama</p>
          {MENU.map((m) => (
            <Link key={m.href} href={m.href} title={m.judul} onClick={bukaMenu}
              className={`nav ${path === m.href ? "aktif" : ""}`}>
              <svg viewBox="0 0 24 24">{m.ikon}</svg>
              <span className="teks-nav">{m.judul}</span>
              {m.href === "/riwayat" && <span className="lencana">{riwayat.length}</span>}
            </Link>
          ))}
          <p className="nav-judul">Info</p>
          <Link href="/tentang" title="Tentang" onClick={bukaMenu} className={`nav ${path === "/tentang" ? "aktif" : ""}`}>
            <svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="9" /><path d="M12 11v6M12 7.5v.5" /></svg>
            <span className="teks-nav">Tentang</span>
          </Link>
        </nav>

        <div className="kartu-mini teks-nav">
          <small>Korpus Wikipedia (id)</small>
          <b>356 dokumen</b>
          <small>Data per {tanggalIndo(info?.batas_data ?? "2026-12-13")}</small>
        </div>

        <button className="nav nav-sembunyi" title="Sembunyikan sidebar" onClick={() => aturSidebar("sembunyi")}>
          <svg viewBox="0 0 24 24"><path d="M12 4v12M6 10l6 6 6-6M5 20h14" /></svg>
          <span className="teks-nav">Sembunyikan</span>
        </button>
      </aside>

      <button className="titik-sidebar" title="Lebarkan / ciutkan sidebar" aria-label="Lebarkan atau ciutkan sidebar"
        onClick={() => aturSidebar(sidebar === "lebar" ? "ringkas" : "lebar")}>
        <svg viewBox="0 0 24 24"><path d="m10 6 6 6-6 6" /></svg>
      </button>

      <button className="tombol-muncul kaca" title="Tampilkan sidebar" aria-label="Tampilkan sidebar" onClick={munculkanSidebar}>
        <svg viewBox="0 0 24 24"><rect x="3" y="4" width="18" height="16" rx="3" /><path d="M9 4v16" /></svg>
      </button>

      <main id="isi">
        <header className="topbar">
          <div className="topbar-kiri">
            <button className="tombol-ikon kaca-tipis" title="Tampilkan / sembunyikan sidebar (⌘B)" aria-label="Tampilkan atau sembunyikan sidebar" onClick={alihSembunyiSidebar}>
              <svg viewBox="0 0 24 24"><rect x="3" y="4" width="18" height="16" rx="3" /><path d="M9 4v16" /></svg>
            </button>
            <div className="remah kaca-tipis">
              <span>CekJabat</span><span className="panah">›</span><b>{judulHalaman(path)}</b>
              <span className="titik-hijau" /><Jam />
            </div>
          </div>
          <div className="topbar-kanan">
            <StatusSistem />
            <SaklarTema />
          </div>
        </header>

        {children}

        <footer className="kaki">
          Data per {tanggalIndo(info?.batas_data ?? "2026-12-13")} · Sumber: Wikipedia bahasa Indonesia (CC BY-SA 4.0) ·
          Hasil bisa keliru, periksa bukti dan tautan revisinya.
        </footer>
      </main>
    </>
  );
}
