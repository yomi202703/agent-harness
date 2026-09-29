#!/usr/bin/env python3
"""Breed new questions from a recorded answer into the grill ledger.

The breeder is grill's only question author: main records answers and sets
dispositions; this script hands the slot table, the owner's whole verbatim
record, the ledger and the fresh answer to a context-free external worker
(the record, not the slot digests, is what lets it widen the frame instead
of only refining the last answer), vets every item the worker
returns, and appends the survivors to the ledger. A zero-yield run is a
complete run ── breeding is attempted every time, not harvested every time.

Which CLI runs the worker is a table entry, not a branch: see ENGINES
below, and name a chain with --engine or GRILL_REGEN_ENGINES when a plan
the owner already pays for should take the job. Vendor names, model pins
and containment live here, at the dispatch site, never in SKILL.md.
Containment differs by engine; each entry in ENGINES says what it gets.
grok and claude run under a HOME holding only their credentials, with
subagents and the shell denied by flag.
The codex leg runs on the owner's real HOME at the read-only level, and
everything else about it is codex-ops' (skills/codex-ops). Test hooks:
REGEN_FAKE_RESULT / REGEN_FAKE_CODEX_RESULT substitute worker replies (the
first engine and every later one; they suppress every real dispatch);
REGEN_SHOW_DISPATCH=1 prints the assembled chain instead of running it.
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
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Callable

sys.path.insert(0, str(Path(__file__).resolve().parent))

import codex_client  # noqa: E402  (-> ../../codex-ops/scripts/client.py)
import slots  # noqa: E402

MODEL = "grok-4.7"
EFFORT = "high"


def _timeout() -> int:
    """Wall-clock cap per worker, overridable with GRILL_REGEN_TIMEOUT.

    This is not the model's own speed. Measured 2026-09-19: a one-word grok
    probe answered in 5.9s of model time (apiDurationMs) but took 181s of wall
    clock with 7 concurrent `grok -p` workers from other sessions on the same
    machine. At the old 900s cap a real breeder prompt (22K chars, ~104K input
    tokens) timed out under that contention and fell through to the codex
    fallback, which swaps the model without the caller asking for it. Raise the
    cap instead, and let a slow generation be slow.
    """
    raw = os.environ.get("GRILL_REGEN_TIMEOUT")
    if not raw:
        return 3600
    try:
        value = int(raw)
    except ValueError:
        raise SystemExit(f"GRILL_REGEN_TIMEOUT is not an integer: {raw!r}")
    if value <= 0:
        raise SystemExit(f"GRILL_REGEN_TIMEOUT must be positive: {value}")
    return value


TIMEOUT = _timeout()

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

The full question ledger. The live rows are what the owner's answer is replying to; the closed list is the do-not-restate corpus ── every question this frame has already carried, in the owner's or the breeder's own words:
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


def ledger_block(state: dict) -> str:
    """The ledger as the breeder needs it, not as main reads it.

    Two jobs, two shapes. A live row is what the answer is replying to, so it
    keeps its id, slot, status and ── on the `asked` row ── the hypothesis
    note. A closed row does only one job here, telling the breeder not to
    restate it, so it ships as bare text: its id and status decide nothing
    the breeder does, and its note is main's own digest, which this prompt
    already tells the breeder to read the `said` record over
    (d-ah-20260909-001). Identical closed texts collapse to one line.

    Measured on the live table of 2026-09-21 (244 rows, 242 of them closed,
    110 owner utterances): the ledger block fell from 99,346 bytes to 47,941
    and the whole prompt from 113,604 to 62,439 ── on a dispatch billed as
    fresh input every turn, because the prompt cache does not survive
    between `grok -p` runs (grok-manual 7.1, 5.6). The saving grows with the
    grill: closed rows only accumulate, live rows do not.
    """
    rows = state.get("questions", [])
    if not rows:
        return "(empty)"
    live = [r for r in rows if r.get("status") in slots.LIVE_STATUSES]
    lines: list[str] = []
    if live:
        lines.append("live:")
        lines.extend(slots.question_line(r) for r in live)
    seen = {str(r.get("text", "")).strip().casefold() for r in live}
    closed: list[str] = []
    for row in rows:
        if row.get("status") in slots.LIVE_STATUSES:
            continue
        text = str(row.get("text", "")).strip()
        key = text.casefold()
        if not text or key in seen:
            continue
        seen.add(key)
        closed.append(text)
    if closed:
        lines.append("already carried, do not restate:")
        lines.extend(closed)
    return "\n".join(lines)


def output_contract() -> str:
    """The schema, written into the prompt rather than passed as a flag.

    `--json-schema` is for a tool-free job, and this dispatch is one, but on
    grok 1.0.34 it came back as a schema-shaped blank that parses clean:
    every reading "placeholder", the one question grok's own build-plan todo
    ("Need to inspect the breeder skill and any prior notes"). Measured
    2026-09-19, twice in a row, then a third run with the flag dropped and
    this contract appended returned a full generation from the same prompt.
    Because the blank is schema-valid, payload_pair() waves it through and the
    ledger takes a fabricated row, so the flag fails toward silent bad data
    rather than toward an error. Keep the schema here.
    """
    return (
        "\n\nOUTPUT CONTRACT\n"
        "Return exactly one JSON object as the LAST thing in your reply, "
        "matching this schema. No prose after it, no code fence.\n"
        + json.dumps(SCHEMA, ensure_ascii=False, separators=(",", ":"))
    )


def build_prompt(state: dict, born_from: str, answer: str) -> str:
    ledger = ledger_block(state)
    return PROMPT.format(
        table=slots.render(state), said=said_record(state), ledger=ledger,
        born_from=born_from, answer=answer) + output_contract()


def last_json_object(text: str) -> Any:
    """The last balanced JSON object in a reply (grok manual 0, 4.6)."""
    decoder = json.JSONDecoder()
    for start in range(len(text) - 1, -1, -1):
        if text[start] != "{":
            continue
        try:
            obj, _ = decoder.raw_decode(text[start:])
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict) and "questions" in obj:
            return obj
    raise RuntimeError("no JSON object matching the contract in the reply")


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


# ---- the engine table ----------------------------------------------------
#
# A breeder dispatch is the simplest shape a CLI agent has: one prompt in,
# one JSON object out, no turns the caller drives. The job needs no tools,
# and grok and claude are denied them by flag; the codex leg gets what the
# read-only level of codex-ops leaves it.
# The output contract rides in the prompt (see output_contract), so an
# engine has to supply only three things ── how to find its binary, how to
# build an argv, and where in its reply the text sits. The temp cwd, the
# closed stdin, the timeout, the vetting and the ledger write are shared;
# an isolated HOME is per engine (home_keep).
#
# What the table is for is the owner's paid plans. `grok` reaches the xAI
# subscription, `codex` the OpenAI one, `claude` the Anthropic one, `gemini`
# the Google one; a plan that is sitting idle can take the breeder job by
# being named in GRILL_REGEN_ENGINES, and a plan that is not in this table
# yet is one entry. Vendor names, model pins and containment stay here at
# the dispatch site, never in SKILL.md.


@dataclass
class Engine:
    """One CLI's half of a dispatch. Everything else is shared."""

    name: str
    model: str
    effort: str | None
    bins: tuple[str, ...]
    argv: Callable[["Engine", str, str, Path, Path], list[str]]
    read: Callable[["Engine", subprocess.CompletedProcess, Path], Any]
    # None keeps the caller's HOME; a tuple builds an isolated one and
    # symlinks these entries back in, which is how an engine keeps its
    # credentials while losing the owner's rules, skills and hooks.
    home_keep: tuple[str, ...] | None = None
    env: dict[str, str] = field(default_factory=dict)
    # Variables removed from the child's environment, not blanked: a CLI
    # that reads a key as "set but empty" routes differently from one that
    # sees nothing at all.
    env_drop: tuple[str, ...] = ()
    setup: Callable[["Engine", Path], None] | None = None
    # Refuses the leg before anything is spawned, with the sentence that
    # tells the owner how to make this plan reachable.
    preflight: Callable[["Engine"], None] | None = None
    # Pulls the human half out of a failed run's envelope; without it a
    # non-zero exit reports whatever the CLI dumped on stdout.
    detail: Callable[["Engine", subprocess.CompletedProcess], str | None] \
        | None = None

    def pin(self) -> str:
        """How this leg is named on screen when the chain moves to it."""
        model = self.model or "the CLI's own default model"
        return model + (f", effort {self.effort}" if self.effort else "")


