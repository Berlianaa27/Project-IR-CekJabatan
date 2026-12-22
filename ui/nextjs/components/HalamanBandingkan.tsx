"use client";

// Halaman Bandingkan: klaim sama diperiksa dua sistem (berurutan: A lalu B, karena satu GPU),
// lalu vonis, metrik, irisan bukti, dan bukti masing-masing ditampilkan berdampingan.

import { useEffect, useState } from "react";
import { usePenyedia } from "@/components/Penyedia";
import { DaftarBuktiSaja, KartuVonis } from "@/components/Hasil";
import type { Bukti, HasilPeriksa } from "@/lib/jenis";
import { labelPendek, persen, urutkanKonfigurasi } from "@/lib/format";
import { periksaKlaim } from "@/lib/periksa";

type Sisi = "a" | "b";

const PRESET: [string, string][] = [["b0", "b6_mitigasi"], ["b3", "b4"], ["b4", "b5"], ["b5", "b6_mitigasi"]];

function semuaBukti(h: HasilPeriksa): Bukti[] {
  return [...h.bukti_mendukung, ...h.bukti_membantah];
}

function BarisDuel({ judul, a, b, teksA, teksB, lebihBaik }: {
  judul: string; a: number; b: number; teksA: string; teksB: string; lebihBaik: "besar" | null;
}) {
  const [tumbuh, setTumbuh] = useState(false);
  useEffect(() => {
    const id = requestAnimationFrame(() => requestAnimationFrame(() => setTumbuh(true)));
    return () => cancelAnimationFrame(id);
  }, []);
  const maks = Math.max(a, b, 1e-9);
  const menang: Sisi | null = lebihBaik && a !== b ? (a > b ? "a" : "b") : null;
  const piala = (s: Sisi) => (menang === s ? <span className="piala">🏆</span> : null);
  return (
    <div className="duel-baris">
      <div className="duel-sisi a">
        <span className="duel-nilai">{piala("a")} {teksA}</span>
        <div className="duel-jalur"><div className="duel-batang" style={{ width: tumbuh ? `${(a / maks) * 100}%` : 0 }} /></div>
      </div>
      <div className="duel-tengah">{judul}</div>
      <div className="duel-sisi b">
        <div className="duel-jalur"><div className="duel-batang" style={{ width: tumbuh ? `${(b / maks) * 100}%` : 0 }} /></div>
        <span className="duel-nilai">{teksB} {piala("b")}</span>
      </div>
    </div>
  );
}

function Irisan({ a, b }: { a: HasilPeriksa; b: HasilPeriksa }) {
  const petaA = new Map(semuaBukti(a).map((x) => [x.doc_id, x]));
  const petaB = new Map(semuaBukti(b).map((x) => [x.doc_id, x]));
  const hanyaA = [...petaA.keys()].filter((d) => !petaB.has(d));
  const keduanya = [...petaA.keys()].filter((d) => petaB.has(d));
  const hanyaB = [...petaB.keys()].filter((d) => !petaA.has(d));
  const kolom = (kelas: string, judul: string, daftar: string[], peta: Map<string, Bukti>) => (
    <div className={`irisan-kolom ${kelas}`}>
      <h4><span>{judul}</span><span>{daftar.length}</span></h4>
      <div className="irisan-isi">
        {daftar.length ? daftar.map((d, i) => {
          const x = peta.get(d);
          const gaya = { animationDelay: `${0.3 + i * 0.05}s` };
          // doc_id tanpa tautan revisi = tidak ada di korpus (mis. B0 mengarang id dokumen)
          return x?.url_revisi
            ? <a key={d} href={x.url_revisi} target="_blank" rel="noopener noreferrer" title={x.judul ?? ""} style={gaya}>{d}</a>
            : <a key={d} title="tidak ada di korpus" style={{ ...gaya, opacity: 0.6, textDecoration: "line-through" }}>{d}</a>;
        }) : <span className="kecil">–</span>}
      </div>
    </div>
  );
  return (
    <div className="irisan">
      {kolom("a", "Hanya A", hanyaA, petaA)}
      {kolom("ab", "Keduanya", keduanya, petaA)}
      {kolom("b", "Hanya B", hanyaB, petaB)}
    </div>
  );
}

