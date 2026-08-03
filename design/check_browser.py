#!/usr/bin/env python3
"""Browser mechanical gate: the checks that need a real layout, not a parse.

Why this exists. The house floor already demands four things that no static
script can see - no horizontal scroll at any width, no clickable text that
takes two lines, ambient motion stopped under prefers-reduced-motion, and no
JS errors on load - and until this file there was no script behind any of
them. The instruction was "eyeball each viewport", so every session that
needed the check wrote its own throwaway Playwright script, and each one
re-derived the same two mistakes. Both are encoded here as fixes:

  1. Two-line detection counts DISTINCT ROW POSITIONS, not client rects.
     Range.getClientRects() splits on font runs, so "\N{OPEN BOOK} 月次レポート"
     (emoji + CJK, two font runs, one line) returns two rects and a
     rect-counting check calls it a two-line control. Measured: both rects at
     y=429 in a 320px viewport. Rounding y and counting the distinct values
     keeps the real wraps and drops that whole class of false positive.

  2. The stillness check settles before it measures, and twice.
     A single "shoot, wait, shoot" comparison reported a still page as moving
     on 2 of 5 runs of the same file, with a later pixel diff of zero. The
     first frame was being caught mid-first-paint. Here the page must first
     produce two identical consecutive frames, and a difference is re-tested
     once before it is reported.

Exit codes:
  0  every check passed
  1  a check failed - that is a defect in the view
  3  could not run (no playwright, no chromium). Nothing was measured.

Screenshots are written to a run directory and its path is printed, so the
render evidence a ship needs comes out of the same command as the gate.
"""

import argparse
import json
import sys
import tempfile
from pathlib import Path

WIDTHS = [320, 360, 375, 414, 768, 1024, 1280, 1440, 1920, 2560]
NARROW = [320, 375, 414]

# One text node can produce several client rects for reasons that are not line
# breaks (a font-run change, a bidi run). Two lines means two row positions, so
# round the top edge and count the distinct values. TOLERANCE absorbs the
# sub-pixel drift between rects that sit on the same baseline.
TOLERANCE = 3

TWO_LINE = """() => {
  const out = [];
  const sel = 'a,button,[role=button],label,summary';
  document.querySelectorAll(sel).forEach(e => {
    const nodes = [...e.childNodes].filter(n => n.nodeType === 3 && n.textContent.trim());
    if (!nodes.length) return;
    const range = document.createRange();
    const rows = [];
    nodes.forEach(n => {
      range.selectNodeContents(n);
      [...range.getClientRects()].forEach(r => {
        if (r.width < 1 || r.height < 1) return;
        if (!rows.some(y => Math.abs(y - r.top) <= %d)) rows.push(r.top);
      });
    });
    if (rows.length > 1) {
      out.push({text: (e.textContent || '').trim().slice(0, 40), rows: rows.length});
    }
  });
  return out;
}""" % TOLERANCE

OVERFLOW = "() => document.documentElement.scrollWidth - document.documentElement.clientWidth"


def _bbox(a, b):
    """Where the two frames differ, when Pillow is here to say. Returns None if
    they are identical, the string 'differs' if we cannot be more precise."""
    if a == b:
        return None
    try:
        import io

        from PIL import Image, ImageChops
    except ImportError:
        return "differs (install Pillow for the changed region)"
    try:
        ia = Image.open(io.BytesIO(a)).convert("RGB")
        ib = Image.open(io.BytesIO(b)).convert("RGB")
    except Exception:  # noqa: BLE001 - a frame we cannot open is still a difference
        return "differs (a frame could not be read)"
    if ia.size != ib.size:
        return f"size changed {ia.size} -> {ib.size}"
    box = ImageChops.difference(ia, ib).getbbox()
    return None if box is None else f"changed region {box}"


def _settle(page, shots, limit=6, wait=350):
    """Shoot until two consecutive frames agree, so the stillness test never
    measures a page that has not finished its first paint. Returns the settled
    frame, or the last one if it never settled."""
    prev = page.screenshot()
    for _ in range(limit):
        page.wait_for_timeout(wait)
        cur = page.screenshot()
        shots.append(cur)
        if cur == prev:
            return cur, True
        prev = cur
    return prev, False


