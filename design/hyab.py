#!/usr/bin/env python3
"""Perceptual separation between palette colours (OKLab HyAB).

The question check_contrast.py cannot answer. Contrast measures a colour against
its BACKGROUND: is this readable on that. This measures colours against EACH
OTHER: are these two distinguishable at all. Two colours can both clear contrast
against the ground and still be near-identical to one another, which makes the
channel carrying them convey nothing - a comprehension defect no contrast check
will ever surface.

Metric: OKLab with Ottosson's toe correction, HyAB distance |dLr| + sqrt(da^2+db^2),
ported from pixelmatch v7. Calibrated so black-to-white = 1.0, which the self-test
at the bottom of every run verifies. Chosen over CIEDE2000 because it is ~15 lines
instead of ~60 and needs no hue-rotation terms.

Roles, and why they exist: a naive all-pairs sweep produces false positives on
tokens that cannot co-occur. The house `--card` and `--paper` sit 0.024 apart,
which looks like a collision under a print-only premise for `--paper`. That premise
is correct for a print ground and wrong the moment a build uses the same token
(or `#fff`) as a screen fill on a card. A static file cannot know which, so role
holes are reported rather than silently passed: the pair still does not count as a
hard collision (exit stays driven by same-role pairs only), but the output names
the hole and the dual-use risk. This mirrors a real design linter that exempts a
border-radius equal to the element height, because a pill is intentional rather
than an off-scale value. Value alone says violation; value plus role says "maybe,
check the premise".

Usage:
    python3 hyab.py design/registers.css
    python3 hyab.py view.html --floor 0.04
    python3 hyab.py --pair 4c6ef5 3b5bde
"""

import argparse
import itertools
import re
import sys
from math import cbrt, sqrt

TOE_K1, TOE_K2 = 0.206, 0.03
TOE_K3 = (1 + TOE_K1) / (1 + TOE_K2)

# Default separation floor. Not a measured JND: the nearest published anchor is a
# CIEDE2000 threshold of 3 used by a stylesheet colour linter, which does not
# translate directly to HyAB. Treat as chosen and tune against real palettes.
DEFAULT_FLOOR = 0.03

# Tokens that never share a surface with the rest, so they are compared only
# within their own group. Extend deliberately; every entry here is a hole in the
# gate and needs a stated reason. Role-skipped pairs below the floor are reported
# as HOLE (not silent exempt): the static premise may be false for a given build.
ROLES = {
    "print": ({"--paper"},
              "print ground, @media print only - never co-occurs with screen grounds; "
              "if this token is used as a screen fill the collision is real and this "
              "gate cannot tell which"),
    "ink": ({"--accent-ink"},
            "text colour on --accent-fill only - never a fill or page ground, so never "
            "adjacent to a surface as one surface beside another; if a build paints this "
            "token as a fill the collision is real and this gate cannot tell which"),
    "state": ({"--ok", "--warn", "--danger"},
              "state colours: compared among themselves, and against grounds, but a "
              "state colour sitting near an accent is acceptable since they are read "
              "in different places"),
}


def _linearize(c):
    c /= 255
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def oklab(hex_color):
    h = hex_color.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    if len(h) != 6:
        raise ValueError(f"expected a 3- or 6-digit hex colour, got {hex_color!r}")
    r, g, b = (_linearize(int(h[i:i + 2], 16)) for i in (0, 2, 4))
    l_ = cbrt(0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b)
    m_ = cbrt(0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b)
    s_ = cbrt(0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b)
    lightness = 0.2104542553 * l_ + 0.7936177850 * m_ - 0.0040720468 * s_
    a = 1.9779984951 * l_ - 2.4285922050 * m_ + 0.4505937099 * s_
    b2 = 0.0259040371 * l_ + 0.7827717662 * m_ - 0.8086757660 * s_
    x = TOE_K3 * lightness - TOE_K1
    lr = 0.5 * (x + sqrt(x * x + 4 * TOE_K2 * TOE_K3 * lightness))
    return lr, a, b2


