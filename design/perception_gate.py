#!/usr/bin/env python3
"""Perception gate: does the view read the way it was built to read?

Every other gate in this directory measures a proxy on the artifact in isolation -
contrast ratio, heading order, palette separation. None of them measures whether
the thing was UNDERSTOOD faster, which is the actual objective function. A view can
pass every check and still lead with a footnote.

This gate measures the one thing that can be measured about comprehension without a
human: the delta between what the builder INTENDED the view to say at a glance and
what a reader actually takes from it at a glance.

Three properties make it work, and all three are load-bearing:

1. The reviewer must not be the builder. A model grading its own output
   rationalizes it: it looks at its own overlapping headline and calls it fine.
   So this script does not judge. It produces artifacts and a prompt, and the
   caller dispatches a FRESH agent that has never seen the source.
2. The reviewer sees a degraded image, not the HTML. Blurred past readability, the
   only thing left is the visual hierarchy. If the topic, the priority, and the
   entry point survive the blur, layer one is doing its job; if they do not, the
   view depends entirely on the reader reading it, which is the failure this whole
   design unit exists to prevent.
3. The intent is declared BEFORE the review, so the comparison is falsifiable. The
   builder writes down what the eye should land on; the reviewer says where it
   actually lands; the delta is the finding. Without a pre-declared intent this
   degenerates into asking a model whether a picture looks nice.

Scope, stated honestly: this reaches the ENCODING level only. If a view is legible,
fast, and still does not help, the failure is in the abstraction - the view answers
a question nobody asked - and that level has no immediate validation at all. It can
only be tested by using the view for real work. See design/forms.md.

Two limits found by running it, both worth knowing before trusting a verdict:

- It is weak on a TEMPLATE. A template's placeholder content is uniform by
  construction, so containers that would carry different real content look
  identical, and a reviewer correctly reports "these read as peers with no
  ranking". That finding may be about the placeholders rather than about the
  design. Run it on a view with real content; on a template, treat repeated-block
  complaints as unproven.
- Do not let it become a per-view iteration loop. Three rounds on one template
  moved the entry and the priority but never resolved two findings, because those
  two were design facts and not tuning targets. If a finding survives two
  revisions, stop revising: generalise it into the forbidden ledger and let the
  next view start better. Per-view iteration is the exact cost this whole unit
  exists to remove.

Requires: chromium on PATH (or --browser), and Pillow.

Usage:
    # 1. builder declares intent and renders
    python3 perception_gate.py view.html \\
        --subject "the install pipeline's failure modes" \\
        --focus "the three red failure states in the middle column" \\
        --entry "the big title top-left"

    # 2. dispatch a fresh agent with the printed prompt and the blurred PNG
    # 3. compare its answers to the intent block
"""

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

try:
    from PIL import Image, ImageFilter
except ImportError:
    print("perception_gate.py needs Pillow: pip install Pillow", file=sys.stderr)
    sys.exit(2)

# Blur radius as a fraction of image width. Tuned so 12-16px body text becomes
# unreadable while block structure, weight and colour survive. Not a measured
# constant - adjust if your views run much denser or much larger.
BLUR_FRACTION = 0.006
SQUINT_WIDTH = 240  # thumbnail width for the "across the room" pass

# Chrome refuses to make a window narrower than this, headless included, and it does
# so SILENTLY: --window-size=375,812 lays the page out at 500 CSS px and then writes a
# 375-wide screenshot, so the file is a crop of a wider layout. Measured 2026-08-03 on
# Chrome/macOS with a probe page that paints its own innerWidth: the request was 375
# and the page read 500.
#
# That is a lie the gate cannot survive. Every mobile run below this floor produced a
# render whose right-hand content was cut off, and a blind reviewer correctly reported
# "the title is clipped, content overflows the viewport" about a page that has no
# overflow at 320, 375, 414 or 768 - a false defect indistinguishable from a real one.
#
# So below the floor we do not screenshot the page directly. We put it in an iframe of
# exactly the requested width inside a wider window and crop to that width. The iframe
# gets a true narrow viewport, so media queries, wrapping and any real overflow are the
# ones the page would show on a device.
MIN_WINDOW_WIDTH = 500

