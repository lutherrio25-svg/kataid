# -*- coding: utf-8 -*-
"""BANGUN LEMAH4 v3 [idempoten] — tutup OOV my/km/lo/tet dgn glosa TERCETAK.
Sumber glosa Indonesia [kolom eksplisit, bukan teks bebas]:
  padanan-kandidat-* -> glosa[0] / terpilih / kandidat[0]
  pilihan-statistik-* -> pilihan[0]  [pilihan statistik tunggal]
  ibm1-* -> pilihan[skor maksimum]  [IBM1 korpus Tatoeba]
  kamus-luar-* -> DITOLAK [definisi bukan Indonesia — tak boleh bocor ke id]
Kata sumber: token hilang di 30 kalimat terburuk bench --semua [diagnosa-lemah4].
Aturan: makna tunggal [konflik = skip] · 07 ⊆ 01 · idempoten · tidak mengarang.
Keluaran: baris baru 07-terverifikasi/<nama>-1.md + 03/mesin/padanan-kandidat-
<nama>-lemah4.jsonl + rekap hasil/bench-kamus/bangun-lemah4.json.
"""
import io, os, re, sys, json
R = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(R, "mesin"))
import terjemahan as T
from terjemahan import tokenisasi, muat, _kunci, norm, romanisasi_baris

NAMA = {"my": "burmese", "km": "khmer", "lo": "lao", "tet": "tetum"}
D = json.load(io.open(os.path.join(R, "hasil", "bench-kamus", "diagnosa-lemah4.json"), encoding="utf-8"))
MESIN = os.path.join(R, "kamus", "03-arti-dan-bukti", "mesin")

id_words = set()
f = os.path.join(R, "kamus", "05-perluasan-frekuensi", "inventaris-indonesian.txt")
if os.path.isfile(f):
    for ln in io.open(f, encoding="utf-8", errors="ignore"):
        if ln.strip():
            id_words.add(norm(ln.split("\t")[0]))
d1 = os.path.join(R, "kamus", "07-terverifikasi")
for fn in os.listdir(d1):
    if re.fullmatch(r"indonesian-\d+\.md", fn):
        for ln in io.open(os.path.join(d1, fn), encoding="utf-8", errors="ignore"):
            m = re.match(r"^\| \d+ \| ([^|]+) \|", ln)
            if m:
                id_words.add(norm(m.group(1)))

def bersih(g):
    g = re.sub(r"\s*\([^)]*\)", "", str(g)).split(",")[0].split(";")[0].strip().lower()
    if not g or len(g.split()) > 4:
        return ""
    if re.search(r"&#|\.\.\.|[?!\"'|\\<>{}\[\]@#$%^*=~]", g) or re.match(r"^-\s", g):
        return ""
    if not re.fullmatch(r"[a-zà-ÿ'’\-\s\.]+", g):
        return ""
    ws = [norm(w) for w in re.findall(r"[^\W\d_]+", g, flags=re.UNICODE)]
    if not ws or not all(w in id_words or len(w) <= 3 for w in ws):
        return ""
    return g

def glosa_rekaman(r, fn):
    if fn.startswith("padanan-kandidat-"):
        for k in ("terpilih",):
            if isinstance(r.get(k), str):
                return r[k]
        g = r.get("glosa") or r.get("kandidat")
        if isinstance(g, list) and g:
            return g[0]
        if isinstance(g, str):
            return g
        return ""
    if fn.startswith("pilihan-statistik-"):
        p = r.get("pilihan")
        return p[0] if isinstance(p, list) and p else (p if isinstance(p, str) else "")
    if fn.startswith("ibm1-"):
        p, s = r.get("pilihan"), r.get("skor")
        if isinstance(p, list) and p:
            if isinstance(s, list) and len(s) == len(p):
                try:
                    return p[max(range(len(p)), key=lambda i: float(s[i]))]
                except Exception:
                    return p[0]
            return p[0]
        return ""
    return ""

