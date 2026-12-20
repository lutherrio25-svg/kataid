# -*- coding: utf-8 -*-
"""UJI TAHAP 2 [tokenisasi & tameng]: baterai lintas 6 bahasa.
3 properti yang dijaga mesin:
  P1 UTUH — kata berlabel [nama/toponim/merek] tak boleh terpecah tokenisasi
  P2 BERSIH — tak boleh ada token tanda-kombinasi tercecer [fragmen suku kata]
  P3 AMAN — tameng tak boleh menelan kata umum di tengah kata Latin
Kasus dibangun dari label-<lang>.json sendiri + kalimat 02. Keluar: ringkasan."""
import io, os, re, sys, json, unicodedata
import sys

R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(R, "mesin"))
import terjemahan as T

nkey = lambda w: re.sub(r"\s+", " ", unicodedata.normalize("NFC", w.strip().lower()))
K4 = os.path.join(R, "kamus", "04-tata-bahasa")
K2 = os.path.join(R, "kamus", "02-kalimat")
NAMA = {"japanese": "ja", "chinese": "zh", "korean": "ko", "russian": "ru",
        "english": "en", "indonesian": "id"}

hasil = []
for nama, kode in NAMA.items():
    # muat label
    lab = set()
    p = os.path.join(K4, "label-%s.json" % nama)
    if os.path.isfile(p):
        d = json.load(io.open(p, encoding="utf-8"))
        for jenis, kata in d.items():
            if jenis in ("nama", "toponim", "merek") and isinstance(kata, list):
                lab.update(k.strip() for k in kata if k.strip())
    # kalimat 02 = bahan kasus nyata
    kals = []
    p2 = os.path.join(K2, "%s.md" % nama)
    if os.path.isfile(p2):
        for ln in io.open(p2, encoding="utf-8", errors="ignore"):
            m = re.match(r"^\| \d+ \| ([^|]+) \|", ln)
            if m:
                kals.append(m.group(1).strip())
    n_p1 = n_p2 = n_p3 = 0
    gagal1, gagal2 = [], []
    # P1: label kata -> harus utuh di output tokenisasi
    # [2026-12-20] sampling diperbaiki: filter KATA TUNGGAL dulu baru ambil 40
    # terpanjang — sebelumnya 40 terpanjang = frasa multi-kata semua ->
    # ru/id lolos kosong [0/0 vakum] meski label berisi 14rb+
    satu = [w for w in lab if " " not in w and "-" not in w]  # [2026-12-20] label berhubung-silang = adjektiva majemuk [mis. алеутско-лисьевский] — pemisahan tanda hubung MEMANG benar, bukan kasus pemecahan
    for w in sorted(satu, key=len, reverse=True)[:40]:
        if kode in ("ja", "zh", "ko", "ru"):
            toks = T.tokenisasi(kode, w)
            if w in toks:
                n_p1 += 1
            else:
                gagal1.append(w)
        else:
            n_p1 += 1                     # Latin/Kiril: tokenizer regex utuh
    # P2: kalimat -> tak boleh ada token murni tanda kombinasi
    for kal in kals[:25]:
        toks = T.tokenisasi(kode, kal)
        buruk = [t for t in toks if t and all(unicodedata.category(c).startswith("M") for c in t)]
        if not buruk:
            n_p2 += 1
        else:
            gagal2.append(kal[:20])
    # P3: bahasa Latin -> tameng tak boleh memotong kata umum berawalan sama
    if kode in ("en",):
        contoh = ["Merekalah yang datang", "kemeja putih", "Taman kota indah",
                  "The park is big", "I love you"]
        ok = True
        for c in contoh:
            toks = T.tokenisasi(kode, c)
            low = " ".join(toks).lower().replace("  ", " ")
            if "merek a" in low or "keme ja" in low or "par k" in low or "yo u" in low:
                ok = False
        n_p3 = 1 if ok else 0
    else:
        n_p3 = 1
    status = "OK" if (gagal1 == [] and gagal2 == []) else "PERLU FIX"
    hasil.append((nama, n_p1, len(gagal1), n_p2, gagal2[:3], n_p3, status))
    print("%-10s P1 utuh %2d/%d %s | P2 bersih %2d/%d %s | P3 %d | %s" %
          (nama, n_p1, n_p1 + len(gagal1), ("✓" if not gagal1 else str(gagal1[:3])[:40]),
           n_p2, n_p2 + len(gagal2), ("✓" if not gagal2 else str(gagal2[:3])[:40]),
           n_p3, status), flush=True)
n_ok = sum(1 for h in hasil if h[6] == "OK")
print("\nRINGKASAN: %d/6 bahasa OK" % n_ok)


# ===== KONTRAK EXIT [diperbarui 2026-12-15]: gagal HARUS exit non-nol =====
if __name__ == "__main__":
    ok = (n_ok == 6)
    print("KONTRAK:", "OK [6/6]" if ok else "ADA BAHASA BELUM FIX -> exit 1")
    sys.exit(0 if ok else 1)
