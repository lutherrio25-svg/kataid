# Sumber — data asal kamus & bukti

## Ringkas

| Sumber | Isi |
|---|---|
| `tatoeba/` | **57.150 bukti penutur** + 834 pasangan ber-ID (bench) |
| `kamus-luar/` | panen JMDict · Zdic · NIKL · SEALang · GNU · Wiktionary · PyThaiNLP |
| `kata-*.txt` | inventaris kata per bahasa (14+ file) |
| `swadesh-*.json` | daftar swadesh (Wiktionary & asisten) |
| `panlex/` | **PanLex Lite [CC0 1.0]** — padanan ind-000 utk km/lo/my/tet |
| `alt/` | **ALT Parallel Corpus [CC BY 4.0, NICT]** — 20.106 kalimat id/khm/lo/my |

## Sumber & bukti
Semua file di folder ini adalah data mentah sumber — bukan turunan mesin. Turunan ada di `kamus/03-arti-dan-bukti/mesin/`.

## Aturan
- Jangan ubah file sumber; koreksi lewat kurasi (`../kurasi-verif`).
- Sitasi sumber luar dicatat di `kamus-luar/README.md`.

## Lisensi sumber panen SEA (2026-12-17)
- **PanLex Lite** — CC0 1.0 Universal (PanLex / The Long Now Foundation, panlex.org).
  DB SQLite `panlex_lite.zip` [2.662.705.304 B] diunduh dari arsip Wayback utk file
  resmi `db.panlex.org/panlex_lite.zip` [snapshot 2024-06-23 — URL resmi
  `github.com/roedhaheimer/panlex-lite` 404 & `db.panlex.org`/`data.panlex.org`
  sudah mati]. Ekstrak turunan `padanan-ind-<kode>.tsv` = padanan ind-000
  tervalidasi glosa [frek-ind.json · maks 4 kata · tanpa angka/tanda].
- **ALT Parallel Corpus** — CC BY 4.0 © National Institute of Information and
  Communications Technology (NICT), Jepang. `ALT-Parallel-Corpus-20191206.zip`
  dari `www2.nict.go.jp/astrec-att/member/mutiyama/ALT/` · kutipan: Hammam Riza,
  …, Masao Utiyama, Chenchen Ding (2016) "Introduction of the Asian Language
  Treebank", Oriental COCOSDA. Dipakai utk frek kemunculan kata [longest-match]
  sisi km/lo/my.
- Unduhan zip & `db.sqlite` mentah tidak di-commit [bisa diunduh ulang]; ekstrak
  turunan TSV di-commit sebagai bahan panen.

## Sumber panen sastra/literer Jepang (2026-12-19)
- **Aozora Bunko [青空文庫]** — https://www.aozora.gr.jp/ [indeks
  `/index_pages/index_all.html`, teks `/cards/<persona>/files/<karya>_txt_<versi>.zip`].
  **Domain publik** (karya sastra hak cipta kedaluwarsa; situs meminta atribusi
  '出典: 青空文庫' + nomor kartu). Unduhan: **1.233 karya · 21.796.242 karakter**
  ke `aozora-bunko/teks/` [mentah, tidak di-commit — bisa diunduh ulang;
  `aozora-bunko/index.jsonl` + `cards.json` = manifest turunan].
  Dipakai utk frek kosakata puitis ja [lihat `kamus/03-arti-dan-bukti/kandidat-sastra-ja.md`].
- **Wiktionary (en) — entri ber-tag sastra/puitis** [CC BY-SA 4.0]:
  kategori `Category:Japanese poetic terms` (112 entri) +
  `Category:Japanese literary terms` (500 entri) via API kategori MediaWiki
  [`wiktionary-sastra-ja/kategori-sastra.json`]. Turunan dump **kaikki.org**
  [CC BY-SA 4.0] `https://kaikki.org/dictionary/Japanese/kaikki.org-dictionary-Japanese.jsonl`
  [387 MB] URL dicatat; ekstraksi entri ber-tag memakai API Wiktionary hulu
  [data sama] karena dump mentah tak disimpan [ikuti pola raw-dihapus].
