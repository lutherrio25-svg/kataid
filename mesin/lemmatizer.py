# -*- coding: utf-8 -*-
"""Lemmatisasi token OOV per bahasa — mesin/lemmatizer.py.

Blueprint operator 2026-12-16 [zona: modul ini + satu titik OOV di
mesin/terjemahan.py]:

    lemmatize_token(token, lang) -> {"surface","lemma","pos",
                                     "prefix_id","suffix_id"}

  * prefix_id = kata bantu Indonesia yang disisipkan SEBELUM arti lemma
    ("sudah tidak" + "makan"); suffix_id disisipkan SESUDAH ("buku"+"nya").
    Perekat [di/ter/kan/i/an/ku/mu/nya/lah/kah/pun] menempel tanpa spasi
    pada arti — lihat gabung_arti().
  * Urutan prefix_id: aspek [akan/pernah/sudah/ingin/sedang] ->
    negasi [tidak] -> perekat pasif [di/ter] yang menempel di arti.

Implementasi per bahasa:
  ja : fugashi + UniDic word.feature.lemma + morfem bantu
       [ない/ん->"tidak", た->"sudah", たい->"ingin", れる/られる->pasif "di"]
  ko : kiwipiepy stem VV/VA + 다 [먹+다->먹다], EP past->"sudah",
       겠->"akan", 지 않/안->"tidak", 고 싶->"ingin"
  ru : pymorphy3 morph.parse()[0].normal_form + tag past->"sudah"
       futr->"akan"
  id : mesin Nusantara bersama ms [meN-/peN-/ber-/ter-/di-/-kan/-i/-in
       + klitik + reduplikasi penuh + daftar pengecualian]
  ms : aturan berbasis imbuhan [COCOKKAN DI BANK DULU via `ada` utk
       hindari over-stemming]: kupas -ku/-mu/-nya/-lah/-kah; awalan
       me-/mem-/men-/meng-/meny-/di-/ter-/ber- dengan peluluhan K-T-S-P;
       sufiks -kan/-i; di-/ter- = pasif [prefix_id "di"]
  tl : reduplikasi suku kata pertama [kakain->kain+"akan",
       kumakain->kain+"sedang"], infiks -um-/-in- [kumain->kain+"sudah"],
       prefiks mag-/nag-/ma-/na-/pag-/i-
  vi/zh/th/km/lo : partikel terpisah/tertempel -> prefix_id
       [zh 了->"sudah" 过->"pernah" 会/将->"akan" 不/没->"tidak";
        vi đã->"sudah" đang->"sedang" sẽ->"akan" không->"tidak";
        th ได้/แล้ว->"sudah" กำลัง->"sedang" จะ->"akan" ไม่->"tidak"]

Library [fugashi/kiwipiepy/pymorphy3] di-try-import; tanpa library modul
tetap jalan lewat aturan murni [fallback wajib hidup]. Bahasa tanpa aturan
[en/tet/my/...] -> lemma=surface + prefix/suffix kosong, sehingga titik
integrasi OOV melewatinya [nol regresi by construction]. id & ms berbagi
mesin Nusantara [meN-/peN-/ber-/ter-/di-/-kan/-i/-in/-an + klitik +
reduplikasi + daftar pengecualian]; th/vi punya aturan afiks sendiri.

Uji asap: python mesin/lemmatizer.py   [15 kasus + 5 kasus regresi]
"""
import re

# ---------------------------------------------------------------- kosakata
ASPEK = {"akan": 1, "pernah": 1, "sudah": 1, "ingin": 2, "sedang": 2}
NEGASI = {"tidak": 3, "belum": 3}
PEREKAT_DEPAN = {"di", "ter"}                  # menempel di depan arti
PEREKAT_AKHIR = {"kan", "i", "an", "ku", "mu", "nya",
                 "lah", "kah", "pun", "in"}    # menempel di akhir arti
_URUT = dict(ASPEK, **NEGASI)
_URUT.update({"di": 4, "ter": 4})


def _hasil(surface, lemma, pos="lain", pre="", suf=""):
    return {"surface": surface, "lemma": lemma, "pos": pos,
            "prefix_id": pre, "suffix_id": suf}


