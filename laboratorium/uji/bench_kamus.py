"""Bench silang akurasi bank-kata: bank vs referensi BUTA (pengetahuan model).

Prinsip: referensi INDEPENDEN dari data pembangun bank, dan penilaian BLIND —
penerjemah referensi HANYA melihat daftar `kata` (tanpa `arti`) sebelum
menulis terjemahannya sendiri.

Tiga subperintah (offline, stdlib):

  1. extract  — ekstrak HANYA daftar `kata` dari bank.json ke file kerja
                (penerjemah referensi tidak pernah membuka `arti`):
        python laboratorium/bench_kamus.py extract --bahasa ms
        -> laboratorium/bench/ms/_bench_kata.txt   (satu kata per baris)

  2. referensi — (dikerjakan MANUSIA/model di luar skrip; format:
                `kata = arti` per baris, `?` = ragu, dihitung terpisah)
                -> laboratorium/bench/ms/_bench_referensi.txt

  3. compare — bandingkan bank vs referensi buta:
        python laboratorium/bench_kamus.py compare --bahasa ms
        -> skor persentase + daftar BEDA (kedua nilai berdampingan)
           + daftar HILANG di salah satu sisi

Normalisasi sebelum banding (kedua sisi): lowercase, buang tanda baca,
buang spasi ganda -> strip. Ragam/sinonim TIDAK dianggap otomatis sama:
semua beda dikeluarkan untuk review manual (klasifikasi: bank salah /
referensi salah / sama-sama benar).

Keluaran mesin-baca: laboratorium/bench/<bahasa>/_bench_hasil.json
"""
from __future__ import annotations

import argparse
import io
import json
import re
import sys
import unicodedata
from pathlib import Path

AKAR = Path(__file__).resolve().parent.parent   # laboratorium/ [pindah ke uji/ 2026-12-13]
# bank-kata DIBUANG operator 2026-12-10 (file basi) — bank kini = kamus/07-terverifikasi
# (bank kata urut abjad + kolom Romanisasi/Arti/Frek). Workspace bench = bench/<bahasa>/
BANK = AKAR.parent / "kamus" / "07-terverifikasi"     # sumber kata+arti
KERJA = AKAR / "bench"                        # kerja: kata/referensi/hasil
JUMLAH_SAMPEL = 400                           # sampel per bahasa (urut Frek)
# kode bench -> nama file bank 07-terverifikasi (file = nama bahasa internasional)
KODE_FILE = {"id": "indonesian", "ja": "japanese", "zh": "chinese", "en": "english",
             "ru": "russian", "ko": "korean"}

TANDA_BACA = re.compile(r"[^\w\s]", re.UNICODE)
SPASI = re.compile(r"\s+")


def normalisasi(teks: str) -> str:
    """lowercase + buang tanda baca + rapikan spasi (untuk KEDUA sisi)."""
    teks = unicodedata.normalize("NFC", str(teks)).lower()
    teks = TANDA_BACA.sub(" ", teks)
    return SPASI.sub(" ", teks).strip()


# ------------------------------------------------------------- extract ----
def cmd_extract(bahasa: str) -> int:
    """Sampel kata dari bank 07-terverifikasi (yang PUNYA arti), urut Frek = prioritas uji.
    Output TANPA arti — aman untuk penulis referensi buta."""
    import glob as _g
    baris_bank = []
    for jalur in sorted(_g.glob(str(BANK / (KODE_FILE.get(bahasa, bahasa) + "-*.md")))):
        for ln in io.open(jalur, encoding="utf-8").read().splitlines():
            m = re.match(r"^\| (\d+) \| ([^|]+?) \| ([^|]*?) \| ([^|]*?) \| (\d+) \|$", ln)
            if m and m.group(4).strip() not in ("\u2014", ""):
                baris_bank.append((int(m.group(5)), m.group(2).strip()))
    if not baris_bank:
        sys.exit("bank 07-terverifikasi kosong/bermasalah utk %s (cek %s)" % (bahasa, BANK))
    baris_bank.sort()
    kata, terlihat = [], set()
    for _, k in baris_bank:
        if k.lower() in terlihat:
            continue
        terlihat.add(k.lower())
        kata.append(k)
        if len(kata) >= JUMLAH_SAMPEL:
            break
    KERJA.mkdir(parents=True, exist_ok=True)
    keluar = KERJA / bahasa / "_bench_kata.txt"
    keluar.parent.mkdir(parents=True, exist_ok=True)
    keluar.write_text("\n".join(kata) + "\n", encoding="utf-8")
    print("%d kata (urut Frek) -> %s" % (len(kata), keluar))
    print("(file ini TIDAK berisi arti; aman untuk penulis referensi buta)")
    return 0


def baca_referensi(jalur: Path) -> dict[str, str]:
    """Format: `kata = arti` per baris; `#` = komentar; `?` akhir = ragu."""
    hasil: dict[str, str] = {}
    for no, baris in enumerate(jalur.read_text(encoding="utf-8").splitlines(), 1):
        baris = baris.strip()
        if not baris or baris.startswith("#"):
            continue
        if "=" not in baris:
            sys.exit(f"{jalur.name}:{no}: tanpa '=': {baris!r}")
        k, v = baris.split("=", 1)
        k = k.strip()
        if not k:
            sys.exit(f"{jalur.name}:{no}: kata kosong")
        if k.lower() in hasil:
            sys.exit(f"{jalur.name}:{no}: kata duplikat: {k}")
        hasil[k.lower()] = v.strip()
    return hasil