def resolve_bin(engine: Engine) -> str:
    """First of the engine's candidates that exists; a name goes through PATH."""
    for candidate in engine.bins:
        if "/" in candidate:
            path = Path(os.path.expanduser(candidate))
            if path.is_file():
                return str(path)
        else:
            found = shutil.which(candidate)
            if found:
                return found
    raise RuntimeError(f"{engine.name} is not on PATH")


def isolated_home(tmp: Path, keep: tuple[str, ...] = (".grok",),
                  real_home: Path | None = None) -> Path:
    """A HOME that keeps an engine's credentials and drops everything else.

    `keep` is a list of paths relative to the real home, symlinked back into
    the fresh one: a whole directory where the engine's state is all
    credential (`.grok`), or single files where it is not (`gemini` keeps its
    OAuth beside a settings file full of the owner's hooks, so only the
    credential files come). An entry that does not exist is skipped, which is
    what makes the same table work on a machine where that plan is not set up.
    An engine whose credentials are in the macOS keychain rather than under
    the home directory keeps nothing and still authenticates.
    """
    src_home = real_home or Path.home()
    dest = tmp / "home"
    dest.mkdir(exist_ok=True)
    for rel in keep:
        src = src_home / rel
        if not src.exists():
            continue
        link = dest / rel
        link.parent.mkdir(parents=True, exist_ok=True)
        link.symlink_to(src)
    return dest


