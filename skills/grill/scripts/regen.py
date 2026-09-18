#!/usr/bin/env python3
"""Breed new questions from a recorded answer into the grill ledger.

The breeder is grill's only question author: main records answers and sets
dispositions; this script hands the slot table, the owner's whole verbatim
record, the ledger and the fresh answer to a context-free external worker
(the record, not the slot digests, is what lets it widen the frame instead
of only refining the last answer), vets every item the worker
returns, and appends the survivors to the ledger. A zero-yield run is a
complete run ── breeding is attempted every time, not harvested every time.

Vendor names and pins live here, at the dispatch site, never in SKILL.md.
The worker is contained: no subagents, no shell, stripped harness cells,
isolated HOME. Test hooks: REGEN_FAKE_RESULT / REGEN_FAKE_CODEX_RESULT
substitute worker replies (and suppress every real dispatch);
REGEN_SHOW_DISPATCH=1 prints the assembled dispatch instead of running it.
"""
from __future__ import annotations

import argparse
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

import slots  # noqa: E402

MODEL = "grok-4.6"
EFFORT = "high"
TIMEOUT = 900
# Fallback engine when the primary cannot answer (auth, balance, network,
# missing binary, unusable reply). Model and effort are pinned here at the
# dispatch site; never inherit the host's config.
CODEX_MODEL = "gpt-5.6-sol"
CODEX_EFFORT = "high"

STRIP_ENV = {
    f"GROK_{vendor}_{cell}_ENABLED": "false"
    for vendor in ("CLAUDE", "CURSOR")
    for cell in ("SKILLS", "RULES", "AGENTS", "MCPS", "HOOKS")
}

