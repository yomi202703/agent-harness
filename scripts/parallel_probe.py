#!/usr/bin/env python3
"""Is another writer working in this tree right now? Three signals, one report.

A blind sweep over a tree that moves loses its verdict, so this runs before
`init`. It exists as a script because the same judgement was made from prose
five times and missed five different ways, each of which is now a separate
signal below rather than a sentence someone has to remember:

- Matching a process by NAME caught an unrelated pane's run three times, and on
  2026-08-17 the caller reported "still running" three times about a job of its
  own that had already finished. Under a multiplexer, several processes share a
  name by default. So the full command string is matched against the target
  path, never a bare program name, and the whole command is reported.
- Commit interval is one-directional evidence. Tight commits prove a writer is
  live; a long gap proves nothing. On 2026-08-04 the last commit was 2h27m old
  while the other session was mid-experiment. So a quiet log never produces a
  quiet verdict on its own.
- A session working uncommitted is invisible to the commit log entirely
  (2026-09-01). Working-tree mtime is the only signal that sees it.

And the limit this cannot fix, recorded so the caller does not read more into a
quiet result than it holds: on 2026-09-01 the other writer's daemon started
about thirty minutes AFTER init. A pre-flight probe is necessary and not
sufficient, and the run's real protection is being able to recover cheaply when
the tree moves ── a fresh run_id, an entry-by-entry snapshot comparison, and
re-dispatch of only the lanes whose claimed files actually changed.

    parallel_probe.py TARGET [--window-minutes N] [--json]

Exit 0 when nothing was seen, 1 when a writer is visible, 2 when a probe could
not be run and the question is therefore unanswered.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

TIMEOUT = 20

# A commit this new means a writer was here moments ago. The reverse does
# not hold: see the module docstring on one-directional evidence.
RECENT = 300


class ProbeFailed(Exception):
    """A signal could not be collected. Never downgraded to 'nothing seen'."""


def _run(cmd: list[str], cwd: Path | None = None) -> str:
    try:
        p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True,
                           timeout=TIMEOUT)
    except (OSError, subprocess.SubprocessError) as exc:
        raise ProbeFailed(f"{cmd[0]}: {exc}") from exc
    if p.returncode != 0:
        raise ProbeFailed(f"{' '.join(cmd[:3])} exited {p.returncode}: "
                          f"{p.stderr.strip()[:200]}")
    return p.stdout


def commits(target: Path, n: int = 3) -> list[dict]:
    out = _run(["git", "log", f"-{n}", "--format=%h\t%at\t%an\t%s"], cwd=target)
    rows = []
    for line in out.splitlines():
        h, at, who, subject = line.split("\t", 3)
        rows.append({"sha": h, "at": int(at), "author": who, "subject": subject,
                     "age_seconds": int(time.time()) - int(at)})
    return rows


def processes(target: Path) -> list[dict]:
    """Processes whose FULL command names this target. Never a name match.

    A program name is shared; a path is not. The whole command line is carried
    into the report so the caller can see whose run it is instead of inferring
    it from a name that several panes produce.
    """
    out = _run(["ps", "-Ao", "pid=,ppid=,etime=,command="])
    needle, mine = str(target), os.getpid()
    rows = []
    for line in out.splitlines():
        parts = line.split(None, 3)
        if len(parts) < 4:
            continue
        pid, ppid, etime, command = parts
        if needle not in command or int(pid) == mine:
            continue
        if "parallel_probe" in command:
            continue
        rows.append({"pid": int(pid), "ppid": int(ppid), "etime": etime,
                     "command": command})
    return rows


def touched(target: Path, minutes: int) -> list[dict]:
    """Working-tree files modified inside the window, `.git` excluded.

    This is the only signal that sees a session working without committing.
    """
    cutoff = time.time() - minutes * 60
    rows = []
    for dirpath, dirnames, filenames in os.walk(target):
        dirnames[:] = [d for d in dirnames
                       if d not in (".git", "node_modules", "__pycache__", ".venv")]
        for name in filenames:
            p = Path(dirpath) / name
            try:
                mtime = p.stat().st_mtime
            except OSError:
                continue
            if mtime >= cutoff:
                rows.append({"path": str(p.relative_to(target)),
                             "age_seconds": int(time.time() - mtime)})
    rows.sort(key=lambda r: r["age_seconds"])
    return rows


def uncommitted(target: Path) -> list[str]:
    out = _run(["git", "status", "--porcelain"], cwd=target)
    return [l for l in out.splitlines() if l.strip()]


def probe(target: Path, minutes: int) -> dict:
    report: dict = {"target": str(target), "window_minutes": minutes,
                    "failed_probes": {}}
    for name, fn in (("commits", lambda: commits(target)),
                     ("processes", lambda: processes(target)),
                     ("touched", lambda: touched(target, minutes)),
                     ("uncommitted", lambda: uncommitted(target))):
        try:
            report[name] = fn()
        except ProbeFailed as exc:
            report[name] = None
            report["failed_probes"][name] = str(exc)

    live = []
    if report.get("processes"):
        live.append(f"{len(report['processes'])} process(es) name this target")
    if report.get("touched"):
        live.append(f"{len(report['touched'])} file(s) modified in the last "
                    f"{minutes} min")
    rows = report.get("commits") or []
    if rows and rows[0]["age_seconds"] < RECENT:
        live.append(f"a commit landed {rows[0]['age_seconds']}s ago")
    if len(rows) >= 2:
        gap = rows[0]["at"] - rows[1]["at"]
        report["last_commit_gap_seconds"] = gap
        if rows[0]["age_seconds"] < RECENT and gap < RECENT:
            live.append("commits are landing minutes apart")

    report["live_signals"] = live
    report["verdict"] = ("live" if live
                         else "unanswered" if report["failed_probes"]
                         else "nothing seen")
    report["caveat"] = (
        "A quiet result is not proof the tree is still. A long commit gap is not "
        "evidence of absence, and a writer that starts after this probe will not "
        "appear in it. Plan for cheap recovery rather than trusting this."
    )
    return report


def main() -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("target")
    ap.add_argument("--window-minutes", type=int, default=30)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()

    target = Path(a.target).resolve()
    if not target.is_dir():
        print(f"parallel-probe: {target} is not a directory", file=sys.stderr)
        return 2
    report = probe(target, a.window_minutes)

    if a.json:
        print(json.dumps(report, ensure_ascii=False, indent=1, sort_keys=True))
    else:
        print(f"parallel-probe: {report['verdict']} ── {target}")
        for name, why in report["failed_probes"].items():
            print(f"  unanswered  {name}: {why}")
        for p in report.get("processes") or []:
            print(f"  process     pid {p['pid']} up {p['etime']}  {p['command'][:120]}")
        for f in (report.get("touched") or [])[:10]:
            print(f"  touched     {f['age_seconds']:>6}s ago  {f['path']}")
        extra = len(report.get("touched") or []) - 10
        if extra > 0:
            print(f"              ... and {extra} more")
        for c in (report.get("commits") or [])[:3]:
            print(f"  commit      {c['sha']} {c['age_seconds']:>7}s ago  "
                  f"{c['author']}: {c['subject'][:60]}")
        if report.get("uncommitted"):
            print(f"  uncommitted {len(report['uncommitted'])} path(s) in git status")
        print(f"  note        {report['caveat']}")

    if report["verdict"] == "live":
        return 1
    if report["verdict"] == "unanswered":
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