def _envelope(raw_out: str, engine_name: str) -> Any:
    if not raw_out:
        raise RuntimeError(f"{engine_name} returned empty stdout")
    try:
        envelope = json.loads(raw_out)
    except json.JSONDecodeError as e:
        raise RuntimeError(f"{engine_name} stdout is not JSON") from e
    if isinstance(envelope, list):
        # A stream-shaped reply: the result is the last event.
        envelope = envelope[-1] if envelope else {}
    if not isinstance(envelope, dict):
        raise RuntimeError(f"{engine_name} output is not a JSON object")
    return envelope


def grok_argv(engine: Engine, bin_path: str, prompt: str,
              tmp: Path, cwd: Path) -> list[str]:
    return [
        bin_path,
        "-p",
        prompt,
        "-m",
        engine.model,
        "--effort",
        engine.effort or "high",
        "--output-format",
        "json",
        "--disallowed-tools",
        "Agent",
        "--deny",
        "Bash",
        "--cwd",
        str(cwd),
    ]


def grok_read(engine: Engine, proc: subprocess.CompletedProcess,
              tmp: Path) -> Any:
    envelope = _envelope((proc.stdout or "").strip(), engine.name)
    err = envelope.get("structuredOutputError")
    if err:
        raise RuntimeError(f"structuredOutputError: {err}")
    so = envelope.get("structuredOutput")
    if isinstance(so, dict):
        return so
    text = envelope.get("text")
    if isinstance(text, str) and text.strip():
        return last_json_object(text)
    return envelope


# The codex leg's files, all under the per-run temp directory. codex_setup
# copies codex-ops' depth-0 catalogue here so the argv names a fixed path, as
# it does for the schema and the payload; REGEN_SHOW_DISPATCH shows that path
# without resolving the catalogue, which would run a subprocess.
CODEX_SCHEMA = "schema.json"
CODEX_LAST_MESSAGE = "last-message.json"
CODEX_CATALOG = "catalog-depth0.json"


