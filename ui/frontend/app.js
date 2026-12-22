// =========================================================================
// CekJabat – logika tampilan
// Alur: pengguna isi form -> fetch("/api/periksa") -> tampilkan hasil di kartu.
//
// Isi file:
//   1. Utilitas & API          5. Riwayat
//   2. Navigasi halaman        6. Sidebar (lebar / ringkas / jatuh)
//   3. Periksa klaim           7. Tema gelap / terang
//   4. Bandingkan sistem       8. Efek interaktif (kilau, riak, gelombang, muncul)
// =========================================================================

const $ = (id) => document.getElementById(id);
const akar = document.documentElement;
const BATAS_RIWAYAT = 20;

// Contoh klaim dari split TRAIN saja (bukan test), tanpa label.
const CONTOH = [
  ["Pramono Anung adalah Gubernur DKI Jakarta.", "2025-04-28"],
  ["Sandiaga Uno menjabat sebagai Menteri Pariwisata dan Ekonomi Kreatif.", "2020-07-06"],
  ["Menteri Perdagangan dijabat oleh Pramono Anung.", "2014-08-30"],
];

const TEKS_VONIS = {
  SUPPORTED: ["✅ Supported", "Klaim didukung bukti di korpus."],
  REFUTED: ["❌ Refuted", "Klaim dibantah bukti di korpus."],
  NOT_ENOUGH_EVIDENCE: ["❔ Not enough evidence", "Bukti di korpus tidak cukup untuk memutuskan."],
};

let sistemDipilih = "B3";
let hasilTerakhir = null;
let tabBukti = "evidence_for";