def _urut_prefix(kata):
    """Urutkan kata bantu: aspek -> negasi -> perekat pasif."""
    return sorted(kata, key=lambda w: (_URUT.get(w, 9),))


def gabung_arti(d, arti):
    """Rakit akhir: prefix_id + arti + suffix_id. Perekat menempel tanpa
    spasi ['di'+'pukul'->'dipukul', 'buku'+'nya'->'bukunya']; kata bantu
    berdiri sendiri ['sudah tidak makan', 'kain sedang']."""
    arti = (arti or "").strip()
    if not arti:
        return " ".join((d.get("prefix_id") or "").split() +
                        (d.get("suffix_id") or "").split())
    pre = (d.get("prefix_id") or "").split()
    suf = (d.get("suffix_id") or "").split()
    depan = [w for w in pre if w not in PEREKAT_DEPAN]
    rekat = [w for w in pre if w in PEREKAT_DEPAN]
    kata = arti.split()
    for w in reversed(rekat):                   # 'di' menempel di kata pertama
        kata[0] = w + kata[0]
    akhir = []
    for w in suf:
        if w in PEREKAT_AKHIR:
            kata[-1] = kata[-1] + w
        else:
            akhir.append(w)
    return " ".join(depan + kata + akhir)


def _pilih(kandidat, ada):
    """Anti over-stemming: COCOKKAN DI BANK DULU. `ada` = callable(kata)->bool.
    Dengan validator: kandidat pertama yang ADA di bank; tak satu pun cocok
    -> '' [jangan menebak — pemanggil jatuh ke bentuk utuh]. Tanpa validator
    -> heuristik akar terpanjang [peluluhan K-T-S-P lebih dulu]."""
    unik = []
    for c in kandidat:
        if c and c not in unik:
            unik.append(c)
    if not unik:
        return ""
    if ada:
        for c in unik:
            if ada(c):
                return c
        return ""
    return sorted(unik, key=lambda c: -len(c))[0]


# ------------------------------------------------------------------ JEPANG
# morfem bantu [disortir terpanjang dulu]; dipakai jalur fugashi & aturan
_BANTU_JA = [
    ("ませんでした", "tidak"), ("ました", "sudah"), ("ません", "tidak"),
    ("なかっ", "tidak"), ("なけれ", "tidak"), ("ない", "tidak"),
    ("ぬ", "tidak"), ("ん", "tidak"),
    ("たかっ", "ingin"), ("たい", "ingin"),
    ("られる", "di"), ("られ", "di"), ("れる", "di"),
    ("た", "sudah"),
]
_E_ROW = "えけげせてでねへべぺめれ"          # akhir batang ichidan -> +る
_I_ROW_U = {"き": "く", "ぎ": "ぐ", "し": "す", "ち": "つ", "に": "ぬ",
            "び": "ぶ", "み": "む", "り": "る", "ひ": "ふ", "い": "う",
            "ぴ": "ぷ"}
_A_ROW_U = {"か": "く", "が": "ぐ", "さ": "す", "た": "つ", "な": "ぬ",
            "ば": "ぶ", "ま": "む", "ら": "る", "わ": "う", "は": "ふ",
            "ぱ": "ぷ"}


def _ja_rule_lemma(stem, ada):
    """Bentuk dasar dari batang: e-row -> +る; i-row -> u-row [書い -> 書く
    atau 書ぐ]; a-row -> u-row [書か -> 書く]; っ -> +う/つ/る [かえった ->
    かえる]. Semua kandidat divalidasi di bank lewat _pilih."""
    if not stem:
        return ""
    kandidat = []
    if stem[-1] in _E_ROW or stem in ("見", "為", "来"):
        kandidat.append(stem + "る")
    if stem[-1] in _I_ROW_U:
        kandidat.append(stem[:-1] + _I_ROW_U[stem[-1]])
        if stem[-1] == "い":                       # 書い/泣い -> 書く/泣ぐ
            kandidat += [stem[:-1] + "く", stem[:-1] + "ぐ"]
    if stem[-1] in _A_ROW_U:                     # 書か [negasi] -> 書く
        kandidat.append(stem[:-1] + _A_ROW_U[stem[-1]])
    if stem.endswith("っ"):                     # かえっ -> かえる
        kandidat += [stem[:-1] + "る", stem[:-1] + "つ", stem[:-1] + "う"]
    kandidat += [stem + "る", stem]
    return _pilih(kandidat, ada)