def codex_setup(engine: Engine, tmp: Path) -> None:
    """Write the strict schema and the depth-0 catalogue before the spawn.

    SCHEMA goes through codex-ops' strict_schema even though it is already in
    that form, so a later loosening cannot reach the wire. When codex-ops
    refuses, the leg fails with the reason named and the chain moves on as
    it does for any other engine error; nothing is launched.
    """
    (tmp / CODEX_SCHEMA).write_text(
        json.dumps(codex_client.strict_schema(SCHEMA), separators=(",", ":")),
        encoding="utf-8")
    try:
        catalog = codex_client.depth0_catalog(
            model=engine.model, bin=resolve_bin(engine))
        shutil.copyfile(catalog, tmp / CODEX_CATALOG)
    except (codex_client.CodexOpsError, OSError) as e:
        raise RuntimeError(f"codex-ops refused: {e}") from e


def codex_argv(engine: Engine, bin_path: str, prompt: str,
               tmp: Path, cwd: Path) -> list[str]:
    try:
        return codex_client.exec_command(
            prompt, sandbox=codex_client.READ_ONLY, catalog=tmp / CODEX_CATALOG,
            cwd=cwd, schema_path=tmp / CODEX_SCHEMA,
            last_message_path=tmp / CODEX_LAST_MESSAGE,
            model=engine.model, effort=engine.effort, bin=bin_path)
    except codex_client.CodexOpsError as e:
        raise RuntimeError(f"codex-ops refused: {e}") from e


def codex_read(engine: Engine, proc: subprocess.CompletedProcess,
               tmp: Path) -> Any:
    try:
        return codex_client.read_last_message(tmp / CODEX_LAST_MESSAGE)
    except codex_client.CodexOpsError as e:
        raise RuntimeError(f"codex {e}") from e


def codex_detail(engine: Engine,
                 proc: subprocess.CompletedProcess) -> str | None:
    """The client's one-line reason, which names a spent plan allowance."""
    return codex_client.hole(proc.returncode, proc.stdout, proc.stderr)


# Tool names denied to an agentic CLI that is being used as a generator.
# grok takes its own two flags (--disallowed-tools, --deny).
# The codex leg takes none of these; see codex-ops.
CLAUDE_DENY = ("Bash", "Task", "Agent", "Write", "Edit", "NotebookEdit",
               "WebFetch", "WebSearch", "Skill")


CLAUDE_TOKEN_VARS = ("CLAUDE_CODE_OAUTH_TOKEN", "ANTHROPIC_API_KEY")


def claude_preflight(engine: Engine) -> None:
    """Refuse the leg unless a token reaches it through the environment.

    Measured 2026-09-21: `claude -p` under an isolated HOME answers "Not
    logged in · Please run /login" whatever is copied across ── a minimal
    `.claude.json`, the whole 259 KB one, or a fresh CLAUDE_CONFIG_DIR. The
    interactive login is not a file under the home directory, so this engine
    cannot borrow it the way the grok engine borrows `~/.grok`.

    Running on the real HOME instead is not an option and is worth naming.
    The owner's `~/.claude/settings.json` carries a UserPromptSubmit hook
    that injects the live grill slot table into the prompt ── the breeder
    would be handed the session's own state through the back door ── beside
    SessionStart and Stop hooks that write files. A contained worker cannot
    run there.

    What is left is a token the owner mints once, `claude setup-token`
    (long-lived, subscription-backed, no API billing), exported as
    CLAUDE_CODE_OAUTH_TOKEN. ANTHROPIC_API_KEY works too and bills the API
    account instead of the plan.
    """
    if not any(os.environ.get(name) for name in CLAUDE_TOKEN_VARS):
        raise RuntimeError(
            "no token in the environment: the interactive login cannot be"
            " borrowed by a contained worker. Run `claude setup-token` once"
            " and export CLAUDE_CODE_OAUTH_TOKEN (subscription-backed), or"
            " set ANTHROPIC_API_KEY to bill the API account instead")


