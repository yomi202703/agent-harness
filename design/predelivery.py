#!/usr/bin/env python3
"""Pre-delivery self-check: run before handing any generated view back.

The point is to catch the model's own misses mechanically instead of spending an
owner strike on them. The owner has reliable negative taste and no positive taste,
so a strike is expensive and rare, and anything a script can catch first should
never reach one.

What this does NOT do is pass judgement. It runs the static gates, prints the
ledger checklist that has no script behind it, and tells you how to run the one
gate that needs a second agent. The verdict is yours to act on.

Three levels, deliberately separated, because they fail differently:

  MECHANICAL  check_contrast / check_structure / hyab / validate_svg.
              Objective. A failure here is a defect, full stop.
  CHECKLIST   the forbidden-ledger lines with no script behind them. You read
              these against your own view. Honest self-report expected: the
              value is entirely in whether you actually look.
  PERCEPTUAL  perception_gate + a fresh agent. The only one that measures
              anything about comprehension, and the only one that needs a
              second model, because grading your own output rationalizes it.

Usage:
    python3 design/predelivery.py view.html
    python3 design/predelivery.py view.html --palette text=14181d bg=e4e8ec \\
        primary=0d635c accent=0f766e
"""

import argparse
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent

# Ledger lines that have no script behind them and never will, because each needs
# to know what the content MEANS. Kept short on purpose: a checklist nobody reads
# is worse than no checklist. If a line here becomes mechanisable, move it into
# check_structure.py and delete it from this list.
CHECKLIST = [
    ("STRUCTURE ASSERTS THE TRUTH",
     "Serial steps as a chain, parallel work as a grid. Does the layout match the "
     "real concurrency, or is it claiming a structure the subject does not have?"),
    ("NO UNMEANT SEQUENCE CLAIM",
     "A vertical stack claims order; a grid claims independence. Audit the claims "
     "you did not intend to make - incidental grids of unrelated cards are the "
     "usual offender."),
    ("POSITION CARRIES MEANING",
     "For any node/arrow diagram: permute the node positions. If it is still "
     "equally true, position encoded nothing and the diagram is filler."),
    ("ONE BORDER LEVEL",
     "Borders at exactly one nesting level; the others grounded by fill and "
     "spacing. Equal frames at every level carry zero grouping information."),
    ("STATE COLOUR MEANS STATE",
     "ok/warn/danger used only for state, never for a structural category. Colour "
     "is read as severity whatever you meant by it."),
    ("REAL TERMS, GLOSSED",
     "Precise internal or proper names kept, with a one-line gloss in the same "
     "box. No euphemisms, no unexplained coined terms."),
    ("GROUNDED IN THE PRIMARY SOURCE",
     "Built from the source itself, not from a prior generated artifact. Every "
     "number verified. Live vs planned distinguished."),
    ("NOTHING LOAD-BEARING ON HOVER",
     "Hover content cannot be compared, reached by keyboard, or seen on touch. If "
     "it matters, lay it out."),
    ("HIDDEN CONTENT DECLARES ITS SIZE",
     "Any filtered or collapsed region shows n of N. A view that hides without "
     "counting reads as whole and lies."),
    ("NOT A GENERIC CLUSTER",
     "Not cream+serif+terracotta, not an indigo-purple gradient, not near-black "
     "with one acid pop - whatever the source of the look."),
]


TIMEOUT = 900

# A gate that could not run says so with this code, so a missing browser is
# never counted as a page that passed.
UNEVALUATED = 3