_TAGGER_JA = {}


def _ja(token, ada):
    lemma, pos = None, "kata kerja"
    try:
        from fugashi import Tagger
        if "t" not in _TAGGER_JA:
            _TAGGER_JA["t"] = Tagger()
        for w in _TAGGER_JA["t"](token):
            f = w.feature
            p1 = getattr(f, "pos1", "") or ""
            if p1 in ("助動詞", "助詞", "記号", "補助記号", "空白"):
                continue
            lemma = getattr(f, "lemma", None) or w.surface
            pos = {"動詞": "kata kerja", "形容詞": "kata sifat",
                   "名詞": "kata benda", "代名詞": "kata ganti",
                   "副詞": "kata keterangan"}.get(p1, "lain")
            break
    except Exception:
        lemma = None
    sisa, bantu = token, []
    while sisa:
        for surf, hlp in _BANTU_JA:
            if sisa.endswith(surf) and len(sisa) > len(surf):
                bantu.append(hlp)
                sisa = sisa[:-len(surf)]
                break
        else:
            break
    bantu = [b for b in bantu if b]
    bantu.reverse()                            # dibaca dari arah kata dasar
    aturan = _ja_rule_lemma(sisa, ada)
    if ada and lemma and not ada(lemma) and aturan:
        lemma = aturan                         # bank menang atas lemma kamus
    if not lemma:
        lemma = aturan
    return _hasil(token, lemma or token, pos,
                  " ".join(_urut_prefix(bantu)), "")


# ------------------------------------------------------------------- KOREA
_BANTU_KO = {"않": "tidak", "못": "tidak", "안": "tidak",
             "싶": "ingin", "았": "sudah", "었": "sudah", "했": "sudah",
             "겠": "akan"}
_AKHIR_KO = ["습니다", "ㅂ니다", "ㄴ답니다", "는데요", "어요", "아요",
             "였다", "았다", "었다", "였다", "ㄴ다", "는다", "한다", "다",
             "요", "네", "군", "지", "고", "는", "은", "이", "가", "를",
             "을", "에", "의", "로", "과", "와", "도", "만", "부터", "까지"]


_KIWI = {}


def _ko_kiwi(w, ada):
    from kiwipiepy import Kiwi
    if "k" not in _KIWI:
        _KIWI["k"] = Kiwi()
    stem, pos, bantu = None, "kata kerja", []
    for t in _KIWI["k"].tokenize(w):
        form, tag = t.form, (t.tag or "")
        if stem is None and (tag.startswith(("VV", "VA")) or
                             tag.startswith(("NNG", "NNP", "NNB", "XR"))):
            stem = form
            pos = ("kata kerja" if tag.startswith(("VV", "VA"))
                   else "kata benda")
        if form in _BANTU_KO:
            bantu.append(_BANTU_KO[form])
        elif tag.startswith("EP") and form in ("았", "었"):
            bantu.append("sudah")
    return stem, pos, bantu


_KUPAS_KO = [("지 않", "tidak"), ("지 못", "tidak"), ("고 싶", "ingin"),
             ("았", "sudah"), ("었", "sudah"), ("했", "sudah"),
             ("겠", "akan"), ("않", "tidak"), ("못", "tidak"),
             ("안", "tidak"), ("싶", "ingin"), ("지않", "tidak"),
             ("어요", ""), ("아요", ""), ("네요", ""), ("해요", ""),
             ("습니다", ""), ("ㅂ니다", ""), ("ㄴ다", ""), ("는다", ""),
             ("다", ""), ("요", ""), ("네", ""), ("군", ""), ("지", ""),
             ("고", ""), ("는", ""), ("은", ""), ("이", ""), ("가", ""),
             ("를", ""), ("을", ""), ("에", ""), ("의", ""), ("로", ""),
             ("과", ""), ("와", ""), ("도", ""), ("만", "")]


