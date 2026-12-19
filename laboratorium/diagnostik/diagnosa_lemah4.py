# -*- coding: utf-8 -*-
"""Diagnosa 4 bahasa lemah [my/km/lo/tet] dari 1.304 pasangan bench --semua.
Sumber: hasil/bench-kamus/uji-terjemahan-semua.log [run sebelumnya, TOTAL 0,463].
Per bahasa: 30 kalimat skor terendah [(recall+prec)/2] diklasifikasi kerugiannya:
  OOV · pemilihan kata · struktur · romanisasi pecah
Bukti: hasil/bench-kamus/diagnosa-lemah4.json [+ .md ringkas].
Pakai: python "laboratorium/diagnostik/diagnosa_lemah4.py"
"""
import io, os, re, sys, json, unicodedata
from collections import Counter
R = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(R, "mesin"))
LOG = os.path.join(R, "hasil", "bench-kamus", "uji-terjemahan-semua.log")
OUTJ = os.path.join(R, "hasil", "bench-kamus", "diagnosa-lemah4.json")
OUTM = os.path.join(R, "hasil", "bench-kamus", "diagnosa-lemah4.md")
LEMAH = ("my", "km", "lo", "tet")

from terjemahan import tokenisasi, romanisasi_baris  # noqa: E402

tok = lambda s: [w.lower() for w in re.findall(r"[^\W\d_]+", s, flags=re.UNICODE)]

def muat_log():
    baris = io.open(LOG, encoding="utf-8").read().splitlines()
    data, k, i = {}, None, 0
    while i < len(baris) - 2:
        m = re.match(r"^\[(\w+)\] sumber : (.*)$", baris[i])
        if m and baris[i + 1].strip().startswith("mesin"):
            k = m.group(1)
            src = m.group(2)
            out = baris[i + 1].split(":", 1)[1].strip()
            mm = re.search(r"^(.*?)\s+\(recall ([\d.]+) prec ([\d.]+)\)", baris[i + 2].split(":", 1)[1])
            if mm and k in LEMAH:
                data.setdefault(k, []).append(
                    {"sumber": src, "mesin": out, "manusia": mm.group(1).strip(),
                     "recall": float(mm.group(2)), "prec": float(mm.group(3))})
            i += 3
        else:
            i += 1
    return data

def fragmen_rom_pecah(out_toks, rom_sumber):
    """Potongan romanisasi < utuh: 'ta doe ng' dari 'tidak tahu'."""
    n = 0
    for rs in rom_sumber:
        if len(rs) < 3:
            continue
        utuh = tok(rs)
        if not utuh:
            continue
        huruf = "".join(utuh)
        gab = "".join(out_toks)
        if huruf and huruf in gab:
            continue                       # jatuh utuh = OOV, bukan pecah
        pot = [t for t in utuh if len(t) <= 3]
        if len(pot) >= 2 and sum(1 for t in pot if t in out_toks) >= 2:
            n += 1
    return n

def klasifikasi(e, kode):
    src, out, ref = e["sumber"], e["mesin"], e["manusia"]
    ot, rt = tok(out), tok(ref)
    # OOV: keluaran = romanisasi fallback utuh token sumber [aturan mesin:
    # 'Tak ada -> romanisasi']
    try:
        kata_s = tokenisasi(kode, src)
    except Exception:
        kata_s = [src]
    rom = [romanisasi_baris(w, kode) for w in kata_s]
    oov = sum(1 for rs in rom if tok(rs) and " ".join(tok(rs)) in " ".join(ot)
              and " ".join(tok(rs)) not in " ".join(tok(ref)))
    pecah = fragmen_rom_pecah(ot, rom)
    irs = sum((Counter(ot) & Counter(rt)).values())
    tumpang = irs / max(len(rt), 1)
    bg_o, bg_r = set(zip(ot, ot[1:])), set(zip(rt, rt[1:]))
    fbi = (2 * len(bg_o & bg_r) / (len(bg_o) + len(bg_r))) if (bg_o or bg_r) else 0.0
    if pecah >= 2 or (pecah >= 1 and e["recall"] < 0.2):
        return "romanisasi pecah", {"fragmen": pecah, "oov": oov, "tumpang": round(tumpang, 2), "bigram_f": round(fbi, 2)}
    if oov >= 2 or (oov >= 1 and e["recall"] < 0.25):
        return "OOV", {"fragmen": pecah, "oov": oov, "tumpang": round(tumpang, 2), "bigram_f": round(fbi, 2)}
    if tumpang >= 0.55 and fbi < 0.25:
        return "struktur", {"fragmen": pecah, "oov": oov, "tumpang": round(tumpang, 2), "bigram_f": round(fbi, 2)}
    return "pemilihan kata", {"fragmen": pecah, "oov": oov, "tumpang": round(tumpang, 2), "bigram_f": round(fbi, 2)}

data = muat_log()
hasil, md = {}, ["# Diagnosa 4 bahasa lemah [my/km/lo/tet] — 30 kalimat terburuk per bahasa",
                 "# sumber: uji-terjemahan-semua.log [1.304 pasangan --semua, TOTAL recall 0,463]", ""]
for kode in LEMAH:
    entri = sorted(data.get(kode, []), key=lambda e: (e["recall"] + e["prec"]) / 2)[:30]
    hitung = {}
    rows = []
    for e in entri:
        kelas, bukti = klasifikasi(e, kode)
        hitung[kelas] = hitung.get(kelas, 0) + 1
        rows.append(dict(e, kelas=kelas, bukti=bukti))
    hasil[kode] = {"n_total_log": len(data.get(kode, [])), "kelas_30_terburuk": hitung, "worst": rows}
    md.append("## %s — %d kalimat di log · 30 terburuk" % (kode, len(data.get(kode, []))))
    md.append("kerugian: %s" % json.dumps(hitung, ensure_ascii=False))
    for e in rows[:5]:
        md.append("- [%s] %s" % (e["kelas"], e["sumber"]))
        md.append("  mesin  : %s" % e["mesin"])
        md.append("  manusia: %s   (recall %.2f prec %.2f)" % (e["manusia"], e["recall"], e["prec"]))
    md.append("")
io.open(OUTJ, "w", encoding="utf-8", newline="\n").write(json.dumps(hasil, ensure_ascii=False, indent=1))
io.open(OUTM, "w", encoding="utf-8", newline="\n").write("\n".join(md) + "\n")
for kode in LEMAH:
    print(kode, hasil[kode]["n_total_log"], hasil[kode]["kelas_30_terburuk"])
print("->", OUTJ)
