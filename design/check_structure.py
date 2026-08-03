#!/usr/bin/env python3
"""Structural legibility gate for a self-contained HTML view.

Companion to check_contrast.py (colour) and hyab.py (palette collisions). This one
checks the STRUCTURE of the document: the outline the reader builds, the measure
they read at, and a handful of defects that a reading pass structurally cannot
catch.

Every rule here is either harvested from a real accessibility/lint engine with its
threshold, or is stated in visual-design.md's forbidden ledger. Provenance is on
each rule. Two rules are original work with no prior art (MEASURE, HIDDEN-COUNT);
they are flagged as such because their thresholds are chosen, not measured.

Pure stdlib. No dependencies, no browser. Rules needing computed style or layout
live in perception_gate.py instead.

Usage:
    python3 check_structure.py view.html
    python3 check_structure.py view.html --strict   # advisory findings fail too
"""

import argparse
import re
import sys
from html.parser import HTMLParser

# Thresholds. Sources in the rule docstrings; change deliberately.
MAX_HEADING_WORDS = 20        # IBM equal-access heading_markup_misuse
# Japanese and Chinese put no spaces between words, so `text.split()` returns 1
# for a heading of any length and the word cap never fires. 40 characters is the
# same signpost-versus-sentence line drawn in the script that has one: at 20
# words of ordinary English prose (~5 chars a word plus a space) the cap lands
# near 120 characters, and CJK carries roughly three times the meaning per
# character. Chosen, not measured, like MEASURE and HIDDEN-COUNT.
MAX_HEADING_CJK_CHARS = 40
MIN_VIEWPORT_SCALE = 2.0      # axe-core meta-viewport scaleMinimum
MEASURE_MIN_CH = 45           # original: no engine implements measure at all
MEASURE_MAX_CH = 85
NATIVE_INTERACTIVE = {"a", "button", "input", "select", "textarea", "summary", "details",
                      "label", "option"}


# Display type is not running text. Three separate rules have now needed this
# exemption (negative tracking, measure, and any future per-text rule), so the
# predicate lives in one place: a threshold meant for prose misfires on a
# headline, where tight tracking and a short measure are both deliberate.
DISPLAY_SELECTOR = re.compile(
    r"(^|[\s,>])(h[1-6]|\.(kicker|title|display|lede|lead|hero|band|foot)\w*)", re.I)


def is_display(selector_name):
    return bool(DISPLAY_SELECTOR.search(selector_name))


def selector_label(raw):
    """Trim a CSS-block capture down to the actual selector.

    `([^{}]*)\\{` scoops up everything since the previous closing brace, which in an
    HTML file includes the markup before the <style> block. Keep only the tail after
    the last `>`, `;` or newline, so findings name the rule rather than whatever
    happened to precede it.
    """
    tail = re.split(r"[>;\n]", raw)[-1]
    return " ".join(tail.split())[:40] or "(rule)"


class Finding:
    def __init__(self, rule, severity, message, line=None):
        self.rule, self.severity, self.message, self.line = rule, severity, message, line

    def __str__(self):
        loc = f" (line {self.line})" if self.line else ""
        return f"[{self.severity}] {self.rule}: {self.message}{loc}"


class ViewParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.headings = []          # (level, text, line)
        self.viewport = None
        self.handler_elements = []  # (tag, attrs_dict, line)
        self.text_runs = []         # (parent_tag, text)
        self._stack = []
        self._heading_buf = None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        line = self.getpos()[0]
        self._stack.append(tag)

        if tag == "meta" and (a.get("name") or "").lower() == "viewport":
            self.viewport = (a.get("content") or "", line)

        if re.fullmatch(r"h[1-6]", tag):
            self._heading_buf = [int(tag[1]), [], line]

        # An element that is operable but is not a native control needs an explicit
        # signifier. Statically we can only see inline handlers and role/tabindex.
        if any(k.startswith("on") for k in a) and tag not in NATIVE_INTERACTIVE:
            self.handler_elements.append((tag, a, line))

    def handle_endtag(self, tag):
        if self._stack and self._stack[-1] == tag:
            self._stack.pop()
        if re.fullmatch(r"h[1-6]", tag) and self._heading_buf:
            lvl, parts, line = self._heading_buf
            self.headings.append((lvl, " ".join("".join(parts).split()), line))
            self._heading_buf = None

    def handle_data(self, data):
        if self._heading_buf is not None:
            self._heading_buf[1].append(data)
        parent = self._stack[-1] if self._stack else ""
        if parent not in ("script", "style") and data.strip():
            self.text_runs.append((parent, data))


