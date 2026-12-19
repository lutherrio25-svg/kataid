# -*- coding: utf-8 -*-
"""Probe akar kerugian per token sumber 30 terburuk: seg-vocab? bank? glosa?"""
import io, os, re, sys, json, unicodedata
R = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(R, "mesin"))
import terjemahan as T
D = json.load(io.open(os.path.join(R, "hasil", "bench-kamus", "diagnosa-lemah4.json"), encoding="utf-8"))
for kode in ("my", "km", "lo", "tet"):
    seg = T._segmen_kamus(kode, "") or T._KAMUS_SEG[kode]
    bank, label, kandidat, pilihan, pos, pos_id = T.muat(kode)
    stat = {"token": 0, "di_seg": 0, "di_bank": 0, "di_kandidat": 0, "hilang_total": 0}
    hilang = []
    contoh_pecah = []
    for e in D[kode]["worst"]:
        src = e["sumber"]
        # normalisasi sumber spasi/ZWSP — deteksi 'spasi kata' aneh
        if "\u200b" in src:
            stat.setdefault("ada_zwsp", 0); stat["ada_zwsp"] = stat.get("ada_zwsp", 0) + 1
        for w in T.tokenisasi(kode, src):
            if not re.search(r"[^\W\d_]", w, flags=re.UNICODE):
                continue
            k = T._kunci(kode, w)
            stat["token"] += 1
            ins, inb, ink = k in seg, k in bank, k in kandidat
            stat["di_seg"] += ins; stat["di_bank"] += inb; stat["di_kandidat"] += ink
            if not (inb or ink):
                stat["hilang_total"] += 1
                if len(hilang) < 25:
                    hilang.append((w, k, ins, e["mesin"][:60]))
        # deteksi pecah: token sumber >3 aksara yang keluar sbg fragmen romanisasi
        if e["kelas"] == "romanisasi pecah":
            contoh_pecah.append((src, e["mesin"]))
    print("==", kode, json.dumps(stat, ensure_ascii=False))
    for h in hilang[:15]:
        print("   hilang:", h)
