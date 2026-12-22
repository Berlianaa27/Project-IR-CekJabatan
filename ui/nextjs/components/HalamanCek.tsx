"use client";

// Halaman utama: form klaim + tanggal + pilihan sistem, lalu hasil lengkap.

import { useState } from "react";
import { usePenyedia } from "@/components/Penyedia";
import {
  Jejak, KartuBukti, KartuVonis, KlaimDiurai, LangkahAgen, PitaPeringatan, TimelinePeriode, UbinBaris,
} from "@/components/Hasil";
import { labelPendek, tanggalIndo, urutkanKonfigurasi } from "@/lib/format";
import { periksaKlaim } from "@/lib/periksa";

export function HalamanCek() {
  const { info, contoh, isian, setIsian, hasilTerakhir, setHasilTerakhir, tambahRiwayat } = usePenyedia();
  const [memuat, setMemuat] = useState(false);
  const [galat, setGalat] = useState<string | null>(null);
  const [putaran, setPutaran] = useState(0); // kunci animasi: naik setiap hasil baru

  const daftarKonfig = urutkanKonfigurasi(Object.keys(info?.konfigurasi ?? {}));

  async function kirim(ev: React.FormEvent) {
    ev.preventDefault();
    const klaim = isian.klaim.trim();
    if (!klaim || !isian.as_of || memuat) return;
    setMemuat(true);
    setGalat(null);
    try {
      const h = await periksaKlaim(klaim, isian.as_of, isian.konfigurasi);
      setHasilTerakhir(h);
      setPutaran((p) => p + 1);
      tambahRiwayat({ klaim, as_of: isian.as_of, konfigurasi: labelPendek(isian.konfigurasi), verdict: h.verdict });
    } catch (e) {
      setGalat(e instanceof Error ? e.message : String(e));
    } finally {
      setMemuat(false);
    }
  }

  const h = memuat || galat ? null : hasilTerakhir;

  return (
    <section className="halaman">
      <div className="sapaan">
        <span className="pil kaca-tipis"><span className="titik-oranye" />Wikipedia bahasa Indonesia · revisi terkunci</span>
        <h1>Cek fakta jabatan,<br /><em>kapan pun waktunya.</em></h1>
        <p className="sub">Tulis klaim &quot;X menjabat Y&quot;, pilih tanggal, dan lihat apakah korpus mendukung, membantah, atau belum cukup bukti.</p>
      </div>

      <div className="grid">
        <form className="kaca kartu input-kartu" onSubmit={kirim}>
          <label className="label" htmlFor="klaim">Klaim</label>
          <textarea id="klaim" rows={3} required maxLength={500} value={isian.klaim}
            placeholder="mis. Supratman Andi Agtas menjabat sebagai Menteri Hukum."
            onChange={(e) => setIsian({ klaim: e.target.value })} />

          <div className="baris-input">
            <div>
              <label className="label" htmlFor="as-of">Tanggal (as_of)</label>
              <input type="date" id="as-of" required min="2014-01-01" max={info?.batas_data ?? "2026-12-13"}
                value={isian.as_of} onChange={(e) => setIsian({ as_of: e.target.value })} />
            </div>
            <div className="isi-sisa">
              <label className="label">Sistem</label>
              <div className="segmen gelombang" data-sumbu="x">
                {daftarKonfig.map((k) => (
                  <button type="button" key={k} title={info?.konfigurasi[k]}
                    className={isian.konfigurasi === k ? "aktif" : ""} onClick={() => setIsian({ konfigurasi: k })}>
                    {labelPendek(k)}
                  </button>
                ))}
              </div>
            </div>
          </div>
          <p className="kecil">{info?.konfigurasi[isian.konfigurasi] ?? ""}</p>

          <div className="baris-tombol">
            <div className="contoh gelombang" data-sumbu="x">
              {contoh.slice(0, 4).map((c, i) => (
                <button type="button" key={i} title={`${c.klaim} (per ${tanggalIndo(c.as_of)})`}
                  onClick={() => setIsian({ klaim: c.klaim, as_of: c.as_of })}>
                  Contoh {i + 1}
                </button>
              ))}
            </div>
            <button className="tombol-utama" type="submit" disabled={memuat}>
              <span>{memuat ? "Memeriksa…" : "Periksa"}</span>
              <svg viewBox="0 0 24 24"><path d="M5 12h14M13 6l6 6-6 6" /></svg>
            </button>
          </div>
        </form>

        <KartuVonis key={`v${putaran}`} hasil={h} memuat={memuat} galat={galat} />
      </div>

      <div key={`h${putaran}`} className="tumpukan">
        {h && <PitaPeringatan hasil={h} onPilihSaran={(c) => setIsian({ klaim: c.klaim, as_of: c.as_of })} />}
        <UbinBaris hasil={h} />
        <div className="grid grid-bawah">
          <KlaimDiurai hasil={h} />
          <KartuBukti hasil={h} />
        </div>
        {h && <TimelinePeriode hasil={h} />}
        {h && <LangkahAgen hasil={h} />}
        {h && <Jejak hasil={h} />}
      </div>
    </section>
  );
}
