# -*- coding: utf-8 -*-
"""BANGUN 05-perluasan-frekuensi DARI 01-kata [turunan penuh, 2026-12-15]:

  inventaris-<lang>.txt = SEMUA kata 01 + Frek [disalin dari 01]
                          [urut frek lalu kata; format lama 'kata<TAB>frek']
  README 05             = tier T1/T2/T3 dihitung ulang

Alur data: sumber mentah -> 01 [bangun_01_semua] -> 05 [skrip ini].
LINGKARAN DIPUTUS: bangun_01_semua tidak lagi menjadikan inventaris sumber
[lihat komentar di skrip itu] — 01 = leksikon induk, 05 = turunan tier.

Dampak positif: _segmen_kamus [segmentasi km/lo/my] & gerbang tier kini
melihat SELURUH kosakata, bukan sebagian. Idempoten: tulis ulang penuh."""
import io, os, re
R = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ROW = re.compile(r"^\| \d+ \| ([^|]+) \| (\d+) \|$")
NAMA = ["chinese","english","indonesian","japanese","korean","russian"]

tot = t1 = t2 = t3 = 0
for nama in NAMA:
    kata = {}
    for f in sorted(os.listdir(os.path.join(R, "kamus", "01-kata"))):
        if re.fullmatch(re.escape(nama) + r"-\d+\.md", f):
            for ln in io.open(os.path.join(R, "kamus", "01-kata", f), encoding="utf-8", errors="ignore"):
                m = ROW.match(ln)
                if m:
                    w, fr = m.group(1).strip(), int(m.group(2))
                    k = w.lower()
                    if k not in kata or fr < kata[k][1]:
                        kata[k] = (w, fr)
    rows = sorted(kata.values(), key=lambda x: (x[1], x[0].lower()))
    with io.open(os.path.join(R, "kamus", "05-perluasan-frekuensi", "inventaris-%s.txt" % nama),
                 "w", encoding="utf-8", newline="\n") as fh:
        for w, fr in rows:
            fh.write("%s\t%d\n" % (w, fr))
    n1 = sum(1 for _, fr in rows if fr <= 10000)
    n2 = sum(1 for _, fr in rows if 10000 < fr <= 50000)
    n3 = len(rows) - n1 - n2
    tot += len(rows); t1 += n1; t2 += n2; t3 += n3
    print("%-10s %8d kata [T1 %d · T2 %d · T3 %d]" % (nama, len(rows), n1, n2, n3))

# README 05
p = os.path.join(R, "kamus", "05-perluasan-frekuensi", "README.md")
t = io.open(p, encoding="utf-8").read()
t = re.sub(r"\*[\d.,]+\* kata", "*%s* kata" % format(tot, ",d").replace(",", "."), t, count=1)
t = re.sub(r"T1 ≤10\.000 \([\d.,]+\) · T2 ≤50\.000 \([\d.,]+\) · T3 >50\.000 \([\d.,]+\)",
           "T1 ≤10.000 (%s) · T2 ≤50.000 (%s) · T3 >50.000 (%s) [turunan 01, 2026-12-15]" %
           (format(t1, ",d").replace(",", "."), format(t2, ",d").replace(",", "."),
            format(t3, ",d").replace(",", ".")), t)
io.open(p, "w", encoding="utf-8", newline="\n").write(t)
print("TOTAL %s · T1 %s · T2 %s · T3 %s" % (format(tot, ",d"), format(t1, ",d"), format(t2, ",d"), format(t3, ",d")))
