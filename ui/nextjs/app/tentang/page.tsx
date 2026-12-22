import type { Metadata } from "next";

export const metadata: Metadata = { title: "Tentang · CekJabat" };

// Halaman statis: arti label, sumber, mode jawaban, batasan (docs/api.md §7), log.
export default function Tentang() {
  return (
    <section className="halaman">
      <div className="sapaan">
        <h1>Tentang <em>CekJabat.</em></h1>
        <p className="sub">Cek fakta temporal: apakah orang X menjabat Y pada tanggal tertentu, menurut korpus Wikipedia bahasa Indonesia yang dibekukan.</p>
      </div>

      <div className="grid tiga">
        <div className="kaca kartu label-kartu hijau-tipis"><h3>✅ SUPPORTED</h3><p>Korpus menunjukkan orang itu menjabat pada tanggal tersebut.</p></div>
        <div className="kaca kartu label-kartu merah-tipis"><h3>❌ REFUTED</h3><p>Korpus menunjukkan orang itu tidak menjabat pada tanggal tersebut (mis. orang lain yang menjabat, atau masa jabatannya sudah/belum mulai).</p></div>
        <div className="kaca kartu label-kartu abu-tipis"><h3>❔ NOT ENOUGH EVIDENCE</h3><p>Korpus tidak cukup untuk memutuskan, jadi sistem abstain daripada menebak.</p></div>
      </div>

      <div className="kaca kartu teks-tentang">
        <h3>Sumber</h3>
        <p>Wikipedia bahasa Indonesia (CC BY-SA 4.0): 356 dokumen berisi artikel tokoh, jabatan, kabinet, kementerian, pilkada,
          dan revisi lama. Data dibekukan per 13 Desember 2026. Setiap bukti diberi tautan ke revisi yang dipakai, jadi kamu bisa memeriksanya sendiri.</p>

        <h3>Sistem</h3>
        <p>Semua sistem memakai model dasar Qwen2.5-1.5B-Instruct. B0 = LLM tanpa korpus; B1–B3 = RAG (BM25, hybrid, reranker);
          B4 = pipeline self-corrective; B5 = B4 + LoRA; B6 = agen dengan alat (cari dokumen, masa jabatan, bandingkan tanggal).
          B6 di demo ini sudah termasuk pengaman tool dan mitigasi red-team (sanitasi injeksi, filter cakupan, redaksi data pribadi);
          di evaluasi laporan, vonisnya sama dengan B6 tanpa mitigasi.</p>

        <h3>Tiga cara jawaban dibuat</h3>
        <p><b>Sistem langsung</b>: backend Python (<code>src/api.py</code>) menjalankan model di mesin ber-GPU.<br />
          <b>Putar ulang</b>: di laptop tanpa GPU, backend <code>src/api_putar_ulang.py</code> mengambil jawaban dari run eksperimen
          yang tersimpan di <code>runs/</code>. Hanya klaim dev, test, dan manual yang punya jawaban; klaim lain dijawab abstain.<br />
          <b>Fallback</b>: kalau backend mati, galat, atau lebih dari 180 detik, demo menjawab NOT_ENOUGH_EVIDENCE dan memberi tahu
          sebabnya. Demo tidak pernah crash. Kalau B6 gagal, backend mencoba B5 lalu B4 dan mencatatnya di pita oranye.</p>

        <h3>Batasan</h3>
        <p>Cakupan hanya jabatan publik Indonesia yang masih dipegang pada atau sesudah 1 Januari 2014. Hasil bisa keliru, terutama
          untuk klaim berbentuk bebas, klaim multi-hop, dan salah ketik nama. Selalu lihat bukti dan tautan revisinya.</p>

        <h3>Log</h3>
        <p>Setiap permintaan dicatat di <code>runs/demo/log_&lt;tanggal&gt;.jsonl</code> (klaim, tanggal, konfigurasi diminta dan dipakai,
          vonis, fallback, latensi). Jejak JSON lengkap tiap jawaban bisa dibuka di bawah hasil.</p>
      </div>
    </section>
  );
}
