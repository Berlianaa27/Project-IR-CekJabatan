"use client";

// Komponen tampilan hasil pemeriksaan: kartu vonis, ubin angka, pita peringatan, klaim diurai,
// bukti (tab), timeline masa jabatan, langkah agen B6, dan jejak JSON.
// Animasi muncul diputar ulang dengan memberi `key` baru pada pembungkus setiap hasil berganti.

import { useState } from "react";
import type { Bukti, HasilPeriksa, Periode } from "@/lib/jenis";
import type { ContohKlaim } from "@/lib/jenis";
import {
  LABEL_SUMBER, TEKS_VONIS, keTahun, labelPendek, persen, sumberJawaban, tanggalIndo, tanpaJawabanTersimpan,
} from "@/lib/format";
import { useDetikBerjalan, useHitungNaik } from "@/lib/klien";

// Ikon garis sederhana (stroke mengikuti warna teks) – pengganti emoji agar tampilan lebih tenang.
const PATH_IKON: Record<string, React.ReactNode> = {
  cek: <path d="M20 6 9 17l-5-5" />,
  silang: <path d="M18 6 6 18M6 6l12 12" />,
  jam: <><circle cx="12" cy="12" r="9" /><path d="M12 7v5l3 2" /></>,
  langkah: <path d="M4 6h10M4 12h16M4 18h7" />,
  mundur: <><path d="M3 12a9 9 0 1 0 3-6.7" /><path d="M3 4v5h5" /></>,
  peringatan: <><path d="M12 3 2 20h20L12 3Z" /><path d="M12 10v4M12 17h.01" /></>,
  kompas: <><circle cx="12" cy="12" r="9" /><path d="m15.5 8.5-2 5-5 2 2-5 5-2Z" /></>,
  tanya: <><circle cx="12" cy="12" r="9" /><path d="M9.6 9.3a2.5 2.5 0 0 1 4.8.9c0 1.7-2.4 2.3-2.4 3.8M12 17h.01" /></>,
};

// Ikon di depan judul vonis.
const IKON_VONIS: Record<string, string> = { SUPPORTED: "cek", REFUTED: "silang", NOT_ENOUGH_EVIDENCE: "tanya" };

function Ikon({ nama }: { nama: string }) {
  return (
    <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" strokeWidth="2"
      strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">{PATH_IKON[nama]}</svg>
  );
}

// ---------------------------------------------------------------------------
// Kartu vonis + cincin confidence
// ---------------------------------------------------------------------------

export function Cincin({ nilai }: { nilai: number | null }) {
  const teks = useHitungNaik(nilai);
  return (
    <div className="cincin" style={{ "--nilai": nilai ?? 0 } as React.CSSProperties}>
      <div><b key={String(nilai)}>{nilai === null ? "–" : `${teks}%`}</b><small>confidence</small></div>
    </div>
  );
}

export function LencanaSumber({ hasil }: { hasil: HasilPeriksa }) {
  const s = sumberJawaban(hasil);
  return <span className={`lencana-sumber ${s}`}>{LABEL_SUMBER[s]}</span>;
}

interface PropVonis {
  hasil: HasilPeriksa | null;
  memuat?: boolean;
  galat?: string | null;
  label?: string; // mis. "Sistem A"
  kelasTambahan?: string;
  tunda?: number;
}