FRAME_WRAPPER = """<!doctype html><meta charset="utf-8">
<style>html,body{{margin:0;padding:0;background:#fff;overflow:hidden}}
iframe{{border:0;display:block;width:{w}px;height:{h}px}}</style>
<iframe src="{uri}"></iframe>
"""


def _works(path):
    """A path on PATH is not proof of a working browser.

    Homebrew leaves a `chromium` shim that execs an app bundle which may not be
    installed; it resolves through `which` and then fails at run time. Probe with
    --version rather than trusting the lookup.
    """
    try:
        r = subprocess.run([path, "--version"], capture_output=True, timeout=20)
        return r.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def find_browser(explicit=None):
    if explicit:
        return explicit
    candidates = [shutil.which(n) for n in
                  ("chromium", "google-chrome", "chrome", "chromium-browser")]
    candidates += ["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
                   "/Applications/Chromium.app/Contents/MacOS/Chromium",
                   "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"]
    for path in candidates:
        if path and Path(path).exists() and _works(path):
            return path
    return None


def render(html_path, out_png, browser, width, height, timeout=45):
    """Screenshot the page at a TRUE viewport width of `width`.

    Headless Chrome does not reliably exit after --screenshot: it writes the file
    and then keeps running. Waiting for a clean exit therefore hangs even though the
    render succeeded. So poll for the artifact and kill the process once it has
    stopped growing, and treat "file exists" rather than "exit code 0" as success.

    Below MIN_WINDOW_WIDTH the page is wrapped in an iframe of the requested width and
    the shot is cropped back down; see that constant for why a direct shot is wrong.
    """
    out = Path(out_png)
    if out.exists():
        out.unlink()
    url = Path(html_path).resolve().as_uri()
    narrow = width < MIN_WINDOW_WIDTH
    window_w = max(width, MIN_WINDOW_WIDTH)
    with tempfile.TemporaryDirectory() as profile:
        if narrow:
            wrapper = Path(profile) / "_viewport.html"
            wrapper.write_text(FRAME_WRAPPER.format(w=width, h=height, uri=url),
                               encoding="utf-8")
            url = wrapper.as_uri()
        cmd = [browser, "--headless=new", "--disable-gpu", "--hide-scrollbars",
               "--no-first-run", "--no-default-browser-check", f"--user-data-dir={profile}",
               f"--screenshot={out_png}", f"--window-size={window_w},{height}", url]
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        stable, last = 0, -1
        for _ in range(timeout * 4):
            if proc.poll() is not None:
                break
            if out.exists():
                size = out.stat().st_size
                stable = stable + 1 if size == last and size > 0 else 0
                last = size
                if stable >= 3:          # unchanged for ~0.75s: the write is done
                    break
            time.sleep(0.25)
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
        err = (proc.stderr.read().decode("utf-8", "replace") if proc.stderr else "")
    if not out.exists() or out.stat().st_size == 0:
        print(err[-1500:] or "browser produced no screenshot", file=sys.stderr)
        return False
    if narrow:
        img = Image.open(out).convert("RGB")
        img.crop((0, 0, min(width, img.width), min(height, img.height))).save(out)
        print(f"  narrow render: page framed at {width}px inside a {window_w}px window, "
              f"then cropped. Chrome will not open a window under {MIN_WINDOW_WIDTH}px.")
    return True


def degrade(src_png, blur_png, squint_png):
    img = Image.open(src_png).convert("RGB")
    radius = max(2.0, img.width * BLUR_FRACTION)
    img.filter(ImageFilter.GaussianBlur(radius)).save(blur_png)
    ratio = SQUINT_WIDTH / img.width
    img.resize((SQUINT_WIDTH, max(1, int(img.height * ratio))),
               Image.Resampling.LANCZOS).save(squint_png)
    return radius