// =========================================================================
// 1. Utilitas & API
// =========================================================================
function aman(teks) {
  // cegah teks dari korpus/pengguna dibaca sebagai HTML
  return String(teks ?? "").replace(/[&<>"']/g, (c) =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

function tanggalIndo(iso) {
  const bulan = ["Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli",
    "Agustus", "September", "Oktober", "November", "Desember"];
  const [t, b, h] = iso.split("-").map(Number);
  return `${h} ${bulan[b - 1]} ${t}`;
}

async function panggilApi(alamat, isi) {
  const res = await fetch(alamat, {
    method: isi ? "POST" : "GET",
    headers: { "Content-Type": "application/json" },
    body: isi ? JSON.stringify(isi) : undefined,
  });
  if (!res.ok) {
    const galat = await res.json().catch(() => ({}));
    throw new Error(galat.detail ? JSON.stringify(galat.detail) : `HTTP ${res.status}`);
  }
  return res.json();
}

async function muatInfo() {
  try {
    const info = await panggilApi("api/info");
    $("info-korpus").textContent = `${info.jumlah_dokumen} dokumen`;
    $("info-batas").textContent = `Data per ${tanggalIndo(info.batas_data)}`;
    $("as-of").value = info.batas_data;
    $("b-as-of").value = info.batas_data;

    const tersambung = info.konfigurasi.filter((k) => k.tersambung).length;
    $("status-sistem").textContent = tersambung
      ? `${tersambung}/7 sistem tersambung`
      : "0/7 sistem tersambung · mode fallback";

    // pilihan awal = sistem tersambung terakhir (B6 bila sistem asli aktif), bukan fallback
    const terakhir = info.konfigurasi.filter((k) => k.tersambung).pop();
    if (terakhir) sistemDipilih = terakhir.kode;

    // tombol B0–B6
    const segmen = $("segmen-sistem");
    segmen.innerHTML = "";
    info.konfigurasi.forEach((k) => {
      const b = document.createElement("button");
      b.type = "button";
      b.textContent = k.kode;
      b.title = `${k.nama}${k.tersambung ? "" : " (belum tersambung)"}`;
      b.classList.toggle("tersambung", k.tersambung);
      b.classList.toggle("aktif", k.kode === sistemDipilih);
      b.addEventListener("click", () => {
        sistemDipilih = k.kode;
        segmen.querySelectorAll("button").forEach((x) => x.classList.toggle("aktif", x === b));
      });
      segmen.appendChild(b);
    });

    // pemilih sistem di halaman bandingkan
    daftarKonfig = info.konfigurasi;
    bangunPemilihBanding();
  } catch (e) {
    $("status-sistem").textContent = "⚠️ API tidak bisa dihubungi";
  }
}

// =========================================================================
// 2. Navigasi halaman
// =========================================================================
const JUDUL = { cek: "Cek klaim", bandingkan: "Bandingkan sistem", riwayat: "Riwayat", tentang: "Tentang" };

function bukaHalaman(nama) {
  document.querySelectorAll(".nav[data-halaman]").forEach((b) =>
    b.classList.toggle("aktif", b.dataset.halaman === nama));
  document.querySelectorAll(".halaman").forEach((s) =>
    s.classList.toggle("aktif", s.id === `hal-${nama}`));
  $("judul-halaman").textContent = JUDUL[nama];
  if (nama === "riwayat") tampilkanRiwayat();
}

document.querySelectorAll(".nav[data-halaman]").forEach((b) =>
  b.addEventListener("click", () => {
    // sidebar ringkas: memencet ikon sekaligus melebarkan sidebar
    if (akar.dataset.sidebar === "ringkas") aturSidebar("lebar");
    bukaHalaman(b.dataset.halaman);
  }));

function perbaruiJam() {
  const s = new Date();
  $("jam").textContent = s.toLocaleDateString("id-ID", { weekday: "short", day: "numeric", month: "short" }) +
    " · " + s.toLocaleTimeString("id-ID", { hour: "2-digit", minute: "2-digit" });
}
perbaruiJam();
setInterval(perbaruiJam, 30000);

// =========================================================================
// 3. Periksa klaim
// =========================================================================
CONTOH.forEach(([klaim, tgl], i) => {
  const b = document.createElement("button");
  b.type = "button";
  b.textContent = `Contoh ${i + 1}`;
  b.title = klaim;
  b.addEventListener("click", () => { $("klaim").value = klaim; $("as-of").value = tgl; });
  $("contoh").appendChild(b);
});

$("form-cek").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  const klaim = $("klaim").value.trim();
  const as_of = $("as-of").value;
  if (!klaim || !as_of) return;

  const tombol = $("tombol-periksa");
  tombol.disabled = true;
  tombol.querySelector("span").textContent = "Memeriksa…";
  $("kartu-vonis").className = "kaca kartu vonis memuat";
  $("vonis-judul").textContent = "Memeriksa…";
  $("vonis-ket").textContent = "Mencari bukti di korpus.";
  $("vonis-mode").textContent = sistemDipilih;

  try {
    const hasil = await panggilApi("api/periksa", { klaim, as_of, konfigurasi: sistemDipilih });
    tampilkanHasil(hasil);
    simpanRiwayat(klaim, as_of, sistemDipilih, hasil.verdict);
  } catch (e) {
    $("kartu-vonis").className = "kaca kartu vonis NOT_ENOUGH_EVIDENCE";
    $("vonis-judul").textContent = "Gagal memeriksa";
    $("vonis-ket").textContent = e.message;
  } finally {
    tombol.disabled = false;
    tombol.querySelector("span").textContent = "Periksa";
  }
});

function tampilkanHasil(h) {
  hasilTerakhir = h;
  const tr = h.trace || {};
  const [judul, ket] = TEKS_VONIS[h.verdict] || TEKS_VONIS.NOT_ENOUGH_EVIDENCE;
  const conf = typeof h.confidence === "number" ? Math.round(h.confidence * 100) : 0;

  $("kartu-vonis").className = `kaca kartu vonis ${h.verdict}`;
  $("vonis-judul").textContent = judul;
  $("vonis-ket").textContent = ket;
  $("vonis-mode").textContent = `${tr.konfigurasi ?? "?"} · ${tr.mode === "fallback" ? "⚠️ fallback" : "sistem asli"}`;
  $("vonis-per").textContent = `Berlaku per ${tanggalIndo(h.as_of)}`;
  $("cincin").style.setProperty("--nilai", conf);
  $("st-mode").textContent = tr.mode === "fallback" ? "Fallback" : "Sistem";

  const u = h.klaim_terurai || {};
  $("u-orang").textContent = u.orang || "tidak terbaca";
  $("u-jabatan").textContent = u.jabatan || "tidak terbaca";
  $("u-waktu").textContent = u.waktu ? tanggalIndo(u.waktu) : "–";
  $("alasan").textContent = h.alasan || "–";

  // buka tab bukti yang ada isinya
  tabBukti = (h.evidence_for || []).length ? "evidence_for"
    : (h.evidence_against || []).length ? "evidence_against" : "dokumen_terkait";
  aturTabBukti();
  $("json-jejak").textContent = JSON.stringify(h, null, 2);

  // animasi: kartu muncul bertahap, kilatan, angka menghitung naik
  animasiHasil();
  hitungNaik($("st-for"), (h.evidence_for || []).length);
  hitungNaik($("st-against"), (h.evidence_against || []).length);
  hitungNaik($("st-latensi"), tr.latensi_detik ?? "–", 2);
  hitungNaik($("cincin-angka"), conf, 0, "%");
}

function htmlBukti(daftar, kosong) {
  if (!daftar || !daftar.length) return `<p class="redup">${kosong}</p>`;
  return daftar.map((b) => `
    <div class="bukti">
      <div class="bukti-kepala">
        <div><span class="chip">${aman(b.doc_id)}</span><b>${aman(b.judul || "")}</b></div>
        ${b.link ? `<a href="${aman(b.link)}" target="_blank" rel="noopener">revisi ${aman(b.revid)} ↗</a>` : ""}
      </div>
      <div class="kecil">${aman(b.jenis || "")}${b.skor !== undefined ? ` · skor ${aman(b.skor)}` : ""}</div>
      <blockquote>${aman(b.kutipan || "")}</blockquote>
    </div>`).join("");
}

const KOSONG_TAB = {
  evidence_for: "Tidak ada bukti yang mendukung.",
  evidence_against: "Tidak ada bukti yang membantah.",
  dokumen_terkait: "Tidak ada dokumen terkait.",
};

function aturTabBukti() {
  document.querySelectorAll("#tab-bukti button").forEach((b) =>
    b.classList.toggle("aktif", b.dataset.tab === tabBukti));
  $("daftar-bukti").innerHTML = hasilTerakhir
    ? htmlBukti(hasilTerakhir[tabBukti], KOSONG_TAB[tabBukti])
    : `<p class="redup">Belum ada bukti.</p>`;
}

document.querySelectorAll("#tab-bukti button").forEach((b) =>
  b.addEventListener("click", () => { tabBukti = b.dataset.tab; aturTabBukti(); }));

// =========================================================================
// 4. Bandingkan sistem (arena duel)
// =========================================================================
let daftarKonfig = [];
const pilihan = { a: "B0", b: "B6" };
const PRESET = [["B0", "B6"], ["B2", "B3"], ["B4", "B5"]];

function namaKonfig(kode) {
  return (daftarKonfig.find((k) => k.kode === kode) || {}).nama || "";
}

function bangunPemilihBanding() {
  ["a", "b"].forEach((sisi) => {
    const wadah = $(`pilih-${sisi}`);
    wadah.innerHTML = "";
    daftarKonfig.forEach((k) => {
      const tombol = document.createElement("button");
      tombol.type = "button";
      tombol.textContent = k.kode;
      tombol.title = k.nama + (k.tersambung ? "" : " (belum tersambung)");
      tombol.addEventListener("click", () => pilihSistem(sisi, k.kode));
      wadah.appendChild(tombol);
    });
  });
  perbaruiPod();
}

function pilihSistem(sisi, kode) {
  pilihan[sisi] = kode;
  perbaruiPod(sisi);
}

function perbaruiPod(sisiBerubah) {
  ["a", "b"].forEach((sisi) => {
    $(`kode-${sisi}`).textContent = pilihan[sisi];
    $(`nama-${sisi}`).textContent = namaKonfig(pilihan[sisi]);
    $(`pilih-${sisi}`).querySelectorAll("button").forEach((t) =>
      t.classList.toggle("aktif", t.textContent === pilihan[sisi]));
    if (!sisiBerubah || sisiBerubah === sisi) mainkanUlang($(`pod-${sisi}`), "ganti");
  });
}

// bola VS: tukar sistem A dan B dengan animasi
$("tukar-sistem").addEventListener("click", () => {
  const orb = $("tukar-sistem"), arena = $("arena");
  orb.classList.toggle("putar");
  arena.classList.add("tukar");
  setTimeout(() => {
    [pilihan.a, pilihan.b] = [pilihan.b, pilihan.a];
    perbaruiPod();
    arena.classList.remove("tukar");
  }, 260);
});

// tombol pasangan cepat
PRESET.forEach(([a, b]) => {
  const tombol = document.createElement("button");
  tombol.type = "button";
  tombol.textContent = `${a} vs ${b}`;
  tombol.addEventListener("click", () => { pilihan.a = a; pilihan.b = b; perbaruiPod(); });
  $("preset-banding").appendChild(tombol);
});

function htmlVonisSisi(h, sisi) {
  const [judul, ket] = TEKS_VONIS[h.verdict] || TEKS_VONIS.NOT_ENOUGH_EVIDENCE;
  const tr = h.trace || {};
  const conf = Math.round((h.confidence || 0) * 100);
  return `
    <div class="kaca kartu vonis vonis-sisi sisi-${sisi} ${h.verdict} muncul-hasil kilat" style="--tunda:${sisi === "a" ? 0 : 0.08}s">
      <div class="vonis-teks">
        <span class="pil kecil">Sistem ${sisi.toUpperCase()} · ${aman(tr.konfigurasi)} · ${tr.mode === "fallback" ? "⚠️ fallback" : "sistem asli"}</span>
        <h2>${judul}</h2><p>${ket}</p>
        <p class="kecil">${aman(namaKonfig(tr.konfigurasi))}</p>
      </div>
      <div class="cincin" style="--nilai:${conf}"><div><b>${conf}%</b><small>confidence</small></div></div>
    </div>`;
}

function htmlBarisDuel(judul, nilaiA, nilaiB, teksA, teksB, lebihBaik) {
  // lebihBaik: "besar" (nilai tinggi menang), "kecil" (nilai rendah menang), atau null (tanpa pemenang)
  const maks = Math.max(nilaiA, nilaiB, 1e-9);
  let menang = null;
  if (lebihBaik && nilaiA !== nilaiB) {
    menang = (lebihBaik === "besar") === (nilaiA > nilaiB) ? "a" : "b";
  }
  const piala = (s) => (menang === s ? ' <span class="piala">🏆</span>' : "");
  return `
    <div class="duel-baris">
      <div class="duel-sisi a">
        <span class="duel-nilai">${piala("a")} ${teksA}</span>
        <div class="duel-jalur"><div class="duel-batang" data-lebar="${(nilaiA / maks) * 100}"></div></div>
      </div>
      <div class="duel-tengah">${judul}</div>
      <div class="duel-sisi b">
        <div class="duel-jalur"><div class="duel-batang" data-lebar="${(nilaiB / maks) * 100}"></div></div>
        <span class="duel-nilai">${teksB}${piala("b")}</span>
      </div>
    </div>`;
}

function htmlIrisan(a, b) {
  const idDari = (h) => new Map([...(h.evidence_for || []), ...(h.evidence_against || []),
    ...((h.evidence_for || []).length || (h.evidence_against || []).length ? [] : h.dokumen_terkait || [])]
    .map((x) => [x.doc_id, x]));
  const petaA = idDari(a), petaB = idDari(b);
  const hanyaA = [...petaA.keys()].filter((d) => !petaB.has(d));
  const keduanya = [...petaA.keys()].filter((d) => petaB.has(d));
  const hanyaB = [...petaB.keys()].filter((d) => !petaA.has(d));
  const chip = (d, peta, i) => {
    const x = peta.get(d);
    return `<a href="${aman(x.link || "#")}" target="_blank" rel="noopener" title="${aman(x.judul || "")}"
              style="animation-delay:${0.3 + i * 0.05}s">${aman(d)}</a>`;
  };
  const kolom = (kelas, judul, daftar, peta) => `
    <div class="irisan-kolom ${kelas}">
      <h4><span>${judul}</span><span>${daftar.length}</span></h4>
      <div class="irisan-isi">${daftar.length ? daftar.map((d, i) => chip(d, peta, i)).join("") : '<span class="kecil">–</span>'}</div>
    </div>`;
  return kolom("a", "Hanya A", hanyaA, petaA) + kolom("ab", "Keduanya", keduanya, petaA) + kolom("b", "Hanya B", hanyaB, petaB);
}

function tampilkanBanding(a, b) {
  const sama = a.verdict === b.verdict;
  const kotak = $("kesepakatan");
  kotak.className = `kesepakatan ${sama ? "sama" : "beda"}`;
  $("kesepakatan-ikon").textContent = sama ? "✓" : "⚡";
  $("kesepakatan-judul").textContent = sama ? "Sepakat" : "Berbeda pendapat";
  $("kesepakatan-ket").textContent = sama
    ? `Kedua sistem memberi vonis ${a.verdict.replaceAll("_", " ")}.`
    : `A: ${a.verdict.replaceAll("_", " ")} · B: ${b.verdict.replaceAll("_", " ")}`;
  mainkanUlang(kotak, "kesepakatan");

  $("vonis-a").innerHTML = htmlVonisSisi(a, "a");
  $("vonis-b").innerHTML = htmlVonisSisi(b, "b");

  const ta = a.trace || {}, tb = b.trace || {};
  const jumlah = (h) => (h.evidence_for || []).length + (h.evidence_against || []).length;
  const ca = Math.round((a.confidence || 0) * 100), cb = Math.round((b.confidence || 0) * 100);
  const la = ta.latensi_detik || 0, lb = tb.latensi_detik || 0;
  const kecepatan = (l) => 1 / Math.max(l, 0.001);   // makin cepat makin panjang batangnya
  $("duel").innerHTML =
    htmlBarisDuel("Confidence", ca, cb, `${ca}%`, `${cb}%`, "besar") +
    htmlBarisDuel("Kecepatan", kecepatan(la), kecepatan(lb), `${la} dtk`, `${lb} dtk`, "besar") +
    htmlBarisDuel("Bukti dikutip", jumlah(a), jumlah(b), jumlah(a), jumlah(b), null) +
    htmlBarisDuel("Dokumen terkait", (a.dokumen_terkait || []).length, (b.dokumen_terkait || []).length,
      (a.dokumen_terkait || []).length, (b.dokumen_terkait || []).length, null);
  // batang tumbuh setelah digambar
  requestAnimationFrame(() => requestAnimationFrame(() =>
    document.querySelectorAll("#duel .duel-batang").forEach((el) => { el.style.width = `${el.dataset.lebar}%`; })));

  $("irisan").innerHTML = htmlIrisan(a, b);

  const buktiAtauTerkait = (h) => {
    const bukti = [...(h.evidence_for || []), ...(h.evidence_against || [])];
    return bukti.length ? bukti : h.dokumen_terkait;
  };
  $("judul-bukti-a").textContent = `Bukti sistem A · ${ta.konfigurasi}`;
  $("judul-bukti-b").textContent = `Bukti sistem B · ${tb.konfigurasi}`;
  $("bukti-a").innerHTML = htmlBukti(buktiAtauTerkait(a), "Tidak ada bukti dikutip.");
  $("bukti-b").innerHTML = htmlBukti(buktiAtauTerkait(b), "Tidak ada bukti dikutip.");

  const wadah = $("hasil-banding");
  wadah.hidden = false;
  wadah.querySelectorAll(":scope > .kaca, :scope > .grid > div > .kaca, :scope > .grid > .kaca").forEach((el, i) => {
    el.style.setProperty("--tunda", `${0.1 + i * 0.07}s`);
    mainkanUlang(el, "muncul-hasil");
  });
}

$("form-banding").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  const isi = { klaim: $("b-klaim").value.trim(), as_of: $("b-as-of").value, kiri: pilihan.a, kanan: pilihan.b };
  if (!isi.klaim || !isi.as_of) return;
  const tombol = $("tombol-banding");
  tombol.disabled = true;
  tombol.querySelector("span").textContent = "Mengadu…";
  $("tukar-sistem").classList.add("putar-terus");
  try {
    const h = await panggilApi("api/bandingkan", isi);
    tampilkanBanding(h.kiri, h.kanan);
    simpanRiwayat(isi.klaim, isi.as_of, `${pilihan.a} vs ${pilihan.b}`,
      h.kiri.verdict === h.kanan.verdict ? h.kiri.verdict : "BERBEDA");
  } catch (e) {
    $("hasil-banding").hidden = false;
    $("vonis-a").innerHTML = `<div class="kaca kartu"><p>Gagal: ${aman(e.message)}</p></div>`;
  } finally {
    tombol.disabled = false;
    tombol.querySelector("span").textContent = "Bandingkan";
    $("tukar-sistem").classList.remove("putar-terus");
  }
});

