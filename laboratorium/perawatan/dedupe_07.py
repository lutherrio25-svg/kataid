# -*- coding: utf-8 -*-
"""DEDUPE 07-terverifikasi — MAKNA TUNGGAL [dijalankan rantai turunan].
Satu kata = satu baris; arti terbaik dipilih [bukan '—', lebih spesifik].
Dipakai panen_semua sebelum bangun_01_semua [panen menulis baris baru yang
bisa menabrak yang lama — pelajaran tahap7 P3 2026-12-15]. Idempoten."""
import io, os, re, glob, unicodedata
R = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
def nkey(w):
    w = w.replace("\u200b", "")
    w = unicodedata.normalize("NFKD", w.strip().lower())
    w = "".join(c for c in w if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", w))
ROW = re.compile(r"^\| \d+ \| ([^|]+) \| ([^|]*) \| ([^|]*) \| (\d+) \|$")
tot0 = tot1 = 0
for nama in ("chinese","english","indonesian","japanese","korean","russian"):
    rows = {}
    for f in sorted(glob.glob(os.path.join(R, "kamus", "07-terverifikasi", "%s-*.md" % nama))):
        for ln in io.open(f, encoding="utf-8", errors="ignore"):
            m = ROW.match(ln)
            if not m: continue
            tot0 += 1
            w, rom, arti, fr = m.group(1).strip(), m.group(2).strip(), m.group(3).strip(), int(m.group(4))
            if "{" in w or not any(c.isalnum() for c in w):
                continue
            k = nkey(w)
            q = (arti not in ("—", "-", ""), len(arti))
            if k not in rows or q > rows[k][0]:
                rows[k] = (q, (w, rom, arti, fr))
    data = [v[1] for v in rows.values()]
    tot1 += len(data)
    data.sort(key=lambda x: nkey(x[0]))
    for f in [f for f in os.listdir(os.path.join(R, "kamus", "07-terverifikasi"))
              if re.fullmatch(re.escape(nama) + r"-\d+\.md", f)]:
        os.remove(os.path.join(R, "kamus", "07-terverifikasi", f))
    for i in range(0, len(data), 49999):
        pot = data[i:i+49999]
        out = ["# %s — arti terverifikasi [kunci jawaban], bagian %d" % (nama, i // 49999 + 1), "",
               "> Format `| № | Kata | Romanisasi | Arti | Frek |` · MAKNA TUNGGAL.",
               "", "| № | Kata | Romanisasi | Arti | Frek |", "|---|---|---|---|---|"]
        for j, (w, rom, arti, fr) in enumerate(pot, i + 1):
            out.append("| %d | %s | %s | %s | %d |" % (j, w, rom, arti, fr))
        io.open(os.path.join(R, "kamus", "07-terverifikasi", "%s-%d.md" % (nama, i // 49999 + 1)),
                "w", encoding="utf-8", newline="\n").write("\n".join(out) + "\n")
print("dedupe 07: %d -> %d baris" % (tot0, tot1))