- **Tatoeba (ja)** [CC BY 2.0 FR] — pencarian tag 'literary' via API
  (2026-12-19) TIDAK mengembalikan entri ja; dicatat: tidak tersedia.
  Bukti kalimat ja tetap memakai `tatoeba/` + `kamus/02-kalimat/japanese.md`.
- **OMW 1.4 × Wordnet Bahasa** [MIT] — glosa id berbukti sinset utk kata
  puitis [しじま, 黎明, 明星, 啜り泣き, 朝ぼらけ, 影法師, 幻, 灯火].

## Sumber gelombang T1-80 tahap-5 (2026-12-19) — glosa BARU ko/zh/th
- **kaikki.org / Wiktextract** [CC BY-SA 4.0 — turunan Wiktionary] — dump JSONL
  edisi Korean/Chinese/Thai/Indonesian:
  `kaikki.org/dictionary/<Korean|Chinese|Thai|Indonesian>/kaikki.org-dictionary-<bahasa>.jsonl`.
  Dipakai utk serapan/kognate `descendants` & etimologi ber-label Indonesia.
- **dump Wikimedia idwiktionary** [CC BY-SA 4.0] —
  `dumps.wikimedia.org/idwiktionary/latest/idwiktionary-latest-pages-articles.xml.bz2`
  [43 MB]. Entri bahasa Korea/Mandarin/Thai + halaman `Indeks:…/Serapan` = glosa
  langsung bahasa Indonesia.
- **OMW 1.4 [Open Multilingual Wordnet]** [Wordnet Bahasa ind = MIT; Thai WN =
  wordnet-license; COW = wordnet-license] —
  `raw.githubusercontent.com/nltk/nltk_data/gh-pages/packages/corpora/omw-1.4.zip`.
  Pivot sinset: `tha/wn-data-tha.tab` + `cow/wn-data-cmn.tab` -> `msa/wn-data-ind.tab`
  [`ind:lemma` / `ind:def`]. OMW 1.4 TIDAK memuat wordnet Korea.
- **OPUS Dictionaries** [opus.nlpl.eu] — pasangan `ko-id`/`zh-id`/`th-id` TIDAK ada
  (404 di `download.php?f=Dictionaries/...`); API opusapi kosong utk pasangan tsb.
- Ekstrak kandidat tersaring ketat [makna tunggal ≤4 kata, tanpa angka/tanda/meta/SAMP;
  ragu = SKIP] di `ekstrak-tahap5/kandidat-<bahasa>-tahap5.jsonl`
  [format {"kata","kandidat","glosa","sumber"}] + turunan builder
  `kamus/03-arti-dan-bukti/mesin/kandidat-online-<bahasa>-2.jsonl`.
- Unduhan mentah [kaikki *.jsonl 1,5 GB · omw-1.4.zip 26 MB · idwiktionary *.bz2
  43 MB] TIDAK di-commit — bisa diunduh ulang dari URL di atas; hanya ekstrak
  turunan yang di-commit.

## Status
Lengkap · 57.150 bukti penutur · 834 pasangan bench ber-ID · panen SEA
[PanLex CC0 + ALT CC BY 4.0] masuk `kamus/07-terverifikasi/<bahasa>-02.md` ·
tahap-5: sumber glosa BARU ko/zh/th masuk `ekstrak-tahap5/`.

## Sumber gelombang KORPUS BESAR (2026-12-19) — 9 bahasa LEMAH [ko zh th tl ms tet lo my km]
Unduhan mentah di `laboratorium/korpus/unduhan-korpus/` [~890 MB] TIDAK di-commit
[bisa diunduh ulang dari URL di bawah]; turunan panen yang di-commit:
`kata-<bahasa>-korpusbesar.txt` + `korpus-besar/hasil-panen-*.json` + lapisan 01/02/03.
- **Wikipedia dump XML** [CC BY-SA 4.0 — Wikimedia Foundation, `dumps.wikimedia.org`]:
  `https://dumps.wikimedia.org/<kode>wiki/latest/<kode>wiki-latest-pages-articles.xml.bz2`
  untuk kode `tet lo km tl my th` [3,5 MB · 9,9 MB · 33,6 MB · 91,3 MB · 77,8 MB · 516,7 MB].
  Dipanen: teks artikel [markup dibersihkan] -> kata, kalimat, frasa.
