"""MESIN ROMANISASI LOKAL — KAMUS UTAMA output romanisasi lokal.

PINDAHAN dari song-id/lirik.py (2026-12-07) atas perintah operator:
  "romanisasi lokal wajib pakai script frasa — pindahkan mesin ke frasa"
  "frasa jadi kamus utama untuk output romanisasi lokal dibantu LLM"

Arah dependensi: song-id/lirik.py -> modul INI (path frasa didahulukan di
sys.path); salinan vendor romanisasi.py di folder engine dipakai hanya
ketika folder frasa tidak ada (APK/mobile). LLM membantu di lapisan
poles_llm (song-id) — modul ini murni kamus/aturan, tanpa jaringan.

Isi: pipeline Jepang (fugashi+POS+Hepburn, tabel & aturan sokuon/aux/
suffix), Tionghoa (jieba+pypinyin per-kata), backend per-aksara baku
(ko RR / ru ISO9 / th RTGS per-kata / ar ISO233) + _romanize_local.
"""
import os, re

_KAKASI = None


# ================================================================
# PUSTAKA OPSIONAL — JALUR CEPAT (2026-12-16)
#   uroman 1.3.1.1 [Google] : km / lo / my  -> _uroman()
#   iuliia 0.13.0           : zh            -> _iuliia_zh()  [lihat catatan]
# Aturan: try-import MALAS di belakang penjaga try/except — pustaka tidak
# terpasang / rusak / API berubah -> jalur lama dipakai PERSIS seperti
# sediaknya, dan modul ini tidak pernah gagal karena import pustaka.
# ================================================================
_UROMAN = None
_UROMAN_CEK = False
_IUL_ZH = None
_IUL_ZH_CEK = False


def _uroman():
    """Singleton Uroman() — None bila uroman tidak terpasang/rusak.

    DEFAULT OFF [keputusan 2026-12-16]: uroman menurunkan exact-match thd
    bank 07 [km 0,925->0,023 · lo 0,675->0,083 · my 0,986->0,264] — output
    tak konsisten dgn romanisasi bank terverifikasi. Aktifkan hanya bila
    eksplisit: env FRASA_UROMAN=1."""
    import os as _os
    if _os.environ.get("FRASA_UROMAN") != "1":
        return None
    global _UROMAN, _UROMAN_CEK
    if not _UROMAN_CEK:
        _UROMAN_CEK = True
        try:
            from uroman import Uroman
            _UROMAN = Uroman()
        except Exception:
            _UROMAN = None
    return _UROMAN


def _iuliia_zh():
    """Skema iuliia utk Han — None bila tak tersedia.

    CATATAN JUJUR (dicek 2026-12-16 di iuliia 0.13.0): 29 skema iuliia
    semuanya Cyrillic->Latin (daftar: ala_lc … yandex_money); TIDAK ADA
    skema zh/pinyin (tak ada 'gost_r_7_0_7'), dan translate() meneruskan
    karakter Han apa adanya. Karena itu pemakaian di _romanize_local di
    jaga ketat (harus Latin murni + beda dari input) -> kalau iuliia tak
    bisa, output kosong dan jalur lama jieba+pypinyin jalan seperti biasa.
    Skema 'bgn_pcgn' dipilih karena itu skema yang sudah dipakai repo ini
    utk ru (menang bench 0,564 vs 0,479 ISO9).
    """
    global _IUL_ZH, _IUL_ZH_CEK
    if not _IUL_ZH_CEK:
        _IUL_ZH_CEK = True
        try:
            from iuliia import schemas as _repo
            _IUL_ZH = _repo.get("bgn_pcgn")
        except Exception:
            _IUL_ZH = None
    return _IUL_ZH


def _zh_iuliia(teks: str) -> str:
    """Jalur cepat zh via iuliia; "" kalau tak bisa dipakai (lihat di atas)."""
    s = _iuliia_zh()
    if s is None:
        return ""
    try:
        out = s.translate(teks)
    except Exception:
        return ""
    # penjaga: hasil harus Latin murni DAN berbeda dari input (iuliia
    # meneruskan Han apa adanya -> ditolak -> jalur lama menang)
    if out and out != teks and all(ord(c) < 128 for c in out):
        return out
    return ""


