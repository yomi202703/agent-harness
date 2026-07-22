#!/usr/bin/env python3
"""Verify judge cards against localized full texts and bake answers.html.

The full-read layer, kept honest by verification: every card claim rides with
verbatim spans that this script verifies against
the localized md ── a card with a failed span is rendered as REJECTED, loudly,
not silently dropped. Measured numbers are grepped mechanically from the md
(figure + unit sentences), never transcribed by a model. The optional synthesis
section is included verbatim from a file and labeled as model-written; it must
cite only card content, and the page says so.

`--synthesis-dir` is the machine-checked form of that last sentence: one md per
aspect flag (plus `_top.md` for the whole set), citing cards as `[[2607.14256]]`.
A citation whose card is absent, rejected, or not even well-formed fails the
run -- in `--check`, and on the way to the page, where no html is written. So
does an id written without brackets, or a `[[` that never closes: in these files
`[[ ]]` is reserved for citations. The guarantee is over bracketed citations;
the bare-id detector is a second net with known holes (see reference/
vault-schema.md), not a claim that every mention is seen.

    answers.py VAULT --ids pilot10.json [--cards cards] [--synthesis synthesis.md]
               [--synthesis-dir synth] [--out answers.html] [--title "..."]

verify-only mode (exit 1 on any failed span or bad citation, no page written):
    answers.py VAULT --ids pilot10.json --check [--synthesis-dir synth]
"""
import argparse, html, json, os, re, sys

CITE = re.compile(r"\[\[(.*?)\]\]", re.S)
ID = re.compile(r"\d{4}\.\d{4,5}")
# Not `\b`: Python's \w is Unicode, so `2607.99999は` has no word boundary after
# the id and every Japanese-punctuated mention walked past the check. Nothing
# numeric may sit against an id, which still refuses to cut one out of a longer
# number: a digit after it, or a dot with a digit behind that dot. A sentence's
# closing period is not part of a number, so `See 2607.14256.` is a mention --
# the commonest shape now that the content layer is written in English. A `vN`
# suffix is part of the shape HERE only, so that a versioned mention is still
# found; inside brackets it is a `bad_citation`, because a card is filed under
# the bare id. Either way the writer's move is the same: cite `[[2607.14256]]`.
ID_IN_PROSE = re.compile(r"(?<![\d.])\d{4}\.\d{4,5}(?:v\d+)?(?!\d)(?!\.\d)")

NUM_SENT = re.compile(
    r"[^.\n]{0,180}?\d+(?:\.\d+)?\s*(?:%|x|×|ms|s\b|sec|seconds|tokens?|steps?|points?|pp\b|GB|MB|hours?|minutes?)[^.\n]{0,120}\.",
    re.I)

CSS = """
:root{--ink:#1a1c23;--muted:#596270;--bg:#e9ebee;--card:#f8f9fb;--line:#ccd2da;
--panel:rgba(96,110,130,.08);--accent:#4c6ef5;--accent-fill:#3b5bde;--danger:#dc2626;
--mono:ui-monospace,"SF Mono",Menlo,monospace}
html,body{overflow-x:clip}
body{margin:0;background:var(--bg);color:var(--ink);
font:15px/1.6 system-ui,-apple-system,"Hiragino Sans","Noto Sans JP",sans-serif}
main{max-width:900px;margin:0 auto;padding:28px 20px 80px}
a{color:var(--accent);text-decoration:none}a:hover{text-decoration:underline}
:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
h1{font-size:23px;margin:0 0 6px;overflow-wrap:anywhere}
h2{font-size:17px;margin:34px 0 10px}
h1,h2,h3{font-style:normal}
.meta{color:var(--muted);font-size:13px;margin:0 0 18px}
.card{background:var(--card);border:1px solid var(--line);border-radius:6px;
padding:14px 18px;margin:12px 0}
.card.tier-answers{box-shadow:inset 3px 0 0 var(--accent)}
.card.rejected{box-shadow:inset 3px 0 0 var(--danger)}
.ch{display:flex;gap:10px;align-items:baseline;flex-wrap:wrap}
.ch a{font-weight:600;flex:1 1 auto;min-width:0;overflow-wrap:anywhere}
.id{font-family:var(--mono);font-size:12.5px;color:var(--muted)}
.tier{font-size:12.5px;font-weight:600;color:#fff;background:var(--accent-fill);
border-radius:4px;padding:2px 8px;white-space:nowrap}
.tier.partial{background:var(--muted)}
.tier.off{background:var(--muted);opacity:.7}
.tier.rej{background:var(--danger)}
.sec{margin-top:8px;font-size:13.5px}
.lbl{color:var(--muted);font-size:12.5px;font-weight:600;margin-right:6px}
blockquote{margin:6px 0 6px 12px;padding:4px 10px;border-left:2px solid var(--line);
color:var(--muted);font-size:13px;overflow-wrap:anywhere}
blockquote .ok{color:var(--muted)}
.links{font-size:12.5px;color:var(--muted)}
.nums{font-family:var(--mono);font-size:12.5px;color:var(--muted);overflow-wrap:anywhere}
.synth{background:var(--card);border:1px solid var(--line);border-radius:6px;
padding:14px 18px;white-space:pre-wrap;overflow-wrap:anywhere;font-size:14px}
.synth.interp{background:var(--panel)}
@media print{body{background:#fff}}
"""