- **Leipzig Corpora Collection (Wortschatz Leipzig, Univ. Leipzig)** —
  `https://downloads.wortschatz-leipzig.de/corpora/zho_news_2020_100K.tar.gz` [36,1 MB] dan
  `https://downloads.wortschatz-leipzig.de/corpora/kor_news_2020_100K.tar.gz` [24,1 MB]
  [masing-masing 100.000 kalimat berita]. Lisensi/syarat pakai: Terms of Usage Wortschatz
  Leipzig [`wortschatz.uni-leipzig.de` — halaman Terms of Usage; pemakaian dgn sitasi
  koleksi]. Frek kata dari berkas `-words.txt` = frek TERHITUNG korpus.
- **OPUS OpenSubtitles v2018 [pasangan id-<kode>]** —
  `https://object.pouta.csc.fi/OPUS-OpenSubtitles/v2018/moses/id-<kode>.txt.zip` utk
  `ko th ms tl` [18,8 MB · 56,4 MB · 43,4 MB · 0,2 MB]; sisi teks <kode> yang dipanen.
  OPUS = the open collection of parallel corpora [Tiedemann 2016]; subtitle OpenSubtitles
  dirilis opensubtitles.org [CC-BY] — atribusi via OPUS/OpenSubtitles. PASANGAN
  `id-zh/id-km/id-lo/id-my/id-tet` TIDAK ada di v2018 [HTTP 404 — dicatat apa adanya].
- **OPUS TED2020 v1 [pasangan id-zh]** —
  `https://object.pouta.csc.fi/OPUS-TED2020/v1/moses/id-zh.txt.zip` [0,6 MB], sisi `.zh`;
  berkas `LICENSE` paket: "same license as the original sources" [transkrip TED = CC BY 4.0].
- Panen: `laboratorium/panen/panen_korpus_besar.py` -> **01-kata** token baru
  [huruf murni · len>=3 · frek>=2 · nkey dedupe global] dgn frek terhitung,
  **02-kalimat** contoh pola taat [huruf+tanda baca, tanpa digit/URL/markup, 8-240 karakter],
  **03 kandidat** frasa 2-4 gram baru [`mesin/kandidat-frasa-korpus-<bahasa>-1.jsonl`,
  status PERLU VERIFIKASI]. N-gram TIDAK disalurkan ke 06 [fokus].

## Bitext paralel 6×6 — OPUS [2026-12-20]

15 pasangan (id/en/ja/zh/ko/ru) × 7 korpus via `object.pouta.csc.fi` [API opus.nlpl.eu].
Bersih: dedupe nkey global · buang `src==tgt` · rasio panjang >2× · huruf <50% ·
**anti-bocor: 834 pasangan Tatoeba bench + tahanan deepl-sim DIBUANG**.
Mentah di scratch `bersih-opus/{utama,full}/<pasangan>/<korpus>-N.jsonl` (tier `utama` =
bebas lisensi restriktif, `full` = TED/CC*); hasil panen ke `laboratorium/korpus-paralel/`.
Total pasangan bersih tercatat: **9,648,583**.

### Lisensi per korpus

