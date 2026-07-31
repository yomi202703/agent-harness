#!/usr/bin/env python3
"""
WCAG contrast ratio checker for two hex colors, or a whole palette at once.

Why this exists: a palette (hand-picked, extracted from a reference image, or a
brand color) can look fine as a swatch and still fail contrast once it is used as
text-on-background or a button label. The easy miss is checking only body text on
background: a primary/accent color can pass that and still be illegible as a
button fill with a white label. This checks pairs against the real WCAG math
instead of eyeballing (house style: contrast is computed, not eyeballed).

Usage:
    # single pair (body-text floor 4.5:1 - the default, unchanged)
    python3 check_contrast.py 050315 fbfbfe
    python3 check_contrast.py "#050315" "#FBFBFE"

    # single pair at the non-text floor 3:1 (UI component boundaries, large text,
    # icons, focus rings - not body text on a background)
    python3 check_contrast.py --ui e9ebee f8f9fb
    python3 check_contrast.py e9ebee f8f9fb --ui

    # a five-role palette at once (checks text/bg, white-on-primary,
    # dark-text-on-primary, primary/bg visibility, accent/bg visibility)
    python3 check_contrast.py --palette text=050315 bg=fbfbfe primary=2f27ce \
        secondary=dedcff accent=433bff

Exit code is nonzero if any checked pairing fails its floor.
"""

import sys

AA_NORMAL = 4.5
AA_LARGE_OR_UI = 3.0


def _linearize(c):
    c = c / 255
    return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4


def _luminance(hex_color):
    hex_color = hex_color.lstrip("#")
    if len(hex_color) != 6:
        raise ValueError(f"expected a 6-digit hex color, got {hex_color!r}")
    r, g, b = (int(hex_color[i:i + 2], 16) for i in (0, 2, 4))
    return 0.2126 * _linearize(r) + 0.7152 * _linearize(g) + 0.0722 * _linearize(b)


def ratio(hex1, hex2):
    l1, l2 = _luminance(hex1), _luminance(hex2)
    l1, l2 = max(l1, l2), min(l1, l2)
    return (l1 + 0.05) / (l2 + 0.05)


def report(label, hex1, hex2, floor=AA_NORMAL):
    r = ratio(hex1, hex2)
    status = "PASS" if r >= floor else "FAIL"
    print(f"[{status}] {label}: {r:.2f}:1 (floor {floor}:1) : #{hex1.lstrip('#')} vs #{hex2.lstrip('#')}")
    return r >= floor


def main():
    args = sys.argv[1:]
    if not args:
        print(__doc__, file=sys.stderr)
        sys.exit(1)

    all_pass = True

    if args[0] == "--palette":
        roles = {}
        for kv in args[1:]:
            if "=" not in kv:
                print(f"Bad --palette argument (expected role=hex): {kv}", file=sys.stderr)
                sys.exit(1)
            k, v = kv.split("=", 1)
            roles[k] = v.lstrip("#")

        missing = {"text", "bg"} - roles.keys()
        if missing:
            print(f"--palette requires at least text= and bg=; missing {missing}", file=sys.stderr)
            sys.exit(1)

        all_pass &= report("body text / background", roles["text"], roles["bg"], AA_NORMAL)

        # Primary is treated as a solid fill (main CTAs), so it needs a label
        # color that is actually readable on it. Whichever of white / dark-text
        # passes is the one to use for button labels.
        if "primary" in roles:
            white_ok = report("white label / primary fill", "ffffff", roles["primary"], AA_NORMAL)
            dark_ok = report(f"dark text ({roles['text']}) / primary fill", roles["text"], roles["primary"], AA_NORMAL)
            if not (white_ok or dark_ok):
                print(f"  -> NEITHER white nor {roles['text']} text is readable on primary #{roles['primary']}: adjust primary, do not just pick a label color and hope.")
            all_pass &= (white_ok or dark_ok)
            all_pass &= report("primary / background (visibility, UI-component floor)", roles["primary"], roles["bg"], AA_LARGE_OR_UI)

        # Accent's role (links, highlights, small pops, not a solid fill) needs
        # only the lighter UI-component / large-text floor against the background.
        if "accent" in roles:
            all_pass &= report("accent / background (visibility + hyperlink-text floor)", roles["accent"], roles["bg"], AA_LARGE_OR_UI)
    else:
        # Optional non-text flag: 3:1 floor for UI boundaries / large text / icons
        # / focus rings. Flag may sit before or after the two hex values. Default
        # with no flag stays body-text floor 4.5:1 exactly as before.
        ui_mode = "--ui" in args
        pair = [a for a in args if a != "--ui"]
        if len(pair) != 2:
            print(
                "Usage: check_contrast.py <hex1> <hex2>\n"
                "       check_contrast.py --ui <hex1> <hex2>\n"
                "       check_contrast.py --palette text=.. bg=.. primary=.. accent=..",
                file=sys.stderr,
            )
            sys.exit(1)
        if ui_mode:
            all_pass = report(
                "given pair (UI boundary / large text / icon / focus-ring floor)",
                pair[0], pair[1], AA_LARGE_OR_UI,
            )
        else:
            all_pass = report("given pair", pair[0], pair[1], AA_NORMAL)

    sys.exit(0 if all_pass else 1)


if __name__ == "__main__":
    main()