def esc(s):
    return html.escape(s or "", quote=True)


# A span shorter than this proves nothing. "the agent" and "we propose" occur in
# any paper, so a substring check passes on a quote carrying no claim and the
# card reads as verified. Measured over the 42 spans of the agent-experience
# pilot: shortest 60 characters, median 117. The floor therefore sits below every
# span a judge has actually written and catches only the degenerate case.
SPAN_MIN = 40

# The bibliography boundary, where it is detectable at all. The localized md is
# raw pdf text with no heading structure, so this is a hint, never a gate: found,
# it labels the spans that landed past it; not found, nothing changes. Measured
# over the pilot's 10 documents, 8 carry a detectable line and 2 do not. It
# cannot mean "everything after this is a citation" either, since an appendix
# follows the bibliography in at least one pilot document -- both of the spans it
# flags there are appendix text, correctly present and worth a second look.
#
# `[^\S\n]` and not `\s`: the class has to admit the form feed that page-broken
# pdf text puts in front of the word, while refusing the newline that would let
# the optional section number eat the page number on the line above. Written
# `\s`, the boundary in 2607.14256 landed on a stray `9` two lines early.
REFS_LINE = re.compile(
    r"^[^\S\n]*(?:\d+[.)]?[^\S\n]*)?"
    r"(?:References|REFERENCES|Bibliography|BIBLIOGRAPHY)[^\S\n]*$", re.M)


def _frac(hay, idx):
    return round(idx / len(hay), 3) if hay else 0.0


def verify(card, md_text):
    """Return (verified_evidence, failed_quotes) for one card against its md.

    What this establishes: the span is PRESENT in the document, verbatim or up to
    whitespace, and is long enough to carry a claim.

    What it does not, and what no substring check can: that the span says what
    the card says it says. A sentence lifted from related work describes someone
    else's system; a sentence lifted from a negation says the opposite of the
    claim resting on it; both verify exactly like a true one. So each span now
    rides with WHERE it matched -- a fraction through the document, and whether it
    landed past a detectable bibliography line -- and the reader checking a card
    sees a suspicious placement without opening the pdf. Position is a hint for a
    human, never a verdict: a span is rejected for being absent or trivially
    short, and for nothing else.

    `failed_quotes` entries are objects rather than strings, because "not found"
    and "too short" are different accusations, and a card that says only REJECTED
    sends its reader hunting the pdf for a quote that is in fact there.
    """
    flat = re.sub(r"\s+", " ", md_text)
    m = REFS_LINE.search(md_text)
    # Compared as fractions rather than offsets, because the loose path searches
    # the whitespace-collapsed text where every offset has shifted. Collapsing
    # preserves order and very nearly preserves proportion, which is all a
    # positional hint needs.
    refs_frac = _frac(md_text, m.start()) if m else None
    good, bad = [], []
    for ev in card.get("evidence", []):
        q = ev.get("quote", "")
        if q and len(q.strip()) < SPAN_MIN:
            bad.append({"quote": q, "why": "too_short"})
            continue
        fq = re.sub(r"\s+", " ", q)
        if q and q in md_text:
            kind, at = "exact", _frac(md_text, md_text.find(q))
        elif q and fq in flat:
            kind, at = "loose", _frac(flat, flat.find(fq))
        else:
            bad.append({"quote": q, "why": "not_found"})
            continue
        good.append({**ev, "match": kind, "at": at,
                     "tail": refs_frac is not None and at > refs_frac})
    return good, bad


