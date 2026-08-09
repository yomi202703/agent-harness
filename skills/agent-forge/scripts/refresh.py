"""Re-fetch shelf A entries that cannot be checked on this machine.

Only `verify_locally: false` entries are refreshed here. The surfaces that are
installed locally are confirmed during the conversation, which is faster and
more reliable than asking a search agent about a file that is already on disk.

This prints commands. It does not run them: a refresh replaces the evidence the
dictionary rests on, and that is the owner's call.

`-p/--single` takes a value, so it swallows a following `--prompt-file`. The
command below deliberately omits it, and omits `--permission-mode` and `--out`
for the reasons recorded on `command_for`.
"""

from __future__ import annotations

import argparse
import datetime as dt
import shlex
import sys
from pathlib import Path

import dictionary


def stale_entries(reference_root: Path, today: dt.date) -> list[str]:
    """Names of remote-only entries whose stale_after has passed."""
    names = []
    for entry in dictionary.load_shelf(reference_root, "runtimes"):
        meta = entry.meta
        if meta.get("verify_locally") is True:
            continue
        stale_after = meta.get("stale_after")
        if isinstance(stale_after, dt.date) and today > stale_after:
            names.append(entry.path.name)
    return sorted(names)


def command_for(brief: Path, out: Path) -> list[str]:
    """The argv for one lane, plus the redirection that captures it.

    Two flags the plan specified are deliberately absent.

    `--permission-mode` is never passed to grok (d-ah-20260731-015). The value
    the plan named, `auto`, was measured during that build to silently cancel
    shell commands while still exiting 0, so a lane would report a refresh it
    never performed -- and grok's own config already carries
    `permission_mode = "always-approve"`, which the flag was overriding.

    `--out` does not exist. It is in no row of the headless flag table in
    `~/.grok/docs/user-guide/14-headless-mode.md` and appears nowhere else in
    those docs; grok writes to stdout. So the destination is a shell
    redirection, which is also why this returns something to print rather than
    something to exec.
    """
    return [
        "grok",
        "--output-format", "plain",
        "--prompt-file", shlex.quote(str(brief)),
        ">", shlex.quote(str(out)),
    ]


def lanes_for(reference_root: Path, names: list[str]) -> tuple[list[str], list[str]]:
    """The lane briefs that actually feed the named entries, and what they miss.

    Printing every brief on disk asks an owner to re-run six research lanes,
    at six lanes of time and metered spend, when one entry went stale -- and
    lands five raw files superseding evidence nobody asked to replace. Each
    entry already names the raw lane files it rests on, so the mapping is in
    the data.

    An entry resting only on local observation has no lane and is returned in
    the second list rather than silently dropped: it still needs refreshing,
    just not this way.
    """
    stems: set[str] = set()
    unmapped = []
    wanted = set(names)
    for entry in dictionary.load_shelf(reference_root, "runtimes"):
        if entry.path.name not in wanted:
            continue
        found = set()
        for source in entry.meta.get("sources") or []:
            if not isinstance(source, dict):
                continue
            path = Path(str(source.get("path", "")))
            if path.parent.name == "lanes" and path.parent.parent.name == "raw":
                if (reference_root / "lanes" / f"{path.stem}.txt").is_file():
                    found.add(path.stem)
        if found:
            stems |= found
        else:
            unmapped.append(entry.path.name)
    return sorted(stems), sorted(unmapped)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Report which dictionary entries need re-fetching.")
    parser.add_argument("reference_root", type=Path)
    parser.add_argument("--today", default=None)
    args = parser.parse_args(argv)
    today = dt.date.fromisoformat(args.today) if args.today else dt.date.today()

    names = stale_entries(args.reference_root, today)
    if not names:
        print("nothing to refresh", file=sys.stderr)
        return 0

    print("expired remote entries: " + ", ".join(names), file=sys.stderr)
    print("run each lane, then update last_verified and stale_after by hand:", file=sys.stderr)
    stamp = today.isoformat()
    stems, unmapped = lanes_for(args.reference_root, names)
    if unmapped:
        print(
            "no lane brief covers: " + ", ".join(unmapped) + " -- refresh by hand",
            file=sys.stderr,
        )
    for stem in stems:
        brief = args.reference_root / "lanes" / f"{stem}.txt"
        out = args.reference_root / "raw" / "lanes" / f"{stem}-{stamp}.md"
        print(" ".join(command_for(brief, out)))
    print(
        "keep the existing raw files; add the new ones beside them, "
        "and mark superseded facts rather than deleting them.",
        file=sys.stderr,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