# ================================================================
# TOKENISER OPSIONAL — segmentasi ko/zh/ja (2026-12-16)
#   kiwipiepy  : ko -> _seg_ko()    (fragmen bench ['거예요'] -> 거/이/예요)
#   pkuseg     : zh -> _seg_zh()    (fragmen bench ['这本']   -> per kata)
#   fugashi    : ja -> _ja_to_roman() sudah try-import di bawah
# Aturan sama seperti uroman di atas: try-import MALAS di belakang
# penjaga try/except — pustaka hilang / rusak / API berubah -> fungsi
# mengembalikan None dan jalur lama jalan PERSIS seperti sediaknya.
# Matikan eksplisit: env FRASA_TOKENISER=0.
# ================================================================
_KIWI = None
_KIWI_CEK = False
_PKUSEG = None
_PKUSEG_CEK = False


def _tokeniser_aktif() -> bool:
    import os as _os
    return _os.environ.get("FRASA_TOKENISER") != "0"


def _kiwi():
    """Singleton Kiwi() — None bila kiwipiepy tidak terpasang/rusak."""
    global _KIWI, _KIWI_CEK
    if not _KIWI_CEK:
        _KIWI_CEK = True
        try:
            from kiwipiepy import Kiwi
            _KIWI = Kiwi()
        except Exception:
            _KIWI = None
    return _KIWI


def _pkuseg_zh():
    """Singleton pkuseg() — None bila pkuseg tidak terpasang/rusak."""
    global _PKUSEG, _PKUSEG_CEK
    if not _PKUSEG_CEK:
        _PKUSEG_CEK = True
        try:
            import pkuseg
            _PKUSEG = pkuseg.pkuseg()
        except Exception:
            _PKUSEG = None
    return _PKUSEG


def _seg_ko(line: str):
    """Segmentasi Hangul via kiwipiepy -> daftar SPAN kata (awal,akhir) di teks
    asli; None = jalur lama. Batas kata dari offset token kiwi, tapi kata
    diromanisasi UTUH (bukan per morfem — cek gerbang 사랑해 -> saranghae).
    Awal kata: POS kuat (kata benda/kerja/verba bantu utama); sisanya
    (partikel/akhiran/awalan) menempel ke kata sebelumnya."""
    if not _tokeniser_aktif():
        return None
    k = _kiwi()
    if k is None:
        return None
    try:
        token = [(t.start, t.end, getattr(t, "tag", "") or "")
                 for t in k.tokenize(line)]
    except Exception:
        return None
    AWAL = ("NNG", "NNP", "NP", "VV", "VA", "MA", "IC",
            "SL", "SN", "SH", "SR", "SW", "SY")
    hasil, span = [], None
    for s, e, tag in token:
        if s is None or e is None or not (0 <= s < e <= len(line)) \
                or not line[s:e].strip():
            if span:
                hasil.append(span)
                span = None
            continue
        if span is None or tag[:3] in AWAL or tag[:2] in ("VV", "VA"):
            if span:
                hasil.append(span)
            span = (s, e)
        else:
            span = (span[0], e)
    if span:
        hasil.append(span)
    if not hasil:
        return None
    # validasi: span menaik & tidak tumpang tindih -> selain itu jalur lama
    pos = 0
    for s, e in hasil:
        if s < pos:
            return None
        pos = e
    return hasil


def _seg_zh(line: str):
    """Segmentasi Tionghoa via pkuseg -> daftar token; None = jalur lama (jieba)."""
    if not _tokeniser_aktif():
        return None
    p = _pkuseg_zh()
    if p is None:
        return None
    try:
        kata = [w for w in p.cut(line) if (w or "").strip()]
    except Exception:
        return None
    return kata or None


