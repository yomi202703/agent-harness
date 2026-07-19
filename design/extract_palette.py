#!/usr/bin/env python3
"""
Extract a five-role palette from a reference image, then gate it.

Why this exists: the owner cannot author a look from scratch (negative taste,
not positive), so an external reference is the sanctioned starting point for any
surface that must not use the house register - a page living inside someone
else's brand context, or a subject whose own materials set the palette. This is
the reference-first path named in docs/decisions/2026-07-19-tastemaker-adoption.

What it does NOT do: it does not pick a look for you, and it never becomes the
house default. It samples what is actually in the image, assigns five roles, and
then runs both gates that stand in for design judgement here:

  1. WCAG contrast (design/check_contrast.py) - hard gate, computed not eyeballed.
  2. The anti-cluster filter from visual-design.md's forbidden ledger - warns when
     the extracted palette lands in a generic AI-design cluster. An extracted
     palette can be perfectly legible and still be the look everyone has seen.

Exit code is nonzero if the contrast gate fails, so this can sit in a pipeline.
Cluster hits warn rather than block: the reference may genuinely be that palette
(a real brand), and that is the owner's call, not the script's.

Usage:
    python3 extract_palette.py reference.png
    python3 extract_palette.py reference.jpg --css        # emit a token block
    python3 extract_palette.py reference.png --colors 12  # sample more deeply
"""

import argparse
import colorsys
import sys

from check_contrast import AA_LARGE_OR_UI, AA_NORMAL, ratio, report

try:
    from PIL import Image
except ImportError:
    print("extract_palette.py needs Pillow: pip install Pillow", file=sys.stderr)
    sys.exit(2)


def _hex(rgb):
    return "{:02x}{:02x}{:02x}".format(*rgb)


def _hsv(rgb):
    h, s, v = colorsys.rgb_to_hsv(*(c / 255 for c in rgb))
    return h * 360, s, v


def _relative_luminance(rgb):
    # Reuse the WCAG math by going through the shared ratio() against black.
    return ratio(_hex(rgb), "000000") - 0.05


def sample(path, n_colors):
    """Dominant colours with their share of the image, most common first."""
    img = Image.open(path).convert("RGB")
    img.thumbnail((400, 400))  # speed; colour distribution survives downsampling
    quantized = img.quantize(colors=n_colors, method=Image.Quantize.MEDIANCUT)
    palette = quantized.getpalette()
    counts = quantized.getcolors()
    if not palette or not counts:
        raise ValueError(f"could not read colours out of {path}")
    total = sum(count for count, _ in counts)
    out = []
    for count, idx in sorted(counts, reverse=True):
        if not isinstance(idx, int):
            continue  # a non-paletted result yields raw tuples; nothing to index
        rgb = tuple(palette[idx * 3:idx * 3 + 3])
        out.append({"rgb": rgb, "hex": _hex(rgb), "share": count / total})
    return out