def run(name, cmd, optional=False):
    """True pass, False fail, None unevaluated. A gate that could not be run is
    not a gate that passed, and it is not a defect in the view either, so it
    gets its own value and is counted separately in the verdict.

    The timeout is 900s rather than 120s because the slowest gates scale with
    page size: the 13-row audit station cleared it in seconds and the 45-row
    one takes 5m03 (d-ah-20260803-001), and check_browser.py drives a real
    browser across thirteen viewports. At 120s that read as an unhandled
    TimeoutExpired traceback, which is the shape this harness keeps finding
    ── a caught failure surfacing as something else.

    check_structure.py itself parses; it does not render. The earlier version
    of this docstring said it did, which contradicted that file's own header."""
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=TIMEOUT)
    except FileNotFoundError:
        if optional:
            return None
        print(f"  [ERROR] {name}: cannot run {cmd[0]}")
        return False
    except subprocess.TimeoutExpired:
        print(f"  [UNEVALUATED] {name}: did not finish within {TIMEOUT}s")
        print(f"        Nothing was measured. Re-run it alone before shipping.")
        return None
    body = (proc.stdout or "").rstrip()
    if proc.returncode == UNEVALUATED:
        print(f"  [UNEVALUATED] {name}")
        for line in (proc.stderr or "").splitlines():
            if line.strip():
                print(f"        {line}")
        return None
    ok = proc.returncode == 0
    print(f"  [{'ok' if ok else 'FAIL'}] {name}")
    for line in body.splitlines():
        if line.strip() and not line.startswith("Note:"):
            print(f"        {line}")
    if proc.stderr.strip():
        print(f"        stderr: {proc.stderr.strip()[:300]}")
    return ok


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("file")
    ap.add_argument("--palette", nargs="*", default=None,
                    help="role=hex pairs for check_contrast, e.g. text=.. bg=.. primary=.. accent=..")
    ap.add_argument("--strict", action="store_true",
                    help="advisory structural findings fail too")
    args = ap.parse_args()

    view = Path(args.file)
    if not view.exists():
        print(f"No such file: {view}", file=sys.stderr)
        sys.exit(2)

    py = sys.executable
    print(f"\n=== 1. MECHANICAL - objective; a failure here is a defect ===\n")
    results = []
    cmd = [py, str(HERE / "check_structure.py"), str(view)]
    if args.strict:
        cmd.append("--strict")
    results.append(run("structure (outline, measure, zoom, signifiers)", cmd))
    results.append(run("palette separation (colours vs each other)",
                       [py, str(HERE / "hyab.py"), str(view)]))
    results.append(run("svg well-formedness",
                       [py, str(HERE / "validate_svg.py"), str(view)]))
    results.append(run("browser (overflow, two-line controls, reduce, page errors)",
                       [py, str(HERE / "check_browser.py"), str(view)]))
    if args.palette:
        results.append(run("contrast (text/bg, label/fill)",
                           [py, str(HERE / "check_contrast.py"), "--palette", *args.palette]))
    else:
        print("  [skip] contrast: pass --palette text=.. bg=.. primary=.. accent=.. to check it")

    print(f"\n=== 2. CHECKLIST - no script can decide these; you read them ===\n")
    for title, body in CHECKLIST:
        print(f"  [ ] {title}")
        print(f"      {body}")

    print(f"\n=== 3. PERCEPTUAL - needs a SECOND agent, not you ===\n")
    print(f"""  Declare what the view is meant to say at a glance, then let an agent that
  has never seen the source tell you what it actually says:

      python3 design/perception_gate.py {view} \\
          --subject "<what it is about>" \\
          --focus "<what the eye should be pulled to>" \\
          --entry "<where the eye should land first>" \\
          --shape "<sequence | comparison | hierarchy | dense reference | narrative>"

  Dispatch a fresh agent with the printed prompt and the two blurred images.
  Score its answers against your declared intent.

  Two things to remember when scoring:
    - A repulsion finding is scored against intent too. "Nothing signals which
      one matters" is a defect if you intended a hierarchy and a TRUE READING if
      the content is a flat sequence.
    - If a finding survives two revisions, stop revising. Generalise it into the
      forbidden ledger so the next view starts better. Per-view iteration is the
      cost this whole unit exists to remove.""")

    failed = [r for r in results if r is False]
    unevaluated = [r for r in results if r is None]
    print(f"\n=== verdict ===\n")
    print(f"  mechanical: {len(results) - len(failed) - len(unevaluated)}/{len(results)} passed"
          + (f", {len(unevaluated)} unevaluated" if unevaluated else ""))
    print("  checklist and perceptual are not scored here - they are yours to run.")
    print("\n  What none of this can tell you: whether the view answers the right\n"
          "  question. That is the abstraction level and it has no authoring-time\n"
          "  test; the only honest check is whether the next question about the\n"
          "  subject got easier. See design/forms.md.")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
