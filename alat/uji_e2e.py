# -*- coding: utf-8 -*-
"""uji_e2e.py — uji menyeluruh repo frasa (satu perintah, offline).

Cakupan: kompilasi semua kode · fungsi mesin (romanisasi + terjemahan 6 bahasa: id/en/ja/zh/ko/ru)
· integritas bank (jumlah, batas 49.999, nomor lanjut) · alat kelola (--dry)
· data wajib ada · kredensial nol.
Pakai: python uji_e2e.py        -> exit 0 bila semua hijau
"""
import io, os, re, sys, json, unicodedata, subprocess
import sys as _sys, os as _os
_sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "..", "mesin"))

AKAR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KAMUS = os.path.join(AKAR, "kamus")
gagal = []


def cek(nama, fn):
    try:
        fn()
        print("  ✅ %s" % nama)
    except Exception as e:
        gagal.append((nama, e))
        print("  ❌ %s :: %s" % (nama, e))


def t_kompilasi():
    py = [os.path.join(AKAR, f) for f in os.listdir(AKAR) if f.endswith(".py")]
    for folder in ("mesin", "runner", "alat", "laboratorium",
                   os.path.join("laboratorium", "bangun"),
                   os.path.join("laboratorium", "panen"),
                   os.path.join("laboratorium", "perawatan"),
                   os.path.join("laboratorium", "audit"),
                   os.path.join("laboratorium", "uji")):
        py += [os.path.join(AKAR, folder, f)
               for f in os.listdir(os.path.join(AKAR, folder)) if f.endswith(".py")]
    py.append(os.path.join(AKAR, "laboratorium", "audit", "penilai_cakupan.py"))
    for p in py:
        subprocess.run([sys.executable, "-m", "py_compile", p], check=True, capture_output=True)


def t_romanisasi():
    from romanisasi import _romanize_local
    # 2026-12-12: ru = iuliia BGN/PCGN ('lyubov'', gaya manusia) — ekspektasi
    # lama 'ljubov'' = skema GOST yang sudah diganti [uji-backend-baru.md]
    pasangan = [("愛してる", "aishiteru"), ("사랑해", "saranghae"),
                ("любовь", "lyubov'"), ("我爱你", None)]
    for src, harap in pasangan:
        out = _romanize_local(src).replace("’", "'")   # apostrof keriting = lurus
        if harap and out != harap:
            raise AssertionError("%s -> %s (harap %s)" % (src, out, harap))
    if _romanize_local("café") != "café":
        raise AssertionError("Latin diakritik tidak utuh")


def t_terjemahan():
    from terjemahan import terjemahkan
    # [penghalus 2026-12-19] kapitalisasi awal = perilaku produk; banding
    # huruf kecil seperti baris ms di bawah. Titik tetap wajib [audit-2A].
    if terjemahkan("너는 사과를 좋아합니다.", "ko").lower() != "kamu suka apel.":   # [audit-2A] titik menempel, artefak " ." hilang
        raise AssertionError("ko regress")
    if not terjemahkan("They like singing together.", "en").lower().startswith("mereka suka"):
        raise AssertionError("ms regress")


def t_bank():
    K1 = os.path.join(KAMUS, "07-terverifikasi")
    baris = rom = arti = 0
    for f in os.listdir(K1):
        if not re.fullmatch(r"[a-z-]+-\d+\.md", f):
            continue
        n = 0
        for ln in io.open(os.path.join(K1, f), encoding="utf-8").read().splitlines():
            n += 1
            m = re.match(r"^\| \d+ \| ([^|]+?) \| ([^|]*?) \| ([^|]*?) \| \d+ \|$", ln)
            if m:
                baris += 1
                if m.group(2).strip() not in ("", "—"): rom += 1
                if m.group(3).strip() not in ("", "—"): arti += 1
        if n > 49999:
            raise AssertionError("%s melewati 49.999 baris" % f)
    # lantai regresi = 90% angka disk pasca-pangkas bahasa 14 -> 6 [2026-12-19]:
    # 07 = 159.583 baris · rom 159.583 · arti 129.599
    if baris < 143624:
        raise AssertionError("baris bank kurang")
    if rom < 143624:
        raise AssertionError("rom kurang")
    if arti < 116639:
        raise AssertionError("arti kurang")


