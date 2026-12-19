# -*- coding: utf-8 -*-
"""Bench mesin terjemahan TANPA LLM vs terjemahan manusia (Tatoeba ber-ID).

SET BARU [2026-12-19 · pasca-pangkas bahasa 14 -> 6]: 5 sumber
ja · zh · ko · ru · en -> id. Baris `en` yang sebelumnya DILEWATI kini MASUK.
Kunci jawaban: 03/padanan-kalimat-tatoeba.md baris ber-pasangan (ind).
Metrik: recall/precision token Indonesia (multiset) + bigram + cocok-persis.
Multi-referensi: sel padanan boleh berisi beberapa padanan manusia sah yang
dipisah ' || '. Dua angka TOTAL dikutip berdampingan: single-ref [referensi
pertama] vs multi-ref [max per metrik atas seluruh referensi].
Catatan: baseline set ini TIDAK dibandingkan dengan skor set 12-bahasa lama
[0,540 dkk] — kumpulan uji berbeda, angka dasar baru berdiri sendiri.
Keluaran: hasil/bench-kamus/uji-terjemahan-6.log
Pakai:  TERJEMAH_ONLINE=0 python alat/uji_terjemahan.py
"""
import io, os, re, sys
from collections import Counter
import sys as _sys, os as _os
_sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "..", "mesin"))
from terjemahan import terjemahkan

ROOT = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
F = os.path.join(ROOT, "kamus", "03-arti-dan-bukti", "padanan-kalimat-tatoeba.md")
LOG = os.path.join(ROOT, "hasil", "bench-kamus", "uji-terjemahan-6.log")
KODE = {"Japanese": "ja", "Chinese": "zh", "Korean": "ko", "Russian": "ru",
        "English": "en"}
BOLEH = {"ja", "zh", "ko", "ru", "en"}          # 5 sumber -> id
RUMPUN = {"zh", "ja"}                            # aksara tanpa spasi

tok = lambda s: Counter(w.lower() for w in re.findall(r"[^\W\d_]+", s, flags=re.UNICODE))
def bigram(s):
    w = [x.lower() for x in re.findall(r"[^\W\d_]+", s, flags=re.UNICODE)]
    return set(zip(w, w[1:]))
def tok_x(s, kode):
    if kode in RUMPUN:
        return Counter(c.lower() for c in re.findall(r"[^\W\d_]", s, flags=re.UNICODE))
    return tok(s)
def bigram_x(s, kode):
    if kode in RUMPUN:
        w = [c.lower() for c in re.findall(r"[^\W\d_]", s, flags=re.UNICODE)]
        return set(zip(w, w[1:]))
    return bigram(s)

# --- multi-referensi: pemisah ' || ' di sel padanan -------------------------
PISAH = "\u0001"
def _sel_baris(ln):
    return [c.strip() for c in ln.replace(" || ", PISAH).strip().strip("|").split("|")]
def _pecah_ref(teks):
    return [r.strip() for r in str(teks).replace("||", PISAH).split(PISAH) if r.strip()]

uji, seen = [], set()
kode = None
for ln in io.open(F, encoding="utf-8").read().splitlines():
    m = re.match(r"^## \d+\. (\w+)", ln)
    if not m:
        m = re.match(r"^### (\w+)", ln)          # seksi tambahan
    if m:
        nama = m.group(1)
        kode = KODE.get(nama) or KODE.get(nama.capitalize())
        continue
    if not ln.startswith("|"):
        continue
    sel = _sel_baris(ln)
    if "(ind)" in ln and len(sel) >= 5 and sel[0].isdigit():
        if kode not in BOLEH:
            continue
        kunci_uji = (kode, sel[1])
        if kunci_uji in seen:
            continue
        seen.add(kunci_uji)
        uji.append((kode, sel[1], _pecah_ref(sel[3])))
n_multi = sum(1 for _, _, rs in uji if len(rs) > 1)
print("pasangan (ind) terbaca: %d [5 sumber ja/zh/ko/ru/en -> id] · multi-ref: %d"
      % (len(uji), n_multi))


