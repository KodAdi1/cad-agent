"""Dimensions from a view image (Faz 10 C.1.6): silhouette scaled by one known length (specs/imagemeasure.py).

Usage: .venv/Scripts/python.exe scripts/measure_views.py <image> --part <parca> (--known width=327 |
       --known height=356 | --known-points x1,y1,x2,y2=120) [--crop x0,y0,x1,y1] [--threshold 0-255]
       [--stations 10] [--axis x|y] [--tolerance-px 1.5]
Writes outputs/<parca>/olcum/<image>{_vN}.json and <image>{_vN}_overlay.png (never overwrites) and prints a summary.
The image may be anywhere inside the project (inputs/ is only read). Pixel coordinates (crop, points) are those of
the picture (x right, y down); --known-points are taken after the crop. The UI's measurement round (ui/pipeline.py,
image-analyst `olcum_istekleri`) uses measure_to_files and summary_lines from here.
"""
import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts._common import rel  # noqa: E402
from specs import imagemeasure as im  # noqa: E402

PART = re.compile(r"[a-z0-9_]+")


def measure_to_files(image, known, out_dir, crop=None, threshold=None, stations=10, axis="x", tolerance_px=1.5):
    """Measure and write <out_dir>/<image stem>{_vN}.json + _overlay.png (first free N). Returns (result, json path)."""
    image = Path(image)
    result = im.measure(image, known, crop, threshold, stations, axis, tolerance_px)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    n = 1
    while True:
        sfx = "" if n == 1 else f"_v{n}"
        js, png = out_dir / f"{image.stem}{sfx}.json", out_dir / f"{image.stem}{sfx}_overlay.png"
        if not js.exists() and not png.exists():
            break
        n += 1
    im.overlay(image, result, png, crop)
    result["image"] = rel(image)
    result["overlay"] = rel(png)
    result.pop("_overlay")
    with open(js, "x", encoding="utf-8") as fh:
        fh.write(json.dumps(result, ensure_ascii=False, indent=1))
    return result, js


def summary_lines(result, json_path):
    out = [f"resim {result['image']}  {result['image_px'][0]}×{result['image_px'][1]} px (kırpma {result['crop']}), "
           f"eşik {result['threshold']}",
           f"siluet kutusu {result['box_px']} px → {result['size_mm'][0]} × {result['size_mm'][1]} mm "
           f"({result['mm_per_px']} mm/px, bilinen {result['known']})",
           f"istasyonlar ({result['stations']['axis']} boyunca, mm; at = konum, low..high = karşı eksende uçlar):"]
    for s in result["stations"]["items"]:
        if s.get("at") is not None:
            out.append(f"  {s['at']:9.2f}: {s['low']:8.2f} .. {s['high']:8.2f}  (boy {s['size']:.2f})")
    out += [f"dış hat {len(result['outline_mm'])} nokta (sadeleştirme ±{result['outline_tolerance_mm']} mm, "
            "orijin siluet kutusunun sol alt köşesi, y yukarı)",
            f"sonuç: {rel(json_path)}", f"bindirme: {result['overlay']}"]
    return out


def known_arg(a):
    if a.known_points:
        pts, mm = a.known_points.split("=")
        return {"points": [float(c) for c in pts.split(",")], "mm": float(mm)}
    key, value = a.known.split("=")
    if key not in ("width", "height"):
        raise SystemExit("--known width=<mm> ya da height=<mm>")
    return {key: float(value)}


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    p = argparse.ArgumentParser(description="Görünüş resminden siluet ölçüsü (bilinen bir ölçüyle ölçekli).")
    p.add_argument("image")
    p.add_argument("--part", required=True)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--known")
    g.add_argument("--known-points")
    p.add_argument("--crop")
    p.add_argument("--threshold", type=int)
    p.add_argument("--stations", type=int, default=10)
    p.add_argument("--axis", choices=("x", "y"), default="x")
    p.add_argument("--tolerance-px", type=float, default=1.5)
    a = p.parse_args()
    if not PART.fullmatch(a.part):
        raise SystemExit("--part ASCII küçük harf, rakam ve alt çizgi olmalı")
    image = ROOT / rel(a.image)
    crop = [int(c) for c in a.crop.split(",")] if a.crop else None
    result, js = measure_to_files(image, known_arg(a), ROOT / "outputs" / a.part / "olcum", crop, a.threshold,
                                  a.stations, a.axis, a.tolerance_px)
    print("\n".join(summary_lines(result, js)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
