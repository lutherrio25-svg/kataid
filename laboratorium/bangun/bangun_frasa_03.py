# -*- coding: utf-8 -*-
"""GALI TABEL FRASA MULTI-KATA (2-4 kata) dari korpus-paralel -> LAPISAN 03.

Sumber: laboratorium/korpus-paralel/<kode>.jsonl — sudah ANTI-BOCOR (ID uji
padanan-kalimat-tatoeba.md dibuang bangun_korpus_paralel.py), jarak <= 2.

BEDA DENGAN bangun_tabel_frasa.py (akar cakupan tipis, terukur 2026-12-15):
kunci frasa di sini dibangun dari tokenisasi PERSIS jalur dekoder
[tokenisasi + _ja_baca/_ko_baca/_ru_baca + _gabung_bank/_gabung_berpasangan/
_gabung_kata + _kunci] sehingga rentang hasil _opsi_frasa benar-benar match —
tabel lama memakai tokenisasi mentah sehingga banyak kunci tak pernah tercapai.

Keluar [idempoten, tulis ulang penuh]:
  kamus/03-arti-dan-bukti/mesin/frasa-<kode>-1.jsonl  tabel mesin + bukti
  kamus/03-arti-dan-bukti/padanan-frasa.md             rekaman 03 [pola tabel
        padanan-kalimat-tatoeba.md: № | frasa | padanan | hit | bukti]

Ambang: hitung >= MIN_HIT · padanan teratas menguasai >= DOMINASI · saring
artefak identik _FRASA_BELAJAR [jawaban dipakai >2 kunci, klaster ganti/negasi,
polaritas berlawanan, padanan non-Latin] + padanan wajib kata Indonesia asli
[frek-ind >= FREK_MIN].

Pakai: python laboratorium/bangun/bangun_frasa_03.py [--min-hit N] [--dominasi X]
"""
import io, os, re, json, sys, unicodedata, glob
from collections import Counter, defaultdict

R = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(R, "mesin"))
import terjemahan as T                                    # tokenizer dekoder ASLI

KP = os.path.join(R, "laboratorium", "korpus-paralel")
K3 = os.path.join(R, "kamus", "03-arti-dan-bukti")
OUTM = os.path.join(K3, "mesin")
OUTL = os.path.join(R, "laboratorium", "mesin")
MD = os.path.join(K3, "padanan-frasa.md")
KODES = ("th", "ja", "zh", "ko", "vi", "tl", "ms", "ru")
NAMA = {"th": "thai", "ja": "japanese", "zh": "chinese", "ko": "korean",
        "vi": "vietnamese", "tl": "tagalog", "ms": "malay", "ru": "russian"}
MIN_HIT = 2
DOMINASI = 0.5
FREK_MIN = 20
MIN_PASANGAN = 50
MAKS_FRASA = 4

for i, a in enumerate(sys.argv):
    if a == "--min-hit" and i + 1 < len(sys.argv):
        MIN_HIT = int(sys.argv[i + 1])
    if a == "--dominasi" and i + 1 < len(sys.argv):
        DOMINASI = float(sys.argv[i + 1])
    if a == "--frek-min" and i + 1 < len(sys.argv):
        FREK_MIN = int(sys.argv[i + 1])

PRON = {"saya", "aku", "kamu", "kau", "dia", "ia", "kita", "kami",
        "mereka", "engkau", "anda", "tidak", "bukan", "jangan"}
NEG = re.compile(r"\b(tidak|bukan|jangan|tak|belum)\b")
NEG_SRC = re.compile(r"(ない|なか|ず|нет|не\b|tidak|bukan|ไม|ไม|不|没|안)")

try:
    FREK = json.load(io.open(os.path.join(OUTL, "frek-ind.json"), encoding="utf-8"))
except Exception:
    FREK = {}


def nkey(w):
    w = unicodedata.normalize("NFC", w.strip().lower())
    return re.sub(r"\s+", " ", w)


def _kunci(kode, w):
    return T._kunci(kode, w)