def baca_bank(bahasa: str) -> dict[str, str]:
    """Kata + Arti dari bank 07-terverifikasi (kolom Arti; `—` dilewati)."""
    import glob as _g
    out: dict[str, str] = {}
    for jalur in sorted(_g.glob(str(BANK / f"{KODE_FILE.get(bahasa, bahasa)}-*.md"))):
        for ln in io.open(jalur, encoding="utf-8").read().splitlines():
            m = re.match(r"^\| (\d+) \| ([^|]+?) \| ([^|]*?) \| ([^|]*?) \| (\d+) \|$", ln)
            if m and m.group(4).strip() not in ("—", ""):
                out[m.group(2).strip().lower()] = m.group(4).strip()
    return out


def ragu(nilai: str) -> bool:
    return nilai.rstrip().endswith("?")


# ------------------------------------------------------------- compare ----
def cmd_compare(bahasa: str, ulang: bool = False) -> int:
    jalur_ref = KERJA / bahasa / "_bench_referensi.txt"
    bank = baca_bank(bahasa)
    if not bank:
        sys.exit(f"bank 07-terverifikasi tanpa arti utk {bahasa} (cek {BANK})")
    if not jalur_ref.is_file():
        sys.exit(f"referensi tidak ada: {jalur_ref}  (jalankan fase extract dulu)")
    ref = baca_referensi(jalur_ref)

    kunci_bank = set(bank)
    kunci_ref = set(ref)
    # pencocokan normalisasi (kunci bisa berbeda ejaan tanda baca/spasi)
    peta_bank = {normalisasi(k): k for k in kunci_bank}
    peta_ref = {normalisasi(k): k for k in kunci_ref}
    semua = set(peta_bank) | set(peta_ref)

    cocok: list[dict] = []
    beda: list[dict] = []
    hilang: list[dict] = []
    ragu_list: list[dict] = []

    for nk in sorted(semua):
        kb = peta_bank.get(nk)
        kr = peta_ref.get(nk)
        if kb is None or kr is None:
            hilang.append({
                "kata": kb or kr,
                "sisi": "di bank, tak ada di referensi" if kb
                        else "di referensi, tak ada di bank",
                "bank": bank.get(kb, "") if kb else "",
                "referensi": ref.get(kr, "") if kr else "",
            })
            continue
        vb, vr = bank[kb], ref[kr]
        if normalisasi(vb) == normalisasi(vr):
            cocok.append({"kata": kb, "bank": vb, "referensi": vr})
        else:
            baris = {"kata": kb, "bank": vb, "referensi": vr,
                     "referensi_ragu": ragu(vr)}
            beda.append(baris)
            if ragu(vr):
                ragu_list.append(baris)

    total_padu = len(cocok) + len(beda)      # kata yang ada di kedua sisi
    skor = 100.0 * len(cocok) / total_padu if total_padu else 0.0
    skor_tegas = (100.0 * len(cocok) /
                  (total_padu + len([h for h in hilang]))) if (
                      total_padu + len(hilang)) else 0.0

    hasil = {
        "bahasa": bahasa,
        "jumlah_bank": len(bank),
        "jumlah_referensi": len(ref),
        "padu": total_padu,
        "cocok": len(cocok),
        "beda": len(beda),
        "beda_referensi_ragu": len(ragu_list),
        "hilang": len(hilang),
        "akurasi_persen": round(skor, 2),
        "akurasi_terhadap_semua_bank_persen": round(skor_tegas, 2),
        "detail_beda": beda,
        "detail_hilang": hilang,
    }
    keluar = KERJA / bahasa / "_bench_hasil.json"
    keluar.write_text(json.dumps(hasil, ensure_ascii=False, indent=2),
                      encoding="utf-8")

    print(f"=== bench {bahasa} (bank vs referensi buta) ===")
    print(f"bank={len(bank)}  referensi={len(ref)}  padu={total_padu}")
    print(f"COCOK  : {len(cocok)}")
    print(f"BEDA   : {len(beda)}  (di antaranya ragu '?': {len(ragu_list)})")
    print(f"HILANG : {len(hilang)}")
    print(f"AKURASI: {skor:.2f}%  (dari {total_padu} kata padu)")
    print(f"          {skor_tegas:.2f}%  (bila hilang ikut dihitung salah)")
    if beda:
        print("\n--- DAFTAR BEDA (bank | referensi) ---")
        for b in beda:
            tanda = "  [ragu?]" if b["referensi_ragu"] else ""
            print(f"  {b['kata']:<18} {b['bank']:<28} | {b['referensi']}{tanda}")
    if hilang:
        print("\n--- HILANG ---")
        for h in hilang:
            print(f"  {h['kata']:<18} {h['sisi']}")
    print(f"\n-> {keluar}")
    return 0


def main() -> int:
    p = argparse.ArgumentParser(
        description=(__doc__ or "").splitlines()[0] if __doc__ else None)
    sub = p.add_subparsers(dest="perintah", required=True)

    pe = sub.add_parser("extract", help="ekstrak daftar kata (tanpa arti)")
    pe.add_argument("--bahasa", required=True)

    pc = sub.add_parser("compare", help="bandingkan bank vs referensi buta")
    pc.add_argument("--bahasa", required=True)

    a = p.parse_args()
    if a.perintah == "extract":
        return cmd_extract(a.bahasa)
    return cmd_compare(a.bahasa)


if __name__ == "__main__":
    raise SystemExit(main())