// =========================================================================
// 5. Riwayat (disimpan di browser)
// =========================================================================
function ambilRiwayat() {
  try { return JSON.parse(localStorage.getItem("cekjabat_riwayat") || "[]"); } catch { return []; }
}

function simpanRiwayat(klaim, as_of, konfigurasi, verdict) {
  const r = [{ klaim, as_of, konfigurasi, verdict, waktu: new Date().toISOString() }, ...ambilRiwayat()]
    .slice(0, BATAS_RIWAYAT);
  localStorage.setItem("cekjabat_riwayat", JSON.stringify(r));
  $("jumlah-riwayat").textContent = r.length;
}

function tampilkanRiwayat() {
  const r = ambilRiwayat();
  $("daftar-riwayat").innerHTML = r.length ? r.map((x, i) => `
    <div class="riwayat-item" data-i="${i}">
      <div><b>${aman(x.klaim)}</b><div class="kecil">${tanggalIndo(x.as_of)} · ${aman(x.konfigurasi)}</div></div>
      <span class="label-mini ${aman(x.verdict)}">${aman(x.verdict).replaceAll("_", " ")}</span>
    </div>`).join("") : `<p class="redup">Belum ada riwayat.</p>`;
  document.querySelectorAll(".riwayat-item").forEach((el) => el.addEventListener("click", () => {
    const x = r[Number(el.dataset.i)];
    $("klaim").value = x.klaim;
    $("as-of").value = x.as_of;
    bukaHalaman("cek");
  }));
}