def _ko(token, ada):
    stem, pos, bantu = None, "kata kerja", []
    try:
        stem, pos, bantu = _ko_kiwi(token, ada)
    except Exception:
        stem = None
    if not stem:                               # aturan murni [fallback]
        sisa = token
        while sisa:
            for surf, hlp in _KUPAS_KO:
                # [2026-12-20] sisakan >=1 huruf [dulu >=2: '먹는다' tak bisa
                # kupas '는다'/'는' -> lemma basi '먹는da' tak pernah kena
                # bank '먹다'/'먹' -> OOV ko bocor mentah ke output]
                if sisa.endswith(surf) and len(sisa) > len(surf):
                    if hlp:
                        bantu.append(hlp)
                    sisa = sisa[:-len(surf)]
                    break
            else:
                break
        stem = sisa
    if not stem:
        stem = token
    if pos == "kata kerja" and not stem.endswith("다"):
        # bentuk dasar ko = stem+다; validasi di BANK dulu [anti over-stemming]:
        # '집은' jangan jadi '집da' bila bank cuma punya '집'
        kand = stem + "다"
        lemma = kand if (not ada or ada(kand) or not ada(stem)) else stem
    else:
        lemma = stem
    return _hasil(token, lemma or token, pos,
                  " ".join(_urut_prefix(bantu)), "")


# ------------------------------------------------------------------ RUSIA
_PERF = ("про", "по", "вы", "на", "за", "при", "у", "от", "до", "пере",
         "рас", "раз", "с", "в", "вс", "под", "над", "обо", "об", "о")


def _ru_tag(pos_tag):
    p = str(pos_tag)
    if p.startswith(("VERB", "INFN", "GRND", "PRTF", "PRTS")):
        return "kata kerja"
    if p.startswith(("ADJF", "ADJS", "COMP")):
        return "kata sifat"
    if p.startswith("NOUN"):
        return "kata benda"
    if p.startswith("NPRO"):
        return "kata ganti"
    if p.startswith("ADVB"):
        return "kata keterangan"
    return "lain"


def _ru_rule(w, ada):
    """Aturan murni [fallback tanpa pymorphy3]: lampau -л/-ла/-ло/-ли ->
    infinitif -ть; 1sg -ю / -у setelah akar ber-a/я -> infinitif -ть
    [berprefiks sempurna -> "akan"]; sisanya nomina: akhiran kasus
    -у/-и/-е/-ой/-ам/... -> -а/-я/-ь/-й."""
    bantu = []
    bentuk = w
    if bentuk.endswith(("ла", "ло", "ли")) and len(bentuk) > 4:
        bentuk = bentuk[:-1]
    if bentuk.endswith("л") and len(bentuk) >= 3:          # lampau -> -ть
        bantu.append("sudah")
        return [bentuk[:-1] + "ть", bentuk], bantu, "kata kerja"
    for akhir in ("ешь", "ет", "ют", "ут", "ят", "ат"):   # kini -> infinitif
        if bentuk.endswith(akhir) and len(bentuk) >= len(akhir) + 2:
            return [bentuk[:-len(akhir)] + "ть", bentuk[:-len(akhir)] + "ти",
                    bentuk], [], "kata kerja"
    verbal = bentuk.endswith("ю") or (bentuk.endswith("у") and
                                      ("а" in bentuk[:-1] or
                                       "я" in bentuk[:-1]))
    if verbal and len(bentuk) > 3:                         # 1sg kini/datang
        if bentuk.startswith(_PERF):
            bantu.append("akan")
        return [bentuk[:-1] + "ть", bentuk], bantu, "kata kerja"
    return ([bentuk[:-1] + "а", bentuk[:-1] + "я", bentuk[:-2] + "а",
             bentuk[:-2] + "я", bentuk[:-1] + "ь", bentuk[:-1] + "й",
             bentuk], bantu, "kata benda")


_MORPH_RU = {}