SCHEMA = {
    "type": "object",
    "properties": {
        "questions": {
            "type": "array",
            "minItems": 0,
            "maxItems": 5,
            "items": {
                "type": "object",
                "properties": {
                    "text": {"type": "string", "minLength": 1},
                    "born_from": {"enum": list(slots.SLOT_NAMES)},
                },
                "required": ["text", "born_from"],
                "additionalProperties": False,
            },
        },
        "readings": {
            "type": "array",
            "minItems": 1,
            "maxItems": 5,
            "items": {
                "type": "object",
                "properties": {
                    "reading": {"type": "string", "minLength": 1},
                    "instance": {"type": "string", "minLength": 1},
                },
                "required": ["reading", "instance"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["questions", "readings"],
    "additionalProperties": False,
}

PROMPT = """An owner just answered a question about a piece of work being framed. Breed the NEW questions this answer creates ── doubts that did not exist before the answer, or that the answer sharpens ── and, reading the answer against everything the owner has said so far, the doubts the frame as a whole still leaves open: what the answer did not touch, what no slot yet decides, what two of the owner's statements together imply but nobody has asked. Do not restate questions the ledger already carries. Do not evaluate the answer. Return zero questions when the answer settles more than it opens and the record leaves nothing undecided.

The slot table (the frame so far, with its live questions):
{table}

Everything the owner has said so far, verbatim, oldest first (the slot values above are main's one-line digests of this record; where the two differ, the record is the source):
{said}

The full question ledger:
{ledger}

The answer just recorded, born from slot {born_from}:
{answer}

Each bred question must be one line, at most 500 bytes of UTF-8, and carry born_from naming the slot it was born from (one of: outcome, constraint, out_of_scope, done_criteria).

Also list the READINGS of the answer just recorded: every way the owner's words can be taken, read against the record and the ledger (the question whose status is `asked` and its note are what the answer replies to). Two readings are different only when the concrete instance each implies differs; readings that imply the same instance are one reading. Order them by plausibility, most plausible first: the session proceeds on the first unless it re-marks. Always return at least one reading and at most five. Each reading is one line in the owner's language, at most 300 bytes of UTF-8; each instance is one line naming the row, column, file, screen or event that reading implies, at most 300 bytes. Do not restate the answer; name what it is taken to mean.

Reply ONLY with JSON matching the schema: 0..5 questions and 1..5 readings.
"""


def said_record(state: dict) -> str:
    """The owner's utterances, numbered, in the order they were said.

    The breeder reads the whole record, not the slot digests alone: a
    breeder that saw four one-line slots and the latest answer could only
    refine that answer, and every question it bred narrowed the frame
    (owner's finding, 2026-09-09). The record is what lets it ask about
    what the frame has not yet decided.
    """
    said = state.get("said") or []
    if not said:
        return "(nothing on record yet)"
    return "\n".join(f"{i}. {row['text']}" for i, row in enumerate(said, 1))


def build_prompt(state: dict, born_from: str, answer: str) -> str:
    ledger_rows = state.get("questions", [])
    ledger = "\n".join(
        slots.question_line(row) for row in ledger_rows) or "(empty)"
    return PROMPT.format(
        table=slots.render(state), said=said_record(state), ledger=ledger,
        born_from=born_from, answer=answer)


def payload_questions(payload: Any) -> list:
    """Schema-level check; a miss is a runtime failure, not a vetting drop."""
    if not isinstance(payload, dict) or not isinstance(
            payload.get("questions"), list):
        raise RuntimeError("worker reply does not match the schema")
    return payload["questions"]


def payload_readings(payload: Any) -> list:
    """A reply without readings is a runtime failure ── the fallback runs."""
    if not isinstance(payload, dict) or not isinstance(
            payload.get("readings"), list):
        raise RuntimeError("worker reply carries no readings")
    return payload["readings"]


def payload_pair(payload: Any) -> tuple[list, list]:
    return payload_questions(payload), payload_readings(payload)


def grok_argv(bin_path: str, prompt: str, cwd: str) -> list[str]:
    return [
        bin_path,
        "-p",
        prompt,
        "-m",
        MODEL,
        "--effort",
        EFFORT,
        "--json-schema",
        json.dumps(SCHEMA, separators=(",", ":")),
        "--disallowed-tools",
        "Agent",
        "--deny",
        "Bash",
        "--cwd",
        cwd,
    ]


def codex_argv(bin_path: str, prompt: str, schema_path: str,
               out_path: str, cwd: str) -> list[str]:
    return [
        bin_path,
        "exec",
        "--sandbox",
        "read-only",
        "--skip-git-repo-check",
        "--json",
        "--output-schema",
        schema_path,
        "-o",
        out_path,
        "-m",
        CODEX_MODEL,
        "-c",
        f"model_reasoning_effort={CODEX_EFFORT}",
        "-C",
        cwd,
        prompt,
    ]


def grok_bin() -> str:
    found = shutil.which("grok")
    if found:
        return found
    fallback = Path.home() / ".grok" / "bin" / "grok"
    if fallback.is_file():
        return str(fallback)
    raise RuntimeError("grok is not on PATH")


def isolated_home(tmp: Path, real_home: Path | None = None) -> Path:
    """Home that keeps grok auth and drops user skills and harness cells."""
    src = (real_home or Path.home()) / ".grok"
    dest = tmp / "home"
    dest.mkdir()
    if src.exists():
        (dest / ".grok").symlink_to(src)
    return dest


def run_grok(prompt: str) -> tuple[list, list]:
    env = os.environ.copy()
    env.update(STRIP_ENV)
    bin_path = grok_bin()
    with tempfile.TemporaryDirectory(prefix="grill-regen-") as raw:
        tmp = Path(raw)
        env["HOME"] = str(isolated_home(tmp))
        cwd = tmp / "cwd"
        cwd.mkdir()
        cmd = grok_argv(bin_path, prompt, str(cwd))
        try:
            proc = subprocess.run(
                cmd, check=False, capture_output=True, text=True,
                encoding="utf-8", timeout=TIMEOUT, env=env)
        except FileNotFoundError as e:
            raise RuntimeError("grok is not on PATH") from e
        except subprocess.TimeoutExpired as e:
            raise RuntimeError(f"grok timed out after {TIMEOUT}s") from e
    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout or "").strip() \
            or f"exit {proc.returncode}"
        raise RuntimeError(err)
    raw_out = (proc.stdout or "").strip()
    if not raw_out:
        raise RuntimeError("grok returned empty stdout")
    try:
        envelope = json.loads(raw_out)
    except json.JSONDecodeError as e:
        raise RuntimeError("grok stdout is not JSON") from e
    if not isinstance(envelope, dict):
        raise RuntimeError("grok output is not a JSON object")
    err = envelope.get("structuredOutputError")
    if err:
        raise RuntimeError(f"structuredOutputError: {err}")
    so = envelope.get("structuredOutput")
    if isinstance(so, dict):
        return payload_pair(so)
    return payload_pair(envelope)


def codex_bin() -> str:
    found = shutil.which("codex")
    if found:
        return found
    raise RuntimeError("codex is not on PATH")


def run_codex(prompt: str) -> tuple[list, list]:
    bin_path = codex_bin()
    with tempfile.TemporaryDirectory(prefix="grill-regen-codex-") as raw:
        tmp = Path(raw)
        schema_path = tmp / "schema.json"
        schema_path.write_text(
            json.dumps(SCHEMA, separators=(",", ":")), encoding="utf-8")
        out_path = tmp / "last-message.json"
        cwd = tmp / "cwd"
        cwd.mkdir()
        cmd = codex_argv(
            bin_path, prompt, str(schema_path), str(out_path), str(cwd))
        try:
            proc = subprocess.run(
                cmd, check=False, capture_output=True, text=True,
                encoding="utf-8", timeout=TIMEOUT)
        except FileNotFoundError as e:
            raise RuntimeError("codex is not on PATH") from e
        except subprocess.TimeoutExpired as e:
            raise RuntimeError(f"codex timed out after {TIMEOUT}s") from e
        if proc.returncode != 0:
            err = (proc.stderr or proc.stdout or "").strip() \
                or f"exit {proc.returncode}"
            raise RuntimeError(err)
        if not out_path.is_file():
            raise RuntimeError("codex wrote no last-message file")
        raw_out = out_path.read_text(encoding="utf-8").strip()
    if not raw_out:
        raise RuntimeError("codex last message is empty")
    try:
        payload = json.loads(raw_out)
    except json.JSONDecodeError as e:
        raise RuntimeError("codex last message is not JSON") from e
    return payload_pair(payload)


def fake_reply(path_value: str, label: str) -> tuple[list, list]:
    """Read a substituted worker reply; failures walk the real error path."""
    try:
        raw = Path(path_value).read_text(encoding="utf-8")
    except OSError as e:
        raise RuntimeError(f"{label} fake result unreadable: {e}") from e
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError as e:
        raise RuntimeError(f"{label} fake result is not JSON") from e
    return payload_pair(payload)


def vet(items: list) -> list[dict]:
    kept: list[dict] = []
    for item in items:
        if not isinstance(item, dict) or not isinstance(
                item.get("text"), str):
            print("dropped: malformed item", file=sys.stderr)
            continue
        text = item["text"].strip()
        born = item.get("born_from")
        if not text or "\n" in item["text"] or "\r" in item["text"]:
            print(f"dropped: not a single non-empty line: {text[:60]!r}",
                  file=sys.stderr)
            continue
        if len(text.encode("utf-8")) > slots.Q_TEXT_MAX_BYTES:
            print(f"dropped: over {slots.Q_TEXT_MAX_BYTES} bytes:"
                  f" {text[:60]!r}", file=sys.stderr)
            continue
        if born not in slots.SLOT_NAMES:
            print(f"dropped: bad born_from {born!r}: {text[:60]!r}",
                  file=sys.stderr)
            continue
        if slots.FORBIDDEN_TOKEN in text:
            print(f"dropped: contains {slots.FORBIDDEN_TOKEN!r}:"
                  f" {text[:60]!r}", file=sys.stderr)
            continue
        kept.append({"text": text, "born_from": born})
    if len(kept) > 5:
        kept = kept[:5]
        print("truncated to 5", file=sys.stderr)
    return kept


def vet_readings(items: list) -> list[dict]:
    """Keep well-formed, distinct readings; a distinct reading is one whose
    instance differs (compared case-insensitively with surrounding
    whitespace stripped; internal whitespace counts)."""
    kept: list[dict] = []
    seen: set[str] = set()
    for item in items:
        if (not isinstance(item, dict)
                or not isinstance(item.get("reading"), str)
                or not isinstance(item.get("instance"), str)):
            print(f"dropped: malformed reading: {str(item)[:60]!r}",
                  file=sys.stderr)
            continue
        reading, instance = item["reading"].strip(), item["instance"].strip()
        label = reading[:60]
        if (not reading or not instance
                or any(c in item["reading"] + item["instance"]
                       for c in "\n\r")):
            print(f"dropped: not a single non-empty line: {label!r}",
                  file=sys.stderr)
            continue
        if (len(reading.encode("utf-8")) > slots.READING_MAX_BYTES
                or len(instance.encode("utf-8")) > slots.READING_MAX_BYTES):
            over = (reading if len(reading.encode("utf-8"))
                    > slots.READING_MAX_BYTES else instance)
            print(f"dropped: over {slots.READING_MAX_BYTES} bytes:"
                  f" {over[:60]!r}", file=sys.stderr)
            continue
        if slots.FORBIDDEN_TOKEN in reading or slots.FORBIDDEN_TOKEN in instance:
            print(f"dropped: contains {slots.FORBIDDEN_TOKEN!r}: {label!r}",
                  file=sys.stderr)
            continue
        key = instance.casefold()
        if key in seen:
            print(f"dropped: same instance as an earlier reading: {label!r}",
                  file=sys.stderr)
            continue
        seen.add(key)
        kept.append({"reading": reading, "instance": instance})
    if len(kept) > slots.READINGS_MAX:
        kept = kept[:slots.READINGS_MAX]
        print(f"truncated to {slots.READINGS_MAX}", file=sys.stderr)
    return kept


def record(items: list[dict]) -> list[str]:
    """Append each question to the ledger; return the lines main prints."""
    lines: list[str] = []
    for item in items:
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            rc = slots.main(["q", "add", item["born_from"], item["text"]])
        if rc != 0:
            reason = err.getvalue().strip() or "ledger rejected the item"
            print(f"dropped: {reason}: {item['text'][:60]!r}",
                  file=sys.stderr)
            continue
        qid = out.getvalue().strip()
        lines.append(f"{qid} [{item['born_from']}] {item['text']}")
    return lines


def show_dispatch(prompt: str) -> int:
    with tempfile.TemporaryDirectory(prefix="grill-regen-show-") as raw:
        tmp = Path(raw)
        home = isolated_home(tmp)
        cwd = tmp / "cwd"
        cwd.mkdir()
        report = {
            "grok_argv": grok_argv("grok", prompt, str(cwd)),
            "codex_argv": codex_argv(
                "codex", prompt, str(tmp / "schema.json"),
                str(tmp / "last-message.json"), str(cwd)),
            "home": str(home),
            "stripped_env": sorted(STRIP_ENV),
            "prompt": prompt,
        }
        print(json.dumps(report, ensure_ascii=False))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Breed new questions from a recorded answer.")
    parser.add_argument("born_from")
    parser.add_argument("answer", nargs="*")
    parser.add_argument("--from-said", action="store_true",
                        help="take the answer from the last `slots.py said` entry, verbatim")
    args = parser.parse_args(argv)
    if args.born_from not in slots.SLOT_NAMES:
        print(
            f"unknown born_from {args.born_from!r}; slots are:"
            f" {', '.join(slots.SLOT_NAMES)}", file=sys.stderr)
        return 1
    state = slots.load(slots.state_path(os.getcwd()))
    if state is None or slots.is_expired(state, slots.now_utc()):
        print("no live slot table here. Run `slots.py open` first.",
              file=sys.stderr)
        return 1
    if args.from_said:
        if args.answer:
            print("--from-said takes no answer text", file=sys.stderr)
            return 1
        said = state.get("said") or []
        if not said:
            print("no `said` entry on record; run `slots.py said <owner's words>` first",
                  file=sys.stderr)
            return 1
        answer = said[-1]["text"]
    else:
        answer = " ".join(args.answer).strip()
    if not answer:
        print("answer must be non-empty", file=sys.stderr)
        return 1
    prompt = build_prompt(state, args.born_from, answer)

    if os.environ.get("REGEN_SHOW_DISPATCH") == "1":
        return show_dispatch(prompt)

    fake = os.environ.get("REGEN_FAKE_RESULT")
    try:
        if fake is not None:
            # Fake mode suppresses every real dispatch, on both runtimes.
            questions, readings = fake_reply(fake, "primary")
        else:
            questions, readings = run_grok(prompt)
    except RuntimeError as primary_err:
        print(f"primary worker failed ({primary_err}); falling back to codex"
              f" ({CODEX_MODEL}, effort {CODEX_EFFORT})", file=sys.stderr)
        try:
            if fake is not None:
                fake_codex = os.environ.get("REGEN_FAKE_CODEX_RESULT")
                if fake_codex is None:
                    raise RuntimeError(
                        "no fake codex result provided")
                questions, readings = fake_reply(fake_codex, "fallback")
            else:
                questions, readings = run_codex(prompt)
        except RuntimeError as codex_err:
            print(f"both workers failed; last error: {codex_err}",
                  file=sys.stderr)
            return 1

    # Readings are vetted before anything is written: an answer with no
    # valid reading records nothing, so a rerun cannot double the ledger.
    kept = vet_readings(readings)
    if not kept:
        print("no valid reading in the worker reply; nothing recorded,"
              " run regen again", file=sys.stderr)
        return 1
    lines = record(vet(questions))
    said_index = len(state.get("said") or []) if args.from_said else 0
    try:
        entry = slots.record_readings(
            slots.state_path(os.getcwd()), args.born_from, kept, said_index)
    except ValueError as e:
        print(f"readings not recorded: {e}", file=sys.stderr)
        return 1
    print(slots.readings_block(entry))
    for line in lines:
        print(line)
    if not lines:
        print("bred nothing")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