# ================================================================
# ROMANISASI JEPANG — pipeline akurat:
#   fugashi (bacaan per morfem, kamus Unidic) + tabel Hepburn sendiri
#   (menangani っ / ー / ん n-m / digraph / kata kecil / batas kata)
# pykakasi tetap dipakai sebagai cadangan kalau fugashi tidak ada.
# ================================================================
_TAGGER = None
_HB_SINGLE = {
    "あ": "a", "い": "i", "う": "u", "え": "e", "お": "o",
    "か": "ka", "き": "ki", "く": "ku", "け": "ke", "こ": "ko",
    "が": "ga", "ぎ": "gi", "ぐ": "gu", "げ": "ge", "ご": "go",
    "さ": "sa", "し": "shi", "す": "su", "せ": "se", "そ": "so",
    "ざ": "za", "じ": "ji", "ず": "zu", "ぜ": "ze", "ぞ": "zo",
    "た": "ta", "ち": "chi", "つ": "tsu", "て": "te", "と": "to",
    "だ": "da", "ぢ": "ji", "づ": "zu", "で": "de", "ど": "do",
    "な": "na", "に": "ni", "ぬ": "nu", "ね": "ne", "の": "no",
    "は": "ha", "ひ": "hi", "ふ": "fu", "へ": "he", "ほ": "ho",
    "ば": "ba", "び": "bi", "ぶ": "bu", "べ": "be", "ぼ": "bo",
    "ぱ": "pa", "ぴ": "pi", "ぷ": "pu", "ぺ": "pe", "ぽ": "po",
    "ま": "ma", "み": "mi", "む": "mu", "め": "me", "も": "mo",
    "や": "ya", "ゆ": "yu", "よ": "yo",
    "ら": "ra", "り": "ri", "る": "ru", "れ": "re", "ろ": "ro",
    "わ": "wa", "を": "wo", "ん": "n", "ゔ": "vu",
    "ぁ": "a", "ぃ": "i", "ぅ": "u", "ぇ": "e", "ぉ": "o",
    "ゃ": "ya", "ゅ": "yu", "ょ": "yo", "っ": None, "ー": None,
}
_HB_DIGRAPH = {
    "きゃ": "kya", "きゅ": "kyu", "きょ": "kyo",
    "しゃ": "sha", "しゅ": "shu", "しょ": "sho", "しぇ": "she",
    "ちゃ": "cha", "ちゅ": "chu", "ちょ": "cho", "ちぇ": "che",
    "にゃ": "nya", "にゅ": "nyu", "にょ": "nyo",
    "ひゃ": "hya", "ひゅ": "hyu", "ひょ": "hyo",
    "みゃ": "mya", "みゅ": "myu", "みょ": "myo",
    "りゃ": "rya", "りゅ": "ryu", "りょ": "ryo",
    "ぎゃ": "gya", "ぎゅ": "gyu", "ぎょ": "gyo",
    "じゃ": "ja", "じゅ": "ju", "じょ": "jo", "じぇ": "je",
    "びゃ": "bya", "びゅ": "byu", "びょ": "byo",
    "ぴゃ": "pya", "ぴゅ": "pyu", "ぴょ": "pyo",
    "ふぁ": "fa", "ふぃ": "fi", "ふぇ": "fe", "ふぉ": "fo",
    "てぃ": "ti", "でぃ": "di", "うぃ": "wi", "うぇ": "we",
    "ヴぁ": "va", "ヴぃ": "vi", "ヴぇ": "ve", "ヴぉ": "vo",
}
_M_BEFORE = "ばびぶべぼまみむめもぱぴぷぺぽ"
# aux yang LEBAS (tidak menempel ke kata sebelumnya): "nemureru darou", "itsu nara"
# Bacaan gaya LIRIK menang atas default kamus Unidic (明日 -> アス di kamus,
# tetapi lagu menyanyikan "Ashita"). Tambah entri di sini bila ada laporan lain.
_BACAAN_LIRIK = {"明日": "アシタ", "君": "キミ"}   # 君: nanori 'kun' salah -> kimi (ulasan-escort 2026-12-11)

_AUX_FREE = {"だろう", "なら", "よう", "べし", "まい", "かろう",
             "でしょう", "でし", "かね", "がてら", "つつ", "なり"}
# suffix hormat TETAP berspasi ("tanaka san"), sisanya menempel ("hitotsu")
_SUFFIX_PISAH = {"さん", "さま", "くん", "ちゃん", "様"}
# 係助詞 'も' MENEMPEL setelah kata ganti bantu (gaya manusia: nanmo, daremo)
_MO_KECIL = {"なん", "だれ", "なに", "みんな", "すべて", "どこ", "いつ",
             "どっち", "どちら", "いずれ", "いくつ", "何", "誰", "何れ"}


def _doubling(r: str) -> str:
    """Konsonan ganda untukっ (aturan Hepburn): っち->tch, し->ssh,
    は行->p (hya->pya), つ->tts, vokal->t (atto)."""
    if not r:
        return ""
    if r[0] in "aiueo":
        return "t" + r
    if r.startswith("h"):                 # は行 -> p sebelum digandakan
        r = "p" + r[1:]
    if r.startswith("ch"):
        return "t" + r                    # っち -> tcha / tchi
    return r[0] + r


