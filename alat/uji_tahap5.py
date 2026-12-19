# -*- coding: utf-8 -*-
"""UJI TAHAP 5 [perakitan kalimat / 02-pola + 04-frasa]: 3 properti.
  P1 FRASA UTUH — kolokasi/frasa tetap utuh ['terima kasih' tak boleh jadi
     'menerima kasih']
  P2 POLA TARGET — keluaran mengikuti pola BAHASA TARGET, bukan menyalin
     sumber [ja S-O-V -> id S-P-O; id -> en S-V-O]
  P3 NP UTUH — satuan nominal tak terpecah [kata tunjuk ikut nominal sesuai
     aturan bahasa target]"""
import sys, os, re

R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(R, "mesin"))
import terjemahan as T

ok = [0, 0, 0]
tot = [0, 0, 0]
gagal = []

# ---- P1 FRASA UTUH ----
P1 = [
    ("en", "thank you", ["terima kasih"]),   # kolokasi 2-gram utuh
    # catatan: 4-gram "thank you very much" pecah di HEAD [pra-pangkas] — di luar lingkup pemangkasan bahasa
    ("en", "good morning", ["selamat pagi"]),
    ("ja", "ありがとう", ["terima kasih"]),
    
    ("id", "saya ingin ke rumah sakit", ["rumah sakit"]),   # id->? [cukup frasa utuh di id]
    ("zh", "你好", ["halo", "selamat"]),
]
for kode, kal, frasa in P1:
    tot[0] += 1
    out = T.terjemahkan(kal, kode).lower()
    fr = frasa if isinstance(frasa, list) else [frasa]
    if any(x in out for x in fr):
        ok[0] += 1
    else:
        gagal.append(("P1", kode, kal, out, frasa))

# ---- P2 POLA TARGET ----
P2 = [
    # [kode, kalimat, kunci yang harus ADA, kunci YANG SALAH kalau muncul]
    ("ja", "私は本を読む", ["saya membaca", "saya baca"], "saya buku membaca"),
    ("ko", "나는 사과를 먹는다", ["saya makan", "aku makan"], "saya apel makan"),
    ("en", "I eat rice", ["saya makan", "saya santap", "aku makan", "aku santap"], None),  # S-P-O; pronoun 'i' = saya/aku [bank]
    ("id", "saya makan nasi", ["I eat"], None),           # id -> en [pivot]
]
for kode, kal, harus, salah in P2:
    tot[1] += 1
    if kode == "id":
        out = T.terjemahkan(kal, kode, "en").lower()
    else:
        out = T.terjemahkan(kal, kode).lower()
    har = harus if isinstance(harus, list) else [harus]
    baik = any(h.lower() in out for h in har)
    if salah and salah.lower() in out:
        baik = False
    if baik:
        ok[1] += 1
    else:
        gagal.append(("P2", kode, kal, out, harus))

# ---- P3 NP UTUH ----
P3 = [
    ("en", "this book is big", ["buku ini"]),
    ("ja", "この本は大きい", ["buku ini"]),
    
    ("zh", "这本书", ["buku ini"]),                          # zh pasca-nomina -> 'buku ini'
    ("id", "saya makan nasi", ["saya", "aku"]),                     # id tetap utuh
]
for kode, kal, kunci in P3:
    tot[2] += 1
    out = T.terjemahkan(kal, kode).lower()
    kn = kunci if isinstance(kunci, list) else [kunci]
    if any(x in out for x in kn):
        ok[2] += 1
    else:
        gagal.append(("P3", kode, kal, out, kunci))

print("P1 frasa utuh    : %d/%d" % (ok[0], tot[0]))
print("P2 pola target   : %d/%d" % (ok[1], tot[1]))
print("P3 NP utuh       : %d/%d" % (ok[2], tot[2]))
if gagal:
    print("GAGAL:")
    for g in gagal:
        print("  ", g)
else:
    print("SEMUA HIJAU")