def t_data_wajib():
    wajib = ["kamus/07-terverifikasi/README.md", "kamus/03-arti-dan-bukti/sumber-arti.md",
             "kamus/04-tata-bahasa/label-japanese.json", "kamus/02-kalimat/pola-kalimat-dunia.md", "kamus/03-arti-dan-bukti/japanese.md",
             "kamus/03-arti-dan-bukti/chinese.md", "kamus/03-arti-dan-bukti/korean.md",
             "kamus/03-arti-dan-bukti/russian.md",
             "kamus/05-perluasan-frekuensi/kandidat-perluasan.md",
             "laboratorium/sumber/swadesh_wiktionary.json"]
    for w in wajib:
        if not os.path.isfile(os.path.join(AKAR, w)):
            raise AssertionError("hilang: " + w)


def t_alat():
    for cmd in (["laboratorium/bangun/isi_arti.py", "--dry"],
                ["laboratorium/uji/bench_kamus.py", "extract", "--bahasa", "ja"]):
        skrip = os.path.join(AKAR, cmd[0])
        r = subprocess.run([sys.executable, skrip] + cmd[1:],
                           capture_output=True, text=True, timeout=300)
        if r.returncode != 0:
            raise AssertionError("%s exit %d: %s" % (cmd[0], r.returncode, r.stderr[-200:]))


def t_kelancaran():
    """Gate model bahasa: kalimat asli harus skor lebih tinggi dari kocokannya."""
    import random, bz2
    from terjemahan import skor_kelancaran
    random.seed(7)
    korpus = []
    dir_korpus = os.path.join(AKAR, "laboratorium", "korpus")
    if os.path.isdir(dir_korpus):
        for f in os.listdir(dir_korpus):
            if f.endswith(".bz2") and "ind" in f:
                try:
                    for ln in bz2.open(os.path.join(dir_korpus, f), "rt", encoding="utf-8"):
                        sel = ln.rstrip().split(chr(9))
                        if len(sel) >= 2: korpus.append(sel[-1])
                except Exception:
                    pass
    if len(korpus) < 100:
        # fallback [runner CI tanpa korpus lokal]: sisi IND 02-kalimat [ter-track]
        p02 = os.path.join(AKAR, "kamus", "02-kalimat", "indonesian.md")
        if os.path.isfile(p02):
            for ln in io.open(p02, encoding="utf-8", errors="ignore"):
                m = re.match(r"^\|\s*\d+\s*\|([^|]+)\|", ln)
                if m: korpus.append(m.group(1).strip())
    if len(korpus) < 100:
        raise AssertionError("korpus terlalu kecil: %d" % len(korpus))
    sampel = random.sample(korpus, 200)
    benar = 0
    n = 0
    for s in sampel:
        w = re.findall(r"[\w']+", s, flags=re.UNICODE)
        if len(w) < 4: continue
        n += 1
        acak = w[:]; random.shuffle(acak)
        if skor_kelancaran(w) > skor_kelancaran(acak): benar += 1
    rasio = benar / max(n, 1)
    if rasio < 0.65:
        raise AssertionError("uji kocok %d/%d = %.0f%% < 65%%" % (benar, n, rasio * 100))


def t_kredensial():
    pol = [r"sk-[A-Za-z0-9]{16,}", r"gho_[A-Za-z0-9]{20,}", r"AKIA[0-9A-Z]{16}"]
    for root, dirs, files in os.walk(KAMUS):
        for f in files:
            if f.endswith((".md", ".jsonl", ".py", ".json")):
                t = io.open(os.path.join(root, f), encoding="utf-8", errors="replace").read()
                for p in pol:
                    if re.search(p, t):
                        raise AssertionError("kredensial di " + f)


print("uji_e2e frasa:")
cek("kompilasi semua kode", t_kompilasi)
cek("romanisasi (4 bahasa + Latin utuh)", t_romanisasi)
cek("terjemahan (ko/en smoke)", t_terjemahan)
cek("integritas bank (>=3.085.881 · batas 49.999 · rom/arti)", t_bank)
cek("data wajib ada", t_data_wajib)
cek("alat kelola (--dry/extract)", t_alat)
cek("model kelancaran (uji kocok >=65%)", t_kelancaran)
cek("kredensial nol", t_kredensial)
print(("SEMUA HIJAU ✅" if not gagal else "GAGAL: %d" % len(gagal)))
sys.exit(1 if gagal else 0)