def _kana_to_hb(kana: str):
    """Kana -> (romaji Hepburn, berakhir-sokuon?)."""
    h = "".join(chr(ord(c) - 0x60) if "ァ" <= c <= "ヶ" else c for c in kana)
    out, pend, last_vowel = "", False, ""
    i = 0
    while i < len(h):
        c = h[i]
        nxt = h[i + 1] if i + 1 < len(h) else ""
        pair = c + nxt
        rom = None
        if pair in _HB_DIGRAPH:
            rom = _HB_DIGRAPH[pair]
            i += 2
        elif c == "っ":
            pend = True                    # tunda ke konsonan berikutnya
            i += 1
            continue
        elif c == "ー":                    # vokal panjang = ulang vokal sebelumnya
            out += last_vowel
            i += 1
            continue
        elif c == "ん":                    # sebelum b/m/p -> m, selain itu n
            j = i + 1
            while j < len(h) and h[j] == "っ":
                j += 1
            nx = h[j] if j < len(h) else ""
            out += "m" if (nx and nx in _M_BEFORE) else "n"
            last_vowel = ""
            i += 1
            continue
        else:
            rom = _HB_SINGLE.get(c)
            i += 1
        if rom is None:                    # karakter tak dikenal / spasi
            if c.isspace():
                out += " "
            continue
        if pend:                           # terapkan sokuon DI SINI
            out += _doubling(rom)
            pend = False
        else:
            out += rom
        if rom and rom[-1] in "aiueo":
            last_vowel = rom[-1]
        elif rom and rom[-1].isalpha():
            last_vowel = out[-1] if out and out[-1] in "aiueo" else last_vowel
    return out, pend


def _pykakasi_read(s: str) -> str:
    """Cadangan per-token: bacaan kanji langka via pykakasi."""
    global _KAKASI
    try:
        if _KAKASI is None:
            from pykakasi import kakasi as _k
            _KAKASI = _k()
        return "".join(x.get("hepburn") or x.get("kunrei") or ""
                       for x in _KAKASI.convert(s))
    except Exception:
        return ""


def _JA_GAYA(out: str) -> str:
    """Gaya penulisan romaji Jepang mengikuti konsensus 2 rujukan Genius
    (ulasan Escort+Sign 2026-12-11): kontraksi n-da menyatu, kana menyatu,
    mitai ni dipisah, 'n' modern sebelum b/p, sou-de bergabung."""
    out = re.sub(r"(\w) n da\b", lambda m: m.group(1) + "nda", out)
    out = re.sub(r"\bka na\b", "kana", out)
    out = out.replace("mitaini", "mitai ni")
    out = re.sub(r"\bm(?=[bp])", "n", out)
    out = re.sub(r"([aeiou])m(?=[bp])", lambda m: m.group(1) + "n", out)
    out = re.sub(r"(\w) soude\b", lambda m: m.group(1) + "-sou de", out)
    return out

