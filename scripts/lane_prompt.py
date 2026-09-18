#!/usr/bin/env python3
"""Render one blind-sweep lane's dispatch prompt from the recorded run state.

Why this is a script and not a paragraph of instructions. rika-chan's MEMORY
carried the lane contract as prose for two months and the same four clauses kept
failing, each for the same reason: the clause is about a value that only the run
state knows, so a hand-written prompt gets it wrong whenever attention slips.

- The output schema. A lane told "return JSON" returns the researcher agent's
  default report shape instead; a lane shown the full object with its key names
  copies it. Measured both ways on 2026-07-30.
- The bound catalog hash. Put a real hash inside the example object and lanes
  read it as a placeholder and recompute their own: three of four did, and every
  report was refused. The value has to be given OUTSIDE the example, named as a
  value to copy.
- Read-only. It means the target does not move, not that the lane authors
  nothing. A lane running pytest leaves `__pycache__` under the target and the
  snapshot guard kills the verdict. Measured three times, and "read-only" in the
  prompt did not prevent any of them; naming the tools does.
- The reserved word. `clean` is refused in authored fields as a whole word, so a
  lane that writes `Status.CLEAN` or `no-clean-needed` passes its own reading and
  is refused at the recording step.

Everything above is derived here from `run.json` rather than retyped, so a lane
prompt cannot disagree with the run it belongs to.

    lane_prompt.py ROOT RUN_ID LANE [--evidence-chars N]

Exits 1 when the rendered prompt exceeds the `clean-fork` hook's 4,000-character
spawn limit, because a prompt that is refused at PreToolUse costs no model call
but does cost a round trip to discover.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import observation_dag  # noqa: E402
from evidence_state import RunState  # noqa: E402

SPAWN_LIMIT = 4000

# Tools that write beside what they read. A lane pointed at a target holding any
# of these leaves cache directories inside the snapshot.
CACHE_WRITERS = ("pytest", "ruff", "mypy", "uv", "python3", "python")


def _hazards(target: Path) -> list[str]:
    out = []
    if (target / ".venv").is_dir() or (target / "venv").is_dir():
        out.append(
            "This target carries a virtual environment, so a single python run "
            "leaves `__pycache__` inside the snapshot."
        )
    if (target / "pytest.ini").exists() or (target / "conftest.py").exists() \
            or (target / "tests").is_dir():
        out.append(
            "This target has a test suite. Running it writes `.pytest_cache/` "
            "into the snapshot; report what you would run instead of running it."
        )
    return out


def render(run: RunState, lane: str, evidence_chars: int = 160) -> str:
    cat = run.nodes("catalog")["catalog"]["payload"]
    lanes = cat["plan"]["lanes"]
    if lane not in lanes:
        raise SystemExit(f"lane {lane!r} is not in the recorded plan: {sorted(lanes)}")
    assigned = lanes[lane]
    entries = cat["entries"]
    target = Path(run.target)

    files = "\n".join(f"  {p}" for p in assigned)
    if entries:
        rows = "\n".join(
            f"  {e['id']}  {e['path']}  ── {e['evidence'][:evidence_chars]}"
            for e in entries
        )
        noun = "entry" if len(entries) == 1 else "entries"
        assess = (
            f"Assess every one of these {len(entries)} catalog {noun}, by id:\n\n"
            f"{rows}\n\n"
            "`implicated` means you confirmed the thing exists inside YOUR assigned\n"
            "files. If a previous run already fixed it, that is `not_implicated`.\n"
            "Every entry needs a substantive reason, including the ones you dismiss.\n"
        )
    else:
        assess = "The catalog is empty, so `stale_assessments` is `{}`.\n"

    hazards = _hazards(target)
    hazard_text = ("\n" + "\n".join(f"- {h}" for h in hazards) + "\n") if hazards else ""

    return f"""\
You are a read-only observation lane in a blind sweep. Your lane is `{lane}`.
Target: {target}

Read exactly these {len(assigned)} files, all of them, and cite nothing outside
this list:

{files}

Do not change the target. Read-only means the target does not move, not that you
author nothing: a tool that writes a cache beside what it reads is not read-only.
Do not run {", ".join(CACHE_WRITERS[:-1])} or {CACHE_WRITERS[-1]} against this
target, and do not commit, stage, or create files in it. If something needs
running to be sure, say so and leave it unrun ── the run loses its verdict if the
target moves while you observe it.{hazard_text}
{assess}
Do not use the word "clean" anywhere in what you return. It is a verdict that
belongs to the end of the run, and it is refused as a whole word, case
insensitive: `CLEAN`, `Status.CLEAN` and `no-clean-needed` are all caught, while
`cleanup` and `clean_md` are not. Write "no action needed" instead. A file path
that contains the word is fine; path fields are excluded from the check.

Do not treat this briefing as ground truth. Check it before you act on it, and if
something here is wrong, say so plainly rather than making your report fit it.

OUTPUT CONTRACT ── return this object, with these key names, as the last thing in
your reply. Not a bare array, not prose:

{{
  "claimed_files": [ every assigned path above, copied character for character ],
  "catalog_hash": "<the bound value below>",
  "findings": [
    {{"finding_id": "F1",
      "occurrences": [{{"path": "<one of your assigned files>",
                       "evidence": "<the line or lines that show it>"}}]}}
  ],
  "stale_assessments": {{
    "<entry id>": {{"verdict": "implicated" | "not_implicated",
                   "reason": "<why, substantively>"}}
  }},
  "failed_files": {{"<path>": "<why you could not read it>"}}
}}

BOUND VALUE ── copy this verbatim into `catalog_hash`. Do not compute a hash;
one you calculate yourself will not match and the report will be refused.

catalog_hash = {cat["catalog_hash"]}
"""


def main() -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("root")
    ap.add_argument("run_id")
    ap.add_argument("lane")
    ap.add_argument("--evidence-chars", type=int, default=160,
                    help="how much of each catalog entry's evidence to quote")
    a = ap.parse_args()

    with RunState.open(Path(a.root), a.run_id) as run:
        text = render(run, a.lane, a.evidence_chars)

    print(text)
    if len(text) > SPAWN_LIMIT:
        print(
            f"lane-prompt: {len(text)} characters, over the clean-fork spawn limit of "
            f"{SPAWN_LIMIT}. The hook refuses this at PreToolUse, so no model call "
            "happens. Split the lane rather than trimming the contract: the length is "
            "the assignment, and a lane too big to brief is too big to observe.",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
