"""Every relative link inside a skill package must resolve.

A dangling link is invisible at runtime: the executor is told to open a file,
finds nothing, and continues without it. This test is the only thing that sees it.

`design/` was scanned alongside the skill packages for the same reason: it held
prose an executor was told to open (the gates, the named tells, the form
catalogue), and a scan limited to skills/ missed eleven breaks the moment two
files moved into it. That unit was retired with hallmark on 2026-08-06
(d-ah-20260806-009). The root is still tested for rather than assumed, so a
comparable prose unit added later is picked up without editing this file.
"""
import re
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
LINK = re.compile(r"\]\(([^)#][^)]*)\)")
# `references/diagnose.md` and the like, inside backticks. Deliberately narrow:
# no spaces, no glob, no leading `/` or `~`, a suffix this repository actually
# opens, and at least one `/`.
#
# The `/` is what makes this a path rather than a mention. Without it the first
# run flagged 78 "breaks" that were all bare filenames used as examples ──
# `benchmark.md`, `create_docx.py`, and `style-profile.md`, which upstream tells
# the user to create at their own project root and does not ship. A gate at that
# precision gets an exception list bolted on instead of being believed.
BACKTICK_PATH = re.compile(r"`([A-Za-z0-9_][A-Za-z0-9_.-]*(?:/[A-Za-z0-9_.-]+)+\.(?:md|py))`")
# The same, plus `some/dir/` ── used only on files this repository wrote. A
# trailing-slash token is a routing claim in our own prose and a placeholder in
# someone else's: applied to the donor trees it flags `old_skill/outputs/` and
# `without_skill/outputs/` in skill-creator's examples, which are illustrations,
# not paths. Different confidence in different authors, so different patterns.
BACKTICK_PATH_OR_DIR = re.compile(
    r"`([A-Za-z0-9_][A-Za-z0-9_.-]*(?:/[A-Za-z0-9_.-]+)+(?:\.(?:md|py)|/))`")


def scanned_roots():
    """Every directory whose markdown an executor is told to open, by name."""
    roots = [d for d in sorted((REPO / "skills").iterdir()) if (d / "SKILL.md").exists()]
    design = REPO / "design"
    if design.is_dir():
        roots.append(design)
    return roots


def collect_dangling(skill_dir, include_vendor=False):
    """Return [(source relative to skill_dir, unresolved target), ...].

    `vendor/` is skipped by default. A vendored tree is byte-identical to a
    pinned upstream commit by contract (`NOTICE.md`, d-ah-20260809-001), so this
    test can never act on what it finds there ── the only permitted fixes are
    re-pinning or reporting upstream, and neither is what a red assertion on a
    donor file asks for. The predicate matches `skillctl`'s: `vendor` as the
    first component relative to the skill root, and nothing else.

    Skipping it is not free. The first vendored tree this mattered for,
    `natural-japanese`, is routed to by its own `SKILL.md`, so an executor does
    open files under `vendor/`. `test_vendored_skill_docs_an_executor_opens_resolve`
    below keeps that part covered; what this skips is `corpus/` and
    `experiments/`, which nothing opens. As measured on 2026-08-17 all four
    breaks there were `[Cloudflare Workers](...)` placeholders inside a quoted
    example sentence in a corpus report ── prose that happens to match the link
    regex, not links.
    """
    out = []
    for path in sorted(skill_dir.rglob("*.md")):
        if path.is_symlink() and not path.exists():
            continue
        rel = path.relative_to(skill_dir).parts
        if not include_vendor and rel and rel[0] == "vendor":
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        for match in LINK.finditer(text):
            target = match.group(1)
            if target.startswith(("http://", "https://", "mailto:", "#")):
                continue
            resolved = (path.parent / target).resolve()
            if not (resolved.exists() or resolved.is_symlink()):
                out.append((str(path.relative_to(skill_dir)), target))
    return out


def collect_dangling_backtick_paths(base, prefix=None, also=(), pattern=None,
                                    top_level_only=False):
    """Return [(source relative to base, unresolved backticked path), ...].

    Only tokens that already look like a file this repository would open: a
    relative path ending in `.md` or `.py`, no spaces, no glob, not absolute and
    not `~`-rooted. Anything looser turns shell snippets and placeholders into
    failures, and a gate that cries wolf gets an exception added instead of a fix.

    `prefix` narrows it further to paths starting with that string, which is how
    a wrapper package checks only its own routing into `vendor/`.

    `also` holds extra bases a path may resolve against. A vendored skill cites
    two roots at once ── `references/foo.md` from the skill directory and
    `corpus/reports/bar.md` from the donor repository root ── and resolving
    against only the first reports the second as broken when it is merely
    addressed from elsewhere.
    """
    bases = (base,) + tuple(also)
    rx = pattern or BACKTICK_PATH
    files = sorted(base.glob("*.md")) if top_level_only else sorted(base.rglob("*.md"))
    out = []
    for path in files:
        if path.is_symlink() and not path.exists():
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        for match in rx.finditer(text):
            target = match.group(1)
            if prefix is not None and not target.startswith(prefix):
                continue
            if not any((b / target).exists() for b in bases):
                out.append((str(path.relative_to(base)), target))
    return out