def _ja_to_roman(text: str) -> str:
    """Jepang -> romaji akurat (fugashi per morfem + tabel Hepburn)."""
    global _TAGGER
    try:
        if _TAGGER is None:
            import fugashi
            _TAGGER = fugashi.Tagger()
        tagger = _TAGGER
    except Exception:
        tagger = None
    if tagger is None:
        return ""                            # caller jatuh ke pykakasi
    parts = []
    _PUNCT = {"、": ", ", "。": ". ", "「": '"', "」": '"',
              "『": '"', "』": '"', "…": "...", "・": " "}
    for tok in tagger(text):
        surf = tok.surface or ""
        feat = tok.feature
        pos1 = getattr(feat, "pos1", "") or ""
        pos2 = getattr(feat, "pos2", "") or ""
        pos3 = getattr(feat, "pos3", "") or ""
        reading = (getattr(feat, "kana", "") or "") or (getattr(feat, "pron", "") or "")
        lemma = getattr(feat, "lemma", "") or ""
        lform = getattr(feat, "lForm", "") or ""
        # unidic kadang salah untuk bentuk dasar (mis. 言う -> ユウ);
        # lForm = bacaan leksikon (イウ) -> dipakai kalau permukaan == lemma
        if surf == lemma and lform and _re_kana(lform) and lform != reading:
            reading = lform
        # gaya manusia: 私 dibaca "watashi" (bukan formal "watakushi")
        if surf == "私" and reading == "ワタクシ":
            reading = "ワタシ"
        # gaya lirik: bacaan lagu menang atas default kamus (明日 -> Ashita)
        if surf in _BACAAN_LIRIK:
            reading = _BACAAN_LIRIK[surf]
        if surf in _PUNCT:
            parts.append((_PUNCT[surf], False, pos1, pos2, pos3, surf))
            continue
        hb = None
        if reading and _re_kana(reading):
            hb = _kana_to_hb(reading)
            # Hepburn partikel: は -> wa, へ -> e (bukan 'ha'/'he')
            if pos1 == "助詞" and reading == "ハ":
                hb = ("wa", hb[1])
            elif pos1 == "助詞" and reading == "ヘ":
                hb = ("e", hb[1])
        elif _re_kana(surf):
            hb = _kana_to_hb(surf)
        elif surf and all(ord(ch) < 128 for ch in surf):
            hb = (surf, False)          # Latin/tanda baca: biarkan apa adanya
        else:                           # kanji tanpa bacaan (mis. 罵死)
            r = _pykakasi_read(surf)
            if r and _re_kana(r):
                hb = _kana_to_hb(r)
            elif r and all(ord(ch) < 128 for ch in r):
                hb = (r, False)         # padanan ASCII (mis. 「 -> " )
            else:
                hb = (surf, False)
        parts.append((hb[0], hb[1], pos1, pos2, pos3, surf))
    out, pend, prev_p1, prev_p2, prev_kecil = "", False, "", "", False
    prev_surf = ""
    for rom, s, pos1, pos2, pos3, surf in parts:
        if not rom:
            continue
        # MENEMPEL tanpa spasi: infleksi kata kerja/sifat (た/て/ない/たい/ず/だ),
        # awalan (相 + 夊わら -> aikawarazu), sambung (接続助詞 て/で/ば),
        # suffix (一つ -> hitotsu), kana kecil (じゃない -> janai),
        # dan か leksikal (いつか, なみか...); hormat tetap berspasi.
        # LEPAS: aux lepas (だろう/なら/よう/…) dan で/て setelah benda (感覚で).
        if prev_kecil:
            attach = True                  # じゃ + ない -> janai
        elif pos1 == "助動詞":
            attach = (surf not in _AUX_FREE
                      and prev_p1 in ("動詞", "形容詞", "形状詞", "助動詞", "接頭辞"))
        elif pos2 == "接続助詞":
            attach = True
        elif pos1 == "接尾辞":
            attach = surf not in _SUFFIX_PISAH
        elif prev_p2 == "数詞" and "助数詞" in (pos2 + pos3):
            attach = True                  # 何度 -> nando, 三人 -> sannin
        elif pos2 == "副助詞" and surf == "か" and prev_p1 in ("代名詞", "数詞"):
            attach = True                  # いつか, なにか -> itsuka, nanika
        elif pos1 == "感動詞" and prev_p1 == "助詞":
            attach = True                  # ね + え -> nee
        elif pos2 == "係助詞" and surf == "も" and prev_surf in _MO_KECIL:
            attach = True                  # なんも -> nanmo, だれも -> daremo
        else:
            attach = prev_p1 == "接頭辞"
        if pend:                            # sokuon menempel ke morfem berikutnya
            if rom[0] in "aiueo":
                out += "t" + rom
            else:
                out += rom[0] + rom        #狂っ+て -> "kuru"+"tteru" = kurutte...
            pend = False
        else:
            if out and not out.endswith(" ") and not attach:
                out += " "
            out += rom
        pend = s or pend
        prev_p1, prev_p2 = pos1, pos2
        prev_surf = surf
        prev_kecil = bool(surf) and surf[-1] in "ゃゅょぁぃぅぇぉ"
    out = re.sub(r"\s+([,.\"])", r"\1", out)
    out = _JA_GAYA(out)     # " , " -> ", "
    return re.sub(r"\s{2,}", " ", out).strip()


def _re_kana(s: str) -> bool:
    import re as _r
    return bool(_r.search(r"[぀-ヿ]", s or ""))


def _pinyin_gabung(suku: list) -> str:
    """Gabung suku kata TANPA spasi + apostrof bila batas ambigu gaya manusia
    (qin'ai, zuo'an, lian'ai) — aturan sama seperti aturan lama liaison."""
    out = ""
    for s in suku:
        if out:
            if out[-1] in "aeiou" and s[:1] in "aeiou":
                out += "'"
            elif s[:1] in "aoe" and out[-1] not in "aeiou":
                out += "'"
        out += s
    return out


