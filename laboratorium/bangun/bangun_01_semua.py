# -*- coding: utf-8 -*-
"""BANGUN 01-kata [daftar KATA LENGKAP] dari SEMUA sumber kosakata:
  1) inventaris korpus [05 — sudah memuat kaikki headword + bank]
  2) daftar kata kamus resmi [laboratorium/sumber/kata-*.txt]
  3) kata dari aliran kandidat [03/mesin padanan-kandidat & omw & online]
  4) kata dari KORPUS-PARALEL sisi sumber [token spasi: latin/cyrilik —
     bahasa tanpa spasi sudah tercakup kaikki/inventaris]
  5) kata dari 02-kalimat [sama aturannya]
Anti-dobel [nkey] · frek: min antara sumber · cap 49.999/bagian · idempoten
[tulis ulang penuh tiap jalan]. Keluar: kamus/01-kata/<lang>-N.md."""
import io, os, re, json, glob, unicodedata
R = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
def nkey(w):
    w = w.replace("​", "")
    w = unicodedata.normalize("NFKD", w.strip().lower())
    w = "".join(c for c in w if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", w))
ROW = re.compile(r"^\| \d+ \| ([^|]+) \| (\d+) \|$")
KODE = {"chinese":"zh","english":"en","indonesian":"id","japanese":"ja",
        "korean":"ko","russian":"ru"}
SPASI = {"english","indonesian","russian"}
DICT = {
        "japanese": ["kata-japanese-jmdict.txt"],  # JMdict [CC BY-SA EDRDG] = sumber ja resmi
        "korean": ["kata-korean-nikl.txt", "kata-korean-korpusbesar.txt"],
        "russian": ["kata-russian-inventaris.txt", "kata-russian-wiktionary.txt"],
        "english": ["kata-english-standard.txt"],
        "chinese": ["kata-chinese-zdic.txt", "kata-chinese-korpusbesar.txt"],
        "indonesian": ["kata-indonesian-inventaris.txt", "kata-indonesian-leipzig.txt"]}
# [sinkron-lisensi 2026-12-15] 4 sumber restriktif Dibuang dari repo + DICT,
# digantikan padanan terbuka DK: orst->inventaris+pythainlp [CC0] · prpm->inventaris
# [CC BY-SA] · kwf->inventaris · gramota->inventaris+wiktionary · kbbi->inventaris.
KATA_RE = re.compile(r"[^\W\d_]+", re.UNICODE)

tot_semua = 0
for nama, kode in KODE.items():
    kata = {}
    def tambah(w, fr, afiks=False):
        w = w.strip()
        if not w or len(w) < 1 or not any(c.isalnum() for c in w):
            return
        if "{" in w or "|" in w:      # template Wiktionary bocor — bukan kata
            return
        if w.startswith("-") and not afiks:
            return
        k = nkey(w)
        try: fr = int(fr)
        except Exception: fr = 999999
        if k not in kata or fr < kata[k][1]:
            kata[k] = (w, fr)
    # 1) inventaris
    p = os.path.join(R, "kamus", "05-perluasan-frekuensi", "inventaris-%s.txt" % nama)
    if os.path.isfile(p):
        for ln in io.open(p, encoding="utf-8", errors="ignore"):
            if ln.strip():
                w, _, fr = ln.rstrip("\n").rpartition("\t")
                tambah(w, fr if fr.isdigit() else 999999)
    # 2) kamus resmi [daftar per bahasa — bisa >1 file]
    # [fix 2026-12-15] file DK bentuk 'kata<TAB>frek' — kolom frek Dibuang,
    # kata saja; kalau tidak, '999999' ikut menempel di lema [audited: +210.906
    # baris hantu indonesian sebelum fix]. Frek korpus DK BUKAN frek kita —
    # lema baru diberi 999999 [jujur: belum terhitung korpus].
    for f in DICT.get(nama) or []:
        p = os.path.join(R, "laboratorium", "sumber", f)
        if os.path.isfile(p):
            for ln in io.open(p, encoding="utf-8", errors="ignore"):
                w = ln.rstrip("\n").strip()
                if not w:
                    continue
                pot = w.rsplit(None, 1)
                if len(pot) == 2 and pot[1].isdigit():
                    w = pot[0]
                tambah(w, 999999)
    # 2a) KUNCI JAWABAN 07 — kata terverifikasi WAJIB ada di induk leksikon
    for g in sorted(os.listdir(os.path.join(R, "kamus", "07-terverifikasi"))):
        if re.fullmatch(re.escape(nama) + r"-(\d+)\.md", g):
            for ln in io.open(os.path.join(R, "kamus", "07-terverifikasi", g), encoding="utf-8", errors="ignore"):
                m2 = re.match(r"^\| \d+ \| ([^|]+) \| [^|]* \| [^|]* \| (\d+) \|$", ln)
                if m2:
                    tambah(m2.group(1), m2.group(2), afiks=True)  # entri afiks sah ['-lah','-가']
    # 2b) KBBI VI khusus indonesian [sumber JSON, bukan file kata]
    if nama == "indonesian":
        pj = os.path.join(R, "laboratorium", "sumber", "kbbi", "kbbi_v6_data.json")
        if os.path.isfile(pj):
            for e in json.load(io.open(pj, encoding="utf-8")):
                kand = [e.get("kata", "")]
                for tt in ("turunan", "varian", "dasar"):
                    v = e.get(tt) or []
                    if isinstance(v, list):
                        kand += v
                for w in kand:
                    tambah(w, 999999)
    # 3) kandidat kata
    for pat in ("padanan-kandidat-%s-*" % nama, "omw-%s-*" % nama, "kandidat-online-%s-*" % nama):
        for g in glob.glob(os.path.join(R, "kamus", "03-arti-dan-bukti", "mesin", pat + ".jsonl")):
            for ln in io.open(g, encoding="utf-8", errors="ignore"):
                try: tambah(json.loads(ln).get("kata", ""), 999999)
                except Exception: pass
    # 4) korpus-paralel sisi sumber [bahasa spasi]
    if nama in SPASI:
        for g in glob.glob(os.path.join(R, "laboratorium", "korpus-paralel", "%s*.jsonl" % kode)):
            for ln in io.open(g, encoding="utf-8", errors="ignore"):
                try: s = json.loads(ln).get("s", "")
                except Exception: continue
                for w in KATA_RE.findall(s):
                    tambah(w, 999999)
        # 5) 02-kalimat
        p2 = os.path.join(R, "kamus", "02-kalimat", "%s.md" % nama)
        if os.path.isfile(p2):
            for ln in io.open(p2, encoding="utf-8", errors="ignore"):
                m = ROW.match(ln)
                if m:
                    for w in KATA_RE.findall(m.group(1)):
                        tambah(w, 999999)
    # [urut-tier 2026-12-16] OPSI B: TIER 1 [frek <=10.000] dulu, lalu TIER 2
    # [<=50.000], lalu TIER 3 [>50.000 / 999999 belum terhitung -> paling akhir];
    # dalam tiap tier frek TURUN. Format baris `| № | Kata | Frek |` tidak berubah.
    rows = sorted(kata.values(), key=lambda x: (1 if x[1] <= 10000 else (2 if x[1] <= 50000 else 3), -x[1], nkey(x[0])))
    p01 = os.path.join(R, "kamus", "01-kata")
    for g in [g for g in os.listdir(p01) if re.fullmatch(re.escape(nama) + r"-\d+\.md", g)]:
        os.remove(os.path.join(p01, g))
    nf = 0
    for i in range(0, len(rows), 49999):
        nf += 1
        out = ["# %s — daftar KATA LENGKAP, bagian %d" % (nama, nf), "",
               "> Format `| № | Kata | Frek |` · 999999 = belum terhitung korpus.",
               "> Sumber: inventaris korpus + kamus resmi + aliran kandidat + teks",
               "> korpus-paralel [bahasa spasi] — lihat laboratorium/sumber/README.md.",
               "", "| № | Kata | Frek |", "|---|---|---|"]
        for j, (w, fr) in enumerate(rows[i:i+49999], i + 1):
            out.append("| %d | %s | %d |" % (j, w, fr))
        io.open(os.path.join(p01, "%s-%d.md" % (nama, nf)), "w", encoding="utf-8", newline="\n").write("\n".join(out) + "\n")
    tot_semua += len(rows)
    print("%-10s %9d kata [%d bagian]" % (nama, len(rows), nf))
print("TOTAL:", tot_semua)