def check(url, out_dir, ready_ms):
    from playwright.sync_api import sync_playwright

    findings = []
    notes = []
    saved = []

    with sync_playwright() as pw:
        try:
            browser = pw.chromium.launch()
        except Exception as exc:  # noqa: BLE001 - the message is the finding
            print(f"could not launch chromium: {exc}", file=sys.stderr)
            print("  install it with: python3 -m playwright install chromium", file=sys.stderr)
            return None

        errors = []
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(url)
        page.wait_for_timeout(ready_ms)

        for w in WIDTHS:
            page.set_viewport_size({"width": w, "height": 900})
            page.wait_for_timeout(300)
            over = page.evaluate(OVERFLOW)
            if over > 0:
                findings.append(("H-OVERFLOW", f"{over}px of horizontal scroll at {w}px wide"))

        for w in NARROW:
            page.set_viewport_size({"width": w, "height": 812})
            page.wait_for_timeout(300)
            for hit in page.evaluate(TWO_LINE):
                findings.append(("TWO-LINE-CONTROL",
                                 f"{hit['rows']} lines at {w}px: {hit['text']!r}"))

        page.set_viewport_size({"width": 1440, "height": 900})
        page.wait_for_timeout(300)
        shot = out_dir / "view-1440.png"
        shot.write_bytes(page.screenshot(full_page=True))
        saved.append(shot)
        page.close()

        # Ambient motion. A page is allowed to move on interaction; what the
        # floor forbids is motion nobody asked for, so nothing is clicked here.
        quiet = browser.new_page(viewport={"width": 1280, "height": 900},
                                 reduced_motion="reduce")
        quiet.on("pageerror", lambda e: errors.append(str(e)))
        quiet.goto(url)
        quiet.wait_for_timeout(ready_ms)
        frames = []
        first, settled = _settle(quiet, frames)
        if not settled:
            notes.append("never produced two identical consecutive frames")
        quiet.wait_for_timeout(2500)
        second = quiet.screenshot()
        delta = _bbox(first, second)
        if delta is not None:
            quiet.wait_for_timeout(2500)
            third = quiet.screenshot()
            delta = _bbox(second, third)
            if delta is not None:
                findings.append(("REDUCED-MOTION", f"still moving with reduce set: {delta}"))
        still = out_dir / "reduced-motion.png"
        still.write_bytes(second)
        saved.append(still)
        quiet.close()

        browser.close()

    # The page is loaded twice (once to measure, once with reduce set), so the
    # same throw arrives twice. Report the fault, not the number of loads.
    seen = []
    for e in errors:
        if e not in seen:
            seen.append(e)
    for e in seen[:6]:
        findings.append(("PAGE-ERROR", e[:200]))
    return findings, notes, saved


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("file", help="a local HTML file, or an http(s) URL")
    ap.add_argument("--out", default=None,
                    help="where the screenshots go (default: a temp run dir)")
    ap.add_argument("--ready-ms", type=int, default=1500,
                    help="how long to let the page finish before measuring")
    ap.add_argument("--json", action="store_true", help="machine-readable output")
    args = ap.parse_args()

    target = args.file
    if not target.startswith(("http://", "https://", "file://")):
        path = Path(target).resolve()
        if not path.exists():
            print(f"No such file: {target}", file=sys.stderr)
            sys.exit(2)
        target = path.as_uri()

    try:
        import playwright  # noqa: F401
    except ImportError:
        print("playwright is not installed for this interpreter. Nothing was measured.",
              file=sys.stderr)
        print("  python3 -m pip install playwright && python3 -m playwright install chromium",
              file=sys.stderr)
        sys.exit(3)

    out_dir = Path(args.out) if args.out else Path(tempfile.mkdtemp(prefix="design-browser-"))
    out_dir.mkdir(parents=True, exist_ok=True)

    result = check(target, out_dir, args.ready_ms)
    if result is None:
        sys.exit(3)
    findings, notes, saved = result

    if args.json:
        print(json.dumps({
            "findings": [{"rule": r, "detail": d} for r, d in findings],
            "notes": notes,
            "capture": [str(p) for p in saved],
        }, indent=1))
    else:
        for rule, detail in findings:
            print(f"[fail] {rule}: {detail}")
        for n in notes:
            print(f"[note] {n}")
        if not findings:
            print(f"no browser findings "
                  f"({len(WIDTHS)} widths, {len(NARROW)} narrow, reduce, page errors)")
        print(f"capture: {out_dir}")

    sys.exit(1 if findings else 0)


if __name__ == "__main__":
    main()