def check_heading_order(p):
    """Rule: first heading is h1; a level may drop freely but rise by at most 1.

    Source: axe-core lib/checks/navigation/heading-order-after.js (rule
    `heading-order`); independently html-validate src/rules/heading-level.ts.

    Why it is here and not merely compliance: heading levels ARE the outline the
    reader builds. A skipped level means the tree in their head is wrong, and
    unlike a colour mistake they cannot see the error in order to correct it.
    """
    out = []
    if not p.headings:
        return [Finding("HEADING-ORDER", "warn", "no headings at all; the reader has no outline to build")]
    if p.headings[0][0] != 1:
        out.append(Finding("HEADING-ORDER", "fail",
                           f"first heading is h{p.headings[0][0]}, must be h1", p.headings[0][2]))
    for (prev_l, _, _), (cur_l, cur_t, cur_line) in zip(p.headings, p.headings[1:]):
        if cur_l - prev_l > 1:
            out.append(Finding("HEADING-ORDER", "fail",
                               f"h{prev_l} jumps to h{cur_l} ({cur_t[:40]!r}); may only rise by 1",
                               cur_line))
    return out


CJK_CHAR = re.compile(r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]")


def check_heading_length(p):
    """Rule: a heading over 20 words has stopped being a signpost.

    Source: IBM equal-access heading_markup_misuse.ts, headingLengthThresh = 20.
    Headings are the skim layer; a heading that is a sentence defeats the scan pass.

    A heading written in CJK is measured in characters instead. Word counting is
    whitespace counting, and a Japanese heading has no whitespace: a
    sentence-length h1 came back as 1 word and passed.
    """
    out = []
    for lvl, text, line in p.headings:
        cjk = len(CJK_CHAR.findall(text))
        if cjk >= max(1, len(text.replace(" ", "")) // 2):
            if cjk > MAX_HEADING_CJK_CHARS:
                out.append(Finding("HEADING-LENGTH", "fail",
                                   f"h{lvl} is {cjk} CJK characters "
                                   f"(max {MAX_HEADING_CJK_CHARS}): {text[:40]!r}", line))
            continue
        n = len(text.split())
        if n > MAX_HEADING_WORDS:
            out.append(Finding("HEADING-LENGTH", "fail",
                               f"h{lvl} is {n} words (max {MAX_HEADING_WORDS}): {text[:50]!r}", line))
    return out


def check_viewport(p):
    """Rule: the viewport must permit at least 2x zoom.

    Source: axe-core lib/checks/mobile/meta-viewport.json, scaleMinimum = 2.
    `user-scalable=no` is copy-paste boilerplate that silently blocks pinch-zoom on
    exactly the dense diagram where zooming matters most.
    """
    if not p.viewport:
        return []
    content, line = p.viewport
    out = []
    if re.search(r"user-scalable\s*=\s*(no|0)", content, re.I):
        out.append(Finding("VIEWPORT-ZOOM", "fail", "user-scalable=no blocks zoom", line))
    m = re.search(r"maximum-scale\s*=\s*([\d.]+)", content, re.I)
    if m and float(m.group(1)) < MIN_VIEWPORT_SCALE:
        out.append(Finding("VIEWPORT-ZOOM", "fail",
                           f"maximum-scale={m.group(1)} is below {MIN_VIEWPORT_SCALE}", line))
    return out


def check_measure(text):
    """Rule: the reading column should sit between 45 and 85 characters.

    ORIGINAL WORK - flagged honestly. A field survey of axe-core, IBM equal-access,
    Lighthouse, ACT, HTML_CodeSniffer, pa11y and accessibility-insights found that
    NOTHING implements a measure check. WCAG 1.4.8 states 80 characters in prose and
    the one engine that references it emits bare notices and performs zero checks.
    The 45-85 range is conventional typographic advice that this survey could NOT
    verify against a primary source, so treat the numbers as chosen, not measured.

    Static approximation: look for a max-width in `ch` on a body/prose selector. A
    width in rem/px cannot be converted without the rendered font, so those are
    reported as unknown rather than guessed at.
    """
    out = []
    ch_widths = [(float(v), sel) for sel, v in
                 re.findall(r"([^{}]*)\{[^}]*max-width\s*:\s*([\d.]+)ch", text)]
    if not ch_widths:
        if re.search(r"max-width\s*:\s*[\d.]+(px|rem|em)", text):
            out.append(Finding("MEASURE", "info",
                               "reading column width is set in px/rem; measure cannot be "
                               "checked statically. Prefer `ch` so the gate can see it."))
        return out
    for w, sel in ch_widths:
        name = selector_label(sel)
        if is_display(name):
            continue  # a headline's max-width is wrap control, not a reading measure
        if w < MEASURE_MIN_CH:
            out.append(Finding("MEASURE", "warn", f"{name} is {w}ch, below {MEASURE_MIN_CH}ch"))
        elif w > MEASURE_MAX_CH:
            out.append(Finding("MEASURE", "warn", f"{name} is {w}ch, above {MEASURE_MAX_CH}ch"))
    return out


def check_letterspaced_words(p):
    """Rule: catch the "H E L L O" letter-spacing hack.

    Source: IBM equal-access text_whitespace_valid.ts. Cheapest check available and
    it breaks search, text selection and reading simultaneously.
    """
    pat = re.compile(r"(^|\s)[A-Za-z] [A-Za-z] [A-Za-z]($|\s)")
    out = []
    for _, data in p.text_runs:
        if pat.search(data):
            out.append(Finding("SPACED-LETTERS", "fail",
                               f"letter-spaced word hack: {data.strip()[:40]!r}"))
    return out


def check_negative_tracking(text):
    """Rule: never set negative letter-spacing on RUNNING TEXT.

    The accessibility engines state POSITIVE floors (letter-spacing >= 0.12em), but
    those are user-override accommodation minimums from WCAG 1.4.12, not legibility
    optima - loosened tracking actively degrades word-shape recognition. The real
    defect those numbers gesture at is negative tracking, so that is what is checked.

    Two exemptions that a first version of this rule got wrong, both found by running
    it against the unit's own templates:
      - Units matter. `-.3px` on a 27px heading is -0.011em, which is ordinary display
        typography; comparing a px value against an em threshold flags it as a defect.
        px is normalised against the font-size declared in the same block.
      - Display type is not running text. Tight tracking on a large heading is a
        deliberate and correct choice, so heading and display selectors are skipped.
    """
    out = []
    for sel, body in re.findall(r"([^{}]*)\{([^}]*)\}", text):
        m = re.search(r"letter-spacing\s*:\s*(-[\d.]+)(em|rem|px)", body)
        if not m:
            continue
        name = selector_label(sel)
        if is_display(name):
            continue  # display type: tight tracking is intentional
        val, unit = float(m.group(1)), m.group(2)
        if unit == "px":
            fs = re.search(r"font-size\s*:\s*([\d.]+)px", body)
            if not fs:
                out.append(Finding("NEG-TRACKING", "info",
                                   f"{name} sets letter-spacing {val}px with no font-size in "
                                   "the same block; cannot convert to em, check by hand"))
                continue
            val = val / float(fs.group(1))
        if val < -0.02:
            out.append(Finding("NEG-TRACKING", "warn",
                               f"{name} sets letter-spacing {val:.3f}em on running text; "
                               "negative tracking damages word-shape recognition"))
    return out


def check_unsignified_controls(p):
    """Rule: an element that is operable must look operable.

    Source: Norman's affordance/signifier distinction - the affordance exists (the
    element has a handler) but no signifier communicates it. This failure is MORE
    likely on an internal surface where decoration is forbidden, because the visual
    language that normally signals interactivity has been stripped out.
    """
    out = []
    for tag, a, line in p.handler_elements:
        has_role = "role" in a
        has_tab = "tabindex" in a
        if not (has_role and has_tab):
            missing = " and ".join(x for x, ok in (("role", has_role), ("tabindex", has_tab)) if not ok)
            out.append(Finding("UNSIGNIFIED", "warn",
                               f"<{tag}> has an inline handler but no {missing}; "
                               "an operable element needs a visible signifier", line))
    return out


def check_hidden_without_count(text):
    """Rule: hidden content must declare how much is hidden.

    ORIGINAL WORK, derived from the forbidden ledger rather than from an engine.
    The defect: a filtered or collapsed view that looks like a whole view. This is a
    Gulf-of-Evaluation failure - the filtering action is easy and the filtered state
    is undetectable afterwards, so the reader takes a subset for the population.

    Static approximation only: flag `display:none` / `overflow:hidden` as sites that
    must carry a count, since whether a count is actually rendered needs the DOM.
    Deliberately advisory, never blocking.
    """
    out = []
    n_none = len(re.findall(r"display\s*:\s*none", text))
    n_clip = len(re.findall(r"overflow\s*:\s*(hidden|clip)", text))
    if n_none:
        out.append(Finding("HIDDEN-COUNT", "info",
                           f"{n_none} `display:none` rule(s): verify each hidden region has a "
                           "visible count of what it hides (n of N), or the view reads as whole"))
    if n_clip:
        out.append(Finding("HIDDEN-COUNT", "info",
                           f"{n_clip} `overflow:hidden|clip` rule(s): verify text is not "
                           "guillotined at 200% zoom - clipped text leaves no visible trace"))
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("file")
    ap.add_argument("--strict", action="store_true",
                    help="advisory (warn) findings also fail the gate")
    args = ap.parse_args()

    try:
        text = open(args.file, encoding="utf-8").read()
    except FileNotFoundError:
        print(f"No such file: {args.file}", file=sys.stderr)
        sys.exit(2)

    p = ViewParser()
    p.feed(text)

    findings = (check_heading_order(p) + check_heading_length(p) + check_viewport(p)
                + check_measure(text) + check_letterspaced_words(p)
                + check_negative_tracking(text) + check_unsignified_controls(p)
                + check_hidden_without_count(text))

    fails = [f for f in findings if f.severity == "fail"]
    warns = [f for f in findings if f.severity == "warn"]
    infos = [f for f in findings if f.severity == "info"]

    for f in fails + warns + infos:
        print(f)
    if not findings:
        print("[ok] no structural findings")

    print(f"\n{len(fails)} fail, {len(warns)} warn, {len(infos)} info")
    print("Note: these check the SHAPE of the view. Whether it is the RIGHT shape for the "
          "subject is not checkable here - see design/forms.md 'What the gates cannot see'.")

    bad = len(fails) + (len(warns) if args.strict else 0)
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
