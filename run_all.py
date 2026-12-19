"""Jalankan SEMUA bahasa (1 file per bahasa) -> hasil/*.json + ringkasan.

    python run_all.py [ja zh ko ...]        # kosong = semua
    python run_all.py --lang ja --lang ko   # 1 bahasa saja (iterasi cepat)
    python run_all.py --refresh             # paksa fetch ulang (abaikan cache)

Fetch Genius di-cache di hasil/cache/<kode>.json sehingga run berikutnya
TANPA --refresh menghasilkan angka IDENTIK (reproduktibitas). Fetch
gagal/parsial menandai barisnya INCOMPLETE — angka tidak disajikan valid.
"""
from __future__ import annotations

import importlib
import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "mesin"))
sys.path.insert(0, str(Path(__file__).resolve().parent / "runner"))

import common


def _ambil_opsi_gaya(argv: list[str]) -> tuple[list[str], str | None]:
    """Ambil --gaya (baku|santai|gaul) dari argv -> (sisa, gaya).
    Gaya valid diset ke env FRASA_GAYA sehingga seluruh pemanggilan
    terjemahkan() (runner/*, alat/uji) ikut register tanpa ubah tanda
    tangan fungsi."""
    gaya = None
    sisa: list[str] = []
    i = 0
    while i < len(argv):
        if argv[i] == "--gaya" and i + 1 < len(argv):
            gaya = argv[i + 1].strip().lower()
            i += 2
        elif argv[i].startswith("--gaya="):
            gaya = argv[i].split("=", 1)[1].strip().lower()
            i += 1
        else:
            sisa.append(argv[i])
            i += 1
    if gaya in ("baku", "santai", "gaul"):
        os.environ["FRASA_GAYA"] = gaya
    return sisa, gaya

BAHASA_SEMUA = ["ja", "zh", "ko", "ru"]   # 4 bahasa sumber runner [pasca-pangkas 2026-12-19: 14 -> 6 bahasa id/en/ja/zh/ko/ru; pivot id & en di luar daftar ini]
HASIL_DIR = Path(__file__).resolve().parent / "hasil"


def baca_arg(argv: list[str]) -> tuple[list[str], bool]:
    """-> (pilihan_bahasa, refresh). --lang <kode> (boleh berulang),
    --refresh; sisanya kode posisional — pemakaian lama tetap jalan."""
    refresh = False
    lang: list[str] = []
    posisi: list[str] = []
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == "--refresh":
            refresh = True
        elif a == "--lang":
            i += 1
            if i >= len(argv):
                sys.exit("--lang butuh kode bahasa (mis. --lang hi)")
            lang.append(argv[i])
        elif a.startswith("--lang="):
            lang.append(a.split("=", 1)[1])
        elif a.startswith("-"):
            sys.exit(f"argumen tak dikenal: {a}")
        else:
            posisi.append(a)
        i += 1
    return (lang + posisi) or BAHASA_SEMUA, refresh


def _angka(v, parsial: bool) -> str:
    if v is None:
        return "-"
    return f"{v} (parsial)" if parsial else str(v)


