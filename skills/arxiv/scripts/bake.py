#!/usr/bin/env python3
"""Bake the owner-facing closed.html: one synthesis section over verified cards.

The terminal artifact of the closed line. `answers.py` is the working page --
a rejected card rides along labeled REJECTED so an in-flight loop keeps moving
-- and `closed.html` does the same: a rejected or missing card renders red
(`検証却下` / `カード欠落`) rather than dropping the page, because a page the
owner reads must not disappear over one failed quote. What IS refused is a
page whose synthesis cannot be trusted: `--out` stops and writes nothing when
a synthesis citation is bad or a `synth/` file's name matches no declared
aspect, since both poison the interpretation every card sits under.
`--check` is the strict health gate: exit 1 on any rejected or missing card,
a bad citation, or a misnamed synth file, and no page written either way --
the unattended loop reads that exit code to decide whether to halt. Nothing
here re-derives a verdict or re-checks a quote: `verify()` and `numbers_of()`
come from `answers.py` unchanged, and `cite_check()` / `scan_synth()` do the
citation work this file would otherwise duplicate.

The chain shape measured for this vault is `parallel` (decisions 2026-07-22,
chain-shape measurement): one independent card per paper, plus one post-hoc
synthesis. There is no per-aspect card nesting here -- `synth/*.md` sections
render in the flat order `scan_synth` returns them (`_top.md` first, then any
aspect files), each followed by the full set of read cards, tier-sorted.

The reduction trail (`enumerated -> unique -> in -> read`) and the effective
window come from `manifest.json` and `verdicts.json` only, never a declared
count and never a model; `report.py`'s header (report.py:280-289) is the
pattern this follows, reproduced by hand since report.py is out of scope to
import from for this (nothing else in it applies here).

    bake.py VAULT [--ids pilot10.json] [--cards cards] [--synthesis-dir synth]
            [--recs recs.json] [--verdicts verdicts.json]
            [--manifest manifest.json] [--status STATUS.md]
            [--out closed.html] [--title "..."]

`--ids` is optional, unlike answers.py's: the closed line bakes every card
that was already read (interface: "Consumes ... cards/*.json"), so with no
flag the card set is every `<id>.json` under `--cards`, sorted. Pass `--ids`
to bake a named subset instead (a slice mid-read, a test fixture).

verify-only mode (exit 1 on any failed span, bad citation, or synth file whose
name matches no declared aspect slug; no page written):
    bake.py VAULT --check
"""
import argparse, json, os, re, sys

# Reuse surface named by the phase-4 brief: card verification and number
# extraction (the two this file must not re-implement), the synth-dir scanner
# and its citation gate, the escaper, and the base CSS.
from answers import (verify, numbers_of, scan_synth, cite_check, cite_lines, esc,
                     span_note, fail_note, CSS)
# The `## aspects` slug pattern (4b) and the `## criterion` extractor, both
# already written once in triage.py; a second copy in this file would be the
# same duplication the answers.py imports above exist to avoid.
from triage import _ASPECT, _criterion
# report.py was declared out of scope to import when this file was written, and
# the coverage-proof line was hand-copied instead. Both copies then asserted `ok`
# from no input. A duplicated honesty claim is exactly the thing that gets fixed
# in one place and left standing in the other, so it is imported now.
from report import coverage_note

CRIT_CSS = """
.crit{background:var(--card);border:1px solid var(--line);border-radius:6px;
padding:12px 16px;font-size:13px;color:var(--muted);white-space:pre-wrap;overflow-wrap:anywhere}
"""


def page_css():
    """answers.py's CSS reused verbatim, plus the one rule this page needs that
    answers.py has no use for (`.crit`, the criterion panel report.py also
    carries). No new custom properties: every color in CRIT_CSS is one of
    answers.py's existing `var(--...)` tokens. No hallmark critique stamp: this
    design is answers.py's existing token system reused, not a hallmark run, so
    the page does not claim one (decisions 2026-07-22)."""
    return CSS + CRIT_CSS