def _ru(token, ada):
    lemma, pos, bantu = None, None, []
    try:
        import pymorphy3
        if "m" not in _MORPH_RU:
            _MORPH_RU["m"] = pymorphy3.MorphAnalyzer()
        p = _MORPH_RU["m"].parse(token)[0]
        lemma = p.normal_form
        pos = _ru_tag(p.tag)
        ten = getattr(p.tag, "tense", None)
        if ten == "past":
            bantu.append("sudah")
        elif ten == "futr":
            bantu.append("akan")
    except Exception:
        lemma = None
    if not lemma:
        kandidat, bantu, pos = _ru_rule(token, ada)
        lemma = _pilih(kandidat, ada)
    return _hasil(token, lemma or token, pos or "lain",
                  " ".join(_urut_prefix(bantu)), "")


# ------------------------------- NUSANTARA [indonesia + melayu, satu mesin]
PENGECUALIAN_NUSANTARA = {
    # tampak berimbuhan tapi akar utuh — jangan dikupas [anti over-stemming]
    "menteri", "melati", "menara", "mentari", "mercusuar", "memang",
    "berita", "berlian", "belanja", "belantara", "betina", "betis",
    "sepatu", "semata", "sekolah", "selamat", "segala", "sempat",
    "mentega", "mentimun", "mentah", "materi", "tangga", "ramai",
    "taman", "ikan", "dokter", "tertawa", "terjun", "ternak",
    "terong", "terung",
}
_KLITIK_NS = ("nya", "lah", "kah", "pun", "ku", "mu")
_SUF_NS = (("kan", 3), ("an", 4), ("in", 4), ("i", 4))
_PREF_NS = (("memper", ""), ("diper", "di"), ("meny", ""), ("menc", ""),
            ("menj", ""), ("meng", ""), ("mem", ""), ("men", ""),
            ("peng", ""), ("pem", ""), ("peny", ""), ("penc", ""),
            ("penj", ""), ("pen", ""), ("per", ""), ("ber", ""), ("bel", ""),
            ("be", ""), ("ter", "di"), ("di", "di"), ("me", ""), ("pe", ""),
            ("ke", ""), ("se", ""))
# simbol nasal yang HILANG saat meN-/peN- menempel [memukul<pukul,
# menulis<tulis, menyapu<sapu, mencari<cari, mengirim<kirim]
_RESTORASI_NS = {"mem": "p", "men": "t", "meny": "s", "menc": "c",
                 "menj": "j", "meng": "k", "pem": "p", "pen": "t",
                 "peny": "s", "penc": "c", "penj": "j", "peng": "k"}
_VERBAL_NS = {"memper", "diper", "meny", "menc", "menj", "meng", "mem",
              "men", "ber", "bel", "be", "ter", "di", "me"}


def _nusantara(token, ada):
    """Kupas imbuhan id/ms: meN-/peN-/ber-/ter-/di-/per-/ke- + -kan/-i/
    -in/-an + klitik [-nya/-lah/-kah/-pun/-ku/-mu] + reduplikasi penuh
    [buku-buku -> buku]. Urutan kerja: klitik -> akhiran -> awalan.
    Anti over-stemming: kandidat akar divalidasi di bank via _pilih, dan
    bentuk yang kurang dikupas ikut dicantumkan sehingga kata dasar utuh
    tetap menang ['taman' -> 'taman', bukan 'tam']."""
    if token in PENGECUALIAN_NUSANTARA:
        return _hasil(token, token, "lain", "", "")
    if token.count("-") == 1:                    # reduplikasi penuh
        a, b = token.split("-")
        if a and a == b and len(a) >= 2:
            d = _nusantara(a, ada)
            return _hasil(token, d["lemma"], d["pos"],
                          d["prefix_id"], d["suffix_id"])
    sisa, suf = token, []
    for k in _KLITIK_NS:
        if sisa.endswith(k) and len(sisa) - len(k) >= 3:
            suf.insert(0, k)
            sisa = sisa[:-len(k)]
            break
    sisa1 = sisa
    for k, min_s in _SUF_NS:                     # -kan/-an/-in/-i
        if sisa.endswith(k) and len(sisa) - len(k) >= min_s:
            suf.append(k)
            sisa = sisa[:-len(k)]
            break
    sisa2 = sisa
    kand, pid, verbal, terisi = [], "", False, False
    for dasar in (sisa2, sisa1):                 # dgn / di luar akhiran
        for pref, p in _PREF_NS:
            if dasar.startswith(pref) and len(dasar) - len(pref) >= 3:
                s = dasar[len(pref):]
                if pref in _RESTORASI_NS:
                    kand.append(_RESTORASI_NS[pref] + s)  # simbol nasal
                kand.append(s)
                if not terisi:
                    terisi, pid, verbal = True, p, pref in _VERBAL_NS
    kand += [sisa2, sisa1, token]                # kandidat kurang dikupas
    lemma = _pilih(kand, ada) or token
    if not verbal:
        verbal = any(k in ("kan", "i", "in") for k in suf)
    pos = "kata kerja" if verbal else ("kata benda" if (pid or suf) else "lain")
    return _hasil(token, lemma, pos, pid, " ".join(suf))