def span_note(e):
    """The positional hint as the page shows it. Page chrome is Japanese."""
    note = "%s · 位置 %d%%" % ("逐語一致" if e["match"] == "exact" else "空白差のみ",
                              round(e.get("at", 0) * 100))
    return note + " · References以降" if e.get("tail") else note


def fail_note(q):
    """One failed quote as the page shows it, accusation included.

    A bare string is still accepted so that a card file written by an older run,
    or a caller that never went through `verify`, renders instead of crashing the
    page it was supposed to warn about.
    """
    if not isinstance(q, dict):
        return '検証失敗(本文に不在): "%s"' % q
    why = {"too_short": "短すぎ(%d字未満)" % SPAN_MIN}.get(q.get("why", ""), "本文に不在")
    return '検証失敗(%s): "%s"' % (why, q.get("quote", ""))


def scan_synth(synth_dir):
    """Return (files, skipped). `files` is [(name, text)] for the `*.md` directly
    under synth_dir, sorted by name, which puts `_top.md` first since an aspect
    slug always starts `[a-z]` and `_` sorts below that. The scan is flat and
    case-sensitive on purpose, and everything it does not take comes back in
    `skipped` as a problem: a section the author wrote must not drop off the page
    without a word. Dotfiles are the one silent exclusion. An entry that cannot
    be read is reported the same way rather than raised, since from the reader's
    side the outcome is identical -- the text is not on the page. A directory
    that cannot be listed at all is the caller's mistake, not a finding about the
    contents, so it ends the run the way a missing one does."""
    files, skipped = [], []
    try:
        names = sorted(os.listdir(synth_dir))
    except OSError as e:
        sys.exit("cannot read synthesis dir %s: %s" % (synth_dir, e.strerror))
    for name in names:
        if name.startswith("."):
            continue
        p = os.path.join(synth_dir, name)
        if not (name.endswith(".md") and os.path.isfile(p)):
            skipped.append({"file": name, "id": None, "problem": "not_scanned"})
            continue
        try:
            files.append((name, open(p, encoding="utf-8").read()))
        except (OSError, UnicodeDecodeError):
            skipped.append({"file": name, "id": None, "problem": "unreadable"})
    return files, skipped


def cite_check(synth_dir, cards):
    """Return [{"file", "id", "problem"}] for everything under synth_dir that the
    cards do not back. Citation problems: `bad_citation` (the brackets hold
    something that is not an arxiv id -- a version suffix, padding, a piped
    wikilink, a digit too many, nothing at all), `no_card` (well-formed, but not
    among the ids read, or its card file was missing), `rejected_card` (a card
    whose spans failed verification). Two more catch the ways a writer can leave
    the gate holding nothing: `unbracketed` (an id written in prose, which cites
    a paper while going around the check) and `unclosed_citation` (a `[[` with no
    `]]` after it, which parses as no citation at all). File problems carry
    `id: None`: see scan_synth.

    A closed bracket pair is caught whatever it holds -- any length, newlines
    included -- and then judged, rather than matching well-formed ids only. Every
    other shape a citation can take is reported too, since a guarantee that holds
    only while the writer cooperates is not a guarantee: text written as a
    citation and dropped for not parsing is the failure this layer exists to
    prevent. The bracketed side is exhaustive; the prose side is a net with known
    holes (ID_IN_PROSE above, and reference/vault-schema.md lists them)."""
    by_id = {c["id"]: c for c in cards}
    files, out = scan_synth(synth_dir)
    for name, text in files:
        for raw in sorted(set(CITE.findall(text))):
            if not ID.fullmatch(raw):
                out.append({"file": name, "id": raw, "problem": "bad_citation"})
                continue
            c = by_id.get(raw)
            if c is None or c.get("missing"):
                out.append({"file": name, "id": raw, "problem": "no_card"})
            elif c.get("rejected"):
                out.append({"file": name, "id": raw, "problem": "rejected_card"})
        # What is left once the closed pairs are struck out: ids that cite
        # without brackets, and brackets that never close. A space, not "":
        # deleting a citation joins the characters on either side of it, and the
        # seam both hides a mention (`2607.14396[[ok]]5` reads as one long
        # number) and invents one (`1234[[ok]].5678`).
        rest = CITE.sub(" ", text)
        for i in sorted(set(ID_IN_PROSE.findall(rest))):
            out.append({"file": name, "id": i, "problem": "unbracketed"})
        if "[[" in rest:
            out.append({"file": name, "id": None, "problem": "unclosed_citation"})
    return out


