#!/usr/bin/env python3
"""A plan's line citation into a companion file must resolve, and may carry its claim.

A plan under ``_dev/plan/`` cites its companion directory by line --
``worker.md:54``, ``wiring.md:411-412`` -- so a reader can follow one sentence to
the constraint behind it. Nothing checked those numbers. The cost was measured on
2026-10-02: d-ah-20261001-040027 recorded that round 57 audited all twelve
citations in the plan of the since-retired exsource skill at once, and seven
of the eight re-derivable ones named an unrelated paragraph
(d-ah-20261002-003347). They were repaired twice, both times by a throwaway script in a scratchpad.

What this file decides:

  - a citation whose name carries a ``/`` is a repository path, and that path and
    its lines must exist
  - a bare name is looked for in the plan's companion directory, which is the
    plan's own path with ``.md`` removed, and its lines must exist there
  - a range runs forwards

A bare name that is not in the companion is counted, not failed. The live plan
carries one -- ``SKILL.md:109``, which means ``skills/exsource/SKILL.md:109`` and
is correct -- and no command can know which of this tree's many ``SKILL.md``
files a plan meant. The decidable form is the qualified one, and
``--require-qualified`` is there for a plan that has adopted it.

What it does not decide, and why not -- three mechanisms were measured against
the n=7 citations already known to have been wrong, and all three failed:

  - Matching the backticked names in the citing sentence against the cited
    region, which is the method the queue row proposed -- d-ah-20261002-003347
    named this file and asked that the cited line exist; deriving the claim by
    backtick was the row's wording, not the unit's. Measured over the
    n=17 citations in the live plan: 8 reported no match, and reading them showed
    most were the checker's fault, because a backtick anywhere on the line is
    claimed by whichever clause owns it -- ``(`worker.md:24`, `worker.md:54`);
    `record: bool``` puts the next clause's subject one character away. On the
    n=4 known-wrong wiring.md citations the overlap scored the WRONG line above
    the true one once and scored both at zero twice.
  - Comparing when the citing line was last written against when the companion
    last changed, so a companion that moved under a citation is flagged. Measured
    at 0fe333df^, the commit before the repair: all n=4 wrong wiring.md citations
    had citing lines NEWER than wiring.md, because the folds of rounds 64 and 65
    rewrote the prose around them without re-deriving the numbers -- 3 of the 4
    are 87c33230, round 64, and only one is round 65's d8ad38e1. The rule is
    silent on
    exactly the failure it was built for.
  - Ranking every line of the companion against the citing sentence by shared
    distinctive tokens. Two of the n=4 sentences yield no usable token at all.

So whether a cited line still carries the claim is not decidable from a plan
written in prose, and that half of the rule stays prose (d-ah-20261001-220350).
It becomes decidable when the citation carries its own claim: a backticked span
separated from the citation by whitespace alone is read as an anchor, and the
anchor must appear verbatim inside the cited range.

    (`wiring.md:208-209` `"status": "merged"`)

Whitespace alone, because a comma, a bracket or a word in between hands the span
to some other clause -- measured over the live plan, this form finds n=0 false
anchors among n=17 citations, while any-backtick-on-the-line found 8. It is not
the only thing that can sit there: two citations written side by side put the
second in exactly that position, and reading it as the first's claim refuses a
plan for its spacing, so a span that is itself a citation is skipped. An
unanchored citation is counted and reported, not failed: no plan uses the form
yet, and turning 17 citations into 17 violations would refuse another session's
commit to buy nothing. ``--require-anchor`` is there for a plan that adopts it.

Run with no argument it checks every plan that has a companion directory.
``--plan`` checks one.
"""
from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLANS = Path("_dev/plan")

# A citation is backticked. The bare form is not read: `SKILL.md:109` aside, a
# plan's prose carries file:line shapes that are not citations into a companion.
CITATION = re.compile(r"`([A-Za-z0-9_./-]+\.md):(\d+)(?:-(\d+))?`")
# Whitespace alone between the citation and the anchor. A comma, a bracket or a
# word in between means the span belongs to some other clause. A span that is
# itself a citation is not an anchor either: two citations side by side --
# (`a.md:1` `b.md:2`) -- put one in exactly this position, and reading the
# second as the first's claim refuses a plan for writing them adjacently.
ANCHOR = re.compile(r"\A[ \t]+`([^`\n]+)`")


@dataclass(frozen=True)
class Result:
    violations: tuple[str, ...] = ()
    errors: tuple[str, ...] = ()
    citations: int = 0
    anchored: int = 0
    unqualified: int = 0

    @property
    def returncode(self) -> int:
        if self.errors:
            return 2
        if self.violations:
            return 1
        return 0


