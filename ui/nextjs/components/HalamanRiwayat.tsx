"use client";

// Riwayat 20 pemeriksaan terakhir (localStorage browser ini). Klik untuk membuka lagi di halaman Cek klaim.

import { useRouter } from "next/navigation";
import { usePenyedia } from "@/components/Penyedia";
import { tanggalIndo } from "@/lib/format";

export function HalamanRiwayat() {
  const { riwayat, hapusRiwayat, setIsian } = usePenyedia();
  const router = useRouter();

  return (
    <section className="halaman">
      <div className="sapaan">
        <h1>Riwayat <em>pemeriksaan.</em></h1>
        <p className="sub">20 pemeriksaan terakhir di browser ini. Klik untuk membuka lagi. Log lengkap ada di <code>runs/demo/</code>.</p>
      </div>
      <div className="kaca kartu">
        <div className="riwayat-kepala">
          <span className="kecil">{riwayat.length} pemeriksaan</span>
          {riwayat.length > 0 && <button type="button" className="tombol-kecil" onClick={hapusRiwayat}>Hapus riwayat</button>}
        </div>
        {riwayat.length ? riwayat.map((x, i) => (
          <div className="riwayat-item" key={`${x.waktu}-${i}`} role="button" tabIndex={0}
            onClick={() => { setIsian({ klaim: x.klaim, as_of: x.as_of }); router.push("/"); }}
            onKeyDown={(e) => { if (e.key === "Enter") { setIsian({ klaim: x.klaim, as_of: x.as_of }); router.push("/"); } }}>
            <div>
              <b>{x.klaim}</b>
              <div className="kecil">per {tanggalIndo(x.as_of)} · {x.konfigurasi}</div>
            </div>
            <span className={`label-mini ${x.verdict}`}>{x.verdict.replaceAll("_", " ")}</span>
          </div>
        )) : <p className="redup">Belum ada riwayat.</p>}
      </div>
    </section>
  );
}
