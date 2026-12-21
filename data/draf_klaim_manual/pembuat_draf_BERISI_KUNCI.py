"""Membuat draf klaim manual (tanpa label) + kunci usulan terpisah, dan memeriksa kutipan."""
import csv, json, sys
from pathlib import Path

ROOT = Path('/root/Project-IR-CekJabatan')
OUT = Path(__file__).resolve().parent
OUT.mkdir(parents=True, exist_ok=True)
korpus = {}
for l in open(ROOT / 'data' / 'korpus_retrieval.jsonl'):
    x = json.loads(l); korpus[x['doc_id']] = x

BULAN = ['', 'Januari', 'Februari', 'Maret', 'April', 'Mei', 'Juni', 'Juli', 'Agustus',
         'September', 'Oktober', 'November', 'Desember']
def teks_tgl(iso):
    y, m, d = iso.split('-'); return f"{int(d)} {BULAN[int(m)]} {y}"

S, R, N = 'SUPPORTED', 'REFUTED', 'NOT_ENOUGH_EVIDENCE'
# (tipe, jabatan, klaim, as_of, label, bukti_utama, bukti_pendukung, kutipan(dari bukti_utama), alasan)
K = [
# ---------------- manual_bebas ----------------
('manual_bebas', 'Menteri Kelautan dan Perikanan',
 'Pada pertengahan 2021, kursi Menteri Kelautan dan Perikanan sudah diduduki Sakti Wahyu Trenggono.',
 '2021-07-15', S, 'TKH-00114', '',
 'Sakti dilantik oleh Presiden Joko Widodo sebaga Menteri Kelautan dan Perikanan pada 23 Desember 2020',
 'Dilantik 23 Des 2020, belum ada tanggal selesai.'),
('manual_bebas', 'Menteri Luar Negeri',
 'Retno Marsudi masih memimpin Kementerian Luar Negeri pada hari Kabinet Merah Putih dilantik.',
 '2024-10-21', R, 'TKH-00103', 'KAB-00305',
 'menjabat dari 27 Oktober 2014 hingga 20 Oktober 2024',
 'Masa jabatan berakhir 20 Okt 2024; kabinet baru dilantik 21 Okt 2024.'),
('manual_bebas', 'Menteri Keuangan',
 'Di akhir tahun 2025, posisi bendahara negara sudah tidak dipegang Sri Mulyani, melainkan oleh Purbaya Yudhi Sadewa.',
 '2025-12-31', S, 'TKH-00098', 'TKH-00124',
 'menjabat dari 8 September 2025 hingga 14 September 2026',
 'Purbaya Menkeu 8 Sep 2025 - 14 Sep 2026; as_of di dalam rentang.'),
('manual_bebas', 'Panglima Tentara Nasional Indonesia',
 'Jenderal Agus Subiyanto sudah memimpin TNI ketika upacara Hari Kemerdekaan 17 Agustus 2024 digelar.',
 '2024-08-17', S, 'JAB-00211', '',
 'Panglima TNI saat ini dijabat oleh Jenderal Agus Subiyanto dari matra TNI Angkatan Darat, yang dilantik oleh Presiden Joko Widodo pada tanggal 22 November 2023',
 'Dilantik 22 Nov 2023, dokumen (rev 2026-10) masih menyebut "saat ini".'),
('manual_bebas', 'Menteri Perindustrian',
 'Pada September 2026, Kementerian Perindustrian masih dipimpin Agus Gumiwang Kartasasmita.',
 '2026-09-20', S, 'TKH-00004', '',
 'menjabat sebagai Menteri Perindustrian dari 23 Oktober 2019 hingga 1 Oktober 2026',
 'as_of sebelum 1 Okt 2026.'),
('manual_bebas', 'Kepala Badan Intelijen Negara',
 'Mantan Wakapolri Budi Gunawan masih menjabat Kepala BIN pada hari Prabowo Subianto dilantik sebagai presiden.',
 '2024-10-20', S, 'TKH-00036', 'TKH-00095',
 'menjabat Kepala Badan Intelijen Negara (BIN) dari 9 September 2016 hingga 21 Oktober 2024',
 'Korpus: selesai 21 Okt 2024 (Wikidata: 20 Okt). as_of 20 Okt masih di dalam rentang menurut korpus. Kasus batas.'),
('manual_bebas', 'Gubernur Maluku',
 'Awal Maret 2025, Provinsi Maluku sudah dipimpin gubernur hasil Pilkada 2024, Hendrik Lewerissa.',
 '2025-03-01', S, 'PIL-00261', '',
 'Hendrik Lewerissa dan Abdullah Vanath resmi dilantik sebagai Gubernur dan Wakil Gubernur Maluku periode 2025–2030 di Istana Negara pada 20 Februari 2025',
 'Dilantik 20 Feb 2025.'),
('manual_bebas', 'Gubernur Kalimantan Barat',
 'Ria Norsan, yang dulu menjadi wakil Sutarmidji, kini memimpin Kalimantan Barat sebagai gubernur.',
 '2025-06-01', S, 'PIL-00239', 'TKH-00132',
 'Ria Norsan dan Krisantus Kurniawan resmi dilantik sebagai Gubernur dan Wakil Gubernur Kalimantan Barat periode 2025–2030 di Istana Negara pada 20 Februari 2025',
 'Dilantik 20 Feb 2025; TKH-00132 menyebut Sutarmidji menggandeng Ria Norsan pada Pilgub 2018.'),
('manual_bebas', 'Gubernur Banten',
 'Saat pemungutan suara Pilkada 27 November 2024, Banten sudah dipimpin Gubernur Andra Soni.',
 '2024-11-27', R, 'PIL-00220', 'TKH-00011',
 'Andra Soni dan Achmad Dimyati Natakusumah resmi dilantik sebagai Gubernur dan Wakil Gubernur Banten periode 2025–2030 di Istana Negara pada 20 Februari 2025',
 'Andra Soni baru dilantik 20 Feb 2025; saat itu Banten dipimpin Penjabat Al Muktabar (TKH-00011).'),
('manual_bebas', 'Menteri Dalam Negeri',
 'Tito Karnavian, mantan Kapolri, sudah memimpin Kementerian Dalam Negeri sejak awal Kabinet Indonesia Maju dan masih menjabat pada Juni 2026.',
 '2026-06-01', S, 'TKH-00139', '',
 'menjabat sebagai Menteri Dalam Negeri Indonesia sejak tanggal 23 Oktober 2019',
 'Mulai 23 Okt 2019, tanpa tanggal selesai (rev 2026-11). Nama Tito tidak muncul di teks KAB-00305 (tabel menteri tidak terambil), jadi bukti hanya dari "sejak" di TKH-00139.'),
('manual_bebas', 'Gubernur Maluku',
 'Pada Maret 2027, Hendrik Lewerissa tetap menjabat Gubernur Maluku.',
 '2027-03-01', N, 'NONE', '',
 '',
 'as_of sesudah batas data 13 Des 2026 (pedoman: selalu NEE).'),
('manual_bebas', 'Gubernur Jawa Barat',
 'Pada Desember 2023, Jawa Barat dipimpin Penjabat Gubernur Bey Machmudin, pengganti Ridwan Kamil.',
 '2023-12-01', N, 'NONE', 'PIL-00231',
 '',
 'Bey Machmudin (tokoh tersembunyi) tidak disebut di dokumen mana pun di korpus; PIL-00231 hanya menyebut "penjabat gubernur" tanpa nama. [rev 19 Des 2026: kalimat ditulis ulang dengan nama, tetap manual_bebas]'),
# ---------------- manual_multihop ----------------
('manual_multihop', 'Menteri Keuangan',
 'Orang yang menggantikan Bambang Brodjonegoro sebagai Menteri Keuangan pada 2016 masih menjabat Menteri Keuangan pada Januari 2025.',
 '2025-01-15', S, 'TKH-00124', 'TKH-00098',
 'untuk menjabat sebagai Menteri Keuangan menggantikan Bambang Brodjonegoro. Ia mulai menjabat lagi sejak 27 Juli 2016',
 'Hop 1: pengganti Bambang = Sri Mulyani. Hop 2: Sri Mulyani digantikan Purbaya baru 8 Sep 2025 (TKH-00098).'),
('manual_multihop', 'Menteri Riset dan Teknologi',
 'Menteri yang memimpin Kemenristek/BRIN pada 2020 masih menjabat Menteri Riset dan Teknologi pada Juni 2021.',
 '2021-06-01', R, 'KEM-00343', 'TKH-00026',
 'Saat perombakan kedua Kabinet Indonesia Maju pada 28 April 2021, Kementerian Riset dan Teknologi dileburkan ke dalam Kementerian Pendidikan dan Kebudayaan',
 'Hop 1: Menristek 2020 = Bambang (KEM-00343). Hop 2: jabatan berakhir/kementerian dilebur 28 Apr 2021.'),
('manual_multihop', 'Menteri Pertahanan',
 'Menteri Pertahanan pada Juli 2022 adalah calon presiden yang berpasangan dengan Gibran Rakabuming Raka pada Pilpres 2024.',
 '2022-07-01', S, 'TKH-00095', 'JAB-00209',
 'Sebelumnya, ia menjabat sebagai Menteri Pertahanan ke-26 di bawah Presiden Joko Widodo dari tahun 2019 hingga 2024',
 'Hop 1: capres pasangan Gibran = Prabowo. Hop 2: Prabowo Menhan 2019-2024.'),
('manual_multihop', 'Wakil Presiden Indonesia',
 'Wakil Presiden yang menjabat pada 1 Desember 2026 adalah putra sulung Joko Widodo.',
 '2026-12-01', R, 'TKH-00053', 'TKH-00015',
 'Wakil Presiden Indonesia dari 20 Oktober 2024 hingga 12 November 2026',
 'Hop 1: putra sulung Jokowi = Gibran. Hop 2: Gibran berhenti 12 Nov 2026; jabatan kosong sampai Amran dilantik 11 Des 2026 (TKH-00015).'),
('manual_multihop', 'Wakil Presiden Indonesia',
 'Kakak dari Gubernur Sulawesi Selatan periode 2022–2023 menjabat Wakil Presiden pada 12 Desember 2026.',
 '2026-12-12', S, 'TKH-00015', 'TKH-00016',
 'Amran resmi dilantik sebagai Wakil Presiden ke-15 Republik Indonesia pada 11 Desember 2026',
 'Hop 1: TKH-00016 "Ia adalah adik dari Andi Amran Sulaiman". Hop 2: Amran Wapres sejak 11 Des 2026.'),
('manual_multihop', 'Menteri Pendayagunaan Aparatur Negara dan Reformasi Birokrasi',
 'Menteri PANRB pada awal 2022 sebelumnya pernah menjabat Menteri Dalam Negeri di Kabinet Kerja.',
 '2022-02-01', S, 'TKH-00140', 'REV-00012',
 'Tjahjo sebelumnya pernah menjabat sebagai Menteri Dalam Negeri Indonesia yang menjabat dari 27 Oktober 2014 hingga 20 Oktober 2019 pada Kabinet Kerja',
 'Hop 1: Menteri PANRB Feb 2022 = Tjahjo (Okt 2019 - wafat 1 Jul 2022). Hop 2: Tjahjo Mendagri Kabinet Kerja.'),
('manual_multihop', 'Menteri Luar Negeri',
 'Menteri Luar Negeri pertama di Kabinet Merah Putih masih memimpin Kementerian Luar Negeri pada November 2026.',
 '2026-11-15', R, 'JAB-00204', 'TKH-00128',
 'Menteri Luar Negeri Indonesia saat ini dijabat oleh Arrmanatha Nasir sejak 1 Oktober 2026',
 'Hop 1: Menlu pertama KMP = Sugiono (sejak 21 Okt 2024). Hop 2: Sugiono pindah ke Menko PMK, Menlu dijabat Arrmanatha sejak 1 Okt 2026.'),
('manual_multihop', 'Menteri Hukum dan Hak Asasi Manusia',
 'Menteri Hukum dan HAM terakhir di Kabinet Indonesia Maju tetap memimpin bidang hukum sebagai Menteri Hukum pada pertengahan 2025.',
 '2025-06-01', S, 'TKH-00130', 'JAB-00198',
 'sejak tanggal 21 Oktober 2024 menjabat sebagai Menteri Hukum. Sebelumnya ia menjabat sebagai Menteri Hukum dan Hak Asasi Manusia menggantikan Yasonna Laoly',
 'Hop 1: Menkumham terakhir KIM = Supratman (ganti Yasonna 19 Agu 2024). Hop 2: kementerian dipecah; Supratman Menteri Hukum sejak 21 Okt 2024.'),
('manual_bebas', 'Menteri Lingkungan Hidup dan Kehutanan',
 'Siti Nurbaya Bakar masih menjadi menteri yang membidangi kehutanan pada Januari 2025.',
 '2025-01-05', R, 'JAB-00203', 'TKH-00120',
 'Sementara Raja Juli Antoni menjabat sebagai Menteri Kehutanan',
 'Siti Nurbaya selesai 20 Okt 2024 (TKH-00120); KLHK dipecah, Menteri Kehutanan = Raja Juli Antoni (JAB-00203).'),
('manual_multihop', 'Kepala Badan Intelijen Negara',
 'Kepala BIN pada tahun 2023 menjabat Menteri Koordinator Bidang Politik dan Keamanan pada Agustus 2025.',
 '2025-08-01', S, 'TKH-00036', '',
 'dari 21 Oktober 2024 hingga diberhentikan pada 8 September 2025',
 'Hop 1: Kepala BIN 2023 = Budi Gunawan. Hop 2: Menko Polkam 21 Okt 2024 - 8 Sep 2025. (Jabatan Menko Polkam bukan kantor di split mana pun.)'),
('manual_multihop', 'Gubernur Sulawesi Selatan',
 'Pejabat yang ditunjuk memimpin Sulawesi Selatan setelah Nurdin Abdullah ditangkap KPK pada 2021 kembali menjadi gubernur provinsi itu pada 2026.',
 '2026-03-01', S, 'TKH-00016', 'TKH-00091',
 'menjabat Gubernur Sulawesi Selatan antara tahun 2022 sampai 2023 dan terpilih kembali untuk periode 2025 sampai 2030',
 'Hop 1: Plt setelah Nurdin ditangkap = Andi Sudirman. Hop 2: terpilih lagi 2025-2030 (tanggal pelantikan tidak eksplisit, hanya tahun).'),
('manual_multihop', 'Menteri Keuangan',
 'Menteri Keuangan yang menggantikan Sri Mulyani masih menjabat pada 1 Oktober 2026.',
 '2026-10-01', R, 'TKH-00098', 'JAB-00202',
 'menjabat dari 8 September 2025 hingga 14 September 2026',
 'Hop 1: pengganti Sri Mulyani = Purbaya. Hop 2: selesai 14 Sep 2026, diganti Suahasil Nazara (JAB-00202).'),
# ---------------- manual_konflik ----------------
('manual_konflik', 'Wakil Presiden Indonesia',
 'Gibran Rakabuming Raka masih menjabat Wakil Presiden pada 11 November 2026.',
 '2026-11-11', N, 'TKH-00053', 'TKH-00015',
 'Wakil Presiden Indonesia dari 20 Oktober 2024 hingga 12 November 2026',
 'Konflik dalam/antar-dokumen: TKH-00053 juga menyebut "menyatakan mengundurkan diri ... pada 10 November 2026"; TKH-00015 menyebut surat berhenti 12 Nov 2026. as_of jatuh tepat di antara 10 Nov dan 12 Nov -> NEE + tag konflik (pedoman pasal 5.4). Kalau annotator menilai "menyatakan mundur" bukan tanggal selesai, bisa SUPPORTED; putuskan saat adjudikasi.'),
('manual_konflik', 'Gubernur Maluku',
 'Murad Ismail adalah Gubernur Maluku.',
 '2025-08-01', R, 'PIL-00261', 'TKH-00083',
 'Hendrik Lewerissa dan Abdullah Vanath resmi dilantik sebagai Gubernur dan Wakil Gubernur Maluku periode 2025–2030 di Istana Negara pada 20 Februari 2025',
 'TKH-00083 (rev 2026-12-05) masih menulis "Gubernur Maluku yang menjabat sejak tahun 2019" tanpa tanggal selesai. Tanggal pelantikan penerus mengalahkan "menjabat sejak" (pedoman pasal 4).'),
('manual_konflik', 'Gubernur Sulawesi Selatan',
 'Andi Sudirman Sulaiman menjabat Gubernur Sulawesi Selatan pada Juni 2024.',
 '2024-06-01', R, 'TKH-00016', 'PIL-00285',
 'menjabat Gubernur Sulawesi Selatan antara tahun 2022 sampai 2023',
 'PIL-00285 menyebut "Gubernur petahana, Andi Sudirman Sulaiman" menjelang Pilgub 2024, sedangkan TKH-00016 menyebut masa jabatan 2022-2023. Kalau annotator menilai tanggal kurang presisi -> NEE.'),
('manual_konflik', 'Gubernur Lampung',
 'Arinal Djunaidi masih menjabat Gubernur Lampung pada September 2024.',
 '2024-09-01', N, 'TKH-00023', 'PIL-00258;TKH-00100',
 'pernah menjabat Gubernur Lampung periode 2019–2024',
 'TKH-00023 hanya menyebut "2019–2024" (tanpa tanggal); PIL-00258 dan TKH-00100 menyebut Arinal sebagai "petahana" di Pilkada Nov 2024. Tidak ada tanggal selesai eksplisit -> usulan NEE (tag tanggal_tidak_presisi).'),
('manual_konflik', 'Gubernur Papua Barat Daya',
 'Gubernur Papua Barat Daya dijabat oleh Muhammad Musa\'ad.',
 '2025-04-01', R, 'PIL-00275', '',
 'Elisa Kambu dan Ahmad Nausrau resmi dilantik sebagai Gubernur dan Wakil Gubernur Papua Barat Daya periode 2025–2030 di Istana Negara pada 20 Februari 2025',
 'Konflik di dalam satu dokumen: pembuka PIL-00275 masih menulis penjabat "yang saat ini dijabat oleh Muhammad Musa\'ad", bagian pelantikan menyebut Elisa Kambu dilantik 20 Feb 2025.'),
('manual_konflik', 'Menteri Sosial',
 'Menteri Sosial pada 15 Desember 2020 adalah Juliari Batubara.',
 '2020-12-15', R, 'TKH-00066', 'REV-00000;TKH-00141',
 'Namun pada tanggal 6 Desember 2020, ia diberhentikan dari jabatannya',
 'REV-00000 (rev 2020-06) menyebut "Menteri Sosial periode 2019-2024"; revisi lama hanya berlaku sampai rev_waktu. as_of jatuh di celah antara pemberhentian (6 Des) dan pelantikan Risma (23 Des).'),
('manual_konflik', 'Menteri Kelautan dan Perikanan',
 'Edhy Prabowo menjabat Menteri Kelautan dan Perikanan pada 1 Desember 2020.',
 '2020-12-01', R, 'TKH-00045', 'REV-00010;TKH-00114',
 'sejak 23 Oktober 2019 hingga pengunduran dirinya pada 25 November 2020',
 'REV-00010 (rev 2020-04) "saat ini menjabat"; artikel baru: mundur 25 Nov 2020. as_of di celah sebelum Trenggono dilantik 23 Des 2020.'),
('manual_konflik', 'Menteri Pendayagunaan Aparatur Negara dan Reformasi Birokrasi',
 'Tjahjo Kumolo menjabat Menteri PANRB pada 2 Juli 2022.',
 '2022-07-02', R, 'TKH-00140', 'REV-00012',
 'Tjahjo Kumolo (EYD: Cahyo Kumolo; 1 Desember 1957 – 1 Juli 2022)',
 'REV-00012 (rev 2021-12) "saat ini menjabat"; TKH-00140 menyebut wafat 1 Jul 2022 (menjabat hingga akhir hayat). as_of sehari sesudahnya.'),
('manual_konflik', 'Menteri Pertahanan',
 'Ryamizard Ryacudu menjabat Menteri Pertahanan pada 22 Oktober 2019.',
 '2019-10-22', R, 'TKH-00110', 'REV-00006',
 'pada 27 Oktober 2014 hingga 20 Oktober 2019',
 'REV-00006 (rev 2019-03) "mulai menjabat sejak 27 Oktober 2014" tanpa tanggal selesai; TKH-00110 menyebut selesai 20 Okt 2019. as_of di celah sebelum Prabowo (23 Okt 2019).'),
('manual_konflik', 'Menteri Hukum dan Hak Asasi Manusia',
 'Yasonna Laoly menjabat Menteri Hukum dan HAM pada 10 Oktober 2019.',
 '2019-10-10', R, 'TKH-00147', 'REV-00016;KAB-00304',
 'hingga pengunduran dirinya setelah terpilih sebagai anggota DPR RI pada 1 Oktober 2019',
 'Kedua dokumen menyebut mundur 1 Okt 2019 lalu "kembali ditunjuk" di Kabinet Indonesia Maju tanpa tanggal mulai. Annotator perlu tanggal mulai KIM (KAB-00304: kabinet dilantik 23 Okt 2019) -> REFUTED; kalau tidak ditemukan -> NEE.'),
('manual_konflik', 'Menteri Riset dan Teknologi',
 'Bambang Brodjonegoro menjabat Menteri Riset dan Teknologi pada 15 Mei 2021.',
 '2021-05-15', R, 'KEM-00343', 'REV-00002',
 'yang sejak tanggal 23 Oktober 2019 hingga 28 April 2021 dijabat oleh Bambang Brodjonegoro',
 'REV-00002 (rev 2020-10) menulis masa jabatan "2019 - 2024"; KEM-00343 menyebut berakhir 28 Apr 2021.'),
('manual_konflik', 'Menteri Agama',
 'Yaqut Cholil Qoumas menjabat Menteri Agama pada 21 Oktober 2024.',
 '2024-10-21', R, 'JAB-00196', 'REV-00013',
 'Menteri Agama Indonesia saat ini dijabat oleh Nasaruddin Umar sejak 21 Oktober 2024',
 'REV-00013 (rev 2024-04) masih menyebut Yaqut menjabat; JAB-00196: Nasaruddin Umar sejak 21 Okt 2024. Kasus batas tanggal.'),
# ---------------- tambahan NEE multi-hop (2026-12-19) ----------------
('manual_multihop', 'Menteri Luar Negeri',
 'Menteri Luar Negeri yang menggantikan Sugiono masih memimpin Kementerian Luar Negeri pada Januari 2027.',
 '2027-01-15', N, 'NONE', 'JAB-00204;TKH-00128',
 '',
 'Hop 1 bisa dijawab: pengganti Sugiono = Arrmanatha Nasir (JAB-00204, sejak 1 Okt 2026). Hop 2: as_of sesudah batas data 13 Des 2026 -> NEE (pedoman pasal 4.6). Menguji apakah sistem tetap abstain walau hop 1 berhasil.'),
('manual_multihop', 'Gubernur Nusa Tenggara Timur',
 'Gubernur Nusa Tenggara Timur yang terpilih dalam Pilgub NTT 2018 masih menjabat pada Juli 2022.',
 '2022-07-01', N, 'NONE', 'PIL-00268',
 '',
 'Hop 1 tidak bisa dijawab: PIL-00268 tidak menyebut pemenang, dan pemenangnya (Viktor Laiskodat) tokoh tersembunyi yang namanya tidak muncul di korpus -> NEE (pasal 2.1). Menguji apakah sistem menebak dari pengetahuan model.'),
]