def cite_lines(problems):
    """One line per problem, naming the file and what it cited. A citation that
    spans lines is collapsed, so one problem stays one line. Three shapes, since
    printing `[[x]]` around text that had no brackets would misquote the file:
    `cites [[x]]` for a bracket pair, `mentions x` for a bare id, and the file
    alone for a problem with no citation text (`id` is None)."""
    out = []
    for p in problems:
        if p["problem"] == "unbracketed":
            out.append("%s mentions %s: unbracketed" % (p["file"], p["id"]))
        elif p["id"] is not None:
            out.append("%s cites [[%s]]: %s"
                       % (p["file"], re.sub(r"\s+", " ", p["id"]), p["problem"]))
        else:
            out.append("%s: %s" % (p["file"], p["problem"]))
    return out


def numbers_of(md_text, limit=6):
    seen, out = set(), []
    for m in NUM_SENT.finditer(md_text):
        s = re.sub(r"\s+", " ", m.group(0)).strip()
        if len(s) > 30 and s not in seen:
            seen.add(s)
            out.append(s)
        if len(out) >= limit:
            break
    return out


def main():
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("vault")
    ap.add_argument("--ids", required=True)
    ap.add_argument("--cards", default="cards")
    ap.add_argument("--synthesis", default="")
    ap.add_argument("--synthesis-dir", default="")
    ap.add_argument("--out", default="answers.html")
    ap.add_argument("--title", default="")
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    v = a.vault.rstrip("/")
    ids = json.load(open(os.path.join(v, a.ids), encoding="utf-8"))
    recs = {r["id"]: r for r in json.load(open(os.path.join(v, "recs.json"), encoding="utf-8"))}

    cards, failures = [], 0
    for i in ids:
        cp = os.path.join(v, a.cards, i + ".json")
        mp = os.path.join(v, "raw", "arxiv", i + ".md")
        if not os.path.exists(cp):
            cards.append({"id": i, "missing": True})
            failures += 1
            continue
        card = json.load(open(cp, encoding="utf-8"))
        md = open(mp, encoding="utf-8").read() if os.path.exists(mp) else ""
        good, bad = verify(card, md)
        card["evidence"], card["failed_quotes"] = good, bad
        card["rejected"] = bool(bad) or not good
        card["numbers"] = numbers_of(md)
        if card["rejected"]:
            failures += 1
        cards.append(card)

    sdir = os.path.join(v, a.synthesis_dir) if a.synthesis_dir else ""
    # A named directory that is not there is a typo, not an empty layer: reading
    # it as empty would return green having checked no citation at all. Not using
    # the layer is said by not passing --synthesis-dir.
    if sdir and not os.path.isdir(sdir):
        sys.exit("no synthesis dir at %s" % sdir)

    if a.check:
        for c in cards:
            print(c["id"], "MISSING" if c.get("missing") else
                  ("REJECTED %d bad quote(s)" % len(c["failed_quotes"]) if c["rejected"] else "ok"))
        bad_cites = 0
        if sdir:
            print(json.dumps({"synth_files": len(scan_synth(sdir)[0])}))
            problems = cite_check(sdir, cards)
            bad_cites = len(problems)
            for line in cite_lines(problems):
                print(line)
        return 1 if failures or bad_cites else 0

    # The same gate on the way to the page, since the page is what the owner
    # reads. A card's failed span rides along as REJECTED because the rest of the
    # card still stands; a synthesis paragraph rests its whole argument on its
    # citations, so a bad one stops the bake instead of shipping.
    if sdir:
        problems = cite_check(sdir, cards)
        if problems:
            for line in cite_lines(problems):
                print(line, file=sys.stderr)
            print("not baking %s: the synthesis cites what the cards do not support" % a.out,
                  file=sys.stderr)
            return 1

    tier_rank = {"answers": 0, "partial": 1, "off": 2}
    cards.sort(key=lambda c: (3 if c.get("missing") or c.get("rejected") else tier_rank.get(c.get("fit"), 2), c["id"]))

    body = []
    for c in cards:
        i = c["id"]
        r = recs.get(i, {})
        if c.get("missing"):
            body.append('<div class="card rejected"><div class="ch"><span class="id">%s</span>'
                        '<span class="tier rej">カード欠落</span></div></div>' % esc(i))
            continue
        tier = ("rej", "検証却下") if c["rejected"] else \
               {"answers": ("answers", "答えている"), "partial": ("partial", "部分的"),
                "off": ("off", "文脈違い")}.get(c.get("fit"), ("off", "?"))
        evid = "".join(
            '<blockquote>"%s" <span class="ok">(%s · %s)</span></blockquote>'
            % (esc(e["quote"]), esc(e.get("about", "")), esc(span_note(e)))
            for e in c["evidence"])
        fails = "".join('<blockquote style="border-left-color:var(--danger)">%s</blockquote>' % esc(fail_note(q))
                        for q in c["failed_quotes"])
        nums = ("<div class='sec'><span class='lbl'>数値(機械抽出)</span><div class='nums'>%s</div></div>"
                % " ▸ ".join(esc(n) for n in c["numbers"])) if c.get("numbers") else ""
        tp = ("<div class='sec'><span class='lbl'>移植メモ</span>%s</div>" % esc(c["transplant"])) \
            if c.get("transplant") else ""
        body.append(
            '<div class="card %s%s"><div class="ch">'
            '<a href="https://arxiv.org/abs/%s">%s</a><span class="id">%s</span>'
            '<span class="tier %s">%s</span></div>'
            '<div class="sec"><span class="lbl">機構</span>%s</div>'
            '<div class="sec"><span class="lbl">根拠(原典逐語・機械検証済)</span>%s%s</div>'
            '<div class="sec"><span class="lbl">反証</span>%s</div>'
            '<div class="sec"><span class="lbl">判定理由</span>%s</div>'
            "%s%s"
            '<div class="sec links">原典: <a href="raw/arxiv/%s.md">md(⌘Fで引用へ)</a> · '
            '<a href="raw/arxiv/%s.pdf">pdf</a></div></div>'
            % ("tier-answers " if (not c["rejected"] and c.get("fit") == "answers") else "",
               "rejected" if c["rejected"] else "",
               esc(i), esc(r.get("title", i).strip()), esc(i), tier[0], tier[1],
               esc(c.get("mechanism", "")), evid, fails, esc(c.get("refute", "")),
               esc(c.get("fit_why", "")), nums, tp, esc(i), esc(i)))

    synth = ""
    # A named file that is not there drops the whole synthesis section from the
    # page without a word, which reads exactly like a run that declared none.
    if a.synthesis and not os.path.isfile(os.path.join(v, a.synthesis)):
        sys.exit("no synthesis file at %s" % os.path.join(v, a.synthesis))
    if a.synthesis:
        synth = ('<h2>統合所見</h2><p class="meta">モデル産。下のカードに引用済みの内容のみを根拠とする。'
                 '原典確認はカード側の動線で。</p><div class="synth interp">%s</div>'
                 % esc(open(os.path.join(v, a.synthesis), encoding="utf-8").read().strip()))

    # One section per aspect md. The panel background separates interpretation
    # from the card bodies (mechanism, quotes, numbers), which are verified. Both
    # synthesis routes wear it, so the background reads as "interpretation" and
    # never as "one of these two was checked".
    for name, text in (scan_synth(sdir)[0] if sdir else []):
        slug = name[:-3]
        synth += ('<h2>統合所見 · %s</h2>'
                  '<p class="meta">解釈。根拠は下のカードの検証済み引用のみ。</p>'
                  '<div class="synth interp">%s</div>'
                  % (esc("全体" if slug == "_top" else slug), esc(text.strip())))

    name = a.title or (os.path.basename(v) + " · answers")
    n_ok = sum(1 for c in cards if not c.get("missing") and not c.get("rejected"))
    doc = ("<!doctype html><html lang=ja><head><meta charset=utf-8>"
           '<meta name=viewport content="width=device-width,initial-scale=1">'
           "<title>%s</title><style>%s</style></head><body><main>"
           "<h1>%s</h1>"
           '<p class="meta">原典読解つき判定 %d本(検証通過 %d)。引用は全て localized md との照合済み。'
           "判定・機構・反証の文はモデル産、数値は機械抽出、引用は逐語。</p>"
           "%s<h2>候補カード</h2>%s"
           "</main></body></html>"
           % (esc(name), CSS, esc(name), len(cards), n_ok, synth, "".join(body)))
    out = os.path.join(v, a.out)
    with open(out, "w", encoding="utf-8") as fh:
        fh.write(doc)
    print(json.dumps({"out": out, "cards": len(cards), "verified": n_ok,
                      "rejected_or_missing": failures}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