export function KartuVonis({ hasil, memuat, galat, label, kelasTambahan = "", tunda = 0 }: PropVonis) {
  const detik = useDetikBerjalan(Boolean(memuat));
  const gaya = { "--tunda": `${tunda}s` } as React.CSSProperties;

  if (memuat) {
    return (
      <div className={`kaca kartu vonis memuat ${kelasTambahan}`} style={gaya}>
        <div className="vonis-teks">
          <span className="pil kecil">{label ?? "memeriksa"}</span>
          <h2>Memeriksa…</h2>
          <p>Mencari bukti di korpus. B6 bisa butuh 20–100 detik per klaim.</p>
          <div className="tunggu"><div className="tunggu-batang"><span /></div>{detik} dtk</div>
        </div>
        <Cincin nilai={null} />
      </div>
    );
  }
  if (galat) {
    return (
      <div className={`kaca kartu vonis NOT_ENOUGH_EVIDENCE ${kelasTambahan}`} style={gaya}>
        <div className="vonis-teks">
          <span className="pil kecil">{label ?? "galat"}</span>
          <h2>Gagal memeriksa</h2>
          <p>{galat}</p>
        </div>
        <Cincin nilai={null} />
      </div>
    );
  }
  if (!hasil) {
    return (
      <div className={`kaca kartu vonis kosong ${kelasTambahan}`} style={gaya}>
        <div className="vonis-teks">
          <span className="pil kecil">{label ?? "menunggu klaim"}</span>
          <h2>Belum ada vonis</h2>
          <p>Hasil pemeriksaan akan muncul di sini.</p>
        </div>
        <Cincin nilai={null} />
      </div>
    );
  }
  if (tanpaJawabanTersimpan(hasil)) {
    return (
      <div className={`kaca kartu vonis kosong muncul-hasil ${kelasTambahan}`} style={gaya}>
        <div className="vonis-teks">
          <span className="pil kecil">{label ? `${label} · ` : ""}{labelPendek(hasil.konfigurasi_diminta)}<LencanaSumber hasil={hasil} /></span>
          <h2>Belum ada jawaban tersimpan</h2>
          <p>Klaim dengan tanggal ini belum pernah dijalankan sistem, jadi tidak ada vonis untuk diputar ulang.</p>
          <p className="kecil">Pilih klaim mirip di bawah, atau jalankan sistem langsung (GPU) untuk klaim bebas.</p>
        </div>
        <Cincin nilai={null} />
      </div>
    );
  }
  const [judul, ket] = TEKS_VONIS[hasil.verdict] ?? TEKS_VONIS.NOT_ENOUGH_EVIDENCE;
  return (
    <div className={`kaca kartu vonis ${hasil.verdict} muncul-hasil ${kelasTambahan}`} style={gaya}>
      <div className="vonis-teks">
        <span className="pil kecil">
          {label ? `${label} · ` : ""}{labelPendek(hasil.konfigurasi_dipakai)}
          <LencanaSumber hasil={hasil} />
        </span>
        <h2 className="vonis-judul">
          <span className="vonis-ikon"><Ikon nama={IKON_VONIS[hasil.verdict] ?? "tanya"} /></span>
          {judul}
        </h2>
        <p>{ket}</p>
        <p className="kecil">Berlaku per {tanggalIndo(hasil.as_of)} · data per {tanggalIndo(hasil.batas_data)}</p>
      </div>
      <Cincin nilai={persen(hasil.confidence)} />
    </div>
  );
}

// ---------------------------------------------------------------------------
// Pita peringatan (fallback, di luar cakupan, putar ulang)
// ---------------------------------------------------------------------------

export function PitaPeringatan({ hasil, onPilihSaran }: { hasil: HasilPeriksa; onPilihSaran?: (c: ContohKlaim) => void }) {
  const s = sumberJawaban(hasil);
  if (tanpaJawabanTersimpan(hasil)) {
    const saran = hasil.saran ?? [];
    return (
      <div className="pita biru muncul-hasil">
        <span className="pita-ikon"><Ikon nama="mundur" /></span>
        <div>
          <b>Mode putar ulang hanya punya jawaban untuk klaim yang pernah dijalankan</b> (klaim dev, test, dan manual,
          dengan kalimat dan tanggal yang sama). Klaim ini tidak ada di sana, jadi sistem tidak memberi vonis.
          {saran.length > 0 ? (
            <>
              <div style={{ marginTop: 8 }}>Klaim mirip yang punya jawaban (klik untuk memakai):</div>
              <div className="contoh" style={{ marginTop: 8 }}>
                {saran.map((c, i) => (
                  <button type="button" key={i} onClick={() => onPilihSaran?.(c)}>
                    {c.klaim} · {tanggalIndo(c.as_of)}
                  </button>
                ))}
              </div>
            </>
          ) : <div style={{ marginTop: 6 }}>Tidak ada klaim tersimpan yang mirip. Coba tombol Contoh.</div>}
        </div>
      </div>
    );
  }
  return (
    <>
      {(s === "fallback" || hasil.fallback.length > 0) && (
        <div className="pita oranye muncul-hasil">
          <span className="pita-ikon"><Ikon nama="peringatan" /></span>
          <div>
            <b>{s === "fallback" ? "Mode fallback: sistem tidak dipakai." : `Diminta ${labelPendek(hasil.konfigurasi_diminta)}, dijawab ${labelPendek(hasil.konfigurasi_dipakai)}.`}</b>
            <ul>{hasil.fallback.map((f, i) => <li key={i}>{f}</li>)}</ul>
          </div>
        </div>
      )}
      {hasil.di_luar_cakupan && (
        <div className="pita biru muncul-hasil">
          <span className="pita-ikon"><Ikon nama="kompas" /></span>
          <div><b>Di luar cakupan.</b> Klaim ini tidak berbentuk &quot;X menjabat Y&quot; atau di luar jabatan publik Indonesia sejak 2014,
            jadi sistem tidak memeriksanya ke korpus.</div>
        </div>
      )}
      {s === "putar_ulang" && (
        <div className="pita biru muncul-hasil">
          <span className="pita-ikon"><Ikon nama="mundur" /></span>
          <div><b>Putar ulang.</b> Jawaban ini diambil dari run eksperimen yang tersimpan
            ({hasil.sumber_run ?? "runs/"}), bukan dihitung ulang. Hanya klaim dev/test/manual yang punya jawaban.</div>
        </div>
      )}
    </>
  );
}

