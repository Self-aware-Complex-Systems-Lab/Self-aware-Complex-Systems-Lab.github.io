"""Tag every site raster as 600 dpi and make sure each one has at least 2x its largest displayed size.

Usage: python3 scripts/image_dpi.py display_sizes.json   (fix all images under public/)
       python3 scripts/image_dpi.py --check                (report images whose DPI tag is not 600)

display_sizes.json maps a site path (/assets/...) to {"w": css_px, "h": css_px}: the largest size the
image takes on any page at any of the measured viewport widths. Images get resampled (Lanczos) only when
they are smaller than 2x that size; the pixels are interpolated, no new detail is added.
GIF cannot carry a DPI tag, so static GIFs are converted to PNG and their references in src/data are updated.
"""
import json
import re
import sys
from pathlib import Path

from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parent.parent
PUB = ROOT / "public"
DPI = (600, 600)
FACTOR = 2.0
EXTS = {".jpg", ".jpeg", ".png", ".webp", ".gif"}


def dpi_ok(p):
    with Image.open(p) as im:
        d = im.info.get("dpi")
        return p.suffix.lower() != ".gif" and d is not None and round(d[0]) == 600 and round(d[1]) == 600


def save(im, dest, fmt):
    if fmt == "JPEG":
        im.convert("RGB").save(dest, "JPEG", quality=92, optimize=True, progressive=True, dpi=DPI)
    elif fmt == "WEBP":
        im.save(dest, "WEBP", quality=92, dpi=DPI)
    else:
        im.save(dest, "PNG", optimize=True, dpi=DPI)


def main():
    if sys.argv[1:] == ["--check"]:
        bad = [str(p.relative_to(ROOT)) for p in sorted(PUB.rglob("*")) if p.suffix.lower() in EXTS and not dpi_ok(p)]
        print("\n".join(bad) or "all rasters tagged 600 dpi")
        sys.exit(1 if bad else 0)
    disp = json.loads(Path(sys.argv[1]).read_text())
    renames, sizes, report = {}, {}, []
    for p in sorted(PUB.rglob("*")):
        if p.suffix.lower() not in EXTS:
            continue
        site = "/" + str(p.relative_to(PUB))
        with Image.open(p) as im0:
            fmt = im0.format
            if fmt == "MPO":
                fmt = "JPEG"
            if fmt == "GIF" and getattr(im0, "n_frames", 1) > 1:
                report.append((site, "animated GIF, skipped"))
                continue
            im = ImageOps.exif_transpose(im0)
            im.load()
        w0, h0 = im.size
        d = disp.get(site) or disp.get(site.replace("/assets/", "/assets/", 1))
        scale = 1.0
        if d and d["w"] and d["h"]:
            scale = max(FACTOR * d["w"] / w0, FACTOR * d["h"] / h0, 1.0)
        if scale > 1.0:
            im = im.resize((round(w0 * scale), round(h0 * scale)), Image.LANCZOS)
        dest = p
        if fmt == "GIF":
            im = im.convert("RGBA")
            dest = p.with_suffix(".png")
            fmt = "PNG"
            renames[site] = "/" + str(dest.relative_to(PUB))
        save(im, dest, fmt)
        if dest != p:
            p.unlink()
        sizes["/" + str(dest.relative_to(PUB))] = list(im.size)
        report.append((site, f"{w0}x{h0} -> {im.size[0]}x{im.size[1]}" + (f" (x{scale:.2f})" if scale > 1 else "") + (" ->PNG" if dest != p else "")))
    # keep src/data in step (text edits, so file formatting is untouched): renamed GIFs, and the
    # "size"/"imageSize": [w, h] that sits in the same object as each "src"/"image"
    for js in (ROOT / "src" / "data").glob("*.json"):
        txt = js.read_text()
        new = txt
        for a, b in renames.items():
            new = new.replace(f'"{a}"', f'"{b}"')
        for src, (w, h) in sizes.items():
            pat = re.compile(r'("(?:src|image)": "' + re.escape(src) + r'"[^{}]*?"(?:size|imageSize)": \[\s*)(\d+)(,\s*)(\d+)')
            new = pat.sub(lambda m: f"{m.group(1)}{w}{m.group(3)}{h}", new)
            pat2 = re.compile(r'("(?:size|imageSize)": \[\s*)(\d+)(,\s*)(\d+)(\s*\][^{}]*?"(?:src|image)": "' + re.escape(src) + r'")')
            new = pat2.sub(lambda m: f"{m.group(1)}{w}{m.group(3)}{h}{m.group(5)}", new)
        if new != txt:
            json.loads(new)
            js.write_text(new)
    for site, msg in report:
        print(f"{site}\t{msg}")


if __name__ == "__main__":
    main()
