# KATAID — Offline dictionary, translation & romanization WITHOUT LLM · 6 languages

![License](https://img.shields.io/badge/license-Apache--2.0-blue) ![Release](https://img.shields.io/badge/release-v1.0.0-brightgreen) ![Languages](https://img.shields.io/badge/languages-6-orange) ![Python](https://img.shields.io/badge/python-3.11%2B-blue) ![Data size](https://img.shields.io/badge/data%20size-lite-lightgrey)

[Bahasa Indonesia](README.md) · [Interactive demo (static page)](docs/demo.html)

A deterministic translation engine for 6 languages (**id · en · ja · zh · ko · ru**) that runs **fully offline with no LLM and no network** — a layered dictionary-lookup cascade, grammar rules, and an n-gram fluency model. The only "brain" is curated data across 8 dictionary layers, not a giant statistical model.

> Product target: *"our machine translation accuracy must exceed the average LLM standard — at least one level better than Google Translate"* — the Google-parity benchmark is **0.641** (Tatoeba bench, 8 languages).

## Snapshot (disk facts, 2026-12-19)

| Metric | Value |
|---|---|
| Words (`01-kata`) | **4.000.381** (tiered T1 **91.482** > T2 **195.220** > T3 **3.713.679**) |
| Verified senses (`07`) | **159.583** single-sense entries (07⊆01) |
| Sentences (`02`) | **34.333** |
| Machine candidate rows (`03`) | **6.358.970** jsonl + **299.983** candidate md rows |
| Labels + POS (`04`) | **963.600** labels + **1.406.350** POS (ja labels **641.232**) |
| Frequency inventory (`05`) | **4.000.381** (synced with 01) |
| Fluency n-grams (`06`) | unigram **209,427** + bigram **238,733** + trigram **1,022,398** |
| Bench (5 sources ja·zh·ko·ru·en → id, Tatoeba) | **0.572 / 0.589 / 0.341 / 0.040** (recall / precision / bigram / exact-match · 500 pairs · TERJEMAH_ONLINE=0 · new 6-language baseline 2026-12-19) |
| Cold start | **4.17 s** (fast-read bundle `KATAID_CEPAT`) — previously 24.7 s |
| Test gates | **8** (`uji_tahap1`–`7` + e2e) — **ALL GREEN** |
| Speaker evidence (Tatoeba) | **57,150** · domain lyrics **204** |

## 8-layer dictionary architecture

| Layer | Role | Key contents |
|---|---|---|
| `00-karakter` | Normalization & world character inventory (UCD 18.0.0 + CLDR) | character tables for 6 languages |
| `01-kata` | **Master lexicon** — source of truth for "which words exist" + frequency | 4.00M words, global nkey dedupe |
| `02-kalimat` | Syntactic patterns + real example sentences (JMdict, ALT, Tatoeba) | 96,233 sentences |
| `03-arti-dan-bukti` | Gloss candidates, equivalence evidence, 2–4-gram phrases, WSD collocations | 7.5M candidate rows |
| `04-tata-bahasa` | POS + label-shield for names/toponyms | 1.6M POS · 1M labels |
| `05-perluasan-frekuensi` | Frequency tiers T1/T2/T3 (exactly synced with 01) | lookup priority |
| `06-kelancaran` | Fluency n-gram models (formal & casual) + O(1) OOV index | uni 209k · bi 239k · tri 1.02M |
| `07-terverifikasi` | **The only home of meanings** — curated single senses | 217,177 entries (07⊆01 gate-enforced) |

Integrity rules are enforced automatically by the gates: **07⊆01** (no meaning without a parent), **05 = 01** (frequencies in sync), **README = disk** (claimed numbers match physical facts).

## How the engine works (no LLM)

Deterministic per-sentence cascade: **label-shield** (proper names untranslated) → **phrase units 2–4 grams** → **lemmatization for 15 languages** → **sense selection** (collocation WSD via PMI · `_paling_lazim` · trigram `_rank_kand`) → **reordering across 8 standard Indonesian sentence patterns** (S-V · S-V-O · … · S-V-O-Comp-Adv; the adverbial always last) → **beam for ja/ko** + `_skor_seq` bonus → **multi-script romanization**. Every decision comes from dictionary data, never from a generative model.

## Features

- **3 style registers**: `gaya="baku"` (default) | `"santai"` | `"gaul"` — contraction `membeli→beli`, intensifier `sangat enak→enak banget`, pragmatic particles (`ね→ya`, `หน่อย→dong`). Choose via the `gaya=` parameter or env `KATAID_GAYA` / CLI `--gaya`.
- **Offline by default**: `TERJEMAH_ONLINE` is **OFF** — a purely offline product; online fallback is opt-in only.
- **Fast read**: pickle compilation (`perawatan/kompilasi_cepat.py`) → cold start 4.17 s; automatic fallback to source paths when the bundle is missing/stale; kill-switch `KATAID_CEPAT=0`. Output is **proven byte-identical** (15/15 tests).
- **Multi-script romanization** for 13 non-Latin scripts (uroman gated OFF `KATAID_UROMAN=1`; iuliia inert for zh).

## Structure

| Path | Contents |
|---|---|
| `kamus/` | 8 data layers (00-karakter … 07-terverifikasi) |
| `mesin/` | engine core: `romanisasi.py` · `terjemahan.py` · `gaya_santai.py` · `common.py` |
| `runner/` | 11 language runners (ja ko zh ru th vi tl km lo my tet) |
| `alat/` | test & bench gates: `uji_tahap1-7.py` · `uji_e2e.py` · `uji_terjemahan.py` |
| `laboratorium/` | source harvesting, layer builders, audits, corpora |
| `perawatan/` | repo maintenance: `kompilasi_cepat.py` · `kemas_rilis.py` · `bangun_manifest.py` · `sinkron_audit_lapisan.py` |
| `run_all.py` | main entry point (12 languages) |

## Usage

```bash
cd Documents\frasa
python run_all.py              # all languages -> hasil/
python run_all.py ja zh        # a subset
python run_all.py ja           # a single language
```

```python
# import the engine as a module
from kataid import romanize, translate
romanize('プロバシ')
translate('saya makan nasi', 'id', 'ms')
translate('ここって、いつも寒いね。', 'ja', 'id', gaya='santai')   # casual register
```

```bash
# offline translation bench (834 Tatoeba pairs with IDs)
TERJEMAH_ONLINE=0 python alat/uji_terjemahan.py            # 8 languages
TERJEMAH_ONLINE=0 python alat/uji_terjemahan.py --semua    # 12 languages
TERJEMAH_ONLINE=0 python alat/uji_terjemahan.py --gaya santai

# 8 test gates (stages 1-7 + e2e) — must be green before any commit
python run_all.py --uji        # or python alat/uji_tahapN.py per stage

# rebuild the fast-read bundle (after data changes)
python perawatan/kompilasi_cepat.py
```

```bash
# install as a module
pip install kataid-1.0.0-py3-none-any.whl   # from the wheel (Release)
pip install "git+https://github.com/lutherrio25-svg/kataid.git"
```

## Quality gates (exit contract)

| Gate | Contract |
|---|---|
| `uji_tahap1` | characters & normalization |
| `uji_tahap2` | 6/6 contract |
| `uji_tahap3` | **P1 ≥53 POS classes** · **P2 ≥183 sentence-final (3σ)** · **P3 = 120/120 particles** |
| `uji_tahap4`–`6` | layer structure & derived sync |
| `uji_tahap7` | P1 07⊆01 · P2 derived sync · P3 candidates · P4 README = disk |
| `uji_e2e` | end-to-end across 8 languages |

Bench is not a gate (measurement only) — numbers are reported as they are, including when they drop.

## Sources & evidence

- **Tatoeba** — 57,150 speaker evidence + 834 ID-matched pairs for the bench (`laboratorium/sumber/tatoeba`).
- **External dictionaries** — JMDict, Zdic, NIKL, SEALang, GNU, Wiktionary, PyThaiNLP (`laboratorium/sumber/kamus-luar`).
- **Leipzig Corpora + full Tatoeba** — n-gram corpus for layer 06 (1.23M sentences, 3× conversational weight).
- **UCD 18.0.0** — world character inventory (`kamus/00-karakter`).
- **8 green test gates** — proof of disk-synced quality (`alat/uji_tahap1-7.py`, `alat/uji_e2e.py`).

## Status & roadmap

Active · all gates green · 6 languages (id en ja zh ko ru) · per-language T1 coverage (top-10k words): en 95.5% · ru 87.3% · ja 81.5% · zh 62.6% · ko 55.4% [after the 14 -> 6 language cut, 2026-12-19]

| Next | Contents |
|---|---|
| Stage C | Distill 2–4-gram phrases from OPUS-MT teachers (CC-BY 4.0) → phrase table `frasa-*-guru` |
| Stage E | Release v1.0.0: wheel + Lite/Full archives + SHA256SUMS → GitHub Releases |
| T1-80 follow-up | Push T1 coverage to 80% (remaining gap: ko 4,460 · zh 3,740 · th 2,971) |
| Speaker verification | 200 core words per language for validation by native speakers |

## Brief history

| Date | Change |
|---|---|
| 2026-12-19 | **Verified tier-sort** · 200-word native-verification list · repo topics · `.gitattributes` · A/B WSD PMI |
| 2026-12-19 | **RELEASE v1.0.0** [github.com/lutherrio25-svg/kataid/releases/tag/v1.0.0]: Lite sterility PASSED [33 files, zero forbidden patterns] · wheel `kataid` import proven · 4 assets |
| 2026-12-19 | **Stage C — OPUS-MT distillation**: 8,421 teacher phrases · honest auto-rollback [vi/th/zh dropped — F1 regressed] |
| 2026-12-19 | **T1-80 wave 4**: **ja 63.9→81.5%** · 07 = 217,177 · remaining ko/zh/th gaps without glosses filtered [honest] |
| 2026-12-19 | **RENAME → KATAID** + `frasa.*` import bugfix [silent no-op romanization] + env `KATAID_*` [fallback `FRASA_*`] |
| 2026-12-19 | **T1-80 wave 3**: malay 33.3→**64.5%** · tetum → 60.5% · SEA labels · casual LM · romanization audit 13 scripts, 0 failures |
| 2026-12-19 | **Fast read**: pickle bundle → cold start 24.7→**4.17 s**, byte-identical output 15/15 |
| 2026-12-18 | **Fix `muat()[5]→[4]` POS bug** · `TERJEMAH_ONLINE` default OFF · slang purge |
| 2026-12-18 | **3-register style system** + conversational LM + 1,200+ dialog sentences |
| 2026-12-18 | **T1-80 waves 1+2**: 07 +24,595 [th 59.8→70.3% · zh 19.6→62.6% · en 33.8→**95.5%** · ru 57.0→87.3% · ko 41.7→55.4%] |
| 2026-12-17 | Full 01→07 chain sync · SEA PanLex CC0 + ALT harvest |
| 2026-12-16 | Waves J-2 & O `07-terverifikasi` |
| 2026-12-15 | DK import into `07-terverifikasi` |
| 2026-12-13 | Gates stages 1–7 + e2e green |
| 2026-12-10 | World character inventory completed |

## License

See `LICENSE`. Policy: **code = pure Apache-2.0**; **data = dual-tier** — tier **Lite = permissive + Swadesh CC BY-SA** (PanLex CC0 · ALT CC-BY 4.0 · Tatoeba CC-BY 2.0 · Wordnet MIT · 29 Wiktionary Swadesh files in 07/labels [CC BY-SA 4.0 — attribution & ShareAlike]) and tier **Full** which includes **CC BY-SA** (JMdict · Wiktionary · NIKL) — commercially legal with attribution + ShareAlike for modified dictionary data. Per-file license labels and the lite/full package profiles live in `manifest_data.json` (built by `perawatan/bangun_manifest.py`).