_ASPECTS_SECTION = re.compile(r"^##\s+aspects\s*$(.*?)(?=^##\s|\Z)", re.M | re.S)


def declared_slugs(status_path):
    """(section_present, {slug, ...}) read from STATUS.md's `## aspects`
    section. Absence of the section (no STATUS.md at all, or no `## aspects`
    heading) means this vault has declared no aspects, which is legal --
    vaults frozen before aspects existed -- and 4b's slug check is then
    skipped entirely rather than treating every non-`_top` synth file as
    unmatched against an empty set. A section present but with no readable
    slug lines under it reads the same way -- `section_present` is True but
    the set is empty -- matching triage.py:415's reading of the identical
    input as "declares no aspects"; it is `slug_problems`, not this function,
    that folds that case into the skip."""
    if not os.path.isfile(status_path):
        return False, set()
    text = open(status_path, encoding="utf-8").read()
    m = _ASPECTS_SECTION.search(text)
    if not m:
        return False, set()
    return True, {mm.group(1) for mm in _ASPECT.finditer(m.group(1))}


def slug_problems(status_path, synth_files):
    """4b: a `synth/<name>.md` whose name is neither `_top` nor a declared
    aspect slug renders as "a section with an ordinary-looking name" while the
    real aspect it typo'd sits with no synthesis at all -- a silent drop this
    catches by name. `synth_files` is the `(name, text)` list `scan_synth`
    already read; this does not re-scan the directory.

    Skipped both when the section is absent AND when it is present but
    declares zero readable slugs (a heading with no lines, or all-blank) --
    checking non-`_top` names against an empty declared set would flag every
    one of them `slug_unknown`, the same degenerate input triage.py:415 also
    reads as "declares no aspects" rather than as a caller error."""
    present, slugs = declared_slugs(status_path)
    if not present or not slugs:
        return []
    out = []
    for name, _ in synth_files:
        slug = name[:-3]
        if slug != "_top" and slug not in slugs:
            out.append({"file": name, "problem": "slug_unknown", "declared": sorted(slugs)})
    return out


def slug_lines(problems):
    return [
        "%s: file name matches no declared aspect (declared: %s, or _top)"
        % (p["file"], ", ".join(p["declared"]) or "(none)")
        for p in problems
    ]


def load_cards(v, cards_dir, ids):
    """Same loop as answers.py's main(): open each card, verify its spans
    against the localized md, and mark it missing/rejected. Necessarily
    duplicated -- answers.py does not factor its main() loop into a function
    -- but the verification itself (`verify`, `numbers_of`) is imported, not
    reimplemented."""
    cards, failures = [], 0
    for i in ids:
        cp = os.path.join(v, cards_dir, i + ".json")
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
    return cards, failures


def reduction_trail(manifest, recs_list, verdicts, ids):
    """(gross, unique, in_k, read_r): the four numbers of the trail, all read
    off disk, never a declared count. `gross`/`unique` fall back to a
    derivation when the manifest field is absent -- a manifest from a run
    older than that field -- exactly as the phase-4 brief specifies.

    `in_k` counts PAPERS, not verdict rows: `verdicts.json` can carry
    duplicate rows for the same id (predicate-migration residue), so the
    count is deduped by id, keeping each id's first verdict, then
    intersected with the recs ids -- report.py:219-238's exact semantics,
    reproduced here since report.py is out of scope to import for this."""
    gross = manifest.get("gross")
    if gross is None:
        gross = sum(manifest.get("predicate_hits", {}).values())
    unique = manifest.get("unique")
    if unique is None:
        unique = len(recs_list)
    rec_ids = {r["id"] for r in recs_list}
    first = {}
    for vd in verdicts:
        first.setdefault(vd.get("id"), vd)
    in_k = sum(1 for i, vd in first.items() if vd.get("verdict") == "in" and i in rec_ids)
    return gross, unique, in_k, len(ids)


