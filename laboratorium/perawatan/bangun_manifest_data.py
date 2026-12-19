# -*- coding: utf-8 -*-
"""BANGUN MANIFEST DATA — daftar file data yang dibutuhkan mesin per bahasa,
ditulis ke mesin/manifest_data.json [ikut repo, jadi wheel tahu apa yang harus
ditarik fetch_data.py dari GitHub]. Idempoten: pola dibaca dari DISK.

Keluar: mesin/manifest_data.json = {"_meta", "bersama": [...],
        "bahasa": {kode: [...], ...}}  [relpath, pemisah '/']."""
import io, os, re, json, glob, datetime

R = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(R, "mesin", "manifest_data.json")
KODE_FILE = {"id": "indonesian", "en": "english", "ja": "japanese", "ko": "korean",
             "zh": "chinese", "ru": "russian"}
# pola per bahasa: {nama} = nama file penuh · {kode} = kode 2 huruf
POLA_BAHASA = [
 "kamus/07-terverifikasi/{nama}-*.md",
 "kamus/04-tata-bahasa/label-{nama}.json",
 "kamus/04-tata-bahasa/mesin/pos-{nama}-*.jsonl",
 "kamus/03-arti-dan-bukti/mesin/padanan-kandidat-{nama}-*.jsonl",
 "kamus/03-arti-dan-bukti/mesin/kandidat-online-{nama}-*.jsonl",
 "kamus/03-arti-dan-bukti/mesin/omw-{nama}-*.jsonl",
 "kamus/03-arti-dan-bukti/mesin/cedict-{nama}-*.jsonl",
 "kamus/05-perluasan-frekuensi/inventaris-{nama}.txt",
 "laboratorium/mesin/pilihan-statistik-{kode}.jsonl",
 "laboratorium/mesin/ibm1-{kode}.jsonl",
 "laboratorium/mesin/frasa-{kode}-*.jsonl",
]
# bersama: dibutuhkan SEMUA bahasa [target id + peringkat]
BERGABUNG = [
 "kamus/06-kelancaran/ngram-indonesian.json",
 "laboratorium/mesin/frek-ind.json",
 "kamus/04-tata-bahasa/normalisasi-indonesian.json",
 "kamus/04-tata-bahasa/sinonim-indonesian.json",
 "kamus/04-tata-bahasa/frasa-umum.json",
 "kamus/04-tata-bahasa/label-indonesian.json",
 "kamus/04-tata-bahasa/mesin/pos-indonesian-*.jsonl",
 "kamus/07-terverifikasi/indonesian-*.md",
 "kamus/03-arti-dan-bukti/mesin/online-cache.json",
]

def pola_ke_rela(p):
    hasil = []
    for f in sorted(glob.glob(os.path.join(R, p))):
        hasil.append(os.path.relpath(f, R).replace(os.sep, "/"))
    return hasil

manifest = {"_meta": {
    "dibuat": datetime.date.today().isoformat(),
    "pembuat": "laboratorium/perawatan/bangun_manifest_data.py",
    "catatan": ("relpath terhadap root repo; fetcher mengunduh dari "
                "raw.githubusercontent branch main; idempoten + inkremental")},
    "bersama": [], "bahasa": {}}

for p in BERGABUNG:
    manifest["bersama"].extend(pola_ke_rela(p))
for kode, nama in KODE_FILE.items():
    daftar = []
    for pola in POLA_BAHASA:
        daftar.extend(pola_ke_rela(pola.format(nama=nama, kode=kode)))
    manifest["bahasa"][kode] = daftar

io.open(OUT, "w", encoding="utf-8", newline="\n").write(
    json.dumps(manifest, ensure_ascii=False, indent=1))
tot = len(manifest["bersama"]) + sum(len(v) for v in manifest["bahasa"].values())
print("manifest: %d file bersama + %d file bahasa = %d entri" %
      (len(manifest["bersama"]), tot - len(manifest["bersama"]), tot))
for k, v in manifest["bahasa"].items():
    print("  %-3s %2d file" % (k, len(v)))