def claude_detail(engine: Engine,
                  proc: subprocess.CompletedProcess) -> str | None:
    try:
        envelope = json.loads((proc.stdout or "").strip())
    except (json.JSONDecodeError, ValueError):
        return None
    if isinstance(envelope, dict) and isinstance(envelope.get("result"), str):
        return envelope["result"]
    return None


def claude_argv(engine: Engine, bin_path: str, prompt: str,
                tmp: Path, cwd: Path) -> list[str]:
    """`claude -p` as a contained one-shot generator.

    Not `--bare`: that mode is documented to read Anthropic auth strictly
    from ANTHROPIC_API_KEY or an apiKeyHelper, which would shut out the
    subscription token this engine exists to reach. The containment comes
    from the isolated HOME instead ── no CLAUDE.md, no settings, no hooks,
    no skills, no plugins, because none of them are under that home ── plus
    a tool denylist, no MCP, and no session written to disk.
    """
    return [
        bin_path,
        "-p",
        prompt,
        "--model",
        engine.model,
        "--output-format",
        "json",
        "--disallowed-tools",
        ",".join(CLAUDE_DENY),
        "--strict-mcp-config",
        "--no-session-persistence",
    ]


def claude_read(engine: Engine, proc: subprocess.CompletedProcess,
                tmp: Path) -> Any:
    envelope = _envelope((proc.stdout or "").strip(), engine.name)
    if envelope.get("is_error"):
        raise RuntimeError(str(envelope.get("result") or "claude reported an error"))
    so = envelope.get("structured_output")
    if isinstance(so, dict):
        return so
    text = envelope.get("result")
    if isinstance(text, str) and text.strip():
        return last_json_object(text)
    raise RuntimeError("claude reply carries no result text")


# The one line of gemini's settings that decides which plan pays. The rest
# of the owner's settings.json is hooks, and a breeder does not get hooks.
GEMINI_AUTH_SETTINGS = {"security": {"auth": {"selectedType": "oauth-personal"}}}


def gemini_setup(engine: Engine, tmp: Path) -> None:
    """Write the auth selection the isolated home would otherwise lose.

    Which Google account pays is the difference between two table entries,
    not a flag: `gemini` inherits whatever the machine is configured for
    (GEMINI_API_KEY, if it is exported) and `gemini-oauth` forces the signed
    -in account. Measured 2026-09-21, neither answered on this machine: the
    key route returned 402 "Your prepayment credits are depleted" and the
    account route IneligibleTierError, "This client is no longer supported
    for Gemini Code Assist for individuals … migrate to the Antigravity
    suite". Both adapters are kept because both are one plan-state change
    away from working, and the error each returns now names which.
    """
    home = tmp / "home" / ".gemini"
    home.mkdir(parents=True, exist_ok=True)
    (home / "settings.json").write_text(
        json.dumps(GEMINI_AUTH_SETTINGS), encoding="utf-8")


def gemini_argv(engine: Engine, bin_path: str, prompt: str,
                tmp: Path, cwd: Path) -> list[str]:
    cmd = [bin_path, "-p", prompt, "-o", "json",
           "--approval-mode", "plan", "--skip-trust"]
    if engine.model:
        cmd[4:4] = ["-m", engine.model]
    return cmd


def gemini_read(engine: Engine, proc: subprocess.CompletedProcess,
                tmp: Path) -> Any:
    raw_out = (proc.stdout or "").strip()
    envelope = _envelope(raw_out, engine.name)
    error = envelope.get("error")
    if error:
        raise RuntimeError(f"gemini error: {error}")
    for key in ("response", "result", "text", "output"):
        text = envelope.get(key)
        if isinstance(text, str) and text.strip():
            return last_json_object(text)
    if "questions" in envelope:
        return envelope
    raise RuntimeError("gemini reply carries no response text")


