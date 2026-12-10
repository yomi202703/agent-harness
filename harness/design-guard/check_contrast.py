#!/usr/bin/env python3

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
        print("check_contrast.py: give two hex colors, or --palette followed by role=hex pairs", file=sys.stderr)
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
            print(f"--palette requires at least text= and bg=, and misses {missing}", file=sys.stderr)
            sys.exit(1)

        all_pass &= report("body text / background", roles["text"], roles["bg"], AA_NORMAL)

        if "primary" in roles:
            white_ok = report("white label / primary fill", "ffffff", roles["primary"], AA_NORMAL)
            dark_ok = report(f"dark text ({roles['text']}) / primary fill", roles["text"], roles["primary"], AA_NORMAL)
            if not (white_ok or dark_ok):
                print(f"  -> NEITHER white nor {roles['text']} text is readable on primary #{roles['primary']}: adjust primary, do not just pick a label color and hope.")
            all_pass &= (white_ok or dark_ok)
            all_pass &= report("primary / background (visibility, UI-component floor)", roles["primary"], roles["bg"], AA_LARGE_OR_UI)

        if "accent" in roles:
            all_pass &= report("accent / background (visibility + hyperlink-text floor)", roles["accent"], roles["bg"], AA_LARGE_OR_UI)
    else:
        ui_mode = "--ui" in args
        pair = [a for a in args if a != "--ui"]
        if len(pair) != 2:
            print(
                "usage: `check_contrast.py <hex1> <hex2>`, `check_contrast.py --ui <hex1> <hex2>` or "
                "`check_contrast.py --palette text=.. bg=.. primary=.. accent=..`",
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