def skor_satu(out, ref, kode):
    o, t = tok_x(out, kode), tok_x(ref, kode)
    if not o or not t:
        return (0.0, 0.0, 0.0, 0.0)
    ir = sum((o & t).values())
    rec = ir / max(1, sum(t.values()))
    prec = ir / max(1, sum(o.values()))
    bo, bt = bigram_x(out, kode), bigram_x(ref, kode)
    bic = len(bo & bt) / max(1, len(bt))
    persis = 1.0 if out.strip().lower().rstrip(".") == ref.strip().lower().rstrip(".") else 0.0
    return (rec, prec, bic, persis)


baris_k = ["# bench uji_terjemahan — set 6 bahasa [ja zh ko ru en -> id]",
           "# sumber: %s" % F.replace("\\", "/"), ""]
hasil_per = {}
for kode in sorted(BOLEH):
    pas = [(s, rs) for (k, s, rs) in uji if k == kode]
    if not pas:
        continue
    n = len(pas)
    s_rec = s_pre = s_bic = s_per = 0.0
    m_rec = m_pre = m_bic = m_per = 0.0
    for sumber, refs in pas:
        out = terjemahkan(sumber, kode)
        r1 = skor_satu(out, refs[0], kode)
        s_rec += r1[0]; s_pre += r1[1]; s_bic += r1[2]; s_per += r1[3]
        best = [0.0, 0.0, 0.0, 0.0]
        for r in refs:
            v = skor_satu(out, r, kode)
            for i in range(4):
                best[i] = max(best[i], v[i])
        m_rec += best[0]; m_pre += best[1]; m_bic += best[2]; m_per += best[3]
    hasil_per[kode] = (n, s_rec / n, s_pre / n, s_bic / n, s_per / n,
                       m_rec / n, m_pre / n, m_bic / n, m_per / n)

print("\n| kode | n | single R/P/B/cocok | multi R/P/B/cocok |")
print("|---|---|---|---|")
baris_k += ["| kode | n | single R/P/B/cocok | multi R/P/B/cocok |", "|---|---|---|---|"]
tot = [0.0] * 8
ntot = 0
for kode in sorted(hasil_per):
    n, sr, sp, sb, sc, mr, mp, mb, mc = hasil_per[kode]
    ntot += n
    for i, v in enumerate((sr, sp, sb, sc, mr, mp, mb, mc)):
        tot[i] += v * n
    row = ("| %s | %d | %.3f / %.3f / %.3f / %.3f | %.3f / %.3f / %.3f / %.3f |"
           % (kode, n, sr, sp, sb, sc, mr, mp, mb, mc))
    print(row); baris_k.append(row)

if ntot:
    s = [x / ntot for x in tot]
    row = ("| **TOTAL** | %d | **%.3f / %.3f / %.3f / %.3f** | **%.3f / %.3f / %.3f / %.3f** |"
           % (ntot, s[0], s[1], s[2], s[3], s[4], s[5], s[6], s[7]))
    print(row); baris_k.append(row)
    print("\nTOTAL single [R / P / B / cocok-persis]: %.3f / %.3f / %.3f / %.3f"
          % (s[0], s[1], s[2], s[3]))
    print("TOTAL multi  [R / P / B / cocok-persis]: %.3f / %.3f / %.3f / %.3f"
          % (s[4], s[5], s[6], s[7]))
    baris_k += ["", "TOTAL single [R / P / B / cocok-persis]: %.3f / %.3f / %.3f / %.3f"
                % (s[0], s[1], s[2], s[3]),
                "TOTAL multi  [R / P / B / cocok-persis]: %.3f / %.3f / %.3f / %.3f"
                % (s[4], s[5], s[6], s[7])]

os.makedirs(os.path.dirname(LOG), exist_ok=True)
io.open(LOG, "w", encoding="utf-8", newline="\n").write("\n".join(baris_k) + "\n")
print("log:", LOG)