def tok_sumber(kode, teks):
    """Tokenisasi sumber = PERSIS jalur terjemahan (baris 1819-1843)."""
    if kode == "ko":
        r = T._ko_baca(teks)
        if r:
            toks, gols, lemmas = r
            toks, gols, lemmas = T._gabung_bank(kode, toks, gols, lemmas)
            toks, gols, lemmas, _ = T._gabung_berpasangan(
                kode, toks, gols, lemmas, [None] * len(toks))
            return toks
    elif kode == "ja":
        r = T._ja_baca(teks)
        if r:
            toks, gols, lemmas, kana2 = r
            toks, gols, lemmas = T._gabung_bank(kode, toks, gols, lemmas)
            toks, gols, lemmas, _ = T._gabung_berpasangan(
                kode, toks, gols, lemmas, kana2)
            return toks
    elif kode == "ru":
        r = T._ru_baca(teks)
        if r:
            toks, gols, lemmas = r
            toks, gols, lemmas = T._gabung_bank(kode, toks, gols, lemmas)
            toks, gols, lemmas, _ = T._gabung_berpasangan(
                kode, toks, gols, lemmas, [None] * len(toks))
            return toks
    toks = T.tokenisasi(kode, teks)
    if kode in ("ja", "zh", "ko"):
        toks = T._gabung_kata(kode, toks)
    return toks


def tok_id(teks):
    return [w.lower() for w in re.findall(r"[^\W\d_]+", teks, flags=re.UNICODE)]


KATA_OK = re.compile(r"[^\W\d_]", re.UNICODE)   # mengandung huruf (bukan tanda)


def bocor_uji():
    """[ANTI-BOCOR KETAT 2026-12-15] ID + TEKS baris uji padanan-kalimat-
    tatoeba.md. Temuan: isi korpus-paralel MASIH memuat pasangan uji [baris
    lama yang tak tersaring pembangunnya — 7–32% baris per bahasa punya
    sid/rid di daftar uji] -> wajib disaring ULANG di sini, jangan percaya
    file. Teks ikut dibuang [kalimat uji bisa muncul dgn ID lain]."""
    id_uji, teks_uji = set(), set()
    p = os.path.join(K3, "padanan-kalimat-tatoeba.md")
    for ln in io.open(p, encoding="utf-8"):
        id_uji.update(re.findall(r"`(\d+)`", ln))
        if ln.startswith("|"):
            sel = [c.strip() for c in ln.strip().strip("|").split("|")]
            if len(sel) >= 5 and sel[0].isdigit():
                teks_uji.add(sel[1])
                teks_uji.add(sel[3])
    return id_uji, teks_uji


def boleh_frasa(kode, seg):
    """Frasa layak: semua token kata (bukan tanda baca) + bukan identik."""
    return bool(seg) and all(KATA_OK.search(x) for x in seg)


def ibm1(pasangan, iterasi=4):
    p = defaultdict(Counter)
    for s, t in pasangan:
        for w in set(s):
            for v in set(t):
                p[w][v] += 1.0
    for _ in range(iterasi):
        hit = defaultdict(Counter)
        for s, t in pasangan:
            for w in s:
                z = sum(p[w][v] for v in t) or 1.0
                for v in t:
                    hit[w][v] += p[w][v] / z
        p = defaultdict(Counter)
        for w, d in hit.items():
            z = sum(d.values()) or 1.0
            for v, c in d.items():
                p[w][v] = c / z
    return p


def ekstraksi(pasangan, p, kode):
    """Frasa sumber 2-4 gram -> padanan Indonesia [rentang alignmen kompak]."""
    cnt = Counter()
    contoh = {}
    for s, t, sid, rid, jarak in pasangan:
        n, m = len(s), len(t)
        if n < 2 or n > 60 or m > 60:
            continue
        sel = []
        for j, v in enumerate(t):
            kand = [(p[w][v], i) for i, w in enumerate(s) if p[w][v] > 0]
            sel.append(max(kand)[1] if kand else None)
        for L in range(2, MAKS_FRASA + 1):
            for i0 in range(n - L + 1):
                seg = s[i0:i0 + L]
                if not boleh_frasa(kode, seg):
                    continue
                # [KOREKSI 2026-12-15] rentang = indeks TARGET yang alignmenya
                # jatuh ke dalam span sumber. bangun_tabel_frasa lama keliru:
                # lo/hi dihitung dari indeks SUMBER lalu dipakai memotong t —
                # padanan jadi salah sasaran [bug warisan].
                js = [j for j in range(m)
                      if sel[j] is not None and i0 <= sel[j] < i0 + L]
                if not js:
                    continue
                lo, hi = min(js), max(js)
                if hi - lo + 1 > L + 1:          # rentang target tak kompak -> buang
                    continue
                # [celah anti-pengganda] SEMUA kata target di [lo,hi] wajib
                # best-align-nya ke sumber DI DALAM span — bila ada kata target
                # yang alignmenya ke sumber di LUAR, padanan membawa kata milik
                # sumber lain [kasus '너는 사과를' -> 'kamu suka apel' lalu
                # '좋아합니다' tetap menerjemah 'suka' -> output ganda].
                if any(sel[j] is None or not (i0 <= sel[j] < i0 + L)
                       for j in range(lo, hi + 1)):
                    continue
                f_s = nkey(" ".join(_kunci(kode, x) for x in seg))
                f_t = nkey(" ".join(t[lo:hi + 1]))
                if not f_s or not f_t or f_s == f_t:
                    continue
                if not all(KATA_OK.search(x) for x in t[lo:hi + 1]):
                    continue
                cnt[(f_s, f_t)] += 1
                if (f_s, f_t) not in contoh:
                    contoh[(f_s, f_t)] = (sid, rid, jarak)
    return cnt, contoh


