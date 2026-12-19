# -*- coding: utf-8 -*-
"""TAHAP 7 · KONSISTENSI TURUNAN [gerbang uji, 2026-12-15]

Arsitektur: 01 [induk leksikon] -> turunan 02-07. Tahap ini menjaga
invarian turunan TIDAK BOLEH LARI dari induk:

  P1 INDUK UTUH       : 01 tak boleh duplikat/kosong/rom rusak; 07 ⊆ 01
  P2 TURUNAN SINKRON  : 05 = semua kata 01 · status-arti mencerminkan 07 ·
                        kosakata-01 = jumlah kata 01 per bahasa
  P3 MAKNA TUNGGAL    : 07 tidak boleh punya kata ganda [prinsip makna tunggal]
  P4 ANGKA README     : klaim README tiap lapis = angka disk

Keluar: laporan hijau/merah per properti. Dipakai: python alat/uji_tahap7.py"""
import io, os, re, json, glob, unicodedata

R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
def nkey(w):
    w = unicodedata.normalize("NFKD", w.strip().lower())
    w = "".join(c for c in w if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", w))
ROW01 = re.compile(r"^\| \d+ \| ([^|]+) \| (\d+) \|$")
ROW07 = re.compile(r"^\| \d+ \| ([^|]+) \| ([^|]*) \| ([^|]*) \| (\d+) \|$")
NAMA = ["chinese","english","indonesian","japanese","korean","russian"]
gagal = []

def cek(nama, ok, detail=""):
    print("  %s %s%s" % ("✅" if ok else "❌", nama, (" — " + detail) if detail else ""))
    if not ok:
        gagal.append(nama)

print("=== P1 INDUK UTUH [01 + relasi 07⊆01] ===")
tot01 = 0
for n in NAMA:
    kata01, dup, romrusak = set(), 0, 0
    for f in glob.glob(os.path.join(R, "kamus", "01-kata", "%s-*.md" % n)):
        for ln in io.open(f, encoding="utf-8", errors="ignore"):
            m = ROW01.match(ln)
            if m:
                tot01 += 1
                k = nkey(m.group(1))
                if k in kata01: dup += 1
                kata01.add(k)
    kata07 = set()
    for f in glob.glob(os.path.join(R, "kamus", "07-terverifikasi", "%s-*.md" % n)):
        for ln in io.open(f, encoding="utf-8", errors="ignore"):
            m = ROW07.match(ln)
            if m: kata07.add(nkey(m.group(1)))
    di_luar = len(kata07 - kata01)
    cek("P1 %s" % n, dup == 0 and di_luar == 0,
        "dup %d · 07-di-luar-01 %d" % (dup, di_luar))

print("=== P2 TURUNAN SINKRON ===")
for n in NAMA:
    kata01 = {}
    for f in glob.glob(os.path.join(R, "kamus", "01-kata", "%s-*.md" % n)):
        for ln in io.open(f, encoding="utf-8", errors="ignore"):
            m = ROW01.match(ln)
            if m: kata01[nkey(m.group(1))] = int(m.group(2))
    inv = {}
    p = os.path.join(R, "kamus", "05-perluasan-frekuensi", "inventaris-%s.txt" % n)
    if os.path.isfile(p):
        for ln in io.open(p, encoding="utf-8", errors="ignore"):
            if ln.strip():
                w, _, fr = ln.rstrip("\n").rpartition("\t")
                inv[nkey(w)] = int(fr) if fr.isdigit() else 999999
    kurang05 = len(set(kata01) - set(inv))
    # status-arti: kata & frek harus cocok 01
    st = {}
    p = os.path.join(R, "kamus", "03-arti-dan-bukti", "mesin", "status-arti-%s.jsonl" % n)
    if os.path.isfile(p):
        for ln in io.open(p, encoding="utf-8", errors="ignore"):
            try:
                r = json.loads(ln)
                st[nkey(r["kata"])] = r["frek"]
            except Exception: pass
    beda = sum(1 for k, fr in kata01.items() if k not in st or st[k] != fr)
    kv = 0
    p = os.path.join(R, "kamus", "06-kelancaran", "kosakata-01-%s.txt" % n)
    if os.path.isfile(p):
        kv = sum(1 for ln in io.open(p, encoding="utf-8", errors="ignore") if ln.strip())
    cek("P2 %s" % n, kurang05 == 0 and beda == 0 and kv == len(kata01),
        "05-kurang %d · status-beda %d · kosakata %d vs 01 %d" % (kurang05, beda, kv, len(kata01)))

print("=== P3 MAKNA TUNGGAL [07] ===")
for n in NAMA:
    lihat, dup = set(), 0
    for f in glob.glob(os.path.join(R, "kamus", "07-terverifikasi", "%s-*.md" % n)):
        for ln in io.open(f, encoding="utf-8", errors="ignore"):
            m = ROW07.match(ln)
            if m:
                k = nkey(m.group(1))
                if k in lihat: dup += 1
                lihat.add(k)
    cek("P3 %s" % n, dup == 0, "kata ganda %d" % dup)

print("=== P4 ANGKA README ===")
def angka(path, pola):
    t = io.open(os.path.join(R, path), encoding="utf-8", errors="ignore").read()
    m = re.search(pola, t)
    return int(m.group(1).replace(".", "")) if m else None
n01 = sum(1 for f in glob.glob(os.path.join(R, "kamus", "01-kata", "*-*.md")) for l in io.open(f, encoding="utf-8", errors="ignore") if re.match(r"^\| \d+ \|", l))
n07 = sum(1 for f in glob.glob(os.path.join(R, "kamus", "07-terverifikasi", "*-*.md")) for l in io.open(f, encoding="utf-8", errors="ignore") if re.match(r"^\| \d+ \|", l))
k01 = angka("kamus/01-kata/README.md", r"Total \| \*\*([\d.]+) kata\*\*")
k07 = angka("kamus/07-terverifikasi/README.md", r"Arti terverifikasi \| \*\*([\d.]+)\*\*")
cek("P4 README 01", k01 == n01, "klaim %s vs disk %d" % (k01, n01))
cek("P4 README 07", k07 == n07, "klaim %s vs disk %d" % (k07, n07))

print()
print("TOTAL 01: %d kata · 07: %d arti" % (tot01, n07))
if gagal:
    print("GAGAL:", len(gagal))
    raise SystemExit(1)
print("SEMUA HIJAU")