def effective_window(manifest):
    """(since, until): the swept window, never the declared one. `until` is
    `manifest['effective_until']` when present -- arxiv announces on a delay,
    so the declared until was not yet indexed at sweep time, the same reason
    report.py:277-280 does this -- and `manifest['until']` otherwise."""
    since = manifest.get("since", "")
    until = manifest.get("effective_until") or manifest.get("until", "")
    return since, until


def declared_aspects(status_path):
    """[(slug, definition)] in declaration order, or [] when the vault declares
    none. Same section and line grammar as `declared_slugs`; this one keeps the
    order and the one-sentence definition, which the grouped page renders as the
    section head so the reader learns what the unit means before its cards."""
    if not os.path.isfile(status_path):
        return []
    m = _ASPECTS_SECTION.search(open(status_path, encoding="utf-8").read())
    if not m:
        return []
    return [(mm.group(1), mm.group(2)) for mm in _ASPECT.finditer(m.group(1))]


def synth_texts(sdir):
    """{slug: text} for the synth dir. `_top` is the whole-set synthesis; every
    other slug is one aspect's."""
    return {name[:-3]: text for name, text in (scan_synth(sdir)[0] if sdir else [])}


INTERP_NOTE = '<p class="meta">解釈。根拠は下のカードの検証済み引用のみ。</p>'


def synth_block(slug, text):
    """One interpretation panel with its own heading. Same label and markup as
    answers.py's `--synthesis-dir` rendering, so the panel background means the
    same thing on both pages."""
    return ("<h2>統合所見 · %s</h2>%s<div class=\"synth interp\">%s</div>"
            % (esc("全体" if slug == "_top" else slug), INTERP_NOTE, esc(text.strip())))


def render_synth(sdir):
    """Flat rendering: every synth file as its own section, `_top.md` first
    (scan_synth already sorts it there). Used when the vault declares no aspects
    or no card carries a flag, so there is nothing to group by."""
    return "".join(synth_block(name[:-3], text)
                   for name, text in (scan_synth(sdir)[0] if sdir else []))


def aspect_section(slug, definition, text, cards_html):
    """One meaning-unit: what the aspect is, its interpretation, then the cards
    filed under it. The definition rides in the head because the reader meets
    the unit before its evidence."""
    head = '<h2>観点 · %s</h2><p class="meta">%s</p>' % (esc(slug), esc(definition))
    interp = (INTERP_NOTE + '<div class="synth interp">%s</div>' % esc(text.strip())) if text else ""
    return head + interp + cards_html


def render_card(c, rec):
    """Identical markup to answers.py's card block (answers.py:280-315),
    duplicated by hand because answers.py does not factor it into a function
    and is out of scope to edit for this. The `.rejected` and missing
    branches below ARE reachable through main(): a rejected or missing card
    renders red on the page like it does on answers.py's, since main() no
    longer refuses the write over a single bad card (phase-4 brief,
    "--check と --out は別モード")."""
    i = c["id"]
    if c.get("missing"):
        return (
            '<div class="card rejected"><div class="ch"><span class="id">%s</span>'
            '<span class="tier rej">カード欠落</span></div></div>' % esc(i)
        )
    tier = ("rej", "検証却下") if c["rejected"] else {
        "answers": ("answers", "答えている"),
        "partial": ("partial", "部分的"),
        "off": ("off", "文脈違い"),
    }.get(c.get("fit"), ("off", "?"))
    evid = "".join(
        '<blockquote>"%s" <span class="ok">(%s · %s)</span></blockquote>'
        % (esc(e["quote"]), esc(e.get("about", "")), esc(span_note(e)))
        for e in c["evidence"]
    )
    fails = "".join(
        '<blockquote style="border-left-color:var(--danger)">%s</blockquote>' % esc(fail_note(q))
        for q in c["failed_quotes"]
    )
    nums = (
        "<div class='sec'><span class='lbl'>数値(機械抽出)</span><div class='nums'>%s</div></div>"
        % " ▸ ".join(esc(n) for n in c["numbers"])
    ) if c.get("numbers") else ""
    tp = (
        "<div class='sec'><span class='lbl'>移植メモ</span>%s</div>" % esc(c["transplant"])
    ) if c.get("transplant") else ""
    return (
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
        % (
            "tier-answers " if (not c["rejected"] and c.get("fit") == "answers") else "",
            "rejected" if c["rejected"] else "",
            esc(i), esc(rec.get("title", i).strip()), esc(i), tier[0], tier[1],
            esc(c.get("mechanism", "")), evid, fails, esc(c.get("refute", "")),
            esc(c.get("fit_why", "")), nums, tp, esc(i), esc(i),
        )
    )