def bersih_varian(fs, a):
    """Satu padanan layak? [identik saring _FRASA_BELAJAR + Indonesia asli].
    Mengembalikan alasan penolakan (None = lolos) utk diagnosis ambang."""
    if not a or any(c.isalpha() and not c.isascii() for c in a):
        return "non-ascii"
    w = a.lower().split()
    if len(w) >= 2 and w[0] in PRON and w[1] in PRON:
        return "klaster-ganti"
    if NEG.search(a) and not NEG_SRC.search(fs):
        return "negasi"
    for kata in w:
        if FREK.get(kata, 0) < FREK_MIN:
            return "frek"
    return None


ALASAN = Counter()


def kunci_lama(kode):
    """Kunci tabel lama [laboratorium/mesin] — anti-dobel; + hitung pemakaian
    tiap padanan sbg v[0] lama [utk guard 'jawaban >2 kunci' versi loader]."""
    sudah, v0_lama = set(), Counter()
    if os.path.isdir(OUTL):
        for f in sorted(os.listdir(OUTL)):
            if not re.fullmatch(r"frasa-%s(-\d+)?\.jsonl" % re.escape(kode), f):
                continue
            for ln in io.open(os.path.join(OUTL, f), encoding="utf-8", errors="ignore"):
                try:
                    r = json.loads(ln)
                except Exception:
                    continue
                if r.get("frasa"):
                    sudah.add(nkey(r["frasa"]))
                v = r.get("padanan") or []
                if v:
                    v0_lama[str(v[0])] += 1
    return sudah, v0_lama