export function HalamanBandingkan() {
  const { info, contoh, isian, tambahRiwayat } = usePenyedia();
  const tersedia = urutkanKonfigurasi(Object.keys(info?.konfigurasi ?? {}));

  const [klaim, setKlaim] = useState(isian.klaim);
  const [asOf, setAsOf] = useState(isian.as_of);
  const [pilihan, setPilihan] = useState<Record<Sisi, string>>({ a: "", b: "" });
  const [tukar, setTukar] = useState(false);
  const [putar, setPutar] = useState(false);
  const [hasil, setHasil] = useState<Record<Sisi, HasilPeriksa | null>>({ a: null, b: null });
  const [memuat, setMemuat] = useState<Sisi | null>(null);
  const [galat, setGalat] = useState<string | null>(null);
  const [putaran, setPutaran] = useState(0);

  // pilihan bawaan (atau perbaiki bila konfigurasi tidak tersedia di backend ini)
  const a = tersedia.includes(pilihan.a) ? pilihan.a : tersedia.includes("b0") ? "b0" : tersedia.includes("b4") ? "b4" : tersedia[0] ?? "";
  const b = tersedia.includes(pilihan.b) ? pilihan.b : tersedia.includes("b6_mitigasi") ? "b6_mitigasi" : tersedia.at(-1) ?? "";
  const nama = (k: string) => info?.konfigurasi[k] ?? "";
  const presetTersedia = PRESET.filter(([x, y]) => tersedia.includes(x) && tersedia.includes(y));

  function tukarSistem() {
    setPutar((p) => !p);
    setTukar(true);
    setTimeout(() => { setPilihan({ a: b, b: a }); setTukar(false); }, 260);
  }

  async function kirim(ev: React.FormEvent) {
    ev.preventDefault();
    const k = klaim.trim();
    if (!k || !asOf || memuat) return;
    setGalat(null);
    setHasil({ a: null, b: null });
    setPutaran((p) => p + 1);
    try {
      setMemuat("a");
      const ha = await periksaKlaim(k, asOf, a);
      setHasil({ a: ha, b: null });
      setMemuat("b");
      const hb = await periksaKlaim(k, asOf, b);
      setHasil({ a: ha, b: hb });
      tambahRiwayat({ klaim: k, as_of: asOf, konfigurasi: `${labelPendek(a)} vs ${labelPendek(b)}`,
        verdict: ha.verdict === hb.verdict ? ha.verdict : "BERBEDA" });
    } catch (e) {
      setGalat(e instanceof Error ? e.message : String(e));
    } finally {
      setMemuat(null);
    }
  }

  const ha = hasil.a, hb = hasil.b;
  const tampil = Boolean(memuat || galat || ha);
  const sama = ha && hb ? ha.verdict === hb.verdict : null;

  return (
    <section className="halaman">
      <div className="sapaan">
        <span className="pil kaca-tipis"><span className="titik-oranye" />Klaim sama · dua sistem · hasil berdampingan</span>
        <h1>Adu dua sistem,<br /><em>siapa paling tepat?</em></h1>
        <p className="sub">Pilih dua konfigurasi, misalnya B0 (LLM polos) vs B6 (agentic). Keduanya diperiksa bergantian (A dulu, lalu B).</p>
      </div>

      <form className="kaca kartu form-banding" onSubmit={kirim}>
        <div className="baris-input">
          <div className="isi-sisa">
            <label className="label" htmlFor="b-klaim">Klaim</label>
            <input type="text" id="b-klaim" required maxLength={500} value={klaim} onChange={(e) => setKlaim(e.target.value)}
              placeholder="mis. Supratman Andi Agtas menjabat sebagai Menteri Hukum." />
          </div>
          <div>
            <label className="label" htmlFor="b-as-of">Tanggal (as_of)</label>
            <input type="date" id="b-as-of" required min="2014-01-01" max={info?.batas_data ?? "2026-12-13"}
              value={asOf} onChange={(e) => setAsOf(e.target.value)} />
          </div>
        </div>

        <div className={`arena ${tukar ? "tukar" : ""}`}>
          {(["a", "b"] as Sisi[]).map((sisi) => {
            const kode = sisi === "a" ? a : b;
            const pod = (
              <div className={`pod pod-${sisi}`} key={sisi}>
                <span className="pod-label">Sistem {sisi.toUpperCase()}</span>
                <div className="pod-kode loncat" key={kode}>{labelPendek(kode)}</div>
                <div className="pod-nama">{nama(kode)}</div>
                <div className="pemilih gelombang" data-sumbu="x">
                  {tersedia.map((k) => (
                    <button type="button" key={k} title={nama(k)} className={k === kode ? "aktif" : ""}
                      onClick={() => setPilihan({ a, b, [sisi]: k })}>{labelPendek(k)}</button>
                  ))}
                </div>
              </div>
            );
            if (sisi === "a") return pod;
            return [
              <button type="button" key="vs" title="Tukar sistem A dan B" aria-label="Tukar sistem A dan B" onClick={tukarSistem}
                className={`orb-vs ${putar ? "putar" : ""} ${memuat ? "putar-terus" : ""}`}>
                <span className="orb-teks">VS</span>
                <svg viewBox="0 0 24 24"><path d="M7 7h11l-3-3M17 17H6l3 3" /></svg>
              </button>,
              pod,
            ];
          })}
        </div>

        <div className="baris-tombol">
          <div className="contoh gelombang" data-sumbu="x">
            {presetTersedia.map(([x, y]) => (
              <button type="button" key={`${x}-${y}`} onClick={() => setPilihan({ a: x, b: y })}>
                {labelPendek(x)} vs {labelPendek(y)}
              </button>
            ))}
            {contoh.slice(0, 2).map((c, i) => (
              <button type="button" key={`c${i}`} title={c.klaim} onClick={() => { setKlaim(c.klaim); setAsOf(c.as_of); }}>
                Contoh {i + 1}
              </button>
            ))}
          </div>
          <button className="tombol-utama" type="submit" disabled={Boolean(memuat) || !a || !b}>
            <span>{memuat ? `Memeriksa ${memuat.toUpperCase()}…` : "Bandingkan"}</span>
            <svg viewBox="0 0 24 24"><path d="M5 12h14M13 6l6 6-6 6" /></svg>
          </button>
        </div>
      </form>

      {tampil && (
        <div className="hasil-banding" key={putaran}>
          {sama !== null && ha && hb && (
            <div className={`kesepakatan ${sama ? "sama" : "beda"}`}>
              <span className="kesepakatan-ikon">{sama ? "✓" : "⚡"}</span>
              <div>
                <b>{sama ? "Sepakat" : "Berbeda pendapat"}</b>
                <small>{sama ? `Kedua sistem memberi vonis ${ha.verdict.replaceAll("_", " ")}.`
                  : `A: ${ha.verdict.replaceAll("_", " ")} · B: ${hb.verdict.replaceAll("_", " ")}`}</small>
              </div>
            </div>
          )}

          <div className="grid dua">
            <KartuVonis hasil={ha} memuat={memuat === "a"} galat={memuat ? null : (!ha ? galat : null)}
              label="Sistem A" kelasTambahan="vonis-sisi sisi-a" />
            <KartuVonis hasil={hb} memuat={memuat === "b"} galat={memuat ? null : (ha && !hb ? galat : null)}
              label={memuat === "a" ? "Sistem B · menunggu A selesai" : "Sistem B"} kelasTambahan="vonis-sisi sisi-b" tunda={0.08} />
          </div>

          {ha && hb && (
            <>
              <div className="kaca kartu muncul-hasil" style={{ "--tunda": "0.15s", marginBottom: 18 } as React.CSSProperties}>
                <div className="kepala-kartu"><h3>Adu metrik</h3><span className="kecil">🏆 = lebih unggul</span></div>
                <div className="duel">
                  <BarisDuel judul="Confidence" a={persen(ha.confidence)} b={persen(hb.confidence)}
                    teksA={`${persen(ha.confidence)}%`} teksB={`${persen(hb.confidence)}%`} lebihBaik="besar" />
                  <BarisDuel judul="Kecepatan" a={1 / Math.max(ha.latensi_detik, 0.001)} b={1 / Math.max(hb.latensi_detik, 0.001)}
                    teksA={`${ha.latensi_detik.toFixed(1)} dtk`} teksB={`${hb.latensi_detik.toFixed(1)} dtk`} lebihBaik="besar" />
                  <BarisDuel judul="Bukti dikutip" a={semuaBukti(ha).length} b={semuaBukti(hb).length}
                    teksA={String(semuaBukti(ha).length)} teksB={String(semuaBukti(hb).length)} lebihBaik={null} />
                  <BarisDuel judul="Masa jabatan terbaca" a={ha.periode.length} b={hb.periode.length}
                    teksA={String(ha.periode.length)} teksB={String(hb.periode.length)} lebihBaik={null} />
                </div>
              </div>

              <div className="kaca kartu muncul-hasil" style={{ "--tunda": "0.22s", marginBottom: 18 } as React.CSSProperties}>
                <div className="kepala-kartu"><h3>Irisan bukti</h3><span className="kecil">dokumen yang dikutip tiap sistem</span></div>
                <Irisan a={ha} b={hb} />
              </div>

              <div className="grid dua">
                {([["A", ha, 0.29], ["B", hb, 0.36]] as const).map(([s, h, t]) => (
                  <div className="kaca kartu muncul-hasil" key={s} style={{ "--tunda": `${t}s` } as React.CSSProperties}>
                    <h3>Bukti sistem {s} · {labelPendek(h.konfigurasi_dipakai)}</h3>
                    <p className="kecil">{h.alasan}</p>
                    <div className="daftar-bukti"><DaftarBuktiSaja daftar={semuaBukti(h)} kosong="Tidak ada bukti dikutip." /></div>
                  </div>
                ))}
              </div>
            </>
          )}
        </div>
      )}
    </section>
  );
}