def main():
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("vault")
    ap.add_argument("--ids", default="")
    ap.add_argument("--cards", default="cards")
    ap.add_argument("--synthesis-dir", default="synth")
    ap.add_argument("--recs", default="recs.json")
    ap.add_argument("--verdicts", default="verdicts.json")
    ap.add_argument("--manifest", default="manifest.json")
    ap.add_argument("--status", default="STATUS.md")
    ap.add_argument("--out", default="closed.html")
    ap.add_argument("--title", default="")
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    v = a.vault.rstrip("/")

    if a.ids:
        ids = json.load(open(os.path.join(v, a.ids), encoding="utf-8"))
    else:
        # No named slice: bake every card already read. Sorted so the run is
        # reproducible byte-for-byte regardless of directory listing order.
        cdir = os.path.join(v, a.cards)
        ids = sorted(os.path.splitext(f)[0] for f in os.listdir(cdir) if f.endswith(".json"))
    recs_list = json.load(open(os.path.join(v, a.recs), encoding="utf-8"))
    recs = {r["id"]: r for r in recs_list}
    verdicts = json.load(open(os.path.join(v, a.verdicts), encoding="utf-8"))
    if isinstance(verdicts, dict):
        verdicts = verdicts.get("verdicts", [])

    mpath = os.path.join(v, a.manifest)
    if not os.path.exists(mpath):
        sys.exit(
            "bake.py: no manifest at %s -- the reduction trail and effective "
            "window have nowhere honest to come from. Run `trawl.py enumerate "
            "--manifest manifest.json` first, or pass --manifest to point at "
            "one." % mpath
        )
    manifest = json.load(open(mpath, encoding="utf-8"))

    cards, failures = load_cards(v, a.cards, ids)

    sdir = os.path.join(v, a.synthesis_dir) if a.synthesis_dir else ""
    # A named directory that is not there is a typo, not an empty layer, same
    # guard as answers.py's --synthesis-dir (ruling A): reading it as empty
    # would return green having checked no citation at all.
    if sdir and not os.path.isdir(sdir):
        sys.exit("no synthesis dir at %s" % sdir)

    synth_files = scan_synth(sdir)[0] if sdir else []
    cite_problems = cite_check(sdir, cards) if sdir else []
    slug_probs = slug_problems(os.path.join(v, a.status), synth_files)

    if a.check:
        for c in cards:
            print(c["id"], "MISSING" if c.get("missing") else
                  ("REJECTED %d bad quote(s)" % len(c["failed_quotes"]) if c["rejected"] else "ok"))
        if sdir:
            print(json.dumps({"synth_files": len(synth_files)}))
            for line in cite_lines(cite_problems):
                print(line)
        for line in slug_lines(slug_probs):
            print(line)
        return 1 if failures or cite_problems or slug_probs else 0

    # Unlike --check (strict on failures too), the page write is refused only
    # on cite_problems or slug_probs: those poison the synthesis every card
    # sits under. `failures` (rejected/missing cards) do NOT block the write
    # here -- they render red via render_card, same as answers.py, so the
    # page still ships with everything that did verify (phase-4 brief,
    # "--check と --out は別モード").
    if cite_problems or slug_probs:
        for line in cite_lines(cite_problems):
            print(line, file=sys.stderr)
        for line in slug_lines(slug_probs):
            print(line, file=sys.stderr)
        print(
            "not baking %s: the synthesis cites what the cards do not support, "
            "or a synth/ file name matches no declared aspect" % a.out, file=sys.stderr
        )
        return 1

    tier_rank = {"answers": 0, "partial": 1, "off": 2}
    cards.sort(key=lambda c: (
        3 if c.get("missing") or c.get("rejected") else tier_rank.get(c.get("fit"), 2), c["id"]
    ))

    gross, unique, in_k, read_r = reduction_trail(manifest, recs_list, verdicts, ids)
    trail = "enumerated %d → unique %d → in %d → 読んだ %d" % (
        gross, unique, in_k, read_r)
    since, until = effective_window(manifest)
    window = "%s..%s" % (since, until) if since or until else ""

    criterion = _criterion(os.path.join(v, a.status))

    # Group by meaning when the vault gives something to group by: declared
    # aspects AND at least one card filed under one. The owner reads the page as
    # units, not as one flat list, so the aspect is the section and its cards sit
    # under it. Without either, nothing to group by -- fall back to the flat
    # rendering (one synthesis, then every card tier-sorted).
    aspects = declared_aspects(os.path.join(v, a.status))
    texts = synth_texts(sdir)
    flagged = any(c.get("flag") for c in cards if not c.get("missing"))
    if aspects and flagged:
        by_flag = {}
        for c in cards:
            by_flag.setdefault(c.get("flag") or "other", []).append(c)
        parts = [synth_block("_top", texts["_top"])] if "_top" in texts else []
        for slug, definition in aspects:
            group = by_flag.pop(slug, [])
            if not group and slug not in texts:
                continue  # a declared aspect nothing was filed under and nothing written for
            parts.append(aspect_section(
                slug, definition, texts.get(slug, ""),
                "".join(render_card(c, recs.get(c["id"], {})) for c in group)))
        # Anything no declared slug covers, including a card flagged with an
        # undeclared slug: shown, never dropped.
        rest = [c for g in by_flag.values() for c in g]
        if rest:
            rest.sort(key=lambda c: (3 if c.get("missing") or c.get("rejected") else
                                     tier_rank.get(c.get("fit"), 2), c["id"]))
            parts.append(aspect_section(
                "other", "宣言されたどの観点にも収まらないもの。", texts.get("other", ""),
                "".join(render_card(c, recs.get(c["id"], {})) for c in rest)))
        body_html = "".join(parts)
    else:
        body_html = render_synth(sdir) + "<h2>検証済みカード</h2>" + "".join(
            render_card(c, recs.get(c["id"], {})) for c in cards)

    name = a.title or (os.path.basename(v) + " · closed")
    doc = (
        "<!doctype html><html lang=ja><head><meta charset=utf-8>"
        '<meta name=viewport content="width=device-width,initial-scale=1">'
        "<title>%s</title><style>%s</style></head><body><main>"
        "<h1>%s</h1>"
        '<p class="meta">%s · %s · %s · '
        "焼き出しは決定論(モデル不在)。"
        "統合はモデル産・下のカードの検証済み"
        "引用のみを根拠、カード本文はモデル産・"
        "数値は機械抽出・引用は逐語。</p>"
        '<div class="crit">%s</div>'
        "%s"
        "</main></body></html>"
        % (esc(name), page_css(), esc(name),
           esc(window), esc(trail), esc(coverage_note(manifest)), esc(criterion),
           body_html)
    )
    out = os.path.join(v, a.out)
    with open(out, "w", encoding="utf-8") as fh:
        fh.write(doc)
    print(json.dumps(
        {"out": out, "cards": len(cards), "trail": trail, "window": window},
        ensure_ascii=False,
    ))
    return 0


if __name__ == "__main__":
    sys.exit(main())