ENGINES: dict[str, Engine] = {
    "grok": Engine(
        name="grok", model="grok-4.7", effort="high",
        bins=("grok", "~/.grok/bin/grok"),
        argv=grok_argv, read=grok_read,
        home_keep=(".grok",), env=dict(STRIP_ENV),
    ),
    "codex": Engine(
        # The pin is the codex-ops client's, one pair for every caller
        # (d-ah-20260930-041326). home_keep stays None: this leg runs on the
        # owner's real HOME, with what that loads per codex-ops' manual §7.
        name="codex", model=codex_client.MODEL, effort=codex_client.EFFORT,
        bins=("codex",),
        argv=codex_argv, read=codex_read, setup=codex_setup,
        detail=codex_detail,
    ),
    "claude": Engine(
        name="claude", model="claude-opus-5", effort=None,
        bins=("claude", "~/.local/bin/claude"),
        argv=claude_argv, read=claude_read,
        preflight=claude_preflight, detail=claude_detail,
        # Nothing kept: the login is not a file, so there is nothing to
        # borrow. The token arrives through the environment instead, and the
        # home stays empty of the owner's rules, hooks and skills.
        home_keep=(),
    ),
    "gemini": Engine(
        name="gemini", model="", effort=None,
        bins=("gemini",),
        argv=gemini_argv, read=gemini_read,
        # settings.json carries the owner's hooks and is deliberately left
        # behind; only the credential files come across.
        home_keep=(".gemini/oauth_creds.json", ".gemini/google_accounts.json",
                   ".gemini/installation_id"),
    ),
    "gemini-oauth": Engine(
        name="gemini-oauth", model="", effort=None,
        bins=("gemini",),
        argv=gemini_argv, read=gemini_read, setup=gemini_setup,
        home_keep=(".gemini/oauth_creds.json", ".gemini/google_accounts.json",
                   ".gemini/installation_id"),
        env_drop=("GEMINI_API_KEY", "GOOGLE_API_KEY"),
    ),
}

# The grok plan is being cancelled (seats d-ah-20260921-224123), so it is
# no longer the leg a run takes without being asked; it stays in the table
# and answers to --engine grok while the plan lives. claude second: its
# preflight refuses in milliseconds without CLAUDE_CODE_OAUTH_TOKEN and
# names `claude setup-token`, so until that token exists this chain is
# codex with a named refusal behind it rather than a silent single leg.
DEFAULT_CHAIN = ("codex", "claude")


def engine_chain(spec: str | None = None) -> list[Engine]:
    """The ordered chain to try, from --engine, the environment, or default.

    An item is an engine name, or `name:model` to pin a different model on
    it for this run (`claude:sonnet`, `gemini:gemini-3-pro`). The default is
    DEFAULT_CHAIN.
    """
    raw = spec or os.environ.get("GRILL_REGEN_ENGINES") or ",".join(
        DEFAULT_CHAIN)
    chain: list[Engine] = []
    for item in raw.split(","):
        item = item.strip()
        if not item:
            continue
        name, _, model = item.partition(":")
        name, model = name.strip(), model.strip()
        if name not in ENGINES:
            raise SystemExit(
                f"unknown engine {name!r}; engines are:"
                f" {', '.join(ENGINES)}")
        engine = replace(ENGINES[name])
        if model:
            engine.model = model
        chain.append(engine)
    if not chain:
        raise SystemExit("engine chain is empty")
    return chain