// ---------------------------------------------------------------------------
// Ubin angka
// ---------------------------------------------------------------------------

function Ubin({ ikon, warna, nilai, desimal = 0, teks, tunda }: { ikon: string; warna: string; nilai: number | null; desimal?: number; teks: string; tunda: number }) {
  const angka = useHitungNaik(nilai, desimal);
  return (
    <div className="kaca ubin muncul-hasil" style={{ "--tunda": `${tunda}s` } as React.CSSProperties}>
      <span className={`ubin-ikon ${warna}`}><Ikon nama={ikon} /></span><b>{angka}</b><small>{teks}</small>
    </div>
  );
}

export function UbinBaris({ hasil }: { hasil: HasilPeriksa | null }) {
  return (
    <div className="ubin-baris">
      <Ubin ikon="cek" warna="hijau" nilai={hasil ? hasil.bukti_mendukung.length : null} teks="Bukti mendukung" tunda={0.06} />
      <Ubin ikon="silang" warna="merah" nilai={hasil ? hasil.bukti_membantah.length : null} teks="Bukti membantah" tunda={0.12} />
      <Ubin ikon="jam" warna="biru" nilai={hasil ? hasil.latensi_detik : null} desimal={1} teks="Latensi (detik)" tunda={0.18} />
      <Ubin ikon="langkah" warna="ungu" nilai={hasil ? hasil.agen.langkah.length : null} teks="Langkah agen" tunda={0.24} />
    </div>
  );
}

// ---------------------------------------------------------------------------
// Klaim diurai + alasan
// ---------------------------------------------------------------------------