def assign_roles(colors):
    """Map sampled colours onto the five roles check_contrast understands.

    Deliberately simple and inspectable: extremes for ground and text, chroma
    for the colour roles. A reference image is a starting point the model adapts
    per subject, so a clever assignment would be false precision.
    """
    by_lum = sorted(colors, key=lambda c: _relative_luminance(c["rgb"]))
    darkest, lightest = by_lum[0], by_lum[-1]

    # The ground and the text colour are already spoken for. Letting either fall
    # through into primary/accent produced a self-comparison (text against a fill
    # of the same colour, 1.00:1) that read as a contrast failure but was really a
    # role-assignment bug - a reference whose darkest colour is also its most
    # saturated is the common case, not an edge case.
    spoken_for = {darkest["hex"], lightest["hex"]}
    chromatic = sorted(
        (c for c in colors
         if _hsv(c["rgb"])[1] >= 0.18 and c["hex"] not in spoken_for),
        key=lambda c: _hsv(c["rgb"])[1],
        reverse=True,
    )
    # Primary is a solid fill (it needs a readable label), accent is for links
    # and small pops. Give primary the more saturated, darker of the two.
    if len(chromatic) >= 2:
        primary, accent = sorted(chromatic[:2], key=lambda c: _relative_luminance(c["rgb"]))
    elif chromatic:
        primary = accent = chromatic[0]
    else:
        primary = accent = by_lum[len(by_lum) // 2]

    secondary = max(
        (c for c in colors if c not in (darkest, lightest, primary, accent)),
        key=lambda c: c["share"],
        default=lightest,
    )

    return {
        "text": darkest["hex"],
        "bg": lightest["hex"],
        "primary": primary["hex"],
        "secondary": secondary["hex"],
        "accent": accent["hex"],
    }


def cluster_warnings(roles):
    """The anti-cluster line from visual-design.md, applied mechanically.

    Catches the three named clusters. Heuristic by nature: a miss here does not
    mean the palette is fresh, it means this crude filter did not catch it.
    """
    warnings = []
    bg = tuple(int(roles["bg"][i:i + 2], 16) for i in (0, 2, 4))
    bg_h, bg_s, bg_v = _hsv(bg)
    acc_h, acc_s, acc_v = _hsv(tuple(int(roles["accent"][i:i + 2], 16) for i in (0, 2, 4)))
    pri_h, pri_s, _ = _hsv(tuple(int(roles["primary"][i:i + 2], 16) for i in (0, 2, 4)))

    warm_ground = bg_v > 0.9 and 20 <= bg_h <= 70 and bg_s > 0.03
    warm_accent = 10 <= acc_h <= 55 and acc_s > 0.3
    if warm_ground and warm_accent:
        warnings.append(
            "cream ground + warm accent: the cream + serif + terracotta cluster. "
            "Cool the accent or drop the ground's warmth toward a warm grey."
        )

    if all(235 <= h <= 295 for h in (acc_h, pri_h)) and acc_s > 0.4 and pri_s > 0.4:
        warnings.append(
            "indigo/purple primary AND accent: the default-gradient family. "
            "Move one of the two off that band."
        )

    if bg_v < 0.12 and acc_s > 0.75 and acc_v > 0.8:
        warnings.append(
            "near-black ground + one lone acid accent. Give state colours real "
            "presence so a single colour is not the only thing alight."
        )

    return warnings


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("image", help="reference image (png, jpg, ...)")
    ap.add_argument("--colors", type=int, default=8,
                    help="how many colours to quantize to (default 8)")
    ap.add_argument("--css", action="store_true",
                    help="also emit a :root token block to paste into the surface")
    args = ap.parse_args()

    try:
        colors = sample(args.image, args.colors)
    except FileNotFoundError:
        print(f"No such image: {args.image}", file=sys.stderr)
        sys.exit(2)

    roles = assign_roles(colors)

    print(f"Sampled from {args.image} ({args.colors} colours):")
    for c in colors:
        print(f"  #{c['hex']}  {c['share'] * 100:5.1f}%")

    print("\nProposed roles:")
    for k in ("text", "bg", "primary", "secondary", "accent"):
        print(f"  {k:<10} #{roles[k]}")

    print("\nContrast gate:")
    ok = report("body text / background", roles["text"], roles["bg"], AA_NORMAL)
    white_ok = report("white label / primary fill", "ffffff", roles["primary"], AA_NORMAL)
    dark_ok = report(f"text ({roles['text']}) / primary fill", roles["text"], roles["primary"], AA_NORMAL)
    if not (white_ok or dark_ok):
        print(f"  -> NEITHER white nor #{roles['text']} is readable on primary "
              f"#{roles['primary']}: darken or lighten primary, do not just pick a label colour.")
    ok &= (white_ok or dark_ok)
    ok &= report("primary / background (UI floor)", roles["primary"], roles["bg"], AA_LARGE_OR_UI)
    ok &= report("accent / background (UI floor)", roles["accent"], roles["bg"], AA_LARGE_OR_UI)

    warnings = cluster_warnings(roles)
    print("\nAnti-cluster filter:")
    if warnings:
        for w in warnings:
            print(f"  [CLUSTER] {w}")
        print("  Not a hard failure: the reference may genuinely be this palette. "
              "Owner's call, but say the cluster out loud before shipping it.")
    else:
        print("  [ok] no named cluster matched (a crude filter - it is not proof of freshness)")

    if args.css:
        print("\n/* paste into the surface; adapt per subject, do not ship raw */")
        print(":root {")
        print(f"  --ink:   #{roles['text']};")
        print(f"  --bg:    #{roles['bg']};")
        print(f"  --card:  #{roles['secondary']};")
        print(f"  --accent:      #{roles['accent']};")
        print(f"  --accent-fill: #{roles['primary']};")
        print("}")

    if not ok:
        print("\nContrast gate FAILED. Fix the failing pairings before using this palette.")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