// =========================================================================
// 6. Sidebar: "lebar" (ikon + tulisan), "ringkas" (ikon saja), "sembunyi" (jatuh ke bawah)
// =========================================================================
let sidebarTerakhir = akar.dataset.sidebar === "sembunyi" ? "lebar" : akar.dataset.sidebar;

function aturSidebar(keadaan) {
  if (keadaan !== "sembunyi") sidebarTerakhir = keadaan;
  akar.dataset.sidebar = keadaan;
  localStorage.setItem("cekjabat_sidebar", keadaan);
  resetGelombang($("nav-utama"));
}

// titik khusus di tepi: lebar <-> ringkas
$("titik-sidebar").addEventListener("click", () =>
  aturSidebar(akar.dataset.sidebar === "lebar" ? "ringkas" : "lebar"));

// tombol "Sembunyikan" di sidebar: sidebar jatuh ke bawah
$("tombol-jatuhkan").addEventListener("click", () => aturSidebar("sembunyi"));

// tombol sidebar di topbar: jatuhkan / naikkan lagi
$("tombol-sidebar").addEventListener("click", () =>
  aturSidebar(akar.dataset.sidebar === "sembunyi" ? sidebarTerakhir : "sembunyi"));

// tombol melayang (muncul saat sidebar tersembunyi): naikkan lagi
$("tombol-munculkan").addEventListener("click", () => aturSidebar(sidebarTerakhir));