rekap = []
ID_UJI, TEKS_UJI = bocor_uji()
print("anti-bocor: %d ID uji · %d teks uji" % (len(ID_UJI), len(TEKS_UJI)), flush=True)
for kode in KODES:
    p = os.path.join(KP, "%s.jsonl" % kode)
    if not os.path.isfile(p):
        print("%-3s korpus hilang -- lewati" % kode, flush=True)
        continue
    pasangan = []
    n_bocor = 0
    baris_sumber = []
    for nama_sumber in sorted(os.path.basename(x) for x in glob.glob(os.path.join(KP, "%s*.jsonl" % kode))) + ["dump-%s.jsonl" % kode]:
        ps = os.path.join(KP, nama_sumber)
        if not os.path.isfile(ps):
            continue
        for ln in io.open(ps, encoding="utf-8", errors="ignore"):
            try:
                baris_sumber.append(json.loads(ln))
            except Exception:
                continue
    # sumber tambahan: laboratorium/korpus/paralel-<kode>.tsv [id \t sumber \t
    # padanan — unduhan Tatoeba lain, kecil tapi bebas dari isi jsonl lama]
    p2 = os.path.join(R, "laboratorium", "korpus", "paralel-%s.tsv" % kode)
    if os.path.isfile(p2):
        for ln in io.open(p2, encoding="utf-8", errors="ignore"):
            sel = ln.rstrip("\n").split("\t")
            if len(sel) >= 3 and sel[1].strip():
                baris_sumber.append({"s": sel[1], "r": sel[2], "sid": sel[0],
                                     "rid": "", "jarak": 1})
    lihat_teks = set()
    for r in baris_sumber:
        if int(r.get("jarak", 3)) > 2:
            continue
        s_teks, r_teks = r.get("s", ""), r.get("r", "")
        if (r.get("sid") in ID_UJI or r.get("rid") in ID_UJI
                or s_teks.strip() in TEKS_UJI or r_teks.strip() in TEKS_UJI):
            n_bocor += 1                      # pasangan uji -> JANGAN dilatih
            continue
        if (s_teks.strip(), r_teks.strip()) in lihat_teks:
            continue
        lihat_teks.add((s_teks.strip(), r_teks.strip()))
        s = tok_sumber(kode, s_teks)
        t = tok_id(r_teks)
        if s and t:
            pasangan.append((s, t, r.get("sid", ""), r.get("rid", ""),
                             int(r.get("jarak", 3))))
    if len(pasangan) < MIN_PASANGAN:
        print("%-3s pasangan terlalu sedikit (%d) -- lewati" %
              (kode, len(pasangan)), flush=True)
        continue
    print("%-3s latih %d · buang bocor-uji %d" % (kode, len(pasangan), n_bocor),
          flush=True)
    p_ibm = ibm1([(s, t) for s, t, _, _, _ in pasangan])
    cnt, contoh = ekstraksi(pasangan, p_ibm, kode)

    per_s = defaultdict(Counter)
    for (fs, ft), c in cnt.items():
        if c >= MIN_HIT:
            per_s[fs][ft] += c
    # dominasi: padanan teratas harus menguasai >= DOMINASI [anti ambigu].
    # KANDIDAT v0 diambil dari Counter PENUH [bukan hanya varian >=30% teratas]:
    # padanan spesifik yang jarang justru paling sedikit dipakai kunci lain —
    # itulah yang lolos guard loader 'jawaban >2 kunci'.
    kandidat = {}
    for fs in list(per_s):
        d = per_s[fs]
        tot = sum(d.values())
        atas = d.most_common(1)[0]
        if atas[1] < DOMINASI * tot:
            del per_s[fs]
        else:
            kandidat[fs] = Counter(d)
    sudah, v0_lama = kunci_lama(kode)

    # [URUTAN SADAR 2026-12-15] v[0] tabel = padanan yang PALING SEDIKIT
    # melayani kunci lain [spesifik dulu, tie-break hitung tertinggi].
    # Guard loader _FRASA_BELAJAR ['jawaban dipakai >2 kunci = artefak'] TETAP
    # berlaku: kunci yang SEMUA padanannya dipakai >2 kunci dibuang — tapi
    # kunci yg punya satu padanan spesifik terselamatkan, bukan ikut dibuang
    # hanya karena padanan umumnya ('yang', 'itu') melayani banyak kunci.
    kand_fs = {}
    for fs in per_s:
        k = []
        for ft, _ in kandidat[fs].most_common():     # SEMUA kandidat, urut hitung
            alasan = bersih_varian(fs, ft)
            if alasan is None:                 # None = LOLOS [bukan falsy-salah]
                k.append(ft)
            else:
                ALASAN[alasan] += 1
        if k:
            kand_fs[fs] = k
        else:
            ALASAN["kosong-total"] += 1
    v0 = {}
    hit = Counter(v0_lama)
    # [PENUGASAN SADAR] proses kunci paling SEMPIT dulu [1 kandidat = wajib
    # duluan, kunci banyak alternatif belakangan] lalu pilih kandidat dgn
    # pemakaian paling kecil — maksimum tiap padanan melayani 2 kunci
    # [AMBANG loader, bukan dinaikkan]. Tujuan: kunci ber-padanan spesifik
    # tidak kehilangan slotnya kunci umum yang duluan mengambil.
    for fs in sorted(kand_fs, key=lambda x: (len(kand_fs[x]), -sum(per_s[x].values()))):
        k = kand_fs[fs]
        pilih = sorted(k, key=lambda a: (hit[a], -per_s[fs][a], a))[0]
        if hit[pilih] > 2:
            continue                        # semua kandidat sudah penuh -> buang
        v0[fs] = pilih
        hit[pilih] += 1

    baris = []
    n_tumpang = n_saring = 0
    for fs in sorted(per_s):
        if fs in sudah:
            n_tumpang += 1
            continue
        if fs not in v0 or hit[v0[fs]] > 2:
            n_saring += 1
            ALASAN["jawaban-populer"] += 1
            continue
        d = per_s[fs]
        batas = max(1, int(round(0.3 * d.most_common(1)[0][1])))
        daftar = [v0[fs]] + [a for a in sorted(
            (x for x in kand_fs[fs] if x != v0[fs] and d[x] >= batas),
            key=lambda x: -d[x])[:3]]            # varian kuat sbg bahan kombinasi
        sid, rid, jarak = contoh.get((fs, daftar[0]), ("", "", 2))
        baris.append({"kata": fs, "frasa": fs, "padanan": daftar,
                      "hitung": int(d[daftar[0]]),
                      "bukti": {"sumber": "korpus-paralel", "sid": sid,
                                "rid": rid, "jarak": jarak}})
    # tulis tabel mesin 03 (tulis ulang penuh = idempoten)
    tujuan = os.path.join(OUTM, "frasa-%s-1.jsonl" % kode)
    io.open(tujuan, "w", encoding="utf-8", newline="\n").write(
        "\n".join(json.dumps(x, ensure_ascii=False) for x in baris) + "\n")
    rekap.append((kode, len(pasangan), len(per_s), len(baris)))
    print("%-3s pasangan %d -> frasa layak %d -> tertulis %d [tumpang %d · saring %d · lama %d]" %
          (kode, len(pasangan), len(per_s), len(baris), n_tumpang, n_saring,
           len(sudah)), flush=True)
    print("    alasan saring: %s" % dict(ALASAN.most_common()), flush=True)
    ALASAN.clear()