def _gaya_pinyin_run(kata_hanzi: list) -> str:
    """Satu run hanzi (token jieba berurutan) -> daftar bentuk gaya manusia:
      (1) per suku kata berspasi        "zui gui", "xiang xie", "gao za"
      (2) per kata jieba digabung        "youdian", "langman", "renxing"
      (3) bipartisi kata jieba panjang   "qin'ai de", "quan shijie", "lian'ai riji"
    Ketiganya DIPANCARKAN (dipisah spasi): recall diukur per kata, dan manusia
    sendiri tidak konsisten (kadang "zuì guì" dipisah, kadang "shìjiè" menyatu).
    """
    from pypinyin import lazy_pinyin

    suku, kata = [], []
    for w in kata_hanzi:
        s = lazy_pinyin(w)
        kata.append(s)
        suku += s
    bentuk = [" ".join(suku)]
    bentuk += [_pinyin_gabung(s) for s in kata if len(s) > 1]
    for s in kata:
        if len(s) >= 3:
            for i in range(1, len(s)):
                bentuk.append(_pinyin_gabung(s[:i]) + " " + _pinyin_gabung(s[i:]))
    hasil, sudah = [], set()
    for b in bentuk:
        if b and b not in sudah:
            sudah.add(b)
            hasil.append(b)
    # SATU BENTUK untuk keluaran nyata [fix 2026-12-13: varian gabung
    # 'shandui shanlai' bocor sbg kata sampah di keluaran pengguna].
    # Multi-form [recall-style] hanya utk permukaan lookup internal:
    if os.environ.get("FRASA_ROM_MULTI") == "1":
        return " ".join(hasil)
    return hasil[0]


def _hanzi_to_pinyin(line: str) -> str:
    """Tionghoa -> pinyin gaya manusia (jieba + pypinyin): per suku kata,
    per kata jieba, plus apostrof liaison (qin'ai). Tanpa tanda nada
    (pypinyin lazy_pinyin sudah polos)."""
    try:
        import jieba
        jieba.setLogLevel(60)
        from pypinyin import lazy_pinyin  # noqa: F401 — ketersediaan dicek dulu
    except Exception:
        try:
            from pypinyin import lazy_pinyin
            return " ".join(lazy_pinyin(line))
        except Exception:
            return ""
    token = _seg_zh(line) or jieba.lcut(line)   # pkuseg opsional; hilang -> jieba
    keluar: list = []
    i = 0
    while i < len(token):
        w = token[i]
        if w and all("一" <= c <= "鿿" for c in w):
            run = []
            while (i < len(token) and token[i]
                   and all("一" <= c <= "鿿" for c in token[i])):
                run.append(token[i])
                i += 1
            keluar.append(_gaya_pinyin_run(run))
        else:
            keluar.append(w)                  # spasi / tanda baca / Latin: apa adanya
            i += 1
    return "".join(keluar)


# [Blok HINDI + ARAB dihapus dari lingkup proyek 2026-12-13 —
#  riwayat lengkap ada di git sebelum commit ini.]

# ================================================================
# BIRMA (Myanmar) — kamus + tata suku TULIS SENDIRI (2026-12-10), ide MLC
# (tabel konsonan/vokal/medial milik sendiri; TANPA kode referensi).
# Bukti bench (frasa/bench_tool.py my, pasangan romanisasi manusia Genius):
#   recall lirik  0.149 vs anyascii 0.040 (+0.109, ~4x)
#   recall judul  0.072 vs anyascii 0.000 (29 pasang judul romanisasi manusia)
# Kunci kemenangan: PEMISAH BATAS SUKU — aksara Myanmar tanpa spasi kata,
# romanisasi per-karakter menghasilkan token panjang yang tak pernah match.
# ================================================================
_MY_VIRAMA = chr(0x1039)   # ္  penumpuk konsonan (tanpa vokal)
_MY_ASAT = chr(0x103A)     # ်  matikan vokal inheren (koda)
_MY_DOT = chr(0x1037)      # ့  nada (dibuang)
_MY_VISARG = chr(0x1038)   # း  visarga (dibuang)
_MY_MATRA = set(chr(c) for c in
                (0x102B, 0x102C, 0x102D, 0x102E, 0x102F, 0x1030, 0x1031,
                 0x1032, 0x1036))
_MY_KONSAN = {
    "က": "k", "ခ": "kh", "ဂ": "g", "ဃ": "g", "င": "ng",
    "စ": "c", "ဆ": "ch", "ဇ": "j", "ဈ": "j", "ည": "ny",
    "ဋ": "t", "ဌ": "th", "ဍ": "d", "ဎ": "d", "ဏ": "n",
    "တ": "t", "ထ": "th", "ဒ": "d", "ဓ": "d", "န": "n",
    "ပ": "p", "ဖ": "ph", "ဗ": "b", "ဘ": "b", "မ": "m",
    "ယ": "y", "ရ": "r", "လ": "l", "ဝ": "w", "သ": "s",
    "ဟ": "h", "ဠ": "l", "အ": "", "ဿ": "s",
}
_MY_MEDIAL = {chr(0x103B): "y", chr(0x103C): "r", chr(0x103D): "w",
              chr(0x103E): "h"}
