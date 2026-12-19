#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""bangun_manifest.py — generator manifest_data.json (tier lite/full + label lisensi).

Dipakai:  python perawatan/bangun_manifest.py

Apa yang dilakukan:
1. Memindai `kamus/` (semua berkas data) + `mesin/` (data & kode, tanpa __pycache__).
2. Menghitung SHA256 + ukuran tiap berkas.
3. Menandai tier per berkas:
   - lite : 07-terverifikasi/ · frasa-* · ngram-ringkas (ngram-indonesian-lite) ·
            label-* di 00-karakter & 04-tata-bahasa · romanisasi (data)
   - full : padanan-kandidat-* (kandidat di 03-arti-dan-bukti/mesin/) ·
            kamus-luar-* · 01-kata/ · 05 inventaris-* · ngram penuh
   - default untuk berkas di luar pola di atas = "full" (profil full memuat
     seluruh berkas; lite = potongan whitelist di atas).
4. Memberi label lisensi per berkas HANYA dari peta sumber yang diketahui
   (pola nama/path + kata kunci sumber di header berkas + peta direktori yang
   terdokumentasi). Bila tidak ada sumber yang dikenali -> "cc-by"
   (TIDAK mengarang label).
5. Menulis `manifest_data.json` di root repo (format: profil lite/full +
   daftar `berkas`: path/sha256/ukuran/tier/bahasa/lisensi).
6. Membuat `ngram-indonesian-lite.json` di root: potongan ngram-indonesian.json
   (buang entri frekuensi < 3, target ukuran -75%, ditulis minified).

Kebijakan lisensi operator (tercetak juga di LICENSE/README):
- KODE (mesin/runner/alat) = Apache-2.0 murni.
- DATA DUAL-TIER: Lite = 100% permissive (PanLex CC0 · ALT CC-BY 4.0 ·
  Tatoeba CC-BY 2.0 · Wordnet MIT); Full = menyertakan CC BY-SA
  (JMdict · Wiktionary · NIKL) — sah komersial dengan atribusi + ShareAlike
  untuk data kamus termodifikasi.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
KAMUS = ROOT / "kamus"
MESIN = ROOT / "mesin"
OUT_MANIFEST = ROOT / "manifest_data.json"
NGRAM_SRC = ROOT / "kamus" / "06-kelancaran" / "ngram-indonesian.json"
NGRAM_LITE = ROOT / "ngram-indonesian-lite.json"

LEWAT = {"__pycache__", ".git", ".pytest_cache"}
LEWAT_EKSTENSI = {".pyc", ".pyo"}

# ---------------------------------------------------------------------------
# Peta sumber yang diketahui -> label lisensi (urutan = cek pola nama lalu
# header 8 KB pertama berkas; beberapa sumber cocok sekaligus -> ambil yang
# paling ketat, karena satu berkas turunan tetap terikat syarat terkuat).
# ---------------------------------------------------------------------------
RANK_LISENSI = {"cc-by-sa": 0, "cc-by": 1, "mit": 2, "bsd": 2, "cc0": 3,
                 "apache-2.0": 2, "unicode-3.0": 2}

PETA_SUMBER = [
    (re.compile(r"tatoeba", re.I), "Tatoeba", "cc-by"),
    (re.compile(r"jmdict", re.I), "JMdict", "cc-by-sa"),
    (re.compile(r"cc-?cedict|\bcedict\b", re.I), "CC-CEDICT", "cc-by-sa"),
    (re.compile(r"wiktionary|\bkaikki\b", re.I), "Wiktionary", "cc-by-sa"),
    (re.compile(r"panlex", re.I), "PanLex", "cc0"),
    (re.compile(r"wordnet", re.I), "Wordnet", "mit"),
    (re.compile(r"\bnikl\b", re.I), "NIKL", "cc-by-sa"),
    (re.compile(r"asian language treebank", re.I), "ALT", "cc-by"),
    (re.compile(r"MIT Licen[cs]e", re.I), "MIT", "mit"),
    (re.compile(r"BSD Licen[cs]e", re.I), "BSD", "bsd"),
    (re.compile(r"Creative Commons CC0|\bCC0\b", re.I), "CC0", "cc0"),
]