// pintasan keyboard: Ctrl/Cmd + B
document.addEventListener("keydown", (ev) => {
  if ((ev.metaKey || ev.ctrlKey) && ev.key.toLowerCase() === "b") {
    ev.preventDefault();
    aturSidebar(akar.dataset.sidebar === "sembunyi" ? sidebarTerakhir : "sembunyi");
  }
});

// =========================================================================
// 7. Tema gelap / terang (lingkaran menyebar dari saklar)
// =========================================================================
function perbaruiSaklar() {
  $("saklar-tema").setAttribute("aria-checked", akar.dataset.tema === "gelap");
}

$("saklar-tema").addEventListener("click", (ev) => {
  const temaBaru = akar.dataset.tema === "gelap" ? "terang" : "gelap";
  const ganti = () => {
    akar.dataset.tema = temaBaru;
    localStorage.setItem("cekjabat_tema", temaBaru);
    perbaruiSaklar();
  };
  // titik pusat lingkaran = posisi saklar
  const r = ev.currentTarget.getBoundingClientRect();
  akar.style.setProperty("--tx", `${r.left + r.width / 2}px`);
  akar.style.setProperty("--ty", `${r.top + r.height / 2}px`);
  if (document.startViewTransition && !matchMedia("(prefers-reduced-motion: reduce)").matches) {
    document.startViewTransition(ganti);
  } else {
    ganti();
  }
});