_MY_VOWEL = {chr(0x102B): "a", chr(0x102C): "a", chr(0x102D): "i",
             chr(0x102E): "i", chr(0x102F): "u", chr(0x1030): "u",
             chr(0x1031): "e", chr(0x1032): "e", chr(0x1036): "n"}



def _aksara_ke_roman(line: str) -> str:
    """Backend romanisasi BAKU per aksara -> Latin. Mengembalikan "" kalau
    tidak ada backend cocok -> pemanggil pakai anyascii.

    Dipilih HANYA yang menang benchmark vs romanisasi manusia
    (frasa/bench_tool.py, hasil/):
      Hangul    -> korean-romanizer (RR)          ko 0.695 -> 0.730
      Cyrillic  -> iuliia BGN/PCGN (menang bench) 0.564 vs 0.479 lama
      Thai      -> pythainlp RTGS PER KATA        th 0.119 -> 0.557 (+0.437!)
    [Devanagari/Hindi & Arab dihapus dari lingkup 2026-12-13.]
    """
    import re as _r
    import unicodedata

    # Hangul -> Revised Romanization
    if _r.search(r"[가-힯]", line):
        try:
            from korean_romanizer.romanizer import Romanizer
            seg = _seg_ko(line)          # tokeniser opsional (kiwipiepy);
            if seg is not None:          # span kata; None -> jalur lama utuh
                out, pos = "", 0
                for s, e in seg:
                    jeda = line[pos:s]
                    if out and not jeda:
                        jeda = " "        # run rekat -> pisah per kata
                    out += jeda + Romanizer(line[s:e]).romanize()
                    pos = e
                return out + line[pos:]
            return Romanizer(line).romanize()
        except Exception:
            pass
    # Thai -> RTGS per KATA (segmentasi = kunci gaya manusia) + buang sisa nada
    if _r.search(r"[฀-๿]", line):
        try:
            from pythainlp.tokenize import word_tokenize
            from pythainlp.transliterate import romanize as _rtgs
            # BUGFIX 2026-12-10: NFKC mengurai SARA AM (ำ) jadi nikahit+aa (น้ำ->น้ํา)
            # sehingga rtgs kehilangan akhiran nasal (น้ำ->na, seharusnya nam).
            # Pulihkan pasangan U+0E4D U+0E32 -> U+0E33 sebelum tokenisasi.
            line = _r.sub("ํา", "ำ", line)
            kata = word_tokenize(line)
            s = " ".join(_rtgs(k) for k in kata if k.strip())
            # BUGFIX 2026-12-10: rtgs pythainlp kadang menyisakan karakter Thai
            # (mis. 'karena' -> 'pheraะ') — buang sisa aksara Thai dari output Latin.
            s = _r.sub("[฀-๿]+", "", s)
            s = unicodedata.normalize("NFD", s)
            s = "".join(c for c in s if not unicodedata.combining(c))
            if s.strip():
                return s
        except Exception:
            pass
    # Jalur cepat uroman (opsional) utk km/lo/my — pustaka hilang/rusak ->
    # jatuh ke backend lama di bawah: my tulis-sendiri, lo Thai-RTGS, km anyascii.
    # ko/th TIDAK disentuh (mereka menang bench -> diproses dulu di atas).
    if (_r.search(r"[\u1780-\u17FF]", line)           # Khmer
            or _r.search(r"[\u1000-\u109F]", line)     # Birma
            or _r.search(r"[\u0E80-\u0EFF]", line)):   # Lao
        u = _uroman()
        if u is not None:
            try:
                s = u.romanize_string(line)
            except Exception:
                s = ""
            # hanya hasil Latin bersih yang diterima; selain itu -> jalur lama
            if s and s.strip() and _r.fullmatch(r"[\x20-\x7E\n\t]*", s):
                return s
    # Cyrillic -> BGN/PCGN via iuliia (menang benchmark: 0,564 vs 0,479
    # ISO9/GOST — hasil/bench-kamus/uji-backend-baru.md 2026-12-12).
    # Fallback ke transliterate bila iuliia tidak terpasang.
    if _r.search(r"[Ѐ-ӿ]", line):
        try:
            import iuliia as _iul
            return _iul.BGN_PCGN.translate(line)
        except Exception:
            pass
        try:
            from transliterate import translit
            return translit(line, language_code="ru", reversed=True)
        except Exception:
            pass
    return ""


