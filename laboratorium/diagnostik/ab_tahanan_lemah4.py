# -*- coding: utf-8 -*-
"""A/B 30 tahanan per bahasa lemah [my/km/lo/tet] — sebelum [log run 0,463]
vs sesudah [pipeline sekarang]. 5 contoh per bahasa + rerata recall/prec.
Keluaran: hasil/bench-kamus/ab-lemah4.md + .json.
"""
import io, os, re, sys, json
from collections import Counter
R = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(R, "mesin"))
from terjemahan import terjemahkan

D = json.load(io.open(os.path.join(R, "hasil", "bench-kamus", "diagnosa-lemah4.json"), encoding="utf-8"))
tok = lambda s: Counter(w.lower() for w in re.findall(r"[^\W\d_]+", s, flags=re.UNICODE))
md = ["# A/B 30 tahanan per bahasa lemah — sebelum [log TOTAL 0,463] vs sesudah", ""]
js = {}
for kode in ("my", "km", "lo", "tet"):
    rows = D[kode]["worst"][:30]
    rb = pb = ra = pa = 0.0
    contoh = []
    for e in rows:
        out = terjemahkan(e["sumber"], kode, target="id")
        b, a, r = tok(e["mesin"]), tok(out), tok(e["manusia"])
        ib, ia = sum((b & r).values()), sum((a & r).values())
        rec_b, rec_a = ib / max(sum(r.values()), 1), ia / max(sum(r.values()), 1)
        pre_b, pre_a = ib / max(sum(b.values()), 1), ia / max(sum(a.values()), 1)
        rb += rec_b; ra += rec_a; pb += pre_b; pa += pre_a
        contoh.append({"sumber": e["sumber"], "sebelum": e["mesin"], "sesudah": out,
                       "manusia": e["manusia"], "recall": [round(rec_b, 2), round(rec_a, 2)]})
    n = len(rows)
    js[kode] = {"n": n, "recall_sebelum": round(rb / n, 3), "recall_sesudah": round(ra / n, 3),
                "prec_sebelum": round(pb / n, 3), "prec_sesudah": round(pa / n, 3), "contoh": contoh}
    md.append("## %s — n=%d · recall %.3f -> %.3f · prec %.3f -> %.3f" % (kode, n, rb / n, ra / n, pb / n, pa / n))
    for c in contoh[:5]:
        md.append("- sumber : %s" % c["sumber"])
        md.append("  sebelum: %s   (recall %.2f)" % (c["sebelum"], c["recall"][0]))
        md.append("  sesudah: %s   (recall %.2f)" % (c["sesudah"], c["recall"][1]))
        md.append("  manusia: %s" % c["manusia"])
    md.append("")
io.open(os.path.join(R, "hasil", "bench-kamus", "ab-lemah4.md"), "w", encoding="utf-8", newline="\n").write("\n".join(md) + "\n")
json.dump(js, io.open(os.path.join(R, "hasil", "bench-kamus", "ab-lemah4.json"), "w", encoding="utf-8", newline="\n"), ensure_ascii=False, indent=1)
for k, v in js.items():
    print(k, v["n"], "recall", v["recall_sebelum"], "->", v["recall_sesudah"], "| prec", v["prec_sebelum"], "->", v["prec_sesudah"])
print("OK")
