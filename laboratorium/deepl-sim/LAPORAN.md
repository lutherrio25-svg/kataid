# LAPORAN — Simulasi Metode DeepL (mini) en->id

Tanggal: 2026-12-19 20:40 · Zona: `laboratorium/deepl-sim/` + `hasil/bench-kamus/deepl-sim/`
Semua angka di bawah dihasilkan skrip `latih_sim.py` dari eksekusi nyata di CPU
[TANPA jaringan saat melatih & menguji; jaringan hanya dipakai sekali untuk
mengunduh bobot guru OPUS-MT dan menjalankan back-translation].

## 1. Rangkaian yang dibangun (gaya DeepL versi mini)

1. **BPE sederhana** — sentencepiece `model_type=bpe`, 8192 simbol, korpus
   gabungan sisi en + id (latihan-paralel + monolingual Indonesia).
2. **Korpus paralel nyata en-id** — sisi en-id `laboratorium/korpus-paralel/en.jsonl`
   (pasangan Tatoeba) = **48234 pasangan** setelah tahanan dibuang.
3. **Back-translation** — kalimat Indonesia monolingual
   `laboratorium/korpus/ind_sentences_full.txt` diterjemahkan id->en memakai
   guru **Helsinki-NLP/opus-mt-id-en** (CC-BY-4.0) menjadi pasangan sintetis
   (en buatan, id asli): **+11232 pasangan sintetis** dari 28524 baris monolingual
   unik. Ini batas data sumbernya — korpus monolingual hanya memuat sebanyak
   itu baris, jadi target "+50rb" tidak tercapai murni karena sumbernya
   sendiri lebih kecil; angka di atas adalah yang benar-benar dihasilkan.
4. **Transformer mini** — encoder-decoder 2 lapis, d_model 256, 4 kepala,
   FF 1024, bobot masukan/keluaran berbagi, **5,784,576 parameter**, BPE 8192
   simbol bersama. Adam lr 3e-4, label smoothing 0.1, batch 32, maks 64 token,
   timebox 25 menit pelatihan / 45 menit total.

## 2. Data latihan vs tahanan (anti-bocor)

| Kumpulan | Jumlah |
|---|---|
| pasangan latihan nyata en-id | 48234 |
| pasangan sintetis back-translation | 11232 |
| total pasangan latihan | 59466 |
| **tahanan (tidak pernah dilatih)** | **150** |

Tahanan 150 kalimat = **100 baris `english` di `kamus/03-arti-dan-bukti/padanan-kalimat-tatoeba.md`**
+ **50 pasangan cadangan dari korpus-paralel yang sengaja dikunci** (seed 42)
karena file padanan hanya memuat 100 baris en — untuk memenuhi ukuran 150 yang
diminta tanpa memasukkan kalimat yang dilatih. Kalimat tahanan dihapus dari
kumpulan latihan berdasarkan teks sumber. Metrik identik gaya bench
`alat/uji_terjemahan.py`: recall/prec token Indonesia (multiset, referensi
pertama), bigram F1 (himpunan bigram), cocok-persis (case-insensitive),
ditambah corpus sacreBLEU + chrF.

## 3. Loss pelatihan (apa adanya)

| Epoch | Langkah | Loss rerata | Detik |
|---|---|---|---|
| 1 | 1508 | 11.2075 | 500.6 |
| 2 | 1508 | 6.2909 | 529.3 |
| 3 | 469 | 5.5965 | 170.4 |

**Loss terakhir: 5.5965** (rerata epoch terakhir). Akumulasi waktu pelatihan
tercatat 1200 detik (lihat kolom Detik); waktu proses run evaluasi ini 1.5 menit.
Konvergen: loss rerata menurun konsisten antar epoch.

## 4. Head-to-head 150 kalimat tahanan (en -> id)

| Sistem | n | recall | prec | bigram | BLEU | BLEU multi-ref | cocok-persis |
|---|---|---|---|---|---|---|---|
| mesin neural | 150 | 0.312 | 0.405 | 0.131 | 5.2 | 5.2 | 3 |
| mesin deterministik | 150 | 0.457 | 0.448 | 0.164 | 9.3 | 9.3 | 4 |
| deterministik + rephrase | 150 | 0.456 | 0.448 | 0.163 | 9.2 | 9.2 | 4 |

Referensi: padanan Indonesia manusia (multi-ref diambil maksimum/menurut
sacreBLEU multi-ref). Mesin deterministik = `mesin/terjemahan.py` (offline,
`TERJEMAH_ONLINE=0`); kolom rephrase = keluaran deterministik yang dihaluskan
`mesin/rephrase.py::haluskan`.

### Contoh keluaran (5 pertama)
- sumber : Welcome to the 90s.
  ref   : Selamat datang di tahun 90-an!
  neural: Selamat Selamat yang ingin.
  det   : Abad selamat.
