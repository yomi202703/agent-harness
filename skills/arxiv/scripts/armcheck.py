#!/usr/bin/env python3
"""Pre-sweep gate: refuse a predicate set with no arm for a declared item.

The predicate set is the one defect no coverage proof can see. A vault declares
what is in scope through `## aspects` and boundary-class paragraphs in
`## criterion`; this script checks that the predicates about to be swept carry
at least one content word DISTINCTIVE to every such item.

Distinctive means: the item's content words minus the subject vocabulary. The
subject vocabulary is the content words of every `## criterion` paragraph that
is not a boundary declaration (in practice Subject. and Contribution., but
selected by "boundary detector did not pick this paragraph", not by those
strings). Matching only on the subject's own generic vocabulary is not a gate.

    armcheck.py VAULT --predicates preds.json [--explain] [--force REASON]

Exit 0 when every declared item has at least one arm on its distinctive words,
or when the vault declares neither aspects nor a boundary class (a
single-subject question that does not split -- reported as such, not as a
silent pass). Exit 1 when any item is uncovered, or when any item's words are
entirely inside the subject vocabulary (undecidable: the gate cannot speak for
it). `--force REASON` exits 0 but prints the reason and the unresolved items to
stderr, so an override is recorded rather than silent.

Matching is the same shape as triage `terms` vocabulary work, but runs BEFORE
the sweep rather than mining the in set after it. One distinctive word is
enough: an item is a class, not a conjunction.
"""
import argparse, json, os, re, sys

# Content-word stop set: fixed by the gate contract so a test can pin it. Not
# the same as triage `_STOP` -- that list demotes domain-generic paper language
# for post-hoc mining; this list only drops words that never distinguish an arm.
STOP = frozenset({
    "that", "this", "with", "from", "which", "what", "when", "their", "them",
    "they", "than", "then", "have", "been", "into", "over", "under", "must",
    "some", "only", "same", "other", "others", "each", "both", "more", "most",
    "less", "such", "does", "doing", "done", "about", "after", "before",
    "above", "below", "between", "because", "paper", "papers", "study",
    "studies", "work", "works", "case", "cases", "also", "would", "could",
    "should", "never", "always", "judge", "judged", "label", "labeled",
    "prefix", "class", "classes", "boundary", "default",
})

_ASPECT = re.compile(r"^-\s+([a-z][a-z0-9-]{1,23})\s*:\s*(\S.*?)\s*$")
# Declaration at the start of a line only. A mid-sentence mention such as
# "is a default-in boundary class" inside Subject. must not pull the whole
# subject paragraph out of the subject vocabulary.
_BOUNDARY_DECL = re.compile(r"^(?:default-in\s+)?boundary\s+class\b", re.I)

UNDECIDABLE_NOTE = (
    "does not name itself with any word the subject does not already use; "
    "gate cannot speak for it"
)


def content_words(text):
    """Lowercase tokens of length >= 4, non-alnum split, stopwords dropped."""
    parts = re.split(r"[^a-zA-Z0-9]+", (text or "").lower())
    return [t for t in parts if len(t) >= 4 and t not in STOP]


def carries(pred_tokens, word):
    """True when a predicate token equals word, or one is a long-enough prefix.

    The shorter side must be at least 5 characters so `agent`/`agents` match
    while `age`/`agent` do not.
    """
    for t in pred_tokens:
        if t == word:
            return True
        if len(t) < len(word):
            shorter, longer = t, word
        else:
            shorter, longer = word, t
        if len(shorter) >= 5 and longer.startswith(shorter):
            return True
    return False


def item_covered(words, pred_token_sets):
    """Covered when at least one of its (already reduced) words is carried.

    Caller must pass the distinctive set (item words minus subject vocabulary).
    An empty set is undecidable and must not be routed here as uncovered.
    """
    if not words:
        return False, None
    for w in words:
        for toks in pred_token_sets:
            if carries(toks, w):
                return True, w
    return False, None