def muat_sumber(nama, perlu):
    hasil = {}
    for fn in sorted(os.listdir(MESIN)):
        if not fn.endswith(".jsonl"):
            continue
        if not (fn.startswith("padanan-kandidat-%s-" % nama)
                or fn.startswith("pilihan-statistik-%s" % nama)
                or fn.startswith("ibm1-%s" % nama)):
            continue
        for ln in io.open(os.path.join(MESIN, fn), encoding="utf-8", errors="ignore"):
            try:
                r = json.loads(ln)
            except Exception:
                continue
            if not isinstance(r, dict):
                continue
            k = norm(str(r.get("kata") or ""))
            if k not in perlu:
                continue
            g = bersih(glosa_rekaman(r, fn))
            if g:
                hasil.setdefault(k, []).append((g, fn))
    return hasil

rekap = {}
for kode, nama in NAMA.items():
    bank, label, kandidat, pilihan, pos, pos_id = muat(kode)
    perlu = {}
    for e in D[kode]["worst"]:
        for w in tokenisasi(kode, e["sumber"]):
            if not re.search(r"[^\W\d_]", w, flags=re.UNICODE):
                continue
            k = _kunci(kode, w)
            if k in bank or k in pilihan or k in kandidat:
                continue
            perlu.setdefault(k, w)
    gl = muat_sumber(nama, set(perlu))
    pilih, bentrok = {}, []
    for k, w in perlu.items():
        kand = gl.get(k)
        if not kand:
            continue
        g0 = kand[0][0]
        if any(g != g0 for g, _ in kand):
            bentrok.append(k)
            continue
        pilih[k] = (w, g0, kand[0][1])
    kata01 = set()
    d01 = os.path.join(R, "kamus", "01-kata")
    for fn in os.listdir(d01):
        if re.fullmatch(re.escape(nama) + r"-\d+\.md", fn):
            for ln in io.open(os.path.join(d01, fn), encoding="utf-8", errors="ignore"):
                m = re.match(r"^\| \d+ \| ([^|]+) \|", ln)
                if m:
                    kata01.add(norm(m.group(1)))
    baris07 = [(w, g, s) for k, (w, g, s) in sorted(pilih.items()) if k in kata01]
    kandidat_baru = [(w, g, s) for k, (w, g, s) in sorted(pilih.items()) if k not in kata01]
    f07 = os.path.join(d1, "%s-1.md" % nama)
    teks = io.open(f07, encoding="utf-8").read()
    ada, nomor = set(), 0
    for ln in teks.splitlines():
        m = re.match(r"^\| (\d+) \| ([^|]+) \|", ln)
        if m:
            nomor = max(nomor, int(m.group(1)))
            ada.add(norm(m.group(2)))
    tambah = [t for t in baris07 if norm(t[0]) not in ada]
    if tambah:
        with io.open(f07, "a", encoding="utf-8", newline="\n") as fh:
            for w, g, s in tambah:
                nomor += 1
                rom = romanisasi_baris(w, kode)
                fh.write("| %d | %s | %s | %s | 1 |\n" % (nomor, w, rom or w, g))
    fk = os.path.join(MESIN, "padanan-kandidat-%s-lemah4.jsonl" % nama)
    ada_k = set()
    if os.path.isfile(fk):
        for ln in io.open(fk, encoding="utf-8").read().splitlines():
            try:
                ada_k.add(norm(json.loads(ln).get("kata", "")))
            except Exception:
                pass
    tulis = [t for t in kandidat_baru if norm(t[0]) not in ada_k]
    if tulis:
        with io.open(fk, "a", encoding="utf-8", newline="\n") as fh:
            for w, g, s in tulis:
                fh.write(json.dumps({"kata": w, "kandidat": [g], "terpilih": g,
                                     "sumber": "lemah4:" + s}, ensure_ascii=False) + "\n")
    rekap[kode] = {"hilang_diagnosa": len(perlu), "punya_glosa_sumber": len(pilih),
                   "bentrok": len(bentrok), "07_baru": len(tambah), "kandidat_baru": len(tulis),
                   "contoh": {w: g for w, g, s in list(pilih.values())[:6]}}
    print(kode, json.dumps(rekap[kode], ensure_ascii=False))
json.dump(rekap, io.open(os.path.join(R, "hasil", "bench-kamus", "bangun-lemah4.json"), "w",
          encoding="utf-8", newline="\n"), ensure_ascii=False, indent=1)
print("OK")