| Korpus | Lisensi | Tier |
|---|---|---|
| TED2020 | CC BY-NC-ND 4.0 (TED talks) | full |
| WikiMatrix | CC-BY-SA 4.0 (halaman OPUS) | utama |
| ParaCrawl | CC0 (paracrawl.eu: 'no rights reserved') | utama |
| NLLB | ODC-By (rilis OPUS; NLLB-Seed/NLLB-MD asli CC-BY-SA 4.0) | utama |
| opus100 | OPUS-100: tidak termirroring di opus.nlpl.eu (Helsinki-NLP/opus-100) | utama |
| CCMatrix | tanpa lisensi eksplisit di OPUS; rilis Meta LASER 'freely available' | full |
| CCAligned | tanpa lisensi eksplisit di OPUS; 'no claims of IP on preparation' (statmt.org) | full |

OPUS-100 tidak termirroring di opus.nlpl.eu (404) — daftar resmi:
`github.com/Helsinki-NLP/opus-100`. ParaCrawl hanya tersedia untuk pasangan en-* [v9].

### Status per pasangan [jumlah pasangan bersih]

| Pasangan | Dapat | Tidak ada / 404 |
|---|---|---|
| id-en | TED2020 158,545, WikiMatrix 250,000, NLLB 250,000, CCMatrix 4, CCAligned 141,451 | ParaCrawl (404-moses), opus100 (404-moses) |
| id-ja | TED2020 142,591, WikiMatrix 67,545, NLLB 250,000, CCMatrix 250,000 | ParaCrawl (404-moses), opus100 (404-moses), CCAligned (404-moses) |
| id-zh | TED2020 5,716, WikiMatrix 50,827, NLLB 250,000, CCMatrix 5,310 | ParaCrawl (404-moses), opus100 (404-moses), CCAligned (404-moses) |
| id-ko | TED2020 151,045, WikiMatrix 41,356, NLLB 250,000, CCMatrix 250,000 | ParaCrawl (404-moses), opus100 (404-moses), CCAligned (404-moses) |
| id-ru | TED2020 154,697, WikiMatrix 124,031, NLLB 250,000, CCMatrix 11 | ParaCrawl (404-moses), opus100 (404-moses), CCAligned (404-moses) |
| en-ja | TED2020 49,976, WikiMatrix 250,000, NLLB 250,000, CCMatrix 24, CCAligned 250,000 | ParaCrawl (404-moses), opus100 (404-moses) |
| en-zh | TED2020 11,305, WikiMatrix 250,000, ParaCrawl 250,000, NLLB 250,000, CCMatrix 11,891 | opus100 (404-moses), CCAligned (404-moses) |
| en-ko | TED2020 250,000, ParaCrawl 250,000, NLLB 250,000, CCMatrix 14, CCAligned 49,986 | WikiMatrix (dilewati-batas), opus100 (404-moses) |
| en-ru | TED2020 250,000, WikiMatrix 50,000, ParaCrawl 250,000, CCAligned 250,000 | NLLB (dilewati-batas), opus100 (404-moses), CCMatrix (dilewati-batas) |
| ja-zh | TED2020 13,758, WikiMatrix 249,702, NLLB 250,000, CCMatrix 6,061 | ParaCrawl (404-moses), opus100 (404-moses), CCAligned (404-moses) |
| ja-ko | TED2020 250,000, WikiMatrix 214,541, NLLB 250,000, CCMatrix 35 | ParaCrawl (404-moses), opus100 (404-moses), CCAligned (404-moses) |
| ja-ru | TED2020 250,000, WikiMatrix 179,783, NLLB 250,000, CCMatrix 39 | ParaCrawl (404-moses), opus100 (404-moses), CCAligned (404-moses) |
| zh-ko | TED2020 14,176, WikiMatrix 50,335, NLLB 250,000, CCMatrix 32,471 | ParaCrawl (404-moses), opus100 (404-moses), CCAligned (404-moses) |
| zh-ru | TED2020 11,735, WikiMatrix 103,896, NLLB 250,000, CCMatrix 5,726 | ParaCrawl (404-moses), opus100 (404-moses), CCAligned (404-moses) |
| ko-ru | TED2020 250,000, WikiMatrix 83,385, NLLB 216,615, CCMatrix 250,000 | ParaCrawl (404-moses), opus100 (404-moses), CCAligned (404-moses) |
