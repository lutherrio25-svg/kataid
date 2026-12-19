# -*- coding: utf-8 -*-
"""UJI TAHAP 4 [lookup kaskade bukti / 01+03]: 3 properti hierarki bukti.
  P1 BANK MENANG — arti bank [terpercaya] mengalahkan kandidat/lemma sampah
  P2 JUJUR — kata TANPA bukti jatuh ke ROMANISASI, tak pernah diterjemah palsu
  P3 HOMOGRAF — label + arti bank -> diterjemahkan; label tanpa arti ->
     romanisasi; bukan label -> lookup biasa
Cepat: kasus terarah, tanpa baterai kalimat penuh."""
import sys, os, re, io, unicodedata

R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(R, "mesin"))
import terjemahan as T
nfc = lambda s: unicodedata.normalize("NFC", s)

ok = [0, 0, 0]
tot = [0, 0, 0]
gagal = []

# ---- P1 BANK MENANG ----
P1 = [
    ("ru", "абсолютно", "mutlak"),        # kasus nyata: kandidat 'meninggal' dulu menang
    ("ko", "건설하다", "membangun"),        # lemma '건설'->pembangunan dulu menang
    ("zh", "1/10公升", "desiliter"),        # arti bank menang atas kandidat
    ("en", "/me", "saya"),                  # arti bank menang
    ("ja", "食べました", "makan"),          # lemma utk bentuk berimbuhan
]
for kode, w, harap in P1:
    tot[0] += 1
    out = T.terjemahkan(w, kode)
    if harap in out.lower():
        ok[0] += 1
    else:
        gagal.append(("P1", kode, w, out, harap))

# ---- P2 TANPA FABRIKASI [fallback jujur] ----
# kumpulkan arti bank semua bahasa sbg daftar kata sah
ARTI_SAH = set()
for nama in ("japanese", "chinese", "korean", "russian", "english",
             "indonesian"):
    for f in os.listdir(os.path.join(R, "kamus", "07-terverifikasi")):
        if re.fullmatch(nama + r"-\d+\.md", f):
            for ln in io.open(os.path.join(R, "kamus", "07-terverifikasi", f), encoding="utf-8", errors="ignore"):
                m = re.match(r"^\| \d+ \| [^|]+ \| [^|]* \| ([^|]+) \|", ln)
                if m:
                    for a in m.group(1).split(","):
                        a = re.sub(r"\s*\([^)]*\)", "", a).strip().lower()
                        if a and a != "\u2014":
                            ARTI_SAH.add(a)
P2 = [
    
    ("ja", "とうきょう"), ("zh", "北京"), ("ru", "Сан-Висенте-де-Тагуа"),
]
for kode, w in P2:
    tot[1] += 1
    out = T.terjemahkan(w, kode).lower().replace("\u2019", "'")
    kata2 = [x for x in re.split(r"[\s,\.]+", out) if x]
    bersih = True
    for x in kata2:
        roman = re.fullmatch(r"[a-zà-ÿ'\-]+", x) and x not in ("yang", "dan", "di", "ke", "dari", "itu", "ini", "ada")
        if not (x in ARTI_SAH or roman):
            bersih = False
    if bersih and kata2:
        ok[1] += 1
    else:
        gagal.append(("P2", kode, w, out, "tanpa fabrikasi"))

# ---- P3 HOMOGRAF ----
P3 = [
    ("ko", "51구역", "51 guyeok"),                  # label nama tanpa arti -> romanisasi
    ("ja", "ANA", "mulut"),                        # label TAPI punya arti -> diterjemahkan
    ("en", "They like singing together.", "mereka"),  # bukan label -> normal
]
for kode, w, harap in P3:
    tot[2] += 1
    out = T.terjemahkan(w, kode).lower()
    if harap in out:
        ok[2] += 1
    else:
        gagal.append(("P3", kode, w, out, harap))

print("P1 bank menang      : %d/%d" % (ok[0], tot[0]))
print("P2 jujur [romanisasi]: %d/%d" % (ok[1], tot[1]))
print("P3 homograf         : %d/%d" % (ok[2], tot[2]))
if gagal:
    print("GAGAL:")
    for g in gagal:
        print("  ", g)
else:
    print("SEMUA HIJAU")