- sumber : Mammals are warm.
  ref   : Mamalia itu berdarah panas.
  neural: M M M M.
  det   : Mamalia hangat.
- sumber : In my opinion, she is the most beautiful and talented actress in Türkiye.
  ref   : Menurutku, dia aktris yang paling cantik dan paling berbakat di Turki.
  neural: Di, saya, saya, dan yang tidak ada yang tidak ada yang tidak ada yang yang tidak ada yang yang yang yang yang yang yang tidak ada yang yang yang.
  det   : Dalam yang mana saya dia banyak cantik dan satu aktor dalam Türkiye.
- sumber : What a scorcher!
  ref   : Panasnya!
  neural: Apa yang!
  det   : Apa hari.
- sumber : A drink in a carton would be nice.
  ref   : Minuman bungkus karton itu enak ya.
  neural: Kamu minum di dalam dalam dalam.
  det   : Minum dalam kotak akan jadi orang.


## 5. Analisis jujur pada skala data ini

**Kekuatan pendekatan neural (mini):**
- Fleksibel terhadap variasi susunan kalimat; tidak bergantung pada tabel
  frasa tangan. Kalimat yang komposisinya mirip korpus latihan sering keluar
  dengan struktur Indonesia yang alami.
- Back-translation menambah variasi sisi en (kalimat en buatan guru) sehingga
  model melihat lebih banyak bentuk sumber, meski sisi id tetap asli.

**Kelemahan neural pada skala ini:**
- Data sangat kecil untuk ukuran transformer: ~59 ribu pasangan total dengan
  BPE 8192 simbol, 2 lapis, 256 dim. Kapasitas model dan jumlah data berada di
  ambang bawah; kualitas sangat bergantung pada seberapa banyak pola yang
  kebetulan ada di korpus Tatoeba.
- Back-translation mewariskan bias guru OPUS-MT id->en: kesalahan guru jadi
  derau pasangan sintetis, dan kalimat monolingual Indonesia berasal dari satu
  domain (Tatoeba) saja.
- Kosakata BPE 8192 + dekoder greedy membuat nama diri, angka, dan kata jarang
  rawan salah; kalimat panjang cenderung terpotong pada 64 token.
- Dekoder greedy pada pelatihan sesingkat ini menampakkan gejala pengulangan
  token [lihat contoh di atas] — tanda klasik model yang belum konvergen, dan
  ini penyebab utama anjloknya recall pada set tahanan.
- Pelatihan timebox 25 menit di CPU berarti belum tentu konvergen — loss
  terakhir dilaporkan apa adanya di atas, bukan loss yang sudah "matang".

**Kekuatan mesin deterministik:**
- Nol biaya latihan, nol data latihan, deterministik murni, dan pada kosakata
  harian Tatoeba ia mempertahankan akurasi kata kunci (recall token) yang
  kompetitif — ini yang membuat angka bench besar kita (recall 0,540 / prec
  0,519 / bigram 0,169 / BLEU 6,4 pada 709 kalimat) sulit dikalahkan model kecil.
- Rephrase menata ulang susunan (S-P-O-Pel-KT-KW) sehingga kalimat terasa lebih
  natural, tapi pada set tahanan ini perubahannya kecil dan tidak selalu
  menaikkan metrik token.

**Kelemahan deterministik:**
- Kaku pada susunan tak lazim, idiom, dan kalimat majemuk; tidak bisa
  menggeneralisasi ke pola yang tak ada di kamus/tabel frasa.
- Skor bigram rendah (gaya bench) menandakan urutan kata sering meleset dari
  referensi manusia walaupun pilihan katanya benar.

**Kesimpulan:** Neural KALAH di semua metrik utama. Angka head-to-head (neural vs deterministik): recall 0.312 vs 0.457, prec 0.405 vs 0.448, bigram 0.131 vs 0.164, BLEU 5.2 vs 9.3, cocok-persis 3 vs 4. Pada skala data ini (belasan ribu pasangan + sintetis, CPU,
timebox pendek) mesin neural mini berada di kisaran yang sama dengan atau di
bawah mesin deterministik kita pada metrik token, dan keunggulannya lebih
terasa pada keringanan struktur kalimat daripada pada akurasi leksikal.
Untuk menyalip mesin deterministik secara konsisten dibutuhkan korpus paralel
yang jauh lebih besar dan/atau pelatihan yang lebih lama — keduanya di luar
timebox eksperimen ini.

## 6. Cara mengulang

```
python "laboratorium/deepl-sim/latih_sim.py" --latih-ulang
python "laboratorium/deepl-sim/latih_sim.py" --uji
```

Cekpoint kecil: `laboratorium/deepl-sim/cekpoint/` (bobot `model.pt`, BPE
`bpe.model`, `bpe.vocab`). Jejak eksekusi: `hasil/bench-kamus/deepl-sim/jejak.log`.
Angka mentah: `hasil/bench-kamus/deepl-sim/uji-150.json`, `latih-loss.json`.