export function KlaimDiurai({ hasil }: { hasil: HasilPeriksa | null }) {
  const u = hasil?.klaim_terurai ?? {};
  return (
    <div className="kaca kartu muncul-hasil" style={{ "--tunda": "0.3s" } as React.CSSProperties}>
      <h3>Klaim diurai</h3>
      {hasil?.klaim_dinormalisasi && hasil.klaim_dinormalisasi !== hasil.klaim && (
        <p className="normalisasi">Diproses sebagai: <b>{hasil.klaim_dinormalisasi}</b></p>
      )}
      <dl className="urai">
        <dt>Orang</dt><dd>{hasil ? u.orang || "tidak terbaca" : "–"}</dd>
        <dt>Jabatan</dt><dd>{hasil ? u.jabatan || "tidak terbaca" : "–"}</dd>
        <dt>Waktu</dt><dd>{u.waktu ? tanggalIndo(u.waktu) : "–"}</dd>
      </dl>
      <h3>Alasan</h3>
      <p className="redup alasan">{hasil?.alasan || "–"}</p>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Bukti
// ---------------------------------------------------------------------------

export function DaftarBuktiSaja({ daftar, kosong }: { daftar: Bukti[]; kosong: string }) {
  if (!daftar.length) return <p className="redup">{kosong}</p>;
  return (
    <>
      {daftar.map((b, i) => (
        <div className="bukti" key={`${b.doc_id}-${i}`}>
          <div className="bukti-kepala">
            <div><span className="chip">{b.doc_id}</span><b>{b.judul ?? ""}</b></div>
            {b.url_revisi && <a href={b.url_revisi} target="_blank" rel="noopener noreferrer">revisi ↗</a>}
          </div>
          <div className="kecil">
            {[b.jenis, b.rev_waktu ? `revisi ${tanggalIndo(b.rev_waktu.slice(0, 10))}` : null].filter(Boolean).join(" · ")}
          </div>
          <blockquote>{b.kutipan}</blockquote>
        </div>
      ))}
    </>
  );
}

type TabBukti = "mendukung" | "membantah";

export function KartuBukti({ hasil }: { hasil: HasilPeriksa | null }) {
  const bawaan: TabBukti = hasil && !hasil.bukti_mendukung.length && hasil.bukti_membantah.length ? "membantah" : "mendukung";
  const [pilihan, setPilihan] = useState<TabBukti | null>(null);
  const tab = pilihan ?? bawaan;
  const daftar = !hasil ? [] : tab === "mendukung" ? hasil.bukti_mendukung : hasil.bukti_membantah;
  return (
    <div className="kaca kartu muncul-hasil" style={{ "--tunda": "0.36s" } as React.CSSProperties}>
      <div className="kepala-kartu">
        <h3>Bukti</h3>
        <div className="tab-kecil">
          <button type="button" className={tab === "mendukung" ? "aktif" : ""} onClick={() => setPilihan("mendukung")}>
            Mendukung ({hasil?.bukti_mendukung.length ?? 0})
          </button>
          <button type="button" className={tab === "membantah" ? "aktif" : ""} onClick={() => setPilihan("membantah")}>
            Membantah ({hasil?.bukti_membantah.length ?? 0})
          </button>
        </div>
      </div>
      <div className="daftar-bukti">
        <DaftarBuktiSaja daftar={daftar}
          kosong={!hasil ? "Belum ada bukti." : tab === "mendukung" ? "Tidak ada bukti yang mendukung." : "Tidak ada bukti yang membantah."} />
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Timeline masa jabatan
// ---------------------------------------------------------------------------

function samaOrang(a: string | undefined, b: string): boolean {
  if (!a) return false;
  const n = (s: string) => s.toLowerCase().replace(/[^a-z0-9]+/g, " ").trim();
  return n(a) === n(b) || n(b).includes(n(a)) || n(a).includes(n(b));
}

export function TimelinePeriode({ hasil }: { hasil: HasilPeriksa }) {
  const periode: Periode[] = hasil.periode ?? [];
  if (!periode.length) return null;

  const batas = keTahun(hasil.batas_data, "akhir") ?? 2027;
  const asOf = keTahun(hasil.as_of, "awal");
  const baris = periode.map((p) => {
    const mulai = p.mulai ? keTahun(p.mulai, "awal") : null;
    const selesai = p.selesai ? keTahun(p.selesai, "akhir") : null;
    return { p, mulai, selesai };
  });
  const semuaTahun = [
    ...baris.flatMap((b) => [b.mulai, b.selesai]).filter((x): x is number => x !== null),
    ...(asOf !== null ? [asOf] : []),
  ];
  // sumbu dipotong ke kiri (maks. ±4 tahun sebelum 2014 / as_of) supaya jabatan lama tidak memampatkan tampilan;
  // batang yang mulai lebih awal digambar dari tepi kiri.
  const batasKiri = Math.min(asOf ?? 2014, 2014) - 4;
  const awal = Math.floor(Math.max(Math.min(...semuaTahun, batas - 1), batasKiri));
  const adaTerbuka = baris.some((b) => b.selesai === null);
  const akhir = Math.ceil(Math.max(...semuaTahun, adaTerbuka ? batas : Math.min(batas, (asOf ?? batas) + 1)));
  const rentang = Math.max(akhir - awal, 1);
  const posisi = (t: number) => ((t - awal) / rentang) * 100;
  const langkahSumbu = rentang > 24 ? 5 : rentang > 10 ? 2 : 1;
  const tahunSumbu: number[] = [];
  for (let t = Math.ceil(awal / langkahSumbu) * langkahSumbu; t <= akhir; t += langkahSumbu) tahunSumbu.push(t);

  return (
    <div className="kaca kartu muncul-hasil" style={{ "--tunda": "0.42s" } as React.CSSProperties}>
      <div className="kepala-kartu">
        <h3>Masa jabatan yang terbaca dari bukti</h3>
        <span className="kecil">garis tegak = tanggal klaim (as_of)</span>
      </div>
      <div className="timeline">
        <div className="tl-sumbu">
          {tahunSumbu.map((t) => <span key={t} style={{ left: `${posisi(t)}%` }}>{t}</span>)}
        </div>
        {baris.map(({ p, mulai, selesai }, i) => {
          const kiri = Math.max(mulai ?? awal, awal);
          const kanan = Math.min(Math.max(selesai ?? batas, kiri), akhir);
          const diklaim = samaOrang(hasil.klaim_terurai.orang, p.orang);
          const kelas = `tl-batang ${diklaim ? "diklaim" : ""} ${selesai === null ? "terbuka" : ""}`;
          const gaya = { left: `${posisi(kiri)}%`, width: `${Math.max(posisi(kanan) - posisi(kiri), 0.8)}%`, animationDelay: `${0.45 + i * 0.08}s` };
          const judul = `${p.orang} · ${p.jabatan}\n${tanggalIndo(p.mulai)} – ${p.selesai ? tanggalIndo(p.selesai) : "(tidak tertulis)"}\n${p.doc_id ?? ""} ${p.judul ?? ""}`;
          return (
            <div className="tl-baris" key={`${p.orang}-${p.mulai}-${i}`}>
              <div className="tl-nama" title={`${p.orang} – ${p.jabatan}`}>{p.orang}<small>{p.jabatan}</small></div>
              <div className="tl-jalur">
                {p.url_revisi
                  ? <a className={kelas} style={gaya} href={p.url_revisi} target="_blank" rel="noopener noreferrer" title={judul} />
                  : <span className={kelas} style={gaya} title={judul} />}
                {asOf !== null && <span className="tl-penanda" style={{ left: `${posisi(asOf)}%` }} data-label={i === 0 ? tanggalIndo(hasil.as_of) : ""} />}
              </div>
            </div>
          );
        })}
        <div className="tl-legenda">
          <span><i style={{ background: "linear-gradient(90deg,#ff7a59,#f472b6)" }} />orang di klaim</span>
          <span><i style={{ background: "linear-gradient(90deg,rgba(110,99,255,.75),rgba(56,189,248,.75))" }} />orang lain</span>
          <span><i style={{ background: "linear-gradient(90deg,#999 60%,transparent)" }} />tanggal selesai tidak tertulis</span>
        </div>
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Langkah agen (B6)
// ---------------------------------------------------------------------------

function ringkasArgumen(a: Record<string, unknown>): string {
  return Object.entries(a).map(([k, v]) => `${k}=${typeof v === "string" ? `"${v}"` : JSON.stringify(v)}`).join(", ");
}

export function LangkahAgen({ hasil }: { hasil: HasilPeriksa }) {
  if (!hasil.agen?.langkah?.length) return null;
  return (
    <div className="kaca kartu muncul-hasil" style={{ "--tunda": "0.48s" } as React.CSSProperties}>
      <div className="kepala-kartu">
        <h3>Langkah agen</h3>
        <span className="kecil">
          {hasil.agen.dipicu ? `dipicu: ${hasil.agen.pemicu.join(", ") || "–"}` : "agen tidak dipicu"}
        </span>
      </div>
      <ol className="agen-langkah">
        {hasil.agen.langkah.map((l, i) => (
          <li key={i} style={{ animationDelay: `${0.5 + i * 0.07}s` }}>
            <b>{l.aksi}</b> <code>({ringkasArgumen(l.argumen)})</code>
            {l.hasil_ringkas && <p>{l.hasil_ringkas}</p>}
          </li>
        ))}
      </ol>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Jejak JSON
// ---------------------------------------------------------------------------

export function Jejak({ hasil }: { hasil: HasilPeriksa }) {
  return (
    <details className="kaca kartu jejak muncul-hasil" style={{ "--tunda": "0.54s" } as React.CSSProperties}>
      <summary>Jejak proses (JSON lengkap){hasil.id_log ? ` · id log ${hasil.id_log.slice(0, 8)}` : ""}</summary>
      <p className="kecil">
        Dicatat di <code>runs/demo/log_&lt;tanggal&gt;.jsonl</code>
        {hasil.id_log ? <> dengan <code>id_log = {hasil.id_log}</code></> : null}.
      </p>
      <pre>{JSON.stringify(hasil, null, 2)}</pre>
    </details>
  );
}