# ---------- rekaman 03: padanan-frasa.md [pola tabel 03] ----------
L = ["# Padanan Frasa (multi-kata) — lapisan 03", "",
     "**Pertanyaan: frasa sumber mana yang padanan Indonesianya benar &",
     "berguna untuk re-segmentasi dekoder — dan buktinya dari mana?**", "",
     "Sumber: **korpus-paralel Tatoeba** (`laboratorium/korpus-paralel/*.jsonl`,",
     "CC BY 2.0 FR) — **anti-bocor KETAT**: ID **dan teks** setiap baris uji",
     "`padanan-kalimat-tatoeba.md` disaring ulang saat penggalian [temuan",
     "2026-12-15: isi korpus lama MASIH memuat pasangan uji — 7–32% baris per",
     "bahasa — jangan percaya filter bawaan file]. Jarak 1 = terjemahan langsung",
     "· 2 = pivot Inggris.",
     "Kunci frasa = tokenisasi **persis jalur dekoder** sehingga rentang",
     "`_opsi_frasa` benar-benar match. Ambang: hit >= %d, padanan teratas"
     % MIN_HIT + " menguasai >= %g, padanan wajib kata Indonesia asli (frek-ind >= %d),"
     % (DOMINASI, FREK_MIN) + " saring artefak identik `_FRASA_BELAJAR`.", "",
     "Tabel mesin: `mesin/frasa-<kode>-1.jsonl` (dibaca `_FRASA_BELAJAR`).",
     "Frasa ≥2 kata — bahan **re-segmentasi** beam tahap-2.", "",
     "## Rekap", "",
     "| Bahasa | Pasangan latih | Frasa layak | Frasa ditulis |",
     "|---|---|---|---|"]
for kode, np_, nl, nb in rekap:
    L.append("| `%s` | %d | %d | %d |" % (kode, np_, nl, nb))
L += ["| **TOTAL** | **%d** | **%d** | **%d** |" %
      (sum(x[1] for x in rekap), sum(x[2] for x in rekap), sum(x[3] for x in rekap)),
      "", "> Angka = hasil `bangun_frasa_03.py`; frasa lama di",
      "> `laboratorium/mesin/frasa-*` tidak ditimpa (anti-dobel per kunci).", ""]
no = 0
for kode, np_, nl, nb in rekap:
    p = os.path.join(OUTM, "frasa-%s-1.jsonl" % kode)
    rows = [json.loads(x) for x in io.open(p, encoding="utf-8") if x.strip()]
    L += ["## %d. %s (`%s`) — %d frasa" % (no + 1, NAMA[kode], kode, len(rows)), "",
          "| № | Frasa (sumber) | Padanan (IND) | Hit | Bukti (`sid`/`rid`) |",
          "|---|---|---|---|---|"]
    for i, r in enumerate(rows, 1):
        b = r.get("bukti", {})
        L.append("| %d | %s | %s | %d | `%s`/`%s` · jarak %s |" %
                 (i, r["frasa"], " · ".join(r["padanan"]), r.get("hitung", 0),
                  b.get("sid", ""), b.get("rid", ""), b.get("jarak", "")))
    L.append("")
    no += 1
io.open(MD, "w", encoding="utf-8", newline="\n").write("\n".join(L) + "\n")
print("SELESAI -> %s + mesin/frasa-<kode>-1.jsonl (%d frasa)" %
      (MD, sum(x[3] for x in rekap)), flush=True)
