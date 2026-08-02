#!/usr/bin/env python3
"""Text contrast measured against the pixels that were actually drawn.

Why this ships with capture rather than as a separate thing: without one
consumer, capture solves the cheap half of iteration (looking) and leaves the
expensive half (measuring) where it was. Decision 0003 in x-webdesign-lab
priced that half at thirteen screenshots and a script written by hand, and
recorded that any change to the shader, the exposure, the scrim or the text
colour invalidates the whole sweep. With this, the sweep is a declaration in
states.json instead.

Why hex pairs will not do: the ground under the text is whatever the shader
drew at that scroll position and that instant. check_contrast.py answers "is
this hex readable on that hex". This answers "is this text readable on what
is underneath it", which is a different question and needs the PNG.

The rule, one sentence: drop every colour in the box that is within
--text-distance of the declared text colour in OKLab HyAB, and judge against
the most common colour left. The dominant colour is chosen because
antialiased glyph edges are always a minority of a text rect while the ground
is the plurality; taking the worst pixel instead would fail every box on its
own antialiasing. The worst survivor is still reported, as a diagnostic.

A box whose survivors are under MIN_BACKGROUND_SHARE of the crop is reported
as indeterminate. It is neither passed nor failed, following hyab.py's
handling of role holes: a case the instrument cannot decide is named, not
rounded to green.
"""

import argparse
import pathlib
import re
import sys

from PIL import Image

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from check_contrast import AA_LARGE_OR_UI, AA_NORMAL, ratio   # noqa: E402
from hyab import hyab                                          # noqa: E402
import manifest                                                # noqa: E402

MIN_BACKGROUND_SHARE = 0.20
DEFAULT_TEXT_DISTANCE = 0.10
MAX_COLOURS = 1 << 20

RGB_RE = re.compile(r"rgba?\(\s*([\d.]+)[\s,]+([\d.]+)[\s,]+([\d.]+)")
HEX_RE = re.compile(r"^#?([0-9a-fA-F]{6})$")


def parse_css_color(value):
    """getComputedStyle returns rgb() or rgba(). Hex is accepted for callers
    that hand-write a fixture."""
    match = RGB_RE.match(value.strip())
    if match:
        return tuple(int(round(float(g))) for g in match.groups())
    match = HEX_RE.match(value.strip())
    if match:
        digits = match.group(1)
        return tuple(int(digits[i:i + 2], 16) for i in (0, 2, 4))
    raise ValueError(f"cannot read colour {value!r}")


def to_hex(rgb):
    return "{:02x}{:02x}{:02x}".format(*rgb)


def floor_for(font_size, weight):
    """WCAG large text: 24px, or 18.66px when bold."""
    text = str(weight)
    bold = text in {"bold", "bolder"} or (text.isdigit() and int(text) >= 700)
    if font_size >= 24 or (bold and font_size >= 18.66):
        return AA_LARGE_OR_UI
    return AA_NORMAL


def _colours(crop):
    found = crop.getcolors(maxcolors=MAX_COLOURS)
    if found is None:                       # too many distinct colours: quantise
        found = crop.quantize(colors=256).convert("RGB").getcolors(maxcolors=MAX_COLOURS)
    return found or []


def background_of(crop, text_hex, distance):
    """The ground under a text rect, or None when the instrument cannot say."""
    colours = _colours(crop)
    total = sum(count for count, _ in colours)
    if not total:
        return None
    survivors = [(count, rgb) for count, rgb in colours
                 if hyab(text_hex, to_hex(rgb)) > distance]
    kept = sum(count for count, _ in survivors)
    if not survivors or kept < MIN_BACKGROUND_SHARE * total:
        return None
    dominant = max(survivors)[1]
    worst = min(ratio(text_hex, to_hex(rgb)) for _, rgb in survivors)
    return {"dominant": dominant, "share": kept / total, "worst": worst}


def judge(record, run_dir, distance=DEFAULT_TEXT_DISTANCE):
    """Verdicts for every measured box, plus every state that was not looked at.

    Returns {"results": [...], "skipped": [{"state", "reason"}, ...]}. A skip
    is not a failure: the exit code stays about boxes that fail, not about
    states the instrument never opened.
    """
    run_dir = pathlib.Path(run_dir)
    results = []
    skipped = []
    for entry in record["captured"]:
        boxes = (entry.get("probes") or {}).get("text-boxes")
        if boxes is None:
            skipped.append({"state": entry["name"], "reason": "no probe declared"})
            continue
        if isinstance(boxes, dict):
            detail = boxes.get("error") or str(boxes)
            skipped.append({"state": entry["name"],
                            "reason": f"probe error: {detail}"})
            continue
        if not entry.get("file"):
            skipped.append({"state": entry["name"], "reason": "no image"})
            continue
        if not boxes:
            # Probe ran and found nothing to measure; that is not a skip.
            continue
        with Image.open(run_dir / entry["file"]) as raw:
            image = raw.convert("RGB")
        dpr = entry.get("dpr", 1)
        for box in boxes:
            x, y, w, h = (v * dpr for v in box["rect"])
            left, top = max(0, int(x)), max(0, int(y))
            right = min(image.width, int(x + w))
            bottom = min(image.height, int(y + h))
            if right <= left or bottom <= top:
                continue
            text_hex = to_hex(parse_css_color(box["color"]))
            floor = floor_for(box["font_size"], box["weight"])
            found = background_of(image.crop((left, top, right, bottom)),
                                  text_hex, distance)
            if found is None:
                results.append({"state": entry["name"], "path": box["path"],
                                "ratio": None, "worst": None, "floor": floor,
                                "verdict": "indeterminate", "text": box.get("text", "")})
                continue
            measured = ratio(text_hex, to_hex(found["dominant"]))
            results.append({"state": entry["name"], "path": box["path"],
                            "ratio": measured, "worst": found["worst"],
                            "floor": floor,
                            "verdict": "pass" if measured >= floor else "fail",
                            "text": box.get("text", "")})
    return {"results": results, "skipped": skipped}


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="WCAG contrast for every text box, off the real pixels.")
    parser.add_argument("manifest", help="path to a run's manifest.json")
    parser.add_argument("--text-distance", type=float, default=DEFAULT_TEXT_DISTANCE,
                        help="OKLab HyAB distance below which a colour counts as "
                             "the text itself rather than its ground. Not a "
                             "measured value; revisit against real runs")
    args = parser.parse_args(argv)

    path = pathlib.Path(args.manifest)
    try:
        record = manifest.read(path)
    except manifest.ManifestError as exc:
        print(exc, file=sys.stderr)
        return 2

    out = judge(record, path.parent, args.text_distance)
    results = out["results"]
    skipped = out["skipped"]
    failed = [r for r in results if r["verdict"] == "fail"]
    unclear = [r for r in results if r["verdict"] == "indeterminate"]
    for row in failed:
        print(f"[FAIL] {row['state']} {row['path']}: "
              f"{row['ratio']:.2f}:1 (floor {row['floor']}:1)  {row['text']!r}")
    for row in unclear:
        print(f"[????] {row['state']} {row['path']}: "
              f"no readable ground under this box  {row['text']!r}")
    for row in skipped:
        print(f"[SKIP] {row['state']}: {row['reason']}")
    total = len(record.get("captured") or [])
    measured = total - len(skipped)
    print(f"{len(results)} boxes, {len(failed)} failed, "
          f"{len(unclear)} indeterminate, measured {measured} of {total}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