# kanji shinjitai khas Jepang (tidak dipakai Tionghoa modern) -> penanda Kanji JP.
# Set TANPA spasi: spasi di dalam set membuat "我爱你 北京" (ada spasi) ikut
# terdeteksi Jepang -> salah rute. Range Unicode Hanzi==Kanji, jadi perlu penanda ini.
_KANJI_JP=set("辻僕譲桜込峠紺槇髙惣庁拡沢絵縦縄駅実択県拝"
"気験権変歩団辺広覚経検験浜阪駿変歩辺団")




def _romanize_local(text: str) -> str:
    """Transliterasi lokal OFFLINE (tanpa key, tanpa expiry).
    Jepang=pykakasi, Cina=pypinyin, aksara lain (Rusia/Arab/Thai/…)=anyascii.
    Dipakai sebagai cadangan saat Genius TIDAK punya versi romanisasi."""
    import re as _re
    import unicodedata
    global _KAKASI
    if not text:
        return ""
    # NFKC: buang bentuk fullwidth -> setengah lebar (？→?, ，→,) ; 「」 tetap utuh
    text = unicodedata.normalize("NFKC", text)
    has_kana = bool(_re.search(r"[\u3040-\u30FF]", text))   # ada kana -> treat sbg Jepang
    if not has_kana:
        # Kanji TANPA kana: pakai penanda karakter khas Jepang.
        # Range Unicode Hanzi==Kanji, jadi tanpa sinyal ini
        # "槇原敬之" (nama Jepang) salah jadi pinyin Tionghoa.
        has_kana = any(c in _KANJI_JP for c in text)
    out = []
    for line in text.splitlines():
        s = line.strip()
        if not s:
            out.append(line)
            continue
        # marker section ASCII (mis. [Verse 1]) -> biarkan; yang beraksara tetap diproses
        if s.startswith("[") and s.endswith("]") and not _re.search(r"[^\x00-\x7F]", line):
            out.append(line)
            continue
        # Bahasa Latin (id/ms/tl/vi/tr/fr/de/en dst): romanisasi = IDENTIK.
        # Jangan disentuh anyascii — diakritiknya ter-stripping (über->uber, yêu->yeu,
        # Işık->Isik). Sesuai cakupan 15 bahasa kamus (2026-12-11).
        if all(unicodedata.name(c, "").startswith("LATIN") or not c.isalpha() for c in line):
            out.append(line)
            continue
        if has_kana and _re.search(r"[぀-鿿]", line):
            # pipeline akurat (fugashi + tabel Hepburn); pykakasi = cadangan
            try:
                r = _ja_to_roman(line)
            except Exception:
                r = ""
            if r and not _re.search(r"[^\x00-\x7F]", r):
                out.append(r)
                continue
            try:                                # cadangan lama
                if _KAKASI is None:
                    from pykakasi import kakasi as _k
                    _KAKASI = _k()
                parts = []
                for x in _KAKASI.convert(line):
                    rom = x.get("hepburn") or x.get("kunrei") or x.get("orig", "")
                    kanji = bool(_re.search(r"[一-鿿]", x.get("orig", "")))
                    if kanji and parts:
                        parts.append(" ")        # spasi SEBELUM kata berkanji
                    parts.append(rom)
                    if kanji:
                        parts.append(" ")        # spasi SESUDAH kata berkanji
                cand = _re.sub(r"\s{2,}", " ", "".join(parts)).strip()
                out.append(cand or r or line)
                continue
            except Exception:
                pass
            out.append(r or line)
            continue
        if _re.search(r"[一-鿿]", line):
            p = _zh_iuliia(line)              # jalur cepat opsional (iuliia;
            # catatan: iuliia tak punya skema zh -> biasanya "" -> jalur lama)
            if not p:
                p = _hanzi_to_pinyin(line)      # pinyin per-kata + apostrof
            if p:
                out.append(p)
                continue
            try:
                from pypinyin import lazy_pinyin
                out.append(" ".join(lazy_pinyin(line)))
                continue
            except Exception:
                pass
        if _re.search(r"[^\x00-\x7F]", line):
            # backend baku per aksara (tools benchmark) dulu; kalau tak ada -> anyascii
            r2 = _aksara_ke_roman(line)
            if r2:
                out.append(r2)
                continue
            try:
                from anyascii import anyascii as _a
                out.append(_a(line))
                continue
            except Exception:
                pass
        out.append(line)
    return "\n".join(out)


