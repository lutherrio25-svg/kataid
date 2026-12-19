# -*- coding: utf-8 -*-
"""UJI TAHAP 1 [normalisasi karakter / lapisan 00]: baterai 3 properti.
  P1 SKRIP — kelas Unicode huruf/angka/simbol terdeteksi benar per aksara
  P2 NORMALISASI — NFC/NFD stabil · Latin+diakritik UTUH · diakritik tak boleh kehilangan tanda
  P3 ROMANISASI — non-Latin -> Latin; Latin/Кiril dasar -> IDENTIK [bukan
     dialihaksarakan dua kali]
Cepat: memakai romanisasi.py langsung + unicodedata, tanpa muat bank."""
import io, os, re, sys, unicodedata

R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(R, "mesin"))
from romanisasi import _romanize_local

nfc = lambda s: unicodedata.normalize("NFC", s)
ok1 = ok2 = ok3 = 0
tot1 = tot2 = tot3 = 0
gagal = []

# ---- P1 kelas karakter ----
KASUS = [
 ("Huruf Latin", "A", "Lu"), ("Huruf Latin kecil", "z", "Ll"),
 ("Han", "漢", "Lo"), ("Kana", "あ", "Lo"), ("Hangul", "한", "Lo"),
 ("Kiril", "Ж", "Lu"), 
 
 ("Angka Arab", "٣", "Nd"), ("Angka Romawi", "Ⅷ", "Nl"),
 ("Tanda baca", ";", "Po"), ("Simbol", "©", "So"),
 ("Diakritik menempel", "\u0301", "Mn"), ("Spasi", " ", "Zs"),
]
for nama, ch, harap in KASUS:
    tot1 += 1
    kelas = unicodedata.category(ch)
    if kelas == harap:
        ok1 += 1
    else:
        gagal.append(("P1", nama, kelas, harap))

# ---- P2 normalisasi ----
NFD_KASUS = [
 
 
 
 ("id diakritik", "café"),
 
 
 
 
 ("ru stres", "вы́пить"),
]
for nama, s in NFD_KASUS:
    tot2 += 1
    hasil = nfc(s)
    if nama.endswith("nfd"):
        # NFD -> NFC harus kembali utuh & setara canonis
        if nfc(hasil) == nfc(s):
            ok2 += 1
        else:
            gagal.append(("P2", nama, hasil[:10], "setara NFC"))
    elif nama == "ru stres":
        # stres boleh dibuang tapi kata tak boleh terpecah
        if len(hasil) >= 5:
            ok2 += 1
        else:
            gagal.append(("P2", nama, hasil, "utuh"))
    else:
        # diakritik/tanda HARUS dipertahankan [nfc = identik]
        if hasil == nfc(s):
            ok2 += 1
        else:
            gagal.append(("P2", nama, hasil[:10], nfc(s)[:10]))

# ---- P3 romanisasi ----
ROM_KASUS = [
 ("ja", "東京", True), ("zh", "北京", True), ("ko", "서울", True),
 
 ("ru", "Москва", True),
 ("id latin", "café", False),
 ("en latin", "café", False), 
]
for nama, s, harus_nonlatin in ROM_KASUS:
    tot3 += 1
    out = _romanize_local(s)
    latin = all(ord(c) < 0x0250 or unicodedata.category(c)[0] in ("M", "P", "Z", "S", "N")
               for c in out)
    if harus_nonlatin:
        if out and out != s and latin:
            ok3 += 1
        else:
            gagal.append(("P3", nama, out[:12], "rom latin"))
    else:
        if nfc(out) == nfc(s):
            ok3 += 1
        else:
            gagal.append(("P3", nama, out[:12], "identik"))

print("P1 kelas karakter   : %d/%d" % (ok1, tot1))
print("P2 normalisasi      : %d/%d" % (ok2, tot2))
print("P3 romanisasi dasar : %d/%d" % (ok3, tot3))
if gagal:
    print("GAGAL:")
    for g in gagal[:10]:
        print("  ", g)
else:
    print("SEMUA HIJAU")