# Donor citations to files the donor does not ship. Measured 2026-08-17 against
# coji/natural-japanese@0f1cc1c: its `references/` cite two archived corpus
# reports, `deep-analysis.md` and `sweep_nested_attributive.md`, and
# `corpus/reports/archive/` is not in the published tree at all.
#
# These are allowed rather than fixed because the tree is byte-identical by
# contract, and they are citations to evidence rather than instructions to open
# a file ── losing them costs traceability, not execution. That distinction is
# the whole allowance: an unresolvable path that an executor is told to *read to
# do the work* does not belong here, it belongs in a re-pin.
#
# It is worth knowing what this costs. The claim that upstream dropped its
# nested-attributive detector because the false-positive rate never fell below
# 5% is sourced to `sweep_nested_attributive.md`, and that file is not here ── the
# number survives only as the summary written into `translationese.md`.
KNOWN_VENDOR = {
    ("natural-japanese", "vendor/natural-japanese/skills/natural-japanese",
     "references/forbidden-patterns.md", "corpus/reports/archive/deep-analysis.md"),
    ("natural-japanese", "vendor/natural-japanese/skills/natural-japanese",
     "references/readability-antipatterns.md",
     "corpus/reports/archive/sweep_nested_attributive.md"),
    ("natural-japanese", "vendor/natural-japanese/skills/natural-japanese",
     "references/revision-guide.md", "corpus/reports/archive/deep-analysis.md"),
    ("natural-japanese", "vendor/natural-japanese/skills/natural-japanese",
     "references/translationese.md",
     "corpus/reports/archive/sweep_nested_attributive.md"),
}


# Breaks that predate this test, each one inside donor content that is on its way
# out. The test asserts the set never grows; whatever deletes the file deletes its
# entry here too, and an empty list is the end state.
KNOWN = set()


class SkillLinksResolve(unittest.TestCase):
    def test_no_dangling_link_outside_the_known_set(self):
        found = set()
        for root in scanned_roots():
            for src, target in collect_dangling(root):
                found.add((root.name, src, target))
        new_breaks = sorted(found - KNOWN)
        self.assertEqual(new_breaks, [], f"{len(new_breaks)} new dangling links: {new_breaks[:10]}")

    def test_vendored_skill_docs_an_executor_opens_resolve(self):
        """The part of a vendored tree we route an executor into must resolve.

        `collect_dangling` skips `vendor/` because a break in donor content is
        not ours to fix. That reasoning stops at the files our own `SKILL.md`
        points into: routing an executor at a vendored `SKILL.md` whose
        `references/` are missing fails the same silent way as our own break
        would. This is greenable without editing the donor ── the fix is to pin a
        different upstream commit, or to stop routing there.

        This checks backticked paths, not markdown links. Written as a link test
        it passed while checking nothing: the two vendored trees hold 24 markdown
        files and zero relative `](...)` links between them, because upstream
        writes `references/diagnose.md` in backticks. Backticks are how the
        executor is actually told which file to open, so that is where the
        breakage would be.
        """
        found = set()
        for root in scanned_roots():
            for vendored in sorted(root.glob("vendor/*/**/SKILL.md")):
                donor_root = root / "vendor" / vendored.relative_to(root / "vendor").parts[0]
                for src, target in collect_dangling_backtick_paths(
                        vendored.parent, also=(donor_root,)):
                    found.add((root.name, str(vendored.parent.relative_to(root)),
                               src, target))
        broken = sorted(found - KNOWN_VENDOR)
        self.assertEqual(broken, [], f"{len(broken)} unresolvable paths in vendored "
                                     f"docs an executor is routed into: {broken[:10]}")

    def test_vendor_allowance_holds_nothing_already_resolved(self):
        """A KNOWN_VENDOR entry that now resolves is a stale allowance.

        Re-pinning a donor to a commit that ships the missing file should shrink
        this set, and nothing else would notice that it had.
        """
        live = set()
        for root in scanned_roots():
            for vendored in sorted(root.glob("vendor/*/**/SKILL.md")):
                donor_root = root / "vendor" / vendored.relative_to(root / "vendor").parts[0]
                for src, target in collect_dangling_backtick_paths(
                        vendored.parent, also=(donor_root,)):
                    live.add((root.name, str(vendored.parent.relative_to(root)),
                              src, target))
        stale = sorted(KNOWN_VENDOR - live)
        self.assertEqual(stale, [], f"KNOWN_VENDOR carries {len(stale)} entries "
                                    f"that now resolve: {stale}")

    def test_our_own_routing_into_vendor_resolves(self):
        """A package wrapping a vendored tree must point at files that exist.

        The wrapper `SKILL.md` carries the mapping from upstream's own relative
        paths to where they landed under `vendor/`. Nothing else checks that
        table, and a typo in it sends the executor nowhere while every other gate
        stays green.
        """
        broken = []
        for root in scanned_roots():
            if not (root / "vendor").is_dir():
                continue
            for src, target in collect_dangling_backtick_paths(
                    root, prefix="vendor/", pattern=BACKTICK_PATH_OR_DIR,
                    top_level_only=True):
                broken.append((root.name, src, target))
        self.assertEqual(broken, [], f"{len(broken)} wrapper paths into vendor/ "
                                     f"do not resolve: {broken[:10]}")

    def test_known_set_holds_nothing_already_gone(self):
        """A KNOWN entry for a file that no longer exists is a stale allowance."""
        by_name = {r.name: r for r in scanned_roots()}
        stale = sorted(e for e in KNOWN
                       if e[0] not in by_name or not (by_name[e[0]] / e[1]).exists())
        self.assertEqual(stale, [], f"KNOWN carries {len(stale)} entries whose file is gone: {stale}")


if __name__ == "__main__":
    unittest.main()