def run_engine(engine: Engine, prompt: str) -> tuple[list, list]:
    if engine.preflight is not None:
        engine.preflight(engine)
    bin_path = resolve_bin(engine)
    with tempfile.TemporaryDirectory(
            prefix=f"grill-regen-{engine.name}-") as raw:
        tmp = Path(raw)
        cwd = tmp / "cwd"
        cwd.mkdir()
        env = os.environ.copy()
        for name in engine.env_drop:
            env.pop(name, None)
        env.update(engine.env)
        if engine.home_keep is not None:
            env["HOME"] = str(isolated_home(tmp, engine.home_keep))
        if engine.setup is not None:
            engine.setup(engine, tmp)
        cmd = engine.argv(engine, bin_path, prompt, tmp, cwd)
        try:
            # stdin closed for every engine: the prompt is in argv, codex-ops
            # requires it, and `claude -p` waits 3s for piped input.
            proc = subprocess.run(
                cmd, check=False, capture_output=True, text=True,
                encoding="utf-8", timeout=TIMEOUT, env=env, cwd=str(cwd),
                stdin=subprocess.DEVNULL)
        except FileNotFoundError as e:
            raise RuntimeError(f"{engine.name} is not on PATH") from e
        except subprocess.TimeoutExpired as e:
            raise RuntimeError(
                f"{engine.name} timed out after {TIMEOUT}s") from e
        if proc.returncode != 0:
            detail = engine.detail(engine, proc) \
                if engine.detail is not None else None
            err = detail or (proc.stderr or proc.stdout or "").strip() \
                or f"exit {proc.returncode}"
            raise RuntimeError(err)
        payload = engine.read(engine, proc, tmp)
    return payload_pair(payload)



def dispatch(chain: list[Engine], prompt: str) -> tuple[list, list]:
    """Try each engine in order; the first usable reply wins.

    A failure is reported by name as it happens, because which plan answered
    changes the model behind the questions and the owner is entitled to know
    it without reading a log. The fake hooks keep their old names: the first
    engine takes REGEN_FAKE_RESULT, every later one takes
    REGEN_FAKE_CODEX_RESULT, so a fake run exercises the chain rather than
    any one vendor.
    """
    fake = os.environ.get("REGEN_FAKE_RESULT")
    last: Exception | None = None
    for index, engine in enumerate(chain):
        label = "primary" if index == 0 else "fallback"
        try:
            if fake is not None:
                # Fake mode suppresses every real dispatch, on every engine.
                path_value = fake if index == 0 else os.environ.get(
                    "REGEN_FAKE_CODEX_RESULT")
                if path_value is None:
                    raise RuntimeError("no fake codex result provided")
                return fake_reply(path_value, label)
            return run_engine(engine, prompt)
        except RuntimeError as err:
            last = err
            if index + 1 >= len(chain):
                break
            nxt = chain[index + 1]
            who = "primary worker" if index == 0 else f"{engine.name} worker"
            print(f"{who} failed ({err}); falling back to {nxt.name}"
                  f" ({nxt.pin()})", file=sys.stderr)
    raise RuntimeError(str(last) if last else "no engine in the chain")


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


def show_dispatch(prompt: str, chain: list[Engine]) -> int:
    """The assembled dispatch, engine by engine, without running anything."""
    with tempfile.TemporaryDirectory(prefix="grill-regen-show-") as raw:
        tmp = Path(raw)
        rows = []
        for engine in chain:
            leg = tmp / engine.name
            cwd = leg / "cwd"
            cwd.mkdir(parents=True)
            home = (str(isolated_home(leg, engine.home_keep))
                    if engine.home_keep is not None else None)
            rows.append({
                "engine": engine.name,
                "model": engine.model,
                "effort": engine.effort,
                "argv": engine.argv(engine, engine.name, prompt, leg, cwd),
                "home": home,
                "kept_from_home": list(engine.home_keep or ()),
                "env": sorted(engine.env),
            })
        print(json.dumps({"chain": rows, "prompt": prompt},
                         ensure_ascii=False))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Breed new questions from a recorded answer.")
    parser.add_argument("born_from")
    parser.add_argument("answer", nargs="*")
    parser.add_argument("--from-said", action="store_true",
                        help="take the answer from the last `slots.py said` entry, verbatim")
    parser.add_argument(
        "--engine", default=None,
        help="engine chain to try, in order, as `name` or `name:model`"
             f" ({', '.join(ENGINES)}); overrides GRILL_REGEN_ENGINES."
             f" Default: {','.join(DEFAULT_CHAIN)}")
    args = parser.parse_args(argv)
    chain = engine_chain(args.engine)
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
        return show_dispatch(prompt, chain)

    try:
        questions, readings = dispatch(chain, prompt)
    except RuntimeError as last_err:
        print(f"all {len(chain)} workers failed; last error: {last_err}",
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
