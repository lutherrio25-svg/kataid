"""Benchmark: backend romanisasi BARU (tools) vs pipeline sekarang (anyascii),
diukur terhadap romanisasi MANUSIA per bahasa.

    python bench_tool.py [hi ko ru th ar]
    python bench_tool.py --lang hi --refresh   # 1 bahasa, paksa fetch ulang

Fetch Genius di-cache (hasil/cache/<kode>.json, lihat common.py) supaya
run berikutnya tanpa --refresh identik. Fetch gagal ditandai INCOMPLETE.
Tersimpan ke hasil/bench.json + tabel stdout.
"""
from __future__ import annotations
import sys as _sys, os as _os
_sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "..", "mesin"))

import importlib
import json
import sys
import warnings
from pathlib import Path

warnings.filterwarnings("ignore")

import common  # noqa: E402

HASIL = Path(__file__).resolve().parent / "hasil"


def baca_arg(argv: list[str]) -> tuple[list[str], bool]:
    """-> (pilihan_bahasa, refresh); --lang <kode> boleh berulang."""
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
    return (lang + posisi) or ["ko", "ru", "th"], refresh


# ------------------------------------------------------- backend tools ----
def _per_baris(teks: str, fungsi) -> str:
    """Terapkan fungsi per baris; baris tanpa aksara target dibiarkan."""
    return "\n".join(fungsi(l) for l in teks.splitlines())


def tool_ko(teks: str) -> str:
    """Korea -> Revised Romanization (korean-romanizer)."""
    from korean_romanizer.romanizer import Romanizer

    def f(l):
        if any("가" <= c <= "힯" for c in l):
            return Romanizer(l).romanize()
        return l
    return _per_baris(teks, f)



def tool_ru(teks: str) -> str:
    """Rusia -> gaya ISO9/GOST (transliterate, reversed) — sama dgn gaya manusia."""
    from transliterate import translit

    def f(l):
        if any("Ѐ" <= c <= "ӿ" for c in l):
            try:
                return translit(l, language_code="ru", reversed=True)
            except Exception:
                return l
        return l
    return _per_baris(teks, f)




def main() -> int:
    pilih, refresh = baca_arg(sys.argv[1:])
    common.set_refresh(refresh)
    laporan = []
    for kode in pilih:
        print(f"\n=== {kode} ===")
        mod = importlib.import_module(kode)
        bahasa = mod.BAHASA
        tool = BACKEND.get(kode)
        if tool is None:
            print("  (tanpa backend tool)")
            continue
        common.mulai_bahasa(kode)          # cache fetch per bahasa
        try:
            baris_hasil = _ukur(bahasa, tool)
        finally:
            common.selesai_bahasa()
        fg = common.fetch_gagal()
        if baris_hasil:
            n = len(baris_hasil)
            laporan.append({
                "kode": kode,
                "jumlah": n,
                "recall_pipeline": round(sum(b["recall_pipeline"] for b in baris_hasil) / n, 3),
                "recall_tool": round(sum(b["recall_tool"] for b in baris_hasil) / n, 3),
                "delta_rata2": round(sum(b["delta"] for b in baris_hasil) / n, 3),
                "fetch_gagal": fg,
                "detail": baris_hasil,
            })
        else:
            laporan.append({"kode": kode, "jumlah": 0, "fetch_gagal": fg,
                            "catatan": "tidak ada pasangan asli+manusia (Genius)"})

    HASIL.mkdir(exist_ok=True)
    (HASIL / "bench.json").write_text(
        json.dumps({"backend": list(BACKEND),
                    "incomplete": [h["kode"] for h in laporan if h.get("fetch_gagal")],
                    "hasil": laporan},
                   ensure_ascii=False, indent=2), encoding="utf-8")

    print("\n" + "=" * 74)
    print(f"{'kode':5} {'lagu':5} {'recall pipeline':>16} {'recall tool':>12} {'delta':>8}")
    for h in laporan:
        n_fg = len({(f.get("q") or f.get("alasan"))
                    for f in h.get("fetch_gagal", [])})
        tanda = f"  INCOMPLETE — fetch gagal untuk {n_fg} lagu" if n_fg else ""
        if h.get("jumlah"):
            print(f"{h['kode']:5} {h['jumlah']:5} {h['recall_pipeline']:16.3f} "
                  f"{h['recall_tool']:12.3f} {h['delta_rata2']:+8.3f}{tanda}")
        else:
            print(f"{h['kode']:5} {0:5} {'-':>16} {'-':>12} {'-':>8}  "
                  f"({h.get('catatan','')}){tanda}")
    print(f"\n-> {HASIL / 'bench.json'}")
    return 0


def _ukur(bahasa: dict, tool) -> list[dict]:
    """Ukur semua seed satu bahasa (dipakai main() dengan cache aktif)."""
    baris_hasil = []
    for q in bahasa.get("seeds", []):
        common.mulai_seed(q)
        try:
            rom, asli = common.cari_entri(q)
        except Exception as e:
            print(f"  {q[:40]} -> pencarian gagal: {e}")
            continue
        t_man = common.lirik_dari(rom)
        t_asli = common.lirik_dari(asli)
        if not t_man or not t_asli:
            print(f"  {q[:40]} -> pasangan tidak lengkap (lewati)")
            continue
        d_lama = common.diff_lokal_vs_manusia(t_asli, t_man)     # anyascii/pipeline
        lokal_tool = tool(t_asli)
        A = common.kata(t_man)
        M = common.kata(lokal_tool)
        sa, sm = set(A), set(M)
        rec_t = len(sa & sm) / max(1, len(sa))
        pre_t = len(sa & sm) / max(1, len(sm))
        baris_hasil.append({
            "lagu": (t_man.splitlines() or ["?"])[0][:50],
            "recall_pipeline": d_lama["recall"],
            "recall_tool": round(rec_t, 3),
            "precision_tool": round(pre_t, 3),
            "delta": round(rec_t - d_lama["recall"], 3),
        })
        print(f"  {baris_hasil[-1]['lagu'][:46]:46} "
              f"pipeline={d_lama['recall']:.3f} tool={rec_t:.3f} "
              f"delta={rec_t - d_lama['recall']:+.3f}")
    return baris_hasil


if __name__ == "__main__":
    raise SystemExit(main())