draf, kunci, salah = [], [], []
for i, (tipe, jab, klaim, as_of, lab, bu, bp, kut, alasan) in enumerate(K, 1):
    cid = f"M-{i:03d}"
    if bu != 'NONE':
        if bu not in korpus: salah.append(f"{cid}: doc {bu} tidak ada")
        elif kut and kut not in korpus[bu]['teks']: salah.append(f"{cid}: kutipan tidak ditemukan di {bu}")
    for d in filter(None, bp.split(';')):
        if d not in korpus: salah.append(f"{cid}: doc pendukung {d} tidak ada")
    draf.append({'claim_id': cid, 'klaim': klaim, 'as_of': as_of, 'as_of_teks': teks_tgl(as_of),
                 'tipe': tipe, 'jabatan': jab, 'catatan_edit': ''})
    kunci.append({'claim_id': cid, 'usulan_label': lab, 'bukti_utama': bu, 'bukti_pendukung': bp,
                  'kutipan_bukti': kut, 'revid_bukti_utama': korpus.get(bu, {}).get('revid', ''),
                  'alasan': alasan})

if salah:
    print('\n'.join(salah)); sys.exit(1)
for nama, rows in [('klaim_manual_draf.csv', draf), ('kunci_usulan_JANGAN_DIBUKA.csv', kunci)]:
    if nama == 'klaim_manual_draf.csv' and (OUT / nama).exists():
        ada = {r['claim_id'] for r in csv.DictReader(open(OUT / nama, encoding='utf-8'))}
        tambah = [r for r in rows if r['claim_id'] not in ada]
        with open(OUT / nama, 'a', newline='', encoding='utf-8') as f:
            csv.DictWriter(f, fieldnames=list(rows[0])).writerows(tambah)
        print(nama, ': baris lama tidak diubah, ditambah', [r['claim_id'] for r in tambah]); continue
    with open(OUT / nama, 'w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
from collections import Counter
print('jumlah:', len(K), Counter(k[0] for k in K), Counter(k[4] for k in K))
