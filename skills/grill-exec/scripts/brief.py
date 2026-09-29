#!/usr/bin/env python3
"""Render the brief for one phase worker.

The worker sees its own phase and nothing else of the plan's body. That is the
reason grill-plan makes every phase carry an Interfaces block: an executor
"sees only its own phase" and "learns the names and shapes its neighbours use
from this block and nowhere else". Pasting the whole plan into every brief
would undo that and put the other phases' wording inside a worker that must not
act on it.

What every brief carries, in order:

1. The herdr-ops completion sentence, in the shape that skill's
   reference/recipes.md (a) fixes. The report path is absolute and already
   expanded, because a $TMPDIR the worker's shell expands differently yields a
   worker that finishes its turn and writes nothing.
2. The frame: the plan's Goal / Approach / Input frame and its Global Constraints,
   which bind every phase implicitly and so are stated explicitly here.
3. The phase itself, blocks verbatim.
4. The standing rules of the stage: reversible decisions are the worker's,
   escalation is only for what git cannot undo or a hole in the plan, and the
   worker never edits the plan.

CLI:

    brief.py render --plan PLAN --phase N --report ABS --cwd DIR [--out FILE]

Exit 0 on a rendered brief, 1 when the phase is not executable, 2 when the plan
could not be read or an argument is wrong.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

import phases as phases_mod  # noqa: E402

COMPLETION = (
    "Write your report to {report} by writing {report}.tmp in the same directory "
    "then renaming it; that file is your only completion signal; do not run "
    "`herdr server stop`, `herdr update`, any herdr leaf with no arguments, or "
    "`herdr machine`; close nothing you did not create."
)

STANDING_RULES = """\
## この phase の走らせ方

- 作業ディレクトリは {cwd} です。ここから出ないこと。
- git で戻せる判断は全部あなたのものです。決めて進めてください。人を呼ぶのは
  Escalation 欄が名指しした場合だけです。
- plan 本体 {plan} は読み取り専用です。書き換えないこと。plan に穴があったら
  直さずに report へ穴として書いて止めてください。
- commit はしないこと。push もしないこと。これを止める仕組みがあるとは限らない
  ので、守るのはあなたです。作業結果は作業ツリーに残せば十分です。
- report には次の四つを書いてください。1. 触った path の一覧。2. Acceptance を
  満たしたと言える根拠。3. Validation の command を自分で走らせた結果、その
  ままの出力。4. 穴があればその一件と、選べる案と、どちらを選ぶかを決める目に
  見える条件。
"""


def render(doc: dict[str, Any], n: int, report: str, cwd: str) -> str:
    phase = next((p for p in doc["phases"] if p["n"] == n), None)
    if phase is None:
        raise phases_mod.PlanError(f"no phase {n} in {doc['plan']}")

    header = doc["header"]
    parts: list[str] = [COMPLETION.format(report=report), ""]

    parts.append("## この plan の frame")
    parts.append("")
    for key in phases_mod.HEADER_FIELDS:
        value = header["fields"].get(key, "").strip()
        if value:
            parts.append(f"**{key}**: {value}")
    gc = header["sections"].get("Global Constraints", "").strip()
    if gc:
        parts.append("")
        parts.append("## Global Constraints ── この phase にも全部かかる")
        parts.append("")
        parts.append(gc)
    parts.append("")

    parts.append(f"## Phase {phase['n']}: {phase['name']}")
    parts.append("")
    for key in phases_mod.REQUIRED_BLOCKS:
        value = phase["blocks"].get(key, "").strip()
        if value:
            parts.append(f"**{key}**:")
            parts.append(value)
            parts.append("")

    parts.append(STANDING_RULES.format(cwd=cwd, plan=doc["plan"]))
    return "\n".join(parts).rstrip() + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Render one phase worker brief.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("render")
    s.add_argument("--plan", required=True)
    s.add_argument("--phase", type=int, required=True)
    s.add_argument("--report", required=True)
    s.add_argument("--cwd", required=True)
    s.add_argument("--out")
    args = ap.parse_args(argv)

    if not args.report.startswith("/"):
        print("brief: --report must be an absolute path", file=sys.stderr)
        return 2

    try:
        doc = phases_mod.load(Path(args.plan).expanduser())
        text = render(doc, args.phase, args.report, args.cwd)
    except phases_mod.PlanError as exc:
        print(f"brief: {exc}", file=sys.stderr)
        return 2

    phase = next(p for p in doc["phases"] if p["n"] == args.phase)
    if args.out:
        Path(args.out).expanduser().write_text(text, encoding="utf-8")
    else:
        sys.stdout.write(text)
    if not phase["executable"]:
        missing = ",".join(phase["missing"]) or "Validation-command"
        print(
            f"brief: phase {args.phase} is not executable (missing: {missing})",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
