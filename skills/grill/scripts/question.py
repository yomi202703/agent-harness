#!/usr/bin/env python3
"""One owner-facing question from a brief that carries no talker opinion."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

MODEL = "grok-4.6"
EFFORT = "high"
TIMEOUT = 900

ALLOWED_KEYS = frozenset({"owner_utterances", "facts", "readings"})
FACT_KEYS = frozenset({"claim", "where"})
READING_KEYS = frozenset({"what", "work_if_true"})

SCHEMA = {
    "type": "object",
    "properties": {"question": {"type": "string", "minLength": 1}},
    "required": ["question"],
    "additionalProperties": False,
}

STRIP_ENV = {
    f"GROK_{vendor}_{cell}_ENABLED": "false"
    for vendor in ("CLAUDE", "CURSOR")
    for cell in ("SKILLS", "RULES", "AGENTS", "MCPS", "HOOKS")
}

PROMPT = """Write exactly one question for the owner of this work.

The question must make them point at which surviving reading is theirs. Do not recommend a reading. Do not add a reading. Do not explain. Do not propose what to build. Match the language of owner_utterances.

owner_utterances:
{utterances}

facts:
{facts}

surviving readings (each changes the work):
{readings}

Reply with the schema only.
"""


class BriefError(ValueError):
    pass


def _no_newline(value: str, label: str) -> str:
    if "\n" in value or "\r" in value:
        raise BriefError(f"{label} must be a single line")
    return value


def validate_brief(data: Any) -> dict[str, Any]:
    if not isinstance(data, dict):
        raise BriefError("brief must be a JSON object")
    keys = set(data)
    extra = keys - ALLOWED_KEYS
    if extra:
        raise BriefError("unknown or forbidden key: " + ", ".join(sorted(extra)))
    missing = ALLOWED_KEYS - keys
    if missing:
        raise BriefError("missing key: " + ", ".join(sorted(missing)))

    utterances = data["owner_utterances"]
    if not isinstance(utterances, list) or not utterances:
        raise BriefError("owner_utterances must be a non-empty list of strings")
    cleaned_u: list[str] = []
    for i, u in enumerate(utterances):
        if not isinstance(u, str) or not u.strip():
            raise BriefError("owner_utterances must be non-empty strings")
        cleaned_u.append(_no_newline(u.strip(), f"owner_utterances[{i}]"))

    facts = data["facts"]
    if not isinstance(facts, list):
        raise BriefError("facts must be a list")
    cleaned_f: list[dict[str, str]] = []
    for i, fact in enumerate(facts):
        if not isinstance(fact, dict) or set(fact) != FACT_KEYS:
            raise BriefError(f"facts[{i}] must have claim and where only")
        if not isinstance(fact["claim"], str) or not fact["claim"].strip():
            raise BriefError(f"facts[{i}].claim must be a non-empty string")
        if not isinstance(fact["where"], str) or not fact["where"].strip():
            raise BriefError(f"facts[{i}].where must be a non-empty string")
        cleaned_f.append(
            {
                "claim": _no_newline(fact["claim"].strip(), f"facts[{i}].claim"),
                "where": _no_newline(fact["where"].strip(), f"facts[{i}].where"),
            }
        )

    readings = data["readings"]
    if not isinstance(readings, list) or len(readings) < 2:
        raise BriefError("readings must be a list of at least two")
    cleaned_r: list[dict[str, str]] = []
    seen_what: set[str] = set()
    for i, reading in enumerate(readings):
        if not isinstance(reading, dict) or set(reading) != READING_KEYS:
            raise BriefError(f"readings[{i}] must have what and work_if_true only")
        if not isinstance(reading["what"], str) or not reading["what"].strip():
            raise BriefError(f"readings[{i}].what must be a non-empty string")
        if not isinstance(reading["work_if_true"], str) or not reading["work_if_true"].strip():
            raise BriefError(f"readings[{i}].work_if_true must be a non-empty string")
        what = _no_newline(reading["what"].strip(), f"readings[{i}].what")
        work = _no_newline(
            reading["work_if_true"].strip(), f"readings[{i}].work_if_true"
        )
        if what in seen_what:
            raise BriefError("readings must not repeat the same what")
        seen_what.add(what)
        cleaned_r.append({"what": what, "work_if_true": work})

    return {
        "owner_utterances": cleaned_u,
        "facts": cleaned_f,
        "readings": cleaned_r,
    }


def build_prompt(brief: dict[str, Any]) -> str:
    utterances = "\n".join(f"- {u}" for u in brief["owner_utterances"])
    if brief["facts"]:
        facts = "\n".join(f"- {f['claim']} ({f['where']})" for f in brief["facts"])
    else:
        facts = "- none"
    readings = "\n".join(
        f"- {r['what']} => {r['work_if_true']}" for r in brief["readings"]
    )
    return PROMPT.format(utterances=utterances, facts=facts, readings=readings)


def extract_question(envelope: Any) -> str:
    if not isinstance(envelope, dict):
        raise RuntimeError("grok output is not a JSON object")
    err = envelope.get("structuredOutputError")
    if err:
        raise RuntimeError(f"structuredOutputError: {err}")
    so = envelope.get("structuredOutput")
    if isinstance(so, dict):
        q = so.get("question")
        if isinstance(q, str) and q.strip():
            return q.strip()
    q = envelope.get("question")
    if isinstance(q, str) and q.strip():
        return q.strip()
    raise RuntimeError("no question in structuredOutput")


def grok_bin() -> str:
    found = shutil.which("grok")
    if found:
        return found
    fallback = Path.home() / ".grok" / "bin" / "grok"
    if fallback.is_file():
        return str(fallback)
    raise RuntimeError("grok is not on PATH")


def isolated_home(tmp: Path, real_home: Path | None = None) -> Path:
    """Home that keeps grok auth and drops user skills and Claude/Cursor cells."""
    src = (real_home or Path.home()) / ".grok"
    dest = tmp / "home"
    dest.mkdir()
    if src.exists():
        (dest / ".grok").symlink_to(src)
    return dest


def run_grok(prompt: str) -> str:
    env = os.environ.copy()
    env.update(STRIP_ENV)
    bin_path = grok_bin()
    with tempfile.TemporaryDirectory(prefix="grill-question-") as raw:
        tmp = Path(raw)
        home = isolated_home(tmp)
        env["HOME"] = str(home)
        cwd = tmp / "cwd"
        cwd.mkdir()
        cmd = [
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
            str(cwd),
        ]
        try:
            proc = subprocess.run(
                cmd,
                check=False,
                capture_output=True,
                text=True,
                encoding="utf-8",
                timeout=TIMEOUT,
                env=env,
            )
        except FileNotFoundError as e:
            raise RuntimeError("grok is not on PATH") from e
        except subprocess.TimeoutExpired as e:
            raise RuntimeError(f"grok timed out after {TIMEOUT}s") from e
    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout or "").strip() or f"exit {proc.returncode}"
        raise RuntimeError(err)
    raw_out = (proc.stdout or "").strip()
    if not raw_out:
        raise RuntimeError("grok returned empty stdout")
    try:
        envelope = json.loads(raw_out)
    except json.JSONDecodeError as e:
        raise RuntimeError("grok stdout is not JSON") from e
    return extract_question(envelope)


BRIEF_SHAPE = """brief JSON on stdin is required. Exactly these keys, all strings single-line:
{
  "owner_utterances": ["<the owner's own words>"],
  "facts": [{"claim": "...", "where": "path:line or none"}],
  "readings": [
    {"what": "...", "work_if_true": "..."},
    {"what": "...", "work_if_true": "..."}
  ]
}
At least two readings, each with a distinct "what". No other keys."""


def main(argv: list[str]) -> int:
    raw = sys.stdin.read()
    if not raw.strip():
        print(BRIEF_SHAPE, file=sys.stderr)
        return 1
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as e:
        print(f"invalid JSON: {e}", file=sys.stderr)
        return 2
    try:
        brief = validate_brief(data)
    except BriefError as e:
        print(str(e), file=sys.stderr)
        return 2
    try:
        question = run_grok(build_prompt(brief))
    except RuntimeError as e:
        print(str(e), file=sys.stderr)
        return 3
    print(question)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