def _id(token, ada):
    return _nusantara(token, ada)


def _ms(token, ada):
    return _nusantara(token, ada)

# ---------------------------------------------------------------- TAGALOG
def _tl(token, ada):
    sisa = token
    pid = ""
    for pref in ("pinaka", "makipag", "ipinag", "mag", "nag", "pag",
                 "ma", "na", "i"):
        if sisa.startswith(pref) and len(sisa) - len(pref) >= 3:
            sisa = sisa[len(pref):]
            break
    um = inf = False
    m = re.match(r"^(.?)(um|in)(.+)$", sisa)
    if m and (m.group(1) or m.group(2) == "um"):
        inf = m.group(2) == "in"
        um = m.group(2) == "um"
        sisa = m.group(1) + m.group(3)
    dup = len(sisa) >= 5 and sisa[:2] == sisa[2:4]
    if dup:
        sisa = sisa[2:]
    if inf or (um and not dup):
        suf = "sudah"
    elif um and dup:
        suf = "sedang"
    elif dup:
        suf = "akan"
    else:
        suf = ""
    lemma = _pilih([sisa], ada) or token
    return _hasil(token, lemma, "kata kerja", pid, suf)


# ------------------------------------------------ vi/zh/th/km/lo partikel
PARTIKEL = {
    "zh": {"了": "sudah", "過": "pernah", "过": "pernah", "会": "akan",
           "會": "akan", "将": "akan", "將": "akan", "不": "tidak",
           "没": "tidak", "沒": "tidak"},
}


def _partikel(token, lang):
    tbl = PARTIKEL.get(lang, {})
    if lang == "zh" and len(token) == 2 and token[0] == token[1]:
        return _hasil(token, token[0], "kata kerja", "", "berulang")
    bantu, sisa = [], token
    for surf, hlp in sorted(tbl.items(), key=lambda kv: -len(kv[0])):
        while sisa.endswith(surf) and len(sisa) > len(surf):
            bantu.append(hlp)
            sisa = sisa[:-len(surf)]
    if sisa == token and token in tbl:           # token = partikel murni
        return _hasil(token, "", "partikel", tbl[token], "")
    pos = "kata kerja" if bantu else "lain"
    return _hasil(token, sisa or token, pos,
                  " ".join(_urut_prefix(bantu)), "")


# ------------------------------- thai: awalan nomina + ฯลฯ + reduplikasi
_AFIKS_TH = ("ความ", "การ", "อย่าง", "ผู้", "นัก", "เจ้า", "ประ", "แม่", "คน")