def _read_status(vault):
    path = os.path.join(vault, "STATUS.md")
    if not os.path.isfile(path):
        raise SystemExit("refusing: %s has no STATUS.md" % vault)
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def _section_aspects(text):
    """(section_present, [(slug, definition, words), ...])."""
    m = re.search(r"^##\s+aspects\s*$(.*?)(?=^##\s|\Z)", text, re.M | re.S)
    if not m:
        return False, []
    entries = []
    for line in m.group(1).splitlines():
        if not line.strip():
            continue
        g = _ASPECT.match(line)
        if not g:
            continue
        slug, sentence = g.group(1), g.group(2)
        # Slug hyphen parts are intentional vocabulary; filter them the same way
        # so a 2-char part never becomes a required arm.
        parts = [p for p in slug.lower().split("-") if len(p) >= 4 and p not in STOP]
        words = sorted(set(parts + content_words(sentence)))
        entries.append((slug, sentence, words))
    return True, entries


def _section_criterion(text):
    """Criterion body from its heading to EOF (vault convention)."""
    m = re.search(r"^##\s+criterion\s*$(.*)", text, re.M | re.S)
    if not m:
        return ""
    return m.group(1)


def _criterion_paragraphs(criterion_body):
    """Blank-line split paragraphs as non-empty line lists."""
    if not criterion_body.strip():
        return []
    chunks = re.split(r"\n\s*\n", criterion_body.strip())
    out = []
    for chunk in chunks:
        lines = [ln for ln in chunk.splitlines() if ln.strip()]
        if lines:
            out.append((chunk, lines))
    return out


def _is_boundary_paragraph(lines):
    """True when a line *declares* a boundary class, not merely mentions one."""
    return any(_BOUNDARY_DECL.match(ln.strip()) for ln in lines)


def _subject_vocabulary(criterion_body):
    """Content words of criterion paragraphs the boundary detector did not select.

    Those paragraphs are the subject of the vault (Subject., Contribution.,
    Stage., etc.). Their vocabulary is shared by every predicate set for this
    criterion and must not count as an arm for any item.
    """
    words = set()
    for chunk, lines in _criterion_paragraphs(criterion_body):
        if _is_boundary_paragraph(lines):
            continue
        words.update(content_words(chunk))
    return frozenset(words)


def _boundary_items(criterion_body):
    """Paragraphs that declare a boundary class, as (label, words).

    A paragraph is split on blank lines. A line whose start is
    `Boundary class` or `default-in boundary class` (case-insensitive)
    marks the whole paragraph as a declaration.
    """
    items = []
    for chunk, lines in _criterion_paragraphs(criterion_body):
        if not _is_boundary_paragraph(lines):
            continue
        first = lines[0].strip()
        label = first if len(first) <= 80 else first[:77] + "..."
        words = sorted(set(content_words(chunk)))
        items.append((label, words))
    return items


def _distinctive(words, subject_vocab):
    """Item content words minus subject vocabulary (exact token set difference)."""
    return sorted(set(words) - subject_vocab)


def _load_predicates(path):
    with open(path, encoding="utf-8") as fh:
        doc = json.load(fh)
    if not isinstance(doc, list):
        raise SystemExit(
            "refusing: %s is not a JSON list of predicate strings (got %s)"
            % (path, type(doc).__name__))
    preds = []
    for i, p in enumerate(doc):
        if not isinstance(p, str):
            raise SystemExit(
                "refusing: %s entry %d is not a string (got %s)"
                % (path, i, type(p).__name__))
        preds.append(p)
    return preds


def _format_uncovered(uncovered):
    lines = ["uncovered (%d):" % len(uncovered)]
    for kind, name, words in uncovered:
        lines.append("  %s %s: words looked for: %s"
                     % (kind, name, " ".join(words) if words else "(none)"))
    return "\n".join(lines)