// =========================================================================
// 8. Efek interaktif
// =========================================================================
const PEMILIH_RIAK = ".kaca, .tombol-utama, .nav, .segmen button, .pemilih button, .contoh button, .tab-kecil button, .riwayat-item, .bukti";

// 8a. Kilau mengikuti kursor: posisi kursor disimpan di --mx / --my
document.addEventListener("pointermove", (ev) => {
  const kecil = ev.target.closest(".nav, .bukti, .tombol-utama");
  if (kecil) simpanPosisi(kecil, ev);
  const kaca = ev.target.closest(".kaca");
  if (kaca) simpanPosisi(kaca, ev);
});
function simpanPosisi(el, ev) {
  const r = el.getBoundingClientRect();
  el.style.setProperty("--mx", `${ev.clientX - r.left}px`);
  el.style.setProperty("--my", `${ev.clientY - r.top}px`);
}

// 8b. Riak cahaya dari titik klik (tidak di sidebar kosong & tidak di kolom isian)
document.addEventListener("pointerdown", (ev) => {
  const el = ev.target.closest(PEMILIH_RIAK);
  if (!el || el.id === "sidebar" || ev.target.closest("textarea, input, select")) return;
  const r = el.getBoundingClientRect();
  const riak = document.createElement("span");
  riak.className = "riak";
  riak.style.left = `${ev.clientX - r.left}px`;
  riak.style.top = `${ev.clientY - r.top}px`;
  riak.style.setProperty("--besar", Math.ceil(Math.hypot(r.width, r.height) / 5));
  el.appendChild(riak);
  riak.addEventListener("animationend", () => riak.remove());
});