def companion_dir(plan: Path) -> Path:
    """The directory beside the plan that holds its companion files."""
    return plan.with_suffix("")


def plans_with_companions(root: Path) -> list[Path]:
    directory = root / PLANS
    if not directory.is_dir():
        return []
    return [p for p in sorted(directory.glob("*.md")) if companion_dir(p).is_dir()]


def check_plan(plan: Path, require_anchor: bool = False,
               require_qualified: bool = False, plan_root: Path = ROOT) -> Result:
    if not plan.is_file():
        return Result(errors=(f"{plan}: not a file",))
    companion = companion_dir(plan)
    if not companion.is_dir():
        return Result(errors=(
            f"{plan}: no companion directory at {companion}; a plan with no "
            "companion has nothing to cite by line",))
    try:
        lines = plan.read_text(encoding="utf-8").splitlines()
    except (UnicodeDecodeError, OSError) as error:
        return Result(errors=(f"{plan}: could not read: {error}",))

    violations: list[str] = []
    total = anchored = unqualified = 0
    cache: dict[Path, list[str] | None] = {}
    for number, line in enumerate(lines, 1):
        for match in CITATION.finditer(line):
            total += 1
            name, start = match.group(1), int(match.group(2))
            end = int(match.group(3) or match.group(2))
            where = f"{plan}:{number}"
            qualified = "/" in name
            target = (plan_root / name) if qualified else (companion / name)
            if target not in cache:
                try:
                    cache[target] = (target.read_text(encoding="utf-8").splitlines()
                                     if target.is_file() else None)
                except (UnicodeDecodeError, OSError):
                    cache[target] = None
            body = cache[target]
            if body is None:
                if qualified:
                    violations.append(
                        f"{where}: cites {name}:{match.group(2)} and {target} is "
                        "not a readable file")
                else:
                    unqualified += 1
                    if require_qualified:
                        violations.append(
                            f"{where}: cites {name}:{match.group(2)}, a bare name "
                            f"that is not in {companion}; write the repository "
                            "path so the citation can be followed by command")
                continue
            if start < 1:
                violations.append(
                    f"{where}: cites {name}:{match.group(2)} and a file's first "
                    "line is 1")
                continue
            if end < start:
                violations.append(
                    f"{where}: cites {name}:{start}-{end}, a range that runs "
                    "backwards")
                continue
            if end > len(body):
                violations.append(
                    f"{where}: cites {name}:{start}-{end} and {name} has "
                    f"{len(body)} lines")
                continue
            anchor = ANCHOR.match(line[match.end():])
            if anchor is not None and CITATION.fullmatch(f"`{anchor.group(1)}`"):
                anchor = None
            if anchor is None:
                if require_anchor:
                    violations.append(
                        f"{where}: cites {name}:{start} and carries no anchor, so "
                        "nothing here decides whether that line still says it")
                continue
            anchored += 1
            claim = anchor.group(1)
            region = "\n".join(body[start - 1:end])
            if claim not in region:
                violations.append(
                    f"{where}: cites {name}:{start}-{end} claiming {claim!r}, "
                    f"which is not in those lines; re-derive the number by "
                    "grepping the companion for that text")
    return Result(tuple(violations), (), total, anchored, unqualified)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="A plan's line citations into its companion must resolve.")
    parser.add_argument("--plan", default=None,
                        help="one plan (default: every plan with a companion)")
    parser.add_argument("--root", default=str(ROOT))
    parser.add_argument("--require-anchor", action="store_true",
                        help="an unanchored citation is a violation, for a plan "
                             "that has adopted the anchor form")
    parser.add_argument("--require-qualified", action="store_true",
                        help="a bare name outside the companion is a violation")
    args = parser.parse_args(argv)
    root = Path(args.root).expanduser()

    if args.plan:
        plan = Path(args.plan).expanduser()
        targets = [plan if plan.is_absolute() else root / plan]
    else:
        targets = plans_with_companions(root)

    violations: list[str] = []
    errors: list[str] = []
    citations = anchored = unqualified = 0
    for plan in targets:
        result = check_plan(plan, args.require_anchor, args.require_qualified, root)
        violations.extend(result.violations)
        errors.extend(result.errors)
        citations += result.citations
        anchored += result.anchored
        unqualified += result.unqualified
    for error in errors:
        print(f"plan-citations: {error}", file=sys.stderr)
    for violation in violations:
        print(violation, file=sys.stderr)
    if errors:
        return 2
    if violations:
        return 1
    print(f"PLAN-CITATIONS-OK {citations} cited, {anchored} anchored, "
          f"{unqualified} unqualified and unresolved, "
          f"{citations - anchored - unqualified} checked for existence only")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