def _format_undecidable(undecidable):
    lines = ["undecidable (%d):" % len(undecidable)]
    for kind, name, raw_words in undecidable:
        lines.append("  %s %s: %s (raw words: %s)"
                     % (kind, name, UNDECIDABLE_NOTE,
                        " ".join(raw_words) if raw_words else "(none)"))
    return "\n".join(lines)


def check(vault, predicates_path, explain=False, force=None):
    """Return exit code; write the report to stdout/stderr as required."""
    text = _read_status(vault)
    aspects_present, aspects = _section_aspects(text)
    criterion = _section_criterion(text)
    subject_vocab = _subject_vocabulary(criterion)
    boundaries = _boundary_items(criterion)

    items = []
    for slug, _sentence, words in aspects:
        items.append(("aspect", slug, words))
    for label, words in boundaries:
        items.append(("boundary", label, words))

    if not items:
        # Real state, not an accidental pass: name which sources were empty.
        aspect_note = ("no aspects declared"
                       if not aspects_present or not aspects
                       else "aspects present")
        # aspects_present with zero readable lines still means nothing declared.
        if not aspects_present:
            aspect_note = "no `## aspects` section"
        elif not aspects:
            aspect_note = "`## aspects` empty or unreadable"
        boundary_note = ("no boundary class declaration in criterion"
                         if not boundaries else "boundary classes present")
        print("nothing to check: %s; %s" % (aspect_note, boundary_note))
        return 0

    preds = _load_predicates(predicates_path)
    pred_token_sets = [content_words(p) for p in preds]

    uncovered = []
    undecidable = []
    covered = []
    for kind, name, words in items:
        checked = _distinctive(words, subject_vocab)
        if not checked:
            undecidable.append((kind, name, words))
            continue
        ok, hit = item_covered(checked, pred_token_sets)
        if ok:
            covered.append((kind, name, checked, hit))
        else:
            uncovered.append((kind, name, checked))

    # The matching word is printed always, not only under --explain. A single
    # match is PRESENCE, never sufficiency, and the word says which of the two
    # you got. Measured on `agent-experience` 2026-07-28: the hand-written set
    # cleared "Boundary class 1, measurement papers" on the word `analysis`,
    # carried by one arm reading `failure analysis` -- which is the narrow
    # reading that criterion's own text explicitly rejects, while the wide arm
    # it asks for (benchmark, evaluation, empirical study) was absent. The
    # procedure-built set cleared the same item on `benchmark`, and 26 of the 86
    # records it found that the hand set never saw came through that one arm.
    # Both are "covered" here. Read the word before believing the verdict.
    for kind, name, words, hit in covered:
        if explain:
            print("covered %s %s: matched on %s (looked for: %s)"
                  % (kind, name, hit, " ".join(words)))
        else:
            print("covered %s %s: matched on %s" % (kind, name, hit))

    if not uncovered and not undecidable:
        print("ok: %d item(s) covered. This gate sees ABSENCE of a class's own "
              "vocabulary, never thinness: one matching word clears an item. "
              "Read the matched words above against what the criterion asked "
              "the class to be read as." % len(covered))
        return 0

    parts = []
    if uncovered:
        parts.append(_format_uncovered(uncovered))
    if undecidable:
        parts.append(_format_undecidable(undecidable))
    report = "\n".join(parts)

    if force is not None:
        # Override is recorded, not silent -- reason and items leave on stderr.
        sys.stderr.write("force: %s\n" % force)
        sys.stderr.write(report + "\n")
        return 0

    print(report)
    return 1


def main(argv=None):
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("vault", help="vault directory holding STATUS.md")
    ap.add_argument("--predicates", required=True,
                    help="JSON list of predicate strings about to be swept")
    ap.add_argument("--explain", action="store_true",
                    help="also print which word covered each item")
    ap.add_argument("--force", default=None, metavar="REASON",
                    help="exit 0 despite uncovered/undecidable items; "
                         "print reason + items on stderr")
    a = ap.parse_args(argv)
    return check(a.vault, a.predicates, explain=a.explain, force=a.force)


if __name__ == "__main__":
    sys.exit(main())
