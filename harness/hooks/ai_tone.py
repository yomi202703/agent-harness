#!/usr/bin/env python3
"""PostToolUse Edit|Write guard ── flag the Japanese prose of a deliverable.

stdlib only, and it never blocks. Exit 2 is used because on PostToolUse that is
what puts the message in front of the model; the write has already happened, so
nothing is undone. Same warning-only shape as visual_guard, for the same reason:
the dictionary's false-positive rate is exactly what is being measured, so a
guard that blocked would suppress the evidence it exists to collect.

Scope is narrow on purpose. ai-tone judges "人が開いて読む成果物" and not the
harness's own documents, and a PostToolUse hook cannot read intent, so it reads
location instead: a prose file that carries Japanese and sits outside every git
working tree. Replayed over the 21,038 Edit/Write calls in the 30 days to
2026-08-06, that is 370 calls across 95 files; the same predicate without the
git test is 3,491 calls across 642 files, nearly all of them SKILL.md, decisions
units and plan docs. Content-hash dedupe then takes the 370 down to roughly one
firing per new draft. Both figures are floors: 7,379 of the 13,013 prose-suffix
calls name a path that no longer exists, and the replay reads disk.

The deliverable is never rewritten here, and the flags are never left in chat
alone: they land in the same vault `run.py check` writes, so the owner's
fix/leave verdicts can still be recorded against them. Doctrine, including what
must not happen to a flag, is harness/ai-tone/DOCTRINE.md.
"""
import hashlib
import json
import os
import pathlib
import sys
from datetime import datetime, timezone, date as date_cls

REPO = pathlib.Path(__file__).resolve().parents[2]
SCRIPTS = REPO / "harness" / "ai-tone" / "scripts"
DOCTRINE = REPO / "harness" / "ai-tone" / "DOCTRINE.md"

STATE = pathlib.Path(
    os.path.expanduser("~/.local/state/agent-harness/ai-tone/seen.json"))
SCHEMA = 1
SEEN_TTL_HOURS = 720

PROSE_SUFFIXES = {".md", ".markdown", ".txt", ".html", ".htm"}
CJK_FLOOR = 100
COVERAGE_FLOOR = 0.80
MAX_BYTES = 512 * 1024
SHOW = 8


def cjk_count(text):
    """Kana plus CJK ideographs. The same range extract.py counts coverage on."""
    return sum(1 for c in text
               if "぀" <= c <= "ヿ" or "一" <= c <= "鿿")


def in_git_worktree(path):
    """True if any ancestor carries .git (a directory, or the file a worktree
    or submodule leaves). Stops at the filesystem root."""
    for anc in path.resolve().parents:
        if (anc / ".git").exists():
            return True
    return False


def _now():
    return datetime.now(timezone.utc)


def load_seen():
    """Returns (seen, note). Expired entries decay silently; a trace that cannot
    be used for a knowable reason is reported rather than swallowed (traces.md)."""
    try:
        raw = STATE.read_text(encoding="utf-8")
    except OSError:
        return {}, None
    try:
        blob = json.loads(raw)
    except ValueError:
        return {}, "seen trace is not valid JSON; nothing was deduped this run"
    if not isinstance(blob, dict):
        return {}, "seen trace is well-formed JSON but not a trace"
    schema = blob.get("schema")
    if schema != SCHEMA:
        return {}, ("seen trace carries schema %r, this writer is %d; "
                    "it was ignored rather than misparsed" % (schema, SCHEMA))
    seen = blob.get("seen")
    if not isinstance(seen, dict):
        return {}, "seen trace has no usable seen map"
    cutoff = _now().timestamp() - SEEN_TTL_HOURS * 3600
    kept = {}
    for key, stamp in seen.items():
        try:
            when = datetime.fromisoformat(stamp).timestamp()
        except (TypeError, ValueError):
            continue
        if when >= cutoff:
            kept[key] = stamp
    return kept, None