def _th(token, ada):
    """Kupas thai: reduplikasi [Xๆ -> X], partikel aspek di belakang
    [แล้ว/ได้] dan di depan [ไม่/กำลัง/จะ], lalu awalan derivasi
    [ความ-/การ-/ผู้-/นัก-/อย่าง- ...] -> akar [ความสุข -> สุข]."""
    sisa, bantu = token, []
    if sisa.endswith("ๆ"):
        sisa = sisa[:-1]
    tbl = PARTIKEL["th"]
    for surf, hlp in sorted(tbl.items(), key=lambda kv: -len(kv[0])):
        while sisa.endswith(surf) and len(sisa) > len(surf):
            if hlp:
                bantu.append(hlp)
            sisa = sisa[:-len(surf)]
    for surf, hlp in sorted(tbl.items(), key=lambda kv: -len(kv[0])):
        if sisa.startswith(surf) and len(sisa) > len(surf):
            if hlp:
                bantu.append(hlp)
            sisa = sisa[len(surf):]
            break
    for p in _AFIKS_TH:
        if sisa.startswith(p) and len(sisa) - len(p) >= 2:
            sisa = sisa[len(p):]
            break
    lemma = _pilih([sisa], ada) or sisa or token
    pos = "kata kerja" if bantu else "lain"
    return _hasil(token, lemma, pos, " ".join(_urut_prefix(bantu)), "")


# ------------------------------- vietnam: dấu + awalan/akhiran + reduplikasi
_PREF_VI = ("siêu", "phi", "vô", "bất", "tự", "bị", "đồng", "đa",
            "thuộc", "nửa")
_SUF_VI = ("hóa", "viên", "gia", "tử", "cơ", "học", "nhân", "trưởng",
           "viện", "thế", "giả")
_PARTIKEL_VI = (("đã", "sudah"), ("đang", "sedang"), ("sẽ", "akan"),
                ("không", "tidak"), ("chưa", "belum"), ("sắp", "akan"),
                ("vừa", "sudah"), ("bị", "di"), ("được", "di"))
_UNI = None


def _tanpa_dau(s):
    """Bandingkan tanpa dấu [tanda diakritik]: đã ~ da, không ~ khong."""
    global _UNI
    if _UNI is None:
        import unicodedata
        _UNI = unicodedata
    s = _UNI.normalize("NFD", (s or "").lower())
    s = "".join(c for c in s if _UNI.category(c) != "Mn")
    return s.replace("đ", "d")


def _vi(token, ada):
    """Kupas vietnam: partikel di depan kata [đã/đang/sẽ/không, cocok
    tanpa dấu], reduplikasi [nhà nhà -> nhà], awalan [siêu-/vô-/bất- ...]
    dan akhiran [-hóa/-viên/-gia ...] -> akar."""
    bagian = token.split()
    bantu = []
    while len(bagian) > 1:
        cocok = ""
        for surf, hlp in _PARTIKEL_VI:
            if _tanpa_dau(bagian[0]) == _tanpa_dau(surf):
                cocok = hlp
                break
        if not cocok:
            break
        bantu.append(cocok)
        bagian = bagian[1:]
    sisa, ulang = " ".join(bagian) or token, ""
    if len(bagian) == 2 and bagian[0] == bagian[1]:
        sisa = bagian[0]
        ulang = "berulang"
    for p in _PREF_VI:
        if sisa.startswith(p) and len(sisa) - len(p) >= 2:
            if p == "bị":
                bantu.append("di")
            sisa = sisa[len(p):].strip()
            break
    for s in _SUF_VI:
        if sisa.endswith(s) and len(sisa) - len(s) >= 2:
            sisa = sisa[:-len(s)].strip()
            break
    lemma = _pilih([sisa], ada) or sisa or token
    pos = "kata kerja" if bantu else "lain"
    return _hasil(token, lemma, pos, " ".join(_urut_prefix(bantu)), ulang)



def lemmatize_token(token, lang, ada=None):
    """Lemmatisasi satu token. `ada` = callable(kata)->bool pengecek bank
    [anti over-stemming: kandidat akar harus COCOK di bank dulu]; None =
    heuristik. Bahasa tanpa aturan -> lemma=surface, prefix/suffix kosong."""
    token = (token or "").strip()
    if not token:
        return _hasil(token, "", "lain", "", "")
    lang = (lang or "").lower()
    if lang == "ja":
        return _ja(token, ada)
    if lang == "ko":
        return _ko(token, ada)
    if lang == "ru":
        return _ru(token, ada)
    if lang in ("id", "ms"):
        return _nusantara(token, ada)
    if lang == "tl":
        return _tl(token, ada)
    if lang == "th":
        return _th(token, ada)
    if lang == "vi":
        return _vi(token, ada)
    if lang in PARTIKEL:
        return _partikel(token, lang)
    return _hasil(token, token, "lain", "", "")   # tanpa aturan -> identik


