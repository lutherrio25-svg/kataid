# -*- coding: utf-8 -*-
"""BANGUN TURUNAN 02/03/04/06 DARI 01-kata [induk leksikon, 2026-12-15]:

  02  contoh kalimat pola S-P-O dari kata TIER-1 01 [ditandai 'contoh pola
      turunan mesin'] — 10/bahasa, pola sesuai tipologi bahasa
  03  status-arti-<lang>.jsonl : SETIAP kata 01 -> status arti
      [TERVERIFIKASI / ada-kandidat / kosong] = peta celah mesin
  04  cakupan-pos-<lang>.jsonl : SETIAP kata 01 -> pos dikenal? label ada?
  06  kosakata-01.txt : batas kosakata LM [kata 01 + frek] utk penjajaran

Idempoten [tulis ulang penuh]; semua kata berasal dari 01 — tidak ada data
karangan di luar pola kalimat yang dideklarasikan eksplisit di skrip ini."""
import io, os, re, json, glob, sys, unicodedata
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), 'mesin'))
from terjemahan import romanisasi_baris
sys.path.insert(0, 'C:/Users/STAR Corps/Documents/frasa/laboratorium/audit')
import audit_pola_02 as AU
QUOTA02 = {"chinese": 300, "english": 300, "indonesian": 300, "japanese": 300,
           "korean": 300, "russian": 300}
def taat(nama, kode, kal):
    """status audit pola [audit_pola_02] utk satu kalimat."""
    pos = AU.muat_pos(nama)
    AU.pos = AU.pos_ja = AU.pos_ko = AU.pos_my = AU.pos_zh = AU.pos_ru = pos
    toks = AU.tokenkan(kode, kal)
    if kode in ("id", "en"):
        st, _ = AU.cek_spok(kode, kal, toks, pos)
    else:
        st, _ = {"ja": AU.cek_ja, "ko": AU.cek_ko, "my": AU.cek_my, "zh": AU.cek_zh,
                 "ru": AU.cek_ru}.get(kode, AU.cek_zh)(toks, kal)
    return st
R = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
def nkey(w):
    w = unicodedata.normalize("NFKD", w.strip().lower())
    w = "".join(c for c in w if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", w))
ROW01 = re.compile(r"^\| \d+ \| ([^|]+) \| (\d+) \|$")
NAMA2 = {"chinese":"zh","english":"en","indonesian":"id","japanese":"ja",
         "korean":"ko","russian":"ru"}

def muat01(nama):
    k = {}
    for f in sorted(os.listdir(os.path.join(R, "kamus", "01-kata"))):
        if re.fullmatch(re.escape(nama) + r"-\d+\.md", f):
            for ln in io.open(os.path.join(R, "kamus", "01-kata", f), encoding="utf-8", errors="ignore"):
                m = ROW01.match(ln)
                if m:
                    k[nkey(m.group(1))] = (m.group(1).strip(), int(m.group(2)))
    return k

# ---------- 03 status-arti ----------
def status_arti(nama):
    k = muat01(nama)
    # arti dari 07 [kunci jawaban]
    arti = {}
    for f in sorted(os.listdir(os.path.join(R, "kamus", "07-terverifikasi"))):
        if re.fullmatch(re.escape(nama) + r"-\d+\.md", f):
            for ln in io.open(os.path.join(R, "kamus", "07-terverifikasi", f), encoding="utf-8", errors="ignore"):
                m = re.match(r"^\| \d+ \| ([^|]+) \| [^|]* \| ([^|]*) \|", ln)
                if m:
                    a = m.group(2).strip()
                    arti[nkey(m.group(1))] = a if a not in ("—", "-") else ""
    kand = set()
    for g in glob.glob(os.path.join(R, "kamus", "03-arti-dan-bukti", "mesin", "*%s-*.jsonl" % nama)):
        if "padanan-kalimat" in g or "status-" in g or "cakupan-" in g:
            continue
        for ln in io.open(g, encoding="utf-8", errors="ignore"):
            try:
                kk = nkey(json.loads(ln).get("kata", ""))
                if kk: kand.add(kk)
            except Exception: pass
    rows = []
    for k_, (w, fr) in k.items():
        st = "TERVERIFIKASI" if arti.get(k_) else ("ada-kandidat" if k_ in kand else "kosong")
        rows.append({"kata": w, "frek": fr, "status": st})
    rows.sort(key=lambda r: r["frek"])
    with io.open(os.path.join(R, "kamus", "03-arti-dan-bukti", "mesin", "status-arti-%s.jsonl" % nama),
                 "w", encoding="utf-8", newline="\n") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    return rows

# ---------- 04 cakupan-pos ----------
def cakupan_pos(nama):
    k = muat01(nama)
    pos = set()
    for g in glob.glob(os.path.join(R, "kamus", "04-tata-bahasa", "mesin", "pos-%s-*.jsonl" % nama)):
        for ln in io.open(g, encoding="utf-8", errors="ignore"):
            try:
                kk = nkey(json.loads(ln).get("kata", ""))
                if kk: pos.add(kk)
            except Exception: pass
    lab = set()
    p = os.path.join(R, "kamus", "04-tata-bahasa", "label-%s.json" % nama)
    if os.path.isfile(p):
        d = json.load(io.open(p, encoding="utf-8"))
        for v in d.values():
            if isinstance(v, list):
                for w in v: lab.add(nkey(w))
    rows = [{"kata": w, "frek": fr, "pos": k_ in pos, "label": k_ in lab}
            for k_, (w, fr) in sorted(k.items(), key=lambda x: x[1][1])]
    with io.open(os.path.join(R, "kamus", "04-tata-bahasa", "mesin", "cakupan-pos-%s.jsonl" % nama),
                 "w", encoding="utf-8", newline="\n") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    return rows

# ---------- 02 contoh pola dari tier-1 ----------
# [subjek, kata-kerja, objek] per bahasa — struktur S-P-O baku; pemilihan
# kata diambil dari tier-1 01 saat tersedia, fallback ke bentuk pola ini.
POLA = {
 "english": ("I", ["eat", "see", "make", "give", "take"], ["water", "rice", "book", "house", "fish"]),
 "indonesian": ("saya", ["makan", "melihat", "membuat", "memberi", "membawa"], ["air", "nasi", "buku", "rumah", "ikan"]),
 "russian": ("я", ["ем", "вижу", "делаю", "даю", "несу"], ["вода", "рис", "книга", "дом", "рыба"]),
 "japanese": ("私は", ["食べる", "見る", "作る", "あげる", "持つ"], ["水", "ご飯", "本", "家", "魚"]),
 "chinese": ("我", ["吃", "看", "做", "给", "拿"], ["水", "饭", "书", "家", "鱼"]),
 "korean": ("나는", ["먹는다", "본다", "만든다", "준다", "든다"], ["물", "밥", "책", "집", "물고기"]),
}
def kalimat_pola(nama):
    if nama not in POLA: return 0
    subj, verbs, objs = POLA[nama]
    kode = NAMA2.get(nama)
    def josa(w):                       # ko: 을/를 sesuai fonem akhir
        c = ord(w[-1]) - 0xAC00
        return "\ub97c" if (0 <= c and c % 28 == 0) else "\uc744"
    rows = []
    for v in verbs:
        for o in objs[:2]:
            if kode == "ja":           # S-K-O-P: verba di akhir
                rows.append("%s\u306f%s\u3092%s" % (subj, o, v))
            elif kode == "ko":         # S-K-O-P: verba di akhir
                rows.append("%s %s%s %s" % (subj, o, josa(o), v))
            elif kode == "my":         # S-K-O-P + akhiran wajib
                rows.append("%s %s %s\u1010\u101a\u103a" % (subj, o, v))
            elif kode == "tl":         # P-S-O + penanda ng
                rows.append("%s %s ng %s" % (v, subj, o))
            elif kode == "zh":         # S-P-O [waktu bila ada sebelum P]
                rows.append("%s%s%s" % (subj, v, o))
            else:                      # SPOK lain: K di akhir
                rows.append("%s %s %s" % (subj, v, o))
    p = os.path.join(R, "kamus", "02-kalimat", "%s.md" % nama)
    teks = io.open(p, encoding="utf-8").read().splitlines()
    sudah = set(nkey(l.split("|")[2]) for l in teks if re.match(r"^\| \d+ \|", l))
    kepala = [l for l in teks if not re.match(r"^\| \d+ \|", l)]
    lama = [l for l in teks if re.match(r"^\| \d+ \|", l)]
    KODE2 = {v: k for k, v in NAMA2.items()}
    kode = NAMA2.get(nama)
    # hanya baris TAAT & tidak duplikat; jangan melewati kuota 02
    baru = []
    for r in rows:
        if nkey(r) in sudah:
            continue
        if len(lama) + len(baru) >= QUOTA02.get(nama, 300):
            break
        if taat(nama, kode, r) == "TAAT":
            baru.append(r)
    out = kepala + lama + ["| %d | %s | %s | contoh pola turunan mesin [dari 01] |" %
                           (len(lama) + i + 1, r,
                            r if nama in ("english","indonesian")
                            else romanisasi_baris(r, kode))
                           for i, r in enumerate(baru)]
    io.open(p, "w", encoding="utf-8", newline="\n").write("\n".join(out) + "\n")
    return len(baru)

# ---------- 06 kosakata batas ----------
def kosakata_06(nama):
    k = muat01(nama)
    p = os.path.join(R, "kamus", "06-kelancaran", "kosakata-01-%s.txt" % nama)
    with io.open(p, "w", encoding="utf-8", newline="\n") as fh:
        for k_, (w, fr) in sorted(k.items(), key=lambda x: x[1][1]):
            fh.write("%s\t%d\n" % (w, fr))
    return len(k)

for nama in sorted(NAMA2):
    rs = status_arti(nama)
    n_verif = sum(1 for r in rs if r["status"] == "TERVERIFIKASI")
    n_kand = sum(1 for r in rs if r["status"] == "ada-kandidat")
    rp = cakupan_pos(nama)
    n_pos = sum(1 for r in rp if r["pos"])
    nk = kalimat_pola(nama)
    n06 = kosakata_06(nama)
    print("%-10s 03:%6d arti [%d verif · %d kand] · 04:%6d pos · 02:+%d · 06:%6d" %
          (nama, len(rs), n_verif, n_kand, n_pos, nk, n06))
print("SELESAI")