def save_seen(seen):
    """Atomic deposit: sibling tmp, then replace. A crash mid-write leaves the
    prior trace or nothing, never a torn interior."""
    blob = {
        "schema": SCHEMA,
        "writer": "ai-tone-hook",
        "date": _now().isoformat(timespec="seconds"),
        "ttl_hours": SEEN_TTL_HOURS,
        "consumer": "ai-tone-hook",
        "fold": "overwritten-by-next-firing; entries decay at ttl",
        "seen": seen,
    }
    try:
        STATE.parent.mkdir(parents=True, exist_ok=True)
        tmp = STATE.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(blob, ensure_ascii=False, indent=1),
                       encoding="utf-8")
        os.replace(tmp, STATE)
    except OSError:
        # Dedupe is an economy, not a correctness property. Losing it costs a
        # repeated message and must not stop a session.
        pass


def is_candidate(path, text):
    if path.suffix.lower() not in PROSE_SUFFIXES:
        return False
    if cjk_count(text) < CJK_FLOOR:
        return False
    if in_git_worktree(path):
        return False
    return True


def main():
    try:
        payload = json.load(sys.stdin)
    except Exception:
        return 0

    tool_input = payload.get("tool_input") or {}
    raw = tool_input.get("file_path") or ""
    if not raw:
        return 0
    path = pathlib.Path(raw).expanduser()

    try:
        if path.stat().st_size > MAX_BYTES:
            return 0
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return 0

    if not is_candidate(path, text):
        return 0

    key = hashlib.sha256(
        ("%s\0%s" % (path.resolve(), text)).encode("utf-8")).hexdigest()
    seen, note = load_seen()
    if key in seen:
        return 0

    sys.path.insert(0, str(SCRIPTS))
    try:
        import extract
        import rules
        import run as ai_tone_run
    except Exception:
        print("ai-tone could not be loaded; the prose of "
              f"{path.name} was not judged", file=sys.stderr)
        return 2

    try:
        got = extract.analyze(path)
    except Exception as exc:
        print(f"ai-tone raised on {path.name}: {type(exc).__name__}: {exc}",
              file=sys.stderr)
        return 2

    seen[key] = _now().isoformat(timespec="seconds")

    if got["coverage"] < COVERAGE_FLOOR:
        # Never report zero flags on prose that was not read. A floor break is a
        # judgement about the artifact, not a bug (DOCTRINE.md step 1).
        save_seen(seen)
        print("ai-tone: coverage %.3f is below the %.2f floor on %s "
              "(%d/%d kana), so the prose was NOT judged"
              % (got["coverage"], COVERAGE_FLOOR, path.name,
                 got["extracted_kana"], got["total_kana"]), file=sys.stderr)
        return 2

    flags = rules.flag(got["units"])
    if not flags:
        save_seen(seen)
        return 0

    vault = ai_tone_run.vault_for(path, date_cls.today().isoformat())
    written = None
    try:
        vault.mkdir(parents=True, exist_ok=True)
        snap = ai_tone_run.next_check_path(vault)
        snap.write_text(json.dumps(
            {"source": str(path), "coverage": got["coverage"],
             "units": got["units"]}, ensure_ascii=False, indent=1),
            encoding="utf-8")
        written = snap.with_suffix(".flags.json")
        written.write_text(json.dumps(flags, ensure_ascii=False, indent=1),
                           encoding="utf-8")
    except OSError as exc:
        written = None
        print(f"ai-tone could not deposit the flags: {exc}", file=sys.stderr)

    save_seen(seen)

    if note:
        print(f"ai-tone: {note}", file=sys.stderr)

    counts = rules.by_origin(flags)
    print("ai-tone: %d flags in %s %s"
          % (len(flags), path.name, counts), file=sys.stderr)
    for f in flags[:SHOW]:
        print("  [%s/%s] %s  %s" % (f["rule"], f["origin"], f["addr"],
                                    f["match"]), file=sys.stderr)
    if len(flags) > SHOW:
        print("  ... %d more" % (len(flags) - SHOW), file=sys.stderr)
    if written:
        print("  flags: %s" % written, file=sys.stderr)
        print("  Take the owner's fix/leave, do not rewrite the artifact:",
              file=sys.stderr)
        print("    python3 %s/verdict.py show --flags %s" % (SCRIPTS, written),
              file=sys.stderr)
    print("  Doctrine: %s" % DOCTRINE, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