def hyab(c1, c2):
    l1, a1, b1 = oklab(c1)
    l2, a2, b2 = oklab(c2)
    return abs(l1 - l2) + sqrt((a1 - a2) ** 2 + (b1 - b2) ** 2)


def role_of(token):
    for role, (members, _) in ROLES.items():
        if token in members:
            return role
    return "surface"


def comparable(t1, t2):
    """Two tokens are compared only if they can appear on the same surface."""
    r1, r2 = role_of(t1), role_of(t2)
    if r1 == r2:
        return True
    # A state colour is read against the surface, so surface-vs-state matters.
    return {r1, r2} == {"surface", "state"}


def blocks(text):
    """Yield (label, [(token, hex), ...]) per CSS rule block.

    Grouping by block is what keeps registers from being compared against each
    other: two registers are ALLOWED to be similar, they are alternatives.
    """
    for selector, body in re.findall(r"([^{}]*)\{([^}]*)\}", text):
        toks = re.findall(r"(--[\w-]+)\s*:\s*(#[0-9a-fA-F]{3,8})\b", body)
        if len(toks) >= 2:
            label = " ".join(selector.split())
            label = re.sub(r"/\*.*?\*/", "", label).strip() or "(block)"
            yield label[:56], [(n, h[:7]) for n, h in toks]


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("file", nargs="?", help="CSS or HTML file with custom-property colours")
    ap.add_argument("--floor", type=float, default=DEFAULT_FLOOR)
    ap.add_argument("--pair", nargs=2, metavar=("HEX", "HEX"))
    ap.add_argument("--all-pairs", action="store_true",
                    help="ignore roles and compare every pair (shows what roles are hiding)")
    args = ap.parse_args()

    if args.pair:
        d = hyab(*args.pair)
        verdict = "COLLIDE" if d < args.floor else "ok"
        print(f"[{verdict}] {d:.4f}  #{args.pair[0].lstrip('#')} vs #{args.pair[1].lstrip('#')}"
              f"  (floor {args.floor})")
        sys.exit(1 if d < args.floor else 0)

    if not args.file:
        ap.error("give a file, or --pair HEX HEX")

    text = open(args.file, encoding="utf-8").read()
    collisions = holes = 0

    for label, toks in blocks(text):
        rows = []
        for (n1, h1), (n2, h2) in itertools.combinations(toks, 2):
            try:
                d = hyab(h1, h2)
            except ValueError:
                continue
            skip = not (args.all_pairs or comparable(n1, n2))
            rows.append((d, n1, h1, n2, h2, skip))
        if not rows:
            continue
        rows.sort(key=lambda r: r[0])
        print(f"\n--- {label}  ({len(toks)} colours)")
        shown = 0
        for d, n1, h1, n2, h2, skip in rows:
            if d >= args.floor and shown >= 2:
                continue
            if d < args.floor and skip:
                # Role skip is a stated hole, not a silent pass. Print it so a
                # build that violates the premise (e.g. --paper as a screen fill)
                # still surfaces the near-collision. Does not count as COLLIDE:
                # exit stays driven by same-role pairs only.
                holes += 1
                reason = ROLES[role_of(n1) if role_of(n1) != "surface" else role_of(n2)][1]
                print(f"  [HOLE   ] {d:.4f}  {n1} {h1} vs {n2} {h2}")
                print(f"            roles differ (premise may be false for this build): {reason}")
            elif d < args.floor:
                collisions += 1
                print(f"  [COLLIDE] {d:.4f}  {n1} {h1} vs {n2} {h2}")
            else:
                print(f"  [ok     ] {d:.4f}  {n1} {h1} vs {n2} {h2}")
            shown += 1

    self_test = hyab("000000", "ffffff")
    print(f"\nself-test: black-to-white = {self_test:.4f} (must be 1.0000)")
    if abs(self_test - 1.0) > 1e-6:
        print("  -> the port is wrong; do not trust any number above")
        sys.exit(2)
    summary = f"collisions below {args.floor}: {collisions}"
    if holes:
        summary += f" ({holes} role-hole(s) reported, not counted as collisions)"
    print(summary)
    sys.exit(1 if collisions else 0)


if __name__ == "__main__":
    main()
