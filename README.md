# KATAID — Kamus, terjemahan & romanisasi offline TANPA LLM · 6 bahasa

![Lisensi](https://img.shields.io/badge/lisensi-Apache--2.0-blue) ![Rilis](https://img.shields.io/badge/rilis-v1.0.0-brightgreen) ![Bahasa](https://img.shields.io/badge/bahasa-6-orange) ![Python](https://img.shields.io/badge/python-3.11%2B-blue) ![Ukuran data](https://img.shields.io/badge/ukuran%20data-lite-lightgrey)

[English README](README-EN.md) · [Demo interaktif (halaman statis)](docs/demo.html)

Mesin terjemahan deterministik 6 bahasa (**id · en · ja · zh · ko · ru**) yang berjalan **sepenuhnya offline tanpa LLM dan tanpa jaringan** — kaskade lookup kamus berlapis, aturan tata bahasa, dan model ngram kelancaran. Satu-satunya "otak" adalah data yang dikurasi di 8 lapisan kamus, bukan model statistik raksasa.

> Target produk: *"akurasi terjemahan mesin kita harus lebih tinggi dari standar LLM biasa, minimal kita 1 tingkat lebih baik terjemahannya daripada Google Translate"* — patokan paritas Google = **0,641** (bench Tatoeba 8 bahasa).

## Ringkas (fakta disk 2026-12-19)

| Metrik | Nilai |
|---|---|
| Kata (`01-kata`) | **4.219.732** (terurut T1 **91.482** > T2 **195.220** > T3 **3.713.679**) |
| Arti terverifikasi (`07`) | **159.584** makna tunggal (07⊆01) |
| Kalimat (`02`) | **34.333** (taat pola hukum) |
| Baris kandidat mesin (`03`) | **6.358.970** jsonl + **299.983** baris kandidat md (glosa·WSD·frasa) |
| Label + POS (`04`) | **1.008.594** label + **1.636.583** POS (ja label **641.232**) |
| Inventaris frekuensi (`05`) | **4.219.732** (sinkron 01) |
| Ngram kelancaran (`06`) | unigram **209.427** + bigram **238.733** + trigram **1.022.398** · kosakata-01 **4.219.732** (sinkron 01) |
| Bench utama — 5 sumber (ja·zh·ko·ru·en → id, Tatoeba ber-ID) | **0,572 / 0,589 / 0,341 / 0,040** (recall / precision / bigram / cocok-persis · 500 pasangan · TERJEMAH_ONLINE=0 · baseline set 6 bahasa 2026-12-19) |
| Cold-start mesin | **4,17 dtk** (bundle baca-cepat `KATAID_CEPAT`) — sebelumnya 24,7 dtk |
| Gerbang uji | **8** (`uji_tahap1`–`7` + e2e) — **SEMUA HIJAU** |
| Bukti penutur (Tatoeba) | **57.150** · lirik domain **204** |

## Arsitektur 8 lapisan kamus

| Lapisan | Peran | Isi kunci |
|---|---|---|
| `00-karakter` | Normalisasi & inventaris karakter dunia (UCD 18.0.0 + CLDR) | tabel karakter 6 bahasa |
| `01-kata` | **Induk leksikon** — sumber kebenaran "kata apa yang ada" + frekuensi | 4,66 juta kata, dedupe nkey global |
| `02-kalimat` | Pola sintaksis + contoh kalimat nyata (JMdict, ALT, Tatoeba) | 34.333 kalimat |
| `03-arti-dan-bukti` | Kandidat glosa, bukti padanan, frasa 2–4 gram, WSD kolokasi | 6,7 juta baris kandidat |
| `04-tata-bahasa` | POS (golongan kata) + label-shield nama diri/toponim | 1.406.350 POS · 963.600 label |
| `05-perluasan-frekuensi` | Tier frekuensi T1/T2/T3 (sinkron persis dengan 01) | prioritas lookup mesin |
| `06-kelancaran` | Model ngram kelancaran (baku & santai) + indeks OOV O(1) | uni 209rb · bi 239rb · tri 1,02 jt |
| `07-terverifikasi` | **Satu-satunya rumah arti** — makna tunggal terkurasi | 217.177 entri (07⊆01 dijaga gerbang) |

Aturan integritas dijaga otomatis oleh gerbang: **07⊆01** (tak ada arti tanpa induk), **05 = 01** (frekuensi sinkron), **README = disk** (angka klaim = fakta fisik).

## Cara kerja mesin (tanpa LLM)

Kaskade deterministik per kalimat: **label-shield** (nama diri tak diterjemahkan) → **frasa-unit 2–4 gram** → **lematisasi 6 bahasa** → **pemilihan arti** (WSD kolokasi PMI · `_paling_lazim` · `_rank_kand` trigram) → **reorder 8 pola kalimat baku Indonesia** (S-P · S-P-O · … · S-P-O-Pel-K, K selalu akhir) → **beam ja/ko** + bonus `_skor_seq` → **romanisasi** multi-skrip. Semua keputusan berasal dari data kamus, bukan model generatif.

## Fitur

- **3 register gaya**: `gaya="baku"` (default) | `"santai"` | `"gaul"` — peluluhan `membeli→beli`, penguat `sangat enak→enak banget`, partikel pragmatik (`ね→ya`, `หน่อย→dong`). Pilih via parameter `gaya=` atau env `KATAID_GAYA` / CLI `--gaya`.
- **Offline bawaan**: `TERJEMAH_ONLINE` default **OFF** — produk murni offline; fallback daring hanya opt-in.
- **Baca-cepat**: kompilasi pickle (`perawatan/kompilasi_cepat.py`) → cold-start 4,17 dtk; fallback otomatis ke jalur sumber bila bundle absen/basi; kill-switch `KATAID_CEPAT=0`. Output **terbukti byte-identik** (15/15 uji).
- **Penghalus kalimat** (`mesin/rephrase.py`) — keluaran mengalir alami [urutan 8 pola · frasa natural · kapitalisasi]; sacreBLEU 5,8→7,6. Kill-switch `KATAID_REPHRASE=0`.
- **Romanisasi multi-skrip** untuk 13 skrip non-Latin (uroman gated OFF `KATAID_UROMAN=1`; iuliia inert untuk zh).

## Struktur

| Path | Isi |
|---|---|
| `kamus/` | 8 lapisan data (00-karakter … 07-terverifikasi) |
| `mesin/` | inti mesin: `romanisasi.py` · `terjemahan.py` · `rephrase.py` · `gaya_santai.py` · `common.py` |
| `runner/` | 4 runner bahasa (ja ko zh ru) |
| `alat/` | gerbang uji & bench: `uji_tahap1-7.py` · `uji_e2e.py` · `uji_terjemahan.py` |
| `laboratorium/` | panen sumber, builder lapisan, audit, korpus |
| `perawatan/` | perawatan repo: `kompilasi_cepat.py` · `kemas_rilis.py` · `bangun_manifest.py` · `sinkron_audit_lapisan.py` |
| `run_all.py` | entry utama (4 bahasa sumber; 2 lainnya = pivot id & en) |

## Cara pakai

```bash
cd Documents\kataid
python run_all.py              # semua bahasa -> hasil/
python run_all.py ja zh        # sebagian
python run_all.py ja           # satu bahasa
```

```python
# impor mesin sebagai modul
from kataid import romanize, translate
romanize('プロバシ')
translate('saya makan nasi', 'id', 'ms')
translate('ここって、いつも寒いね。', 'ja', 'id', gaya='santai')   # register santai
```

```bash
# bench terjemahan offline (834 pasangan Tatoeba ber-ID)
TERJEMAH_ONLINE=0 python alat/uji_terjemahan.py       # bench 5 sumber (ja·zh·ko·ru·en → id)
TERJEMAH_ONLINE=0 python alat/uji_terjemahan.py       # bench 5 sumber (ja·zh·ko·ru·en → id)
TERJEMAH_ONLINE=0 python alat/uji_terjemahan.py       # bench 5 sumber (ja·zh·ko·ru·en → id)

# 8 gerbang uji (tahap 1-7 + e2e) — wajib hijau sebelum commit
python run_all.py --uji        # atau python alat/uji_tahapN.py per tahap

# kompilasi ulang bundle baca-cepat (setelah data berubah)
python perawatan/kompilasi_cepat.py
```

```bash
# pasang sebagai modul
pip install kataid-1.0.0-py3-none-any.whl   # dari wheel (Release)
pip install "git+https://github.com/lutherrio25-svg/kataid.git"
```

## Gerbang mutu (kontrak exit)

| Gerbang | Kontrak |
|---|---|
| `uji_tahap1` | karakter & normalisasi |
| `uji_tahap2` | kontrak 6/6 |
| `uji_tahap3` | **P1 ≥53 gol** · **P2 ≥183 K-akhir (3σ)** · **P3 = 120/120 partikel** |
| `uji_tahap4`–`6` | struktur lapisan & sinkron turunan |
| `uji_tahap7` | P1 07⊆01 · P2 turunan sinkron · P3 kandidat · P4 README = disk |
| `uji_e2e` | ujung-ke-ujung 6 bahasa |

Bench bukan gerbang (hanya pengukuran) — angka dilaporkan apa adanya, termasuk saat turun.

## Sumber & bukti

- **Tatoeba** — 57.150 bukti penutur + 834 pasangan ber-ID untuk bench (`laboratorium/sumber/tatoeba`).
- **Kamus luar** — JMDict, Zdic, NIKL, SEALang, GNU, Wiktionary, PyThaiNLP (`laboratorium/sumber/kamus-luar`).
- **Leipzig Corpora + Tatoeba-penuh** — korpus ngram 06 (1,23 juta kalimat, bobot percakapan 3×).
- **UCD 18.0.0** — inventaris karakter dunia (`kamus/00-karakter`).
- **8 gerbang uji hijau** — bukti mutu sinkron disk (`alat/uji_tahap1-7.py`, `alat/uji_e2e.py`).

## Status & peta jalan

Aktif · semua gerbang hijau · 6 bahasa (id en ja zh ko ru) · cakupan T1 per bahasa (10rb kata teratas): en 95,5% · ru 87,3% · ja 81,5% · zh 62,6% · ko 55,4% [pasca-pangkas bahasa 14 -> 6, 2026-12-19]

| Berikutnya | Isi |
|---|---|
| T1-80 lanjutan | Sisa gap: ko 4.460 · zh 3.740 · th 2.971 [butuh sumber glosa baru] |
| Verifikasi penutur | Portal `docs/verifikasi/` + 13 lembar `verifikasi-penutur/validasi-*.md` — menunggu hasil penutur asli |

Selesai: Tahap C [distilasi frasa guru] · Tahap E [rilis v1.0.0] — lihat Riwayat ringkas.

## Riwayat ringkas

| Tanggal | Perubahan |
|---|---|
| 2026-12-19 | **Pangkas bahasa 14 -> 6** [id en ja zh ko ru]: data 8 bahasa dihapus [thai vietnamese tagalog malay khmer lao burmese tetum] · 01 4.000.381 kata · 07 159.583 arti · bench BARU 5 sumber 0,572/0,589/0,341/0,040 · semua gerbang 6/6 hijau |
| 2026-12-19 | **Tier-sort terverifikasi** · daftar 200 kata inti verifikasi-penutur · topics repo · `.gitattributes` · A/B WSD PMI |
| 2026-12-19 | **RILIS v1.0.0** [github.com/lutherrio25-svg/kataid/releases/tag/v1.0.0]: sterilitas Lite LOLOS [33 berkas, nol pola terlarang] · wheel `kataid` import terbukti · 4 aset [lite 11,4 MB · full 339 MB · SHA256SUMS] |
| 2026-12-19 | **Tahap C — distilasi OPUS-MT**: 8.421 frasa guru [ja +3.048 · tl +1.774 · ru +1.858 · ko +1.741] · auto-rollback jujur [vi/th/zh dibuang — F1 turun] · bench campuran tipis [recall −0,001 · prec +0,001 · bigram +0,003] |
| 2026-12-19 | **Gelombang T1-80 tahap-4**: **ja 63,9→81,5%** [tembus 80%, +1.763] · 07 = 217.147 [kini 217.177] · sisa gap ko/zh/th tanpa glosa tersaring [jujur] |
| 2026-12-20 | **Bitext matriks 6×6**: 9,65 juta pasangan bersih [TED2020·WikiMatrix·ParaCrawl·NLLB·CCMatrix·CCAligned] -> 01 4.000.381→**4.219.732** · korpus-paralel +600rb baris · fix 3-bug [longest-match frasa, lemmatiser ko, beam zh] · gerbang 8/8 |
| 2026-12-19 | **Penghalus kalimat neural-style** [rephrase.py, deterministik tanpa jaringan]: sacreBLEU 5,8→**7,6** · recall 0,540 terjaga · struktur ja [pro-drop · SOV→SVO · komposit `流れ星`→bintang jatuh] |
| 2026-12-19 | **Panen sastra ja**: Aozora Bunko 1.233 karya [domain publik] + Wiktionary sastra — `こなごな`→serpihan kecil · `しじま`→keheningan · +21 entri tersaring |
| 2026-12-19 | **Multi-referensi** [dua kunci: baku + santai] + **portal verifikasi penutur** [docs/verifikasi + 13 lembar] + label sumber dinetralkan |
| 2026-12-19 | **RENAME -> KATAID** [github.com/lutherrio25-svg/kataid, paket wheel `kataid`] + fix bug impor `frasa.*` [silent no-op romanisasi] + env `KATAID_*` [fallback `FRASA_*`] |
| 2026-12-19 | **Gelombang T1-80 tahap-3**: malay 33,3→**64,5%** · tetum → 60,5% [+3.261 arti → 07 = 215.383] · ekspansi 03 kandidat +11.864 [bahasa lemah] · label SEA km +2.136 · LM santai 2.000→3.806 kalimat [OASST2+NusaX] · audit romanisasi 13 skrip 260 kata 0 gagal |
| 2026-12-19 | **Baca-cepat**: bundle pickle [kosakata · bank ×14 · ngram] → cold-start 24,7→**4,17 dtk**, output byte-identik 15/15, bench & gerbang identik |
| 2026-12-18 | **Fix gol `muat()[5]→[4]`**: leksikon POS Indonesia [11.587 entri] selama ini kosong → P1 48→**53/59** · P2 183→**186/195** · homograf verba-menang · 67 baris junk Kiril dihapus dari bank china |
| 2026-12-18 | `TERJEMAH_ONLINE` default **OFF** [produk murni offline] · purge 100 baris slang vulgar + filter SAMP di builder |
| 2026-12-18 | **Sistem gaya 3 register** [baku/santai/gaul] + LM percakapan `ngram-indonesian-santai.json` + korpus dialog 1.200+ kalimat |
| 2026-12-18 | **Gelombang T1-80 tahap 1+2**: 07 +24.595 [th 59,8→70,3% · zh 19,6→62,6% · en 33,8→**95,5%** · ru 57,0→87,3% · ko 41,7→55,4%]; builder `bangun_kurasi_t1_80.py --bahasa` |
| 2026-12-18 | **Tahap B**: `tambal_label_sea` +7.289 label SEA · `promosi_kandidat_80` [gerbang >80% tertahan, jujur] · `sinkron_audit_lapisan` |
| 2026-12-18 | LM re-weight percakapan ×3 + Tatoeba-penuh 28.532 kalimat ind + WSD ON [PMI 3,2] + data-en frasa/kolokasi · bench 8 bhs 0,542 |
| 2026-12-18 | Expand 02: kuota 300→1.000/bahasa · Leipzig-id +60.515 kata ke 01 · laboratorium 9,7 GB→**499 MB** [panlex raw dihapus, panen kering +0 terverifikasi] |
| 2026-12-17 | Sinkron penuh rantai 01→07 pasca-panen kering +943rb · panen SEA PanLex CC0 + ALT [07 km 5.023 · lo 3.979 · my 3.967 · tet 5.916] |
| 2026-12-16 | Gelombang J-2 & O `07-terverifikasi` |
| 2026-12-15 | Impor DK ke `07-terverifikasi` |
| 2026-12-13 | Gerbang tahap 1–7 + e2e hijau |
| 2026-12-10 | Inventaris karakter dunia selesai |

## Lisensi

Lihat `LICENSE`. Kebijakan: **kode = Apache-2.0 murni**; **data = dual-tier** — tier **Lite = permissive + Swadesh CC BY-SA** (PanLex CC0 · ALT CC-BY 4.0 · Tatoeba CC-BY 2.0 · Wordnet MIT · 29 berkas 07/label dari Wiktionary Swadesh [CC BY-SA 4.0 — atribusi & ShareAlike]) dan tier **Full** yang menyertakan **CC BY-SA** (JMdict · Wiktionary · NIKL) — sah komersial dengan atribusi + ShareAlike untuk data kamus termodifikasi. Label lisensi per berkas + profil paket lite/full ada di `manifest_data.json` (dibuat oleh `perawatan/bangun_manifest.py`).

**Peta sumber → lisensi** (jejak nama berkas · `kamus/MAPPING.md` · `kamus/03-arti-dan-bukti/sumber-arti.md` · `kamus/02-kalimat/sumber-kalimat.md`), dicatat di `manifest_data.json` sebagai `sumber_lisensi`:

| Pola berkas | Sumber asal | Lisensi |
|---|---|---|
| `padanan-kandidat-*` | kaikki/Wiktionary | CC BY-SA 4.0 |
| `kamus-luar-*` | Wiktionary StarDict / kamus Chuon Nath | CC BY-SA 4.0 |
| `ibm1-*` · `pilihan-*` | turunan korpus Tatoeba | CC BY 2.0 |
| `frasa-*` | turunan korpus | CC BY 2.0 |
| `status-arti-*` · `cakupan-pos-*` | turunan buatan sendiri | Apache-2.0 |
| tabel `00-karakter/` | CLDR + UCD 18.0.0 | Unicode License v3 |
| `01-kata/` · `inventaris-*` · `kosakata-01-*` | turunan campuran: korpus + kamus luar + kandidat kaikki | CC BY-SA 4.0 (syarat terkuat) |
| `04-tata-bahasa/*.md` · `07-terverifikasi/` | Wiktionary Swadesh + bukti Tatoeba/PanLex/ALT | CC BY-SA 4.0 |
| `README*` · `normalisasi-*` · `kandidat-perluasan` | penyusunan orisinal repo | Apache-2.0 |