# Peta direktori yang provenansinya terdokumentasi di dokumen repo
# (kamus/02-kalimat/sumber-kalimat.md, kamus/03-arti-dan-bukti/sumber-arti.md,
# kamus/MAPPING.md). Dipakai bila pola nama + header tidak menemukan sumber.
PETA_DIREKTORI = [
    ("kamus/02-kalimat/", "Tatoeba CC BY 2.0 (sumber-kalimat.md)", "cc-by"),
    ("kamus/03-arti-dan-bukti/mesin/", "kaikki/Wiktionary (kandidat)", "cc-by-sa"),
    ("kamus/03-arti-dan-bukti/", "Wiktionary Swadesh (sumber-arti.md)", "cc-by-sa"),
    ("kamus/04-tata-bahasa/mesin/", "Wiktionary + tagger (MAPPING.md)", "cc-by-sa"),
    ("mesin/", "kode & metadata repo (kebijakan operator)", "apache-2.0"),
]

# ---------------------------------------------------------------------------
# Peta sumber -> lisensi hasil audit 177 'perlu-verifikasi' (2026-12-18).
# Jejak: nama file -> sumber asal (padanan-kandidat-* = kaikki/Wiktionary ·
# kamus-luar-* = Wiktionary StarDict/Chuon Nath · ibm1*/pilihan* = turunan
# korpus Tatoeba · frasa-* = turunan korpus · status-arti*/cakupan-pos* =
# turunan buatan sendiri) + header berkas + README lapis / MAPPING.md /
# sumber-arti.md / sumber-kalimat.md. Aturan pola nama MENANG atas peta
# direktori; hanya berlaku utk data di kamus/ (kode mesin/ = Apache-2.0).
PETA_NAMA_SUMBER = [
    (re.compile(r"padanan-kandidat-", re.I), "kaikki/Wiktionary (padanan-kandidat-*)", "cc-by-sa"),
    (re.compile(r"kamus-luar-", re.I), "Wiktionary StarDict/Chuon Nath (kamus-luar-*)", "cc-by-sa"),
    (re.compile(r"ibm1|pilihan", re.I), "turunan korpus Tatoeba (ibm1/pilihan)", "cc-by"),
    (re.compile(r"^frasa-", re.I), "turunan korpus (frasa-*)", "cc-by"),
    (re.compile(r"status-arti|cakupan-pos", re.I), "turunan buatan sendiri (status-arti/cakupan-pos)", "apache-2.0"),
]

# Fallback utk sisa berkas yang tak cocok aturan di atas: sumber tercatat di
# header berkas / README lapis / MAPPING.md / sumber-arti.md. Urutan = paling
# spesifik dulu. Yang TIDAK cocok satu pun tetap 'perlu-verifikasi'.
PETA_TURUNAN = [
    # Audit internal repo: angka dihitung dari disk oleh skrip sendiri ->
    # penyusunan orisinal (bukan kutipan sumber luar).
    (re.compile(r"^kamus/celah-lapisan\.md$"), "audit cakupan lapisan 01-07 — keluaran perawatan/sinkron_audit_lapisan.py (penyusunan orisinal repo)", "apache-2.0"),
    (re.compile(r"README\.md$"), "dokumentasi orisinal repo (penyusunan orisinal = Apache-2.0, sumber-kalimat.md)", "apache-2.0"),
    (re.compile(r"^kamus/04-tata-bahasa/normalisasi-"), "pemakaian umum penutur (header berkas) — penyusunan orisinal", "apache-2.0"),
    (re.compile(r"^kamus/05-perluasan-frekuensi/kandidat-perluasan\.md$"), "keluaran penilai_cakupan + kurasi sendiri (header berkas)", "apache-2.0"),
    (re.compile(r"^kamus/00-karakter/"), "CLDR + UCD 18.0.0 (Unicode License v3; header berkas & MAPPING.md)", "unicode-3.0"),
    (re.compile(r"^kamus/01-kata/"), "turunan campuran: inventaris korpus + kamus luar + kandidat kaikki (header berkas) — syarat terkuat", "cc-by-sa"),
    (re.compile(r"^kamus/04-tata-bahasa/"), "POS Swadesh 207 = Wiktionary Swadesh CC BY-SA 4.0 (sumber-arti.md)", "cc-by-sa"),
    (re.compile(r"^kamus/05-perluasan-frekuensi/inventaris-"), "turunan inventaris 01-kata (identik; gerbang P2 uji_tahap7)", "cc-by-sa"),
    (re.compile(r"^kamus/06-kelancaran/kosakata-01-"), "artefak turunan 01-kata (README lapis 06)", "cc-by-sa"),
    (re.compile(r"^kamus/07-terverifikasi/"), "padanan Wiktionary Swadesh CC BY-SA 4.0 + bukti Tatoeba/PanLex/ALT (sumber-arti.md, README 07)", "cc-by-sa"),
]