// 8c. Gelombang: pilihan di dekat kursor mengembang, tetangganya ikut sedikit (seperti Dock Mac)
function aturanGelombang(wadah) {
  if (wadah.id === "nav-utama") {
    return akar.dataset.sidebar === "ringkas"
      ? { maks: 1.38, jangkau: 95, geser: 0 }      // ikon saja: mengembang besar
      : { maks: 1.07, jangkau: 80, geser: 12 };    // dengan tulisan: mengembang + bergeser ke kanan
  }
  return { maks: 1.22, jangkau: 90, geser: -3 };   // tombol mendatar: mengembang + sedikit naik
}

function pasangGelombang(wadah) {
  wadah.addEventListener("pointermove", (ev) => {
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const sumbuY = wadah.dataset.sumbu === "y";
    const { maks, jangkau, geser } = aturanGelombang(wadah);
    wadah.querySelectorAll(":scope > button, :scope > a").forEach((el) => {
      const r = el.getBoundingClientRect();
      const pusat = sumbuY ? r.top + r.height / 2 : r.left + r.width / 2;
      const jarak = Math.abs((sumbuY ? ev.clientY : ev.clientX) - pusat);
      const kekuatan = Math.max(0, 1 - jarak / jangkau);
      const halus = Math.sin((kekuatan * Math.PI) / 2);       // lengkung lembut
      el.style.setProperty("--skala", (1 + (maks - 1) * halus).toFixed(3));
      el.style.setProperty(sumbuY ? "--geser-x" : "--geser-y", `${(geser * halus).toFixed(1)}px`);
      el.classList.toggle("mengembang", halus > 0.05);
    });
  });
  wadah.addEventListener("pointerleave", () => resetGelombang(wadah));
}