def main() -> int:
    sys.argv[1:], GAYA_AKTIF = _ambil_opsi_gaya(sys.argv[1:])
    if "--uji" in sys.argv:
        # pintu tunggal 8 gerbang [tahap 1-7 + e2e] — delegasi ke alat/uji_semua_tahap.py
        import subprocess
        r = subprocess.run([sys.executable,
                            str(Path(__file__).resolve().parent / "alat" / "uji_semua_tahap.py")],
                           check=False)
        return r.returncode
    pilih, refresh = baca_arg(sys.argv[1:])
    common.set_refresh(refresh)
    semua = []
    t0 = time.time()
    for kode in pilih:
        print(f"\n=== {kode.upper()} ===")
        try:
            mod = importlib.import_module(kode)
            h = mod.jalankan(mod.BAHASA)
            mod.simpan(h)
            semua.append(h)
        except Exception as e:
            print(f"  GAGAL: {type(e).__name__}: {e}")
            semua.append({"kode": kode, "gagal": f"{type(e).__name__}: {e}"[:200]})

    # ringkasan gabungan
    baris = []
    for h in semua:
        ag = h.get("agregat") or {}
        fg = h.get("fetch_gagal") or []
        n_fg = len({(f.get("q") or f.get("alasan") or "?") for f in fg})
        gagal = h.get("gagal")
        tanda = []
        if gagal:
            tanda.append(f"GAGAL — {gagal}")
        if n_fg:
            tanda.append(f"INCOMPLETE — fetch gagal untuk {n_fg} lagu")
        rm = ag.get("jumlah_ref_manusia")
        if rm is not None and rm < 2:
            # Ref manusia <2 = aturan/keputusan bisa overfit tapi tak kelihatan
            tanda.append(f"⚠ n={rm}, risiko overfit")
        baris.append({
            "kode": h.get("kode"),
            "nama": h.get("nama"),
            "aksara": h.get("aksara", ""),
            "catatan": h.get("catatan", ""),
            "status": " · ".join(tanda) or "OK",
            "incomplete": bool(n_fg) or bool(gagal),
            "jumlah_fetch_gagal": n_fg,
            "detail_fetch_gagal": fg,
            "lagu": ag.get("jumlah_lagu", 0),
            "ref_manusia": ag.get("jumlah_ref_manusia"),
            "ref_lokal": ag.get("jumlah_ref_lokal_otomatis"),
            "lewati": ag.get("jumlah_lewati", 0),
            "recall": ag.get("recall_rata2"),
            "recall_manusia": ag.get("recall_manusia_rata2"),
            "precision": ag.get("precision_rata2"),
            "top_hilang": (ag.get("kata_hilang_paling_sering") or [])[:8],
        })
    n_incomplete = sum(1 for b in baris if b["incomplete"])
    n_fetch_gagal = sum(b["jumlah_fetch_gagal"] for b in baris)
    ringkasan = {
        "waktu": time.strftime("%Y-%m-%d %H:%M:%S"),
        "durasi_detik": round(time.time() - t0, 1),
        "refresh": refresh,
        "status": "lengkap" if not n_incomplete else "incomplete",
        "jumlah_fetch_gagal": n_fetch_gagal,
        "bahasa": baris,
    }
    HASIL_DIR.mkdir(exist_ok=True)
    (HASIL_DIR / "ringkasan.json").write_text(
        json.dumps(ringkasan, ensure_ascii=False, indent=2), encoding="utf-8")

    # tabel markdown — TANPA jam/durasi supaya dua run identik bisa dibuktikan
    # lewat diff (jam selalu beda tiap run dan menutupi perubahan nyata).
    md = ["# Hasil Belajar Frasa — romanisasi lokal vs manusia", ""]
    if n_incomplete:
        md += [(f"Status data: INCOMPLETE — fetch gagal untuk {n_fetch_gagal} lagu "
                f"pada {n_incomplete} bahasa. Angka baris INCOMPLETE adalah "
                "**PARSIAL, bukan hasil valid** — jalankan ulang setelah jaringan "
                "pulih (atau `python run_all.py --refresh`)."), ""]
    else:
        md += [("Status data: LENGKAP — semua fetch sukses "
                "(sumber: cache/ fetch Genius di `hasil/cache/`)"), ""]
    md += [("| Kode | Bahasa | Aksara | Lagu | Ref M/L | Recall (campur) | "
            "Recall MANUSIA | Precision | Status | Catatan pipeline |"),
           "|---|---|---|---|---|---|---|---|---|---|"]
    for b in sorted(baris, key=lambda x: -(x["recall"] or 0)):
        p = b["incomplete"]
        md.append(f"| {b['kode']} | {b['nama']} | {b['aksara']} | {b['lagu']} | "
                  f"{b['ref_manusia'] if b['ref_manusia'] is not None else '-'}/"
                  f"{b['ref_lokal'] if b['ref_lokal'] is not None else '-'} | "
                  f"{_angka(b['recall'], p)} | {_angka(b['recall_manusia'], p)} | "
                  f"{_angka(b['precision'], p)} | {b['status']} | {b['catatan']} |")
    if n_incomplete:
        md += ["", "## Detail fetch gagal (run tidak lengkap)", ""]
        for b in baris:
            if not b["detail_fetch_gagal"]:
                continue
            md.append(f"- **{b['nama']}** ({b['kode']}): "
                      f"{b['jumlah_fetch_gagal']} kegagalan fetch")
            for f in b["detail_fetch_gagal"][:12]:
                md.append(f"  - `{f.get('q') or '-'}` — {f.get('alasan', '')}")
    md += ["", "## Kata paling sering hilang (kandidat aturan berikutnya)", ""]
    for b in baris:
        if b["top_hilang"]:
            md.append(f"- **{b['nama']}**: " +
                      ", ".join(f"`{w}`×{n}" for w, n in b["top_hilang"]))
    (HASIL_DIR / "ringkasan.md").write_text("\n".join(md) + "\n", encoding="utf-8")

    print("\n" + "=" * 70)
    batas = next((i for i, l in enumerate(md) if l.startswith("## ")), len(md))
    print("\n".join(md[:batas]))
    print(f"\n-> {HASIL_DIR / 'ringkasan.json'}")
    print(f"-> {HASIL_DIR / 'ringkasan.md'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