# ------------------------------------------------------------ uji asap
def _smoke():
    mini = {
        "id": {"pukul", "buku", "tulis", "baca", "sapu", "ajar", "kerja"},
        "ja": {"食べる"},
        "ko": {"먹다"},
        "ru": {"книга", "читать", "прочитать"},
    }
    kasus = [
        # (token, lang, harap{lemma,prefix_id,suffix_id})
        ("memukul", "ms", {"lemma": "pukul", "prefix_id": ""}),
        ("dipukul", "ms", {"lemma": "pukul", "prefix_id": "di"}),
        ("bukunya", "ms", {"lemma": "buku", "suffix_id": "nya"}),
        ("membaca", "id", {"lemma": "baca", "prefix_id": ""}),
        ("menulis", "id", {"lemma": "tulis", "prefix_id": ""}),
        ("pemukul", "id", {"lemma": "pukul"}),
        ("buku-buku", "id", {"lemma": "buku"}),
        ("belajar", "id", {"lemma": "ajar"}),
        ("kumakain", "tl", {"lemma": "kain", "suffix_id": "sedang"}),
        ("kakain", "tl", {"lemma": "kain", "suffix_id": "akan"}),
        ("kumain", "tl", {"lemma": "kain", "suffix_id": "sudah"}),
        ("食べなかった", "ja", {"lemma": "食べる", "prefix_id": "sudah tidak"}),
        ("食べた", "ja", {"lemma": "食べる", "prefix_id": "sudah"}),
        ("食べたい", "ja", {"lemma": "食べる", "prefix_id": "ingin"}),
        ("먹지 않았다", "ko", {"lemma": "먹다", "prefix_id": "sudah tidak"}),
        ("먹었다", "ko", {"lemma": "먹다", "prefix_id": "sudah"}),
        ("먹고 싶다", "ko", {"lemma": "먹다", "prefix_id": "ingin"}),
        ("книгу", "ru", {"lemma": "книга", "prefix_id": ""}),
        ("читал", "ru", {"lemma": "читать", "prefix_id": "sudah"}),
        ("прочитаю", "ru", {"lemma": "прочитать", "prefix_id": "akan"}),
    ]
    regresi = [                       # bahasa tanpa aturan: WAJIB identik
        ("swimming", "en"), ("makan", "tet"), ("စား", "my"),
    ]
    ok = gagal = 0
    for tok, lg, harap in kasus:
        d = lemmatize_token(tok, lg, lambda c, _lg=lg: c in mini.get(_lg, ()))
        salah = [k for k, v in harap.items() if d.get(k) != v]
        if salah:
            gagal += 1
            print("FAIL %-10s %-3s %s -> %s [harap %s]" % (
                tok, lg, salah, d, {k: harap[k] for k in salah}))
        else:
            ok += 1
            print("OK   %-10s %-3s lemma=%s pos=%s pre='%s' suf='%s'" % (
                tok, lg, d["lemma"], d["pos"], d["prefix_id"], d["suffix_id"]))
    ok_r = gagal_r = 0
    for tok, lg in regresi:
        d = lemmatize_token(tok, lg)
        if (d["lemma"] == tok and not d["prefix_id"] and not d["suffix_id"]):
            ok_r += 1
            print("OK   %-10s %-3s identik [regresi]" % (tok, lg))
        else:
            gagal_r += 1
            print("FAIL %-10s %-3s regresi BERUBAH -> %s" % (tok, lg, d))
    print("SMOKE: %d/%d kasus \u00b7 REGRESI: %d/%d identik" % (
        ok, len(kasus), ok_r, len(regresi)))
    return 0 if not gagal and not gagal_r else 1


if __name__ == "__main__":
    import sys
    sys.exit(_smoke())