function resetGelombang(wadah) {
  wadah.querySelectorAll(":scope > button, :scope > a").forEach((el) => {
    el.style.removeProperty("--skala");
    el.style.removeProperty("--geser-x");
    el.style.removeProperty("--geser-y");
    el.classList.remove("mengembang");
  });
}

// 8d. Kartu hasil muncul bertahap + kilatan glossy + angka menghitung naik
function mainkanUlang(el, kelas) {
  el.classList.remove(kelas);
  void el.offsetWidth; // paksa browser menggambar ulang supaya animasi bisa diulang
  el.classList.add(kelas);
}

function animasiHasil() {
  const kartu = [$("kartu-vonis"),
    ...document.querySelectorAll("#hal-cek .ubin, #hal-cek .grid-bawah > .kaca, #hal-cek .jejak")];
  kartu.forEach((el, i) => {
    el.style.setProperty("--tunda", `${i * 0.06}s`);
    mainkanUlang(el, "muncul-hasil");
  });
  mainkanUlang($("kartu-vonis"), "kilat");
  mainkanUlang($("cincin-angka"), "loncat");
}

function hitungNaik(el, target, desimal = 0, akhiran = "") {
  const akhir = Number(target);
  if (!Number.isFinite(akhir)) { el.textContent = target; return; }
  const mulai = performance.now(), lama = 650;
  const langkah = (t) => {
    const p = Math.min(1, (t - mulai) / lama), mudah = 1 - Math.pow(1 - p, 3);
    el.textContent = (akhir * mudah).toFixed(desimal) + akhiran;
    if (p < 1) requestAnimationFrame(langkah);
  };
  requestAnimationFrame(langkah);
}

// =========================================================================
// Mulai
// =========================================================================
document.querySelectorAll(".gelombang").forEach(pasangGelombang);
$("jumlah-riwayat").textContent = ambilRiwayat().length;
perbaruiSaklar();
muatInfo();
