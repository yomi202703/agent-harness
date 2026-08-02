#!/usr/bin/env python3
"""Thresholded pixel comparison. sha256 equality appears nowhere in here.

Exact equality is the wrong instrument for a rendered page: a Chromium point
release turns every state red at once, and a check that has gone red once stops
being read. So a pixel counts as different only when its YIQ distance clears a
threshold, and a state fails only when the share of such pixels clears a second
one.

The constants are pixelmatch v5.3.0's, which is the version Playwright bundles
behind toHaveScreenshot. Playwright's documented default threshold is 0.2.

The arithmetic runs through ImageMath.lambda_eval rather than a Python loop
because a 2880x1800 frame is 5.2 million pixels and the settle loop in
runner.py compares one of those per frame. Measured at 0.19s per comparison on
this machine. numpy is deliberately not used: nothing else in design/ needs it.
"""

import pathlib

from PIL import Image, ImageDraw, ImageMath

MAX_YIQ_DELTA = 35215.0
MASK_FILL = (255, 0, 255)


def differing(img_a, img_b, threshold):
    """An "L" image, 255 where the two differ by more than threshold in YIQ."""
    if img_a.size != img_b.size:
        raise ValueError(f"size mismatch: {img_a.size} vs {img_b.size}")
    limit = MAX_YIQ_DELTA * threshold * threshold
    r1, g1, b1 = img_a.convert("RGB").split()
    r2, g2, b2 = img_b.convert("RGB").split()

    def expression(env):
        as_float = env["float"]

        def yiq(r, g, b):
            r, g, b = as_float(r), as_float(g), as_float(b)
            return (r * 0.29889531 + g * 0.58662247 + b * 0.11448223,
                    r * 0.59597799 - g * 0.27417610 - b * 0.32180189,
                    r * 0.21147017 - g * 0.52261711 + b * 0.31114694)

        y1, i1, q1 = yiq(env["r1"], env["g1"], env["b1"])
        y2, i2, q2 = yiq(env["r2"], env["g2"], env["b2"])
        dy, di, dq = y1 - y2, i1 - i2, q1 - q2
        # Scale by 255 so convert("L") yields a paste-ready mask (0 or 255).
        # Unscaled comparison returns 0.0/1.0; L convert keeps 1, which paste treats as nearly transparent.
        return ((0.5053 * dy * dy + 0.299 * di * di + 0.1957 * dq * dq) > limit) * 255

    out = ImageMath.lambda_eval(expression, r1=r1, g1=g1, b1=b1, r2=r2, g2=g2, b2=b2)
    return out.convert("L")


def paint(img, rects, fill=MASK_FILL):
    """Fill each [x, y, w, h] with one flat colour, on a copy.

    Both sides of a comparison get the same fill, so whatever is under a mask
    cannot reach the verdict. This is how a canvas whose clock never stops is
    kept from turning every state red.
    """
    if not rects:
        return img
    out = img.copy()
    draw = ImageDraw.Draw(out)
    for x, y, w, h in rects:
        if w <= 0 or h <= 0:
            continue
        draw.rectangle([x, y, x + w - 1, y + h - 1], fill=fill)
    return out


def ratio(img_a, img_b, threshold, rects=()):
    """(count, share) of differing pixels. runner.py calls this per settle frame."""
    mask = differing(paint(img_a, rects), paint(img_b, rects), threshold)
    count = sum(mask.histogram()[1:])
    total = mask.size[0] * mask.size[1]
    return count, (count / total if total else 0.0)


def write_diff(img_new, mask, out_path):
    """Dim the new frame and paint the differing pixels solid red."""
    base = img_new.convert("RGB").point(lambda v: v // 4)
    base.paste(Image.new("RGB", base.size, (255, 0, 0)), (0, 0), mask)
    out_path = pathlib.Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    base.save(out_path)
    return out_path


def compare_files(baseline_path, actual_path, threshold, max_diff_ratio,
                  rects=(), diff_path=None):
    """Compare two PNGs on disk. Never raises on a mismatch: it reports one."""
    with Image.open(baseline_path) as raw_a, Image.open(actual_path) as raw_b:
        a = raw_a.convert("RGB")
        b = raw_b.convert("RGB")
    if a.size != b.size:
        return {"verdict": "fail", "reason": f"size {a.size} vs {b.size}",
                "diff_pixels": b.size[0] * b.size[1], "diff_ratio": 1.0, "diff": None}
    mask = differing(paint(a, rects), paint(b, rects), threshold)
    count = sum(mask.histogram()[1:])
    total = b.size[0] * b.size[1]
    share = count / total if total else 0.0
    verdict = "pass" if share <= max_diff_ratio else "fail"
    written = None
    if verdict == "fail" and diff_path is not None:
        written = str(write_diff(b, mask, diff_path))
    return {"verdict": verdict, "reason": None, "diff_pixels": count,
            "diff_ratio": share, "diff": written}