REVIEWER_PROMPT = """\
You are reviewing a view you did NOT build. Do not look for the source; you are not
given it, and finding it would defeat the purpose.

You are shown two degraded images of the same page:
  {blur}   - blurred past the point where any text can be read
  {squint} - shrunk to thumbnail size

Text is deliberately unreadable. That is the test. What remains is the visual
hierarchy: block structure, weight, density, colour, and where the eye is pulled.
Do not try to guess the words. Do not squint at pixels to recover letters. If you
find yourself reconstructing text, stop - the answer to that question is "I cannot
tell", and that is a valid and useful finding.

Answer these four, briefly and without hedging:

1. ENTRY. Where does your eye land FIRST? Name the position and the visual reason
   (size, weight, colour, isolation, position).
2. PRIORITY. What appears to be the single most important element, and what appears
   secondary? Rank the top three regions.
3. TOPIC. What kind of thing is this page about? You cannot read it, so answer at
   the level the blur supports: is it a comparison, a sequence, a hierarchy, a
   single figure, a dense reference, a narrative? Say "cannot tell" if the shape
   does not commit.
4. REPULSION. Does anything make you want to look away? Uniform grey mush, a wall
   with no entry point, a busy region competing with the focus, boxes of equal
   weight with no hierarchy.

Then one line: if this page is meant to be understood at a glance, does its shape
help or does the reader have to start reading to find out what matters?

Return your answers as plain text. Your answers ARE the return value; do not
address a human.
"""


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("file")
    ap.add_argument("--subject", required=True, help="what the view is about, in one phrase")
    ap.add_argument("--focus", required=True, help="what the eye SHOULD be pulled to")
    ap.add_argument("--entry", required=True, help="where the eye SHOULD land first")
    ap.add_argument("--shape", default="",
                    help="the structural shape you intended (comparison, sequence, "
                         "hierarchy, dense reference, narrative). See design/forms.md")
    ap.add_argument("--outdir", default=None)
    ap.add_argument("--browser", default=None)
    ap.add_argument("--width", type=int, default=1280)
    ap.add_argument("--height", type=int, default=1024)
    args = ap.parse_args()

    src = Path(args.file)
    if not src.exists():
        print(f"No such file: {src}", file=sys.stderr)
        sys.exit(2)

    browser = find_browser(args.browser)
    if not browser:
        print("No chromium/chrome found. Install one or pass --browser PATH.", file=sys.stderr)
        sys.exit(2)

    outdir = Path(args.outdir) if args.outdir else src.parent / f"{src.stem}.perception"
    outdir.mkdir(parents=True, exist_ok=True)
    shot = outdir / "render.png"
    blur = outdir / "blurred.png"
    squint = outdir / "squint.png"

    print(f"rendering with {browser} at {args.width}x{args.height} ...")
    if not render(src, shot, browser, args.width, args.height):
        sys.exit(1)
    radius = degrade(shot, blur, squint)
    print(f"  {shot}\n  {blur}  (gaussian r={radius:.1f})\n  {squint}  (w={SQUINT_WIDTH})")

    intent = {"file": str(src), "subject": args.subject, "focus": args.focus,
              "entry": args.entry, "shape": args.shape}
    (outdir / "intent.json").write_text(json.dumps(intent, indent=2, ensure_ascii=False))

    print("\n" + "=" * 72)
    print("INTENT (declared by the builder, withheld from the reviewer)")
    print("=" * 72)
    for k in ("subject", "focus", "entry", "shape"):
        if intent[k]:
            print(f"  {k:<8} {intent[k]}")

    print("\n" + "=" * 72)
    print("REVIEWER PROMPT - dispatch a FRESH agent with this and the two images")
    print("=" * 72)
    print(REVIEWER_PROMPT.format(blur=blur, squint=squint))

    print("=" * 72)
    print("SCORING - compare the reviewer's answers to the intent above")
    print("=" * 72)
    print("""\
  ENTRY mismatch     -> the eye lands somewhere you did not intend. The most common
                        cause is a large decorative element outweighing the real lead.
  PRIORITY inversion -> something secondary reads as primary. Fix by weight and
                        isolation, not by adding emphasis to the intended focus.
  TOPIC "cannot tell"-> the shape does not commit. Often correct to accept for a
                        dense reference; a failure for anything meant to be grasped.
  SHAPE mismatch     -> the reviewer reads a different structure than you built (a
                        sequence read as a comparison). This is the serious one: the
                        layout is asserting a structure that is not true.
  REPULSION reported -> fix that before anything else. Do not add explanation to a
                        surface that repels; the reader never reaches the explanation.

  A pass is: entry matches, priority order matches, shape matches, no repulsion.
  Anything else is a finding, and a finding that generalises belongs in the
  forbidden ledger in harness/global/reference/visual-design.md, not in a one-off fix.""")


if __name__ == "__main__":
    main()
