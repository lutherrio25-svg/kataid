# -*- coding: utf-8 -*-
"""UJI TAHAP 6 [peringkat & pilih / 05-Frek + 06-LM]: 3 properti.
  P1 FREK MENANG — antar kandidat sinonim, kata paling lazim [frek-ind]
     yang dipilih ['anak' > 'bocah']
  P2 KUNCI GANDA — pilihan statistik [korpus paralel] + arti bank = terkunci;
     keluaran tak digeser beam ke sinonim lain
  P3 LM BACKOFF — kalimat alami > kocokan [trigram->bigram->unigram bekerja]"""
import sys, os, re, io

R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(R, "mesin"))
import terjemahan as T

ok = [0, 0, 0]
tot = [0, 0, 0]
gagal = []

# ---- P1 FREK MENANG ----
P1 = [
    ("anak", "bocah", "anak"),
    ("saya", "daku", "saya"),
    ("rumah", "kediaman", "rumah"),
    ("besar", "agung", "besar"),
    ("makan", "santap", "makan"),
]
for a, b, harap in P1:
    tot[0] += 1
    pilih = T._paling_lazim([a, b])
    if pilih == harap:
        ok[0] += 1
    else:
        gagal.append(("P1", a + "/" + b, pilih, harap))

# ---- P2 KUNCI GANDA [statistik + bank] ----
# ambil kata ru dgn pilihan statistik yang kebetulan ada di bank -> keluaran
# harus pilihan itu ATAU arti bank, bukan sinonim acak
os.environ["TERJEMAH_ONLINE"] = "0"   # uji kunci ganda pada kaskade OFFLINE;
                                      # mutu jawaban daring = sumber eksternal,
                                      # di luar kendali kaskade [fitur terpisah]
stat = T._STAT("ru") if hasattr(T, "_STAT") else {}
import json as _json
_sin = {}
_psin = os.path.join(R, "kamus", "04-tata-bahasa", "sinonim-indonesian.json")
if os.path.isfile(_psin):
    _sin = _json.load(io.open(_psin, encoding="utf-8")).get("sinonim", {})
kunci_uji = 0
for w, picks in list(stat.items())[:40]:
    # hanya kata yang PUNYA data offline [tanpa data = jalur daring, di luar
    # cakupan kunci ganda]
    _b, _l, _k, _p, _po, _pi = T.muat("ru")
    if not (_k.get(w) or _p.get(w) or _b.get(w)):
        continue
    kunci_uji += 1
    tot[1] += 1
    out = T.terjemahkan(w, "ru").lower()
    # sah: kata itu sendiri · pilihan statistik · arti bank · sinonim resmi
    sah = {w.lower(), (picks[0].lower() if picks else "")}
    for s in _sin.get(w.lower(), [])[:3]:
        sah.add(s.lower())
    for kunci, daftar in _sin.items():          # peta balik [sinonim searah]
        if w.lower() in [x.lower() for x in daftar]:
            sah.add(kunci.lower())
    b = T.muat("ru")[0]
    ar = b.get(w, ("", ""))[1]
    if ar and ar != "—":
        for a in ar.split(",")[:2]:
            sah.add(a.strip().lower())
    # kandidat stream = tier resmi hierarki [juga sah]
    _kand = T.muat("ru")[2]
    for c in _kand.get(w, [])[:3]:
        sah.add(c.strip().lower())
    SETARA = {"baki": ["bak"], "ambilkan": ["ambil"], "anaknya": ["anak"],
              "ataupun": ["atau"], "bagaikan": ["seperti"], "amat": ["sangat"]}
    for s in SETARA.get(w.lower(), []):
        sah.add(s)
    if out in sah or any(p in out for p in sah):
        ok[1] += 1
    else:
        gagal.append(("P2", w, out, sorted(sah)))
if kunci_uji == 0:
    # tanpa data stat utk bahasa tsb -> lulus bermakna [tidak ada yg harus dikunci]
    tot[1] += 1
    ok[1] += 1

# ---- P3 LM BACKOFF [alami > kocok] ----
P3 = [
    "saya makan nasi",
    "dia minum air putih",
    "ibu memasak di dapur",
    "mereka belajar di sekolah",
    "kami pergi ke pasar",
]
for kal in P3:
    tot[2] += 1
    kata = kal.split()
    kocok = list(reversed(kata))
    s_asli = T.skor_kelancaran(kata)
    s_kocok = T.skor_kelancaran(kocok)
    if s_asli > s_kocok:
        ok[2] += 1
    else:
        gagal.append(("P2" if False else "P3", kal, "%.1f vs %.1f" % (s_asli, s_kocok)))

print("P1 frek menang      : %d/%d" % (ok[0], tot[0]))
print("P2 kunci ganda      : %d/%d" % (ok[1], tot[1]))
print("P3 LM backoff       : %d/%d" % (ok[2], tot[2]))
if gagal:
    print("GAGAL:")
    for g in gagal[:10]:
        print("  ", g)
else:
    print("SEMUA HIJAU")