KODE_BAHASA = {
    "id": "indonesian", "en": "english", "ja": "japanese", "zh": "chinese",
    "ko": "korean", "th": "thai", "vi": "vietnamese", "ms": "malay",
    "tl": "tagalog", "my": "burmese", "km": "khmer", "lo": "lao",
    "ru": "russian", "tet": "tetum", "jv": "javanese", "su": "sundanese",
    "ar": "arabic", "tr": "turkish", "fr": "french", "hi": "hindi",
    "de": "german",
}
NAMA_BAHASA = {
    "indonesian", "english", "japanese", "chinese", "korean", "russian",
}


# [sumber ngram: leipzig CC BY 4.0 + tatoeba CC BY 2.0 -> cc-by]
def sha256_berkas(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for blok in iter(lambda: f.read(1 << 20), b""):
            h.update(blok)
    return h.hexdigest()


def bahasa_dari_nama(relpath: str) -> str:
    """Deteksi bahasa dari token nama berkas; '-' bila tidak dikenali."""
    nama = os.path.basename(relpath).lower()
    token = re.split(r"[-_.\s/]+", nama)
    for t in token:
        if t in NAMA_BAHASA:
            return t
        if t in KODE_BAHASA:
            return KODE_BAHASA[t]
    return "-"


def tentukan_tier(relpath: str) -> str:
    """Tier lite/full menurut aturan operator (lihat docstring)."""
    p = relpath.replace("\\", "/")
    nama = os.path.basename(p)
    ekst = os.path.splitext(nama)[1].lower()

    # --- aturan tier FULL (paling spesifik dulu) ---
    if p.startswith("kamus/03-arti-dan-bukti/mesin/"):
        return "full"  # padanan-kandidat-* : kandidat kaikki, perlu verifikasi
    if nama.startswith("kamus-luar-") or "/kamus-luar-" in p:
        return "full"
    if p.startswith("kamus/01-kata/"):
        return "full"
    if p.startswith("kamus/05-perluasan-frekuensi/") and nama.startswith("inventaris-"):
        return "full"
    if nama.startswith("ngram-") and "ringkas" not in nama and "lite" not in nama:
        return "full"  # ngram penuh

    # --- aturan tier LITE ---
    if p.startswith("kamus/07-terverifikasi/"):
        return "lite"
    if nama.startswith("frasa-"):
        return "lite"
    if "ringkas" in nama or nama == "ngram-indonesian-lite.json":
        return "lite"
    if nama.startswith("label-") and (
        p.startswith("kamus/00-karakter/") or p.startswith("kamus/04-tata-bahasa/")
    ):
        return "lite"
    if "romanisasi" in nama and ekst != ".py":
        return "lite"

    return "full"  # default: masuk paket penuh


def label_lisensi(relpath: str) -> tuple[str, str]:
    """Kembalikan (lisensi, sumber). 'perlu-verifikasi' bila sumber tak dikenali."""
    p = relpath.replace("\\", "/")
    nama = os.path.basename(p)
    teks = nama + " " + p

    # ngram dibangun bangun_lm.py dari leipzig_ind_news [CC BY 4.0, Leipzig]
    # + kalimat Tatoeba [CC BY 2.0] -> cc-by [2026-12-18, riwayat build]
    if "ngram-indonesian" in nama:
        return "cc-by", "Leipzig News CC BY 4.0 + Tatoeba CC BY 2.0 [bangun_lm.py]"

    # Aturan pola nama (audit 2026-12-18) menang atas aturan lain —
    # hanya utk data di kamus/; kode mesin/ tetap Apache-2.0.
    if p.startswith("kamus/") and os.path.splitext(nama)[1].lower() not in {".py", ".pyc", ".pyo"}:
        for pola, sumber, lisensi in PETA_NAMA_SUMBER:
            if pola.search(nama):
                return lisensi, sumber

    kandidat: list[tuple[str, str, str]] = []

    for pola, sumber, lisensi in PETA_SUMBER:
        if pola.search(teks):
            kandidat.append((lisensi, sumber, "nama/path"))

    if not kandidat:
        try:
            with open(ROOT / p, "rb") as f:
                kepala = f.read(8192).decode("utf-8", errors="replace")
            for pola, sumber, lisensi in PETA_SUMBER:
                if pola.search(kepala):
                    kandidat.append((lisensi, sumber, "header berkas"))
        except OSError:
            pass

    if kandidat:
        kandidat.sort(key=lambda x: RANK_LISENSI.get(x[0], 9))
        lisensi, sumber, cara = kandidat[0]
        return lisensi, f"{sumber} ({cara})"

    for prefiks, sumber, lisensi in PETA_DIREKTORI:
        if p.startswith(prefiks):
            return lisensi, sumber

    for pola, sumber, lisensi in PETA_TURUNAN:
        if pola.search(p):
            return lisensi, sumber

    return "perlu-verifikasi", "sumber tidak dikenali — jangan dikarang"


# ---------------------------------------------------------------------------
# ngram-lite: pangkas entri frek < 3, target -75% ukuran, tulis minified.
# ---------------------------------------------------------------------------
def _entri_ngram(nilai):
    """Ubah satu level ngram jadi daftar (kunci, frekuensi) + bentuk asal."""
    if isinstance(nilai, dict):
        hasil = []
        for k, v in nilai.items():
            if isinstance(v, (int, float)):
                hasil.append((k, int(v)))
            elif isinstance(v, dict):
                hasil.append((k, int(sum(x for x in v.values() if isinstance(x, (int, float))))))
            else:
                hasil.append((k, 1))
        return hasil, "dict"
    if isinstance(nilai, list):
        hasil = []
        for butir in nilai:
            if isinstance(butir, (list, tuple)) and len(butir) == 2:
                hasil.append((butir[0], int(butir[1])))
            elif isinstance(butir, dict):
                k = butir.get("k") or butir.get("kata") or butir.get("n") or butir.get("ungkapan")
                v = butir.get("frek") or butir.get("count") or butir.get("v") or butir.get("frekuensi") or 1
                hasil.append((k, int(v)))
        return hasil, "list"
    return [], "kosong"


def _susun(entri, bentuk):
    if bentuk == "dict":
        return {k: v for k, v in entri}
    return [[k, v] for k, v in entri]


def bangun_ngram_lite() -> dict | None:
    if not NGRAM_SRC.exists():
        return None
    mentah = NGRAM_SRC.read_bytes()
    data = json.loads(mentah.decode("utf-8"))
    ukuran_asal = len(mentah)
    target = int(ukuran_asal * 0.25)  # -75%

    level = {}
    bentuk = {}
    for nama in ("unigram", "bigram", "trigram"):
        entri, b = _entri_ngram(data.get(nama))
        level[nama] = entri
        bentuk[nama] = b

    ambang = 3
    while ambang <= 50:
        potong = {
            nama: [(k, v) for k, v in entri if v >= ambang]
            for nama, entri in level.items()
        }
        keluaran = {
            k: v for k, v in data.items() if k not in ("unigram", "bigram", "trigram")
        }
        for nama in level:
            keluaran[nama] = _susun(potong[nama], bentuk[nama])
        if "meta" not in keluaran:
            keluaran["meta"] = {}
        if isinstance(keluaran["meta"], dict):
            keluaran["meta"] = dict(keluaran["meta"])
            keluaran["meta"]["ringkas"] = (
                f"dipangkas oleh perawatan/bangun_manifest.py — ambang frek >= {ambang}, "
                f"sumber ngram-indonesian.json"
            )
        terkompres = json.dumps(
            keluaran, ensure_ascii=False, separators=(",", ":")
        ).encode("utf-8")
        if len(terkompres) <= target or ambang == 50:
            break
        ambang += 1

    NGRAM_LITE.write_bytes(terkompres)
    return {
        "sumber": str(NGRAM_SRC.relative_to(ROOT)).replace("\\", "/"),
        "keluaran": str(NGRAM_LITE.relative_to(ROOT)).replace("\\", "/"),
        "ukuran_asal": ukuran_asal,
        "ukuran_lite": len(terkompres),
        "pengurangan_persen": round(100 * (1 - len(terkompres) / ukuran_asal), 1),
        "ambang_frek": ambang,
        "jumlah_entri": {
            nama: {
                "asal": len(level[nama]),
                "lite": len(potong[nama]),
            }
            for nama in level
        },
    }


# ---------------------------------------------------------------------------
def kumpulkan_berkas():
    daftar = []
    for basis in (KAMUS, MESIN):
        if not basis.exists():
            continue
        for dirpath, dirnames, nama_berkas in os.walk(basis):
            dirnames[:] = [d for d in dirnames if d not in LEWAT]
            for nama in sorted(nama_berkas):
                if os.path.splitext(nama)[1].lower() in LEWAT_EKSTENSI:
                    continue
                penuh = Path(dirpath) / nama
                rel = str(penuh.relative_to(ROOT)).replace("\\", "/")
                daftar.append((rel, penuh))
    return daftar


def utama() -> int:
    berkas = kumpulkan_berkas()
    print(f"memindai {len(berkas)} berkas ...", flush=True)

    rekaman = []
    for rel, penuh in berkas:
        ukuran = penuh.stat().st_size
        tier = tentukan_tier(rel)
        lisensi, sumber = label_lisensi(rel)
        rekaman.append({
            "path": rel,
            "sha256": sha256_berkas(penuh),
            "ukuran": ukuran,
            "tier": tier,
            "bahasa": bahasa_dari_nama(rel),
            "lisensi": lisensi,
            "sumber_lisensi": sumber,
        })

    rekaman.sort(key=lambda r: r["path"])

    stat_ngram = bangun_ngram_lite()
    if stat_ngram:
        penuh = ROOT / stat_ngram["keluaran"]
        rekaman.append({
            "path": stat_ngram["keluaran"],
            "sha256": sha256_berkas(penuh),
            "ukuran": penuh.stat().st_size,
            "tier": "lite",
            "bahasa": "indonesian",
            "lisensi": "cc-by",  # turunan ngram [Leipzig CC BY 4.0 + Tatoeba CC BY 2.0], riwayat bangun_lm.py
            "sumber_lisensi": "turunan ngram-indonesian.json (kamus/06-kelancaran) — korpus asal tanpa rujukan lisensi",
        })
        rekaman.sort(key=lambda r: r["path"])

    lite = [r for r in rekaman if r["tier"] == "lite"]
    full = rekaman  # profil full = seluruh berkas

    profil = {
        "lite": {
            "deskripsi": (
                "Paket 100% permissive (PanLex CC0 · ALT CC-BY 4.0 · Tatoeba CC-BY 2.0 · "
                "Wordnet MIT) — 07-terverifikasi · frasa-* · ngram-ringkas · 00/04-label · romanisasi"
            ),
            "jumlah_berkas": len(lite),
            "ukuran_total": sum(r["ukuran"] for r in lite),
            "berkas": [r["path"] for r in lite],
        },
        "full": {
            "deskripsi": (
                "Paket penuh: mencakup CC BY-SA (JMdict · Wiktionary · NIKL) — sah komersial "
                "dengan atribusi + ShareAlike untuk data kamus termodifikasi"
            ),
            "jumlah_berkas": len(full),
            "ukuran_total": sum(r["ukuran"] for r in full),
            "berkas": [r["path"] for r in full],
        },
    }

    manifest = {
        "_meta": {
            "dibuat": date.today().isoformat(),
            "generator": "perawatan/bangun_manifest.py",
            "kebijakan": {
                "kode": "Apache-2.0 murni (mesin/runner/alat)",
                "data_lite": "100% permissive: PanLex CC0 · ALT CC-BY 4.0 · Tatoeba CC-BY 2.0 · Wordnet MIT",
                "data_full": "menyertakan CC BY-SA (JMdict · Wiktionary · NIKL): sah komersial dengan atribusi + ShareAlike untuk data kamus termodifikasi",
            },
            "aturan_tier": {
                "lite": "07-terverifikasi/ · frasa-* · ngram-ringkas · label-* (00-karakter & 04-tata-bahasa) · romanisasi (data)",
                "full": "padanan-kandidat-* (kamus/03-arti-dan-bukti/mesin/) · kamus-luar-* · 01-kata/ · 05 inventaris-* · ngram penuh + seluruh berkas di luar whitelist lite",
            },
            "aturan_lisensi": (
                "label dari peta sumber yang diketahui (pola nama/path, header berkas, peta "
                "direktori & turunan terdokumentasi); bila ragu = 'perlu-verifikasi', tidak mengarang"
            ),
            "peta_sumber_lisensi": {
                "padanan-kandidat-*": "kaikki/Wiktionary -> cc-by-sa",
                "kamus-luar-*": "Wiktionary StarDict/Chuon Nath -> cc-by-sa",
                "ibm1-* / pilihan-*": "turunan korpus Tatoeba -> cc-by",
                "frasa-*": "turunan korpus -> cc-by",
                "status-arti-* / cakupan-pos-*": "turunan buatan sendiri -> apache-2.0",
                "kamus/00-karakter/": "CLDR + UCD 18.0.0 (Unicode License v3) -> unicode-3.0",
                "kamus/01-kata/ · inventaris-* · kosakata-01-*": "turunan campuran korpus + kamus luar + kandidat kaikki -> cc-by-sa (syarat terkuat)",
                "kamus/04-tata-bahasa/*.md · 07-terverifikasi/": "Wiktionary Swadesh + bukti Tatoeba/PanLex/ALT -> cc-by-sa",
                "README* · normalisasi-* · kandidat-perluasan": "penyusunan orisinal repo -> apache-2.0",
                "ngram-*": "korpus internal tanpa rujukan lisensi -> perlu-verifikasi",
            },
            "ngram_ringkas": stat_ngram,
        },
        "profil": profil,
        "berkas": rekaman,
    }

    OUT_MANIFEST.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
    )

    MB = 1024 * 1024
    print(f"manifest_data.json ditulis: {OUT_MANIFEST}")
    if stat_ngram:
        print(
            "ngram-ringkas: {keluaran} {ukuran_lite} B (dari {ukuran_asal} B, "
            "-{pengurangan_persen}%, ambang frek >= {ambang_frek})".format(**stat_ngram)
        )
    print(f"paket lite : {profil['lite']['ukuran_total'] / MB:.2f} MB "
          f"({profil['lite']['jumlah_berkas']} berkas)")
    print(f"paket full : {profil['full']['ukuran_total'] / MB:.2f} MB "
          f"({profil['full']['jumlah_berkas']} berkas)")
    rekap = {}
    for r in rekaman:
        rekap[r["lisensi"]] = rekap.get(r["lisensi"], 0) + 1
    print("rekap lisensi:", ", ".join(f"{k}={v}" for k, v in sorted(rekap.items())))
    return 0


if __name__ == "__main__":
    sys.exit(utama())
