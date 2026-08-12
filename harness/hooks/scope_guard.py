"""PreToolUse gate for a harness driven by another harness. Fails closed.

**No launcher in this repository supplies it yet.** It arrived from rika-chan-adk
when that repo was retired (d-ah-20260809-007), because the confinement it encodes
is reusable and the runner around it was not. `tests/test_scope_guard.py` keeps it
honest; wiring it to a caller is a separate job.

A driven harness owns its own tool set, so refusals made by the *driving* run
never apply to it. For a while the answer was `--permission-mode
bypassPermissions`: every prompt suppressed, the driven harness free to reach
the whole machine, and dry-run merely *detected* afterwards by comparing a
worktree fingerprint. That is a scaffold, not a design.

This is the gate that replaces it. It runs inside the driven harness, is
supplied at launch by the run that started it, and answers one question per
tool call: is this call inside what this pass was allowed to touch? A call
that is not, or that cannot be decided, exits 2 -- which the harness treats as
a refusal, the same contract `agent-harness`'s own PreToolUse hooks use.

Configuration arrives as environment, because a hook command is a string and
the run that writes it knows the target only at run time:

    RIKA_SCOPE           os.pathsep-joined roots this pass may touch
    RIKA_OUTBOX          the one directory this pane may write its report into
    RIKA_ALLOW_MUTATION  "1" if the run was started with --allow-mutation
    RIKA_READ_ONLY       "1" for a blind-sweep researcher, which never writes

`RIKA_OUTBOX` is the exception that keeps the rest of the rule usable. Results
travel by file rather than by screen, so a pane with nothing writable cannot
answer at all -- the first scoped run died there, on the catalog researcher.
The grant is one directory per pane, and a read-only pane keeps every other
refusal.

Two command policies, because one does not fit both modes. A read-only pass
gets an allowlist: a named set of heads, git's read verbs only, and a refusal
for anything else. A pass started with `--allow-mutation` gets no allowlist --
it has to run this repository's build and test tooling, and no enumeration
survives contact with an arbitrary target -- so what it keeps is the path scope
and a denylist of commands that move bytes off the machine. That is weaker, and
is written down here rather than discovered later: under mutation the gate
stops exfiltration and out-of-scope paths, not arbitrary local execution.

**Which of the two actually runs is the launcher's choice, and in the wiring
this came from it was never the allowlist.** The retired `sandbox.py` granted
`Bash` only to a pass whose `writes_ok` was true -- the same predicate this
module uses to pick a policy -- so a read-only researcher had no shell at all
and the allowlist branch never saw a call. Read the mutation denylist as the
policy that runs, and the allowlist as depth behind it, until some launcher
here proves otherwise.

Both modes refuse a construct that hides a command from the gate. A command
substitution lives inside one `shlex` token, so `git log "$(cat /etc/passwd)"`
would otherwise read as an allowlisted `git log`. A newline is a separator here
and not only in `SEPARATORS`: `shlex.split` consumes it as whitespace, so the
lines are cut before lexing. `find -exec` and the argv-style wrappers (`env`,
`xargs`, `timeout`, `nice`, `nohup`) carry a command as ordinary operands, so
every operand is classified, not just the head; a shell interpreter (`sh -c`
and friends) carries one as a string this gate will not re-lex, and is refused.

What this does not reach: whether a permitted read was *understood*, and
whether an edit inside scope was a good idea. Those stay judgement. Nor is this
a shell parser -- it refuses what it cannot classify instead of pretending to
know, so a legitimate call is sometimes split into two. A real grammar would be
the better answer and is not available here: the hook runs as bare `python3
<path>` inside the driven harness, with no virtualenv and therefore no
dependency channel, so `tree-sitter-bash` cannot be imported. Closing that
means vendoring a parser into this file's own directory, which is a decision
and not a patch.

`awk` and `sed` stay in the read allowlist and their execution constructs are
matched by substring. That guard is best-effort and named as such: it is an
enumeration over two embedded languages, and no list of markers completes it.
"""

from __future__ import annotations

import json
import os
import re
import shlex
import sys
from pathlib import Path

# Tools that change the tree. Named rather than inferred: a tool this gate has
# never heard of is refused by `UNKNOWN_IS_REFUSED` below, so the cost of an
# omission here is a stalled run, not a silent write.
WRITE_TOOLS = {"Write", "Edit", "MultiEdit", "NotebookEdit"}
READ_TOOLS = {"Read", "Grep", "Glob", "NotebookRead", "LS"}
# Tools that move data off the machine. A pass has no reason to; a leaked
# repository would be indistinguishable from ordinary research traffic.
EXFIL_TOOLS = {"WebFetch", "WebSearch"}
# Bookkeeping the harness does to itself, touching nothing this gate protects.
INERT_TOOLS = {"TodoWrite", "Task", "AskUserQuestion", "Skill", "ExitPlanMode"}

# Keys that carry a filesystem path, across the tools above.
PATH_KEYS = ("file_path", "notebook_path", "path", "file", "directory")

# Command heads a read-only pass may run. An allowlist, for the reason
# `tools.py` gives about its git verbs: one that grows by guess is not one.
READ_COMMANDS = {
    "git", "rg", "grep", "ls", "cat", "head", "tail", "wc", "find", "fd",
    "jq", "sed", "awk", "sort", "uniq", "cut", "tr", "basename", "dirname",
    "realpath", "file", "stat", "diff", "echo", "true", "test", "which",
}
# `git` is in that list for its read verbs only -- `tools.py` keeps the same
# set for the same reason.
GIT_READ_VERBS = {
    "log", "diff", "show", "status", "ls-files", "rev-parse",
    "branch", "blame", "grep", "cat-file", "describe", "shortlog",
}
# Shell operators that split one command string into several commands. Every
# resulting segment is checked, so `git log | tee out` does not pass on the
# strength of its first word.
SEPARATORS = {"|", "||", "&&", ";", "&", "\n"}
# Redirection writes without naming a command at all.
REDIRECTS = {">", ">>", ">|", "&>", "&>>"}

# Constructs that carry a command this gate cannot see. `shlex` keeps a
# substitution inside a single token, so `git log "$(cat /etc/passwd)"` used to
# read as an allowlisted `git log` with a harmless-looking operand. There is no
# safe way to classify what the shell will expand later, so it is refused --
# split it into two calls.
NESTED_COMMAND_MARKERS = ("$(", "`", "<(", ">(", "${")
# `find` runs whatever follows these, up to the `;` that ends the segment.
FIND_EXEC_FLAGS = {"-exec", "-execdir", "-ok", "-okdir"}
# `awk` and `sed` are in READ_COMMANDS because reading is what they are for,
# but both carry a small language that can execute. These are the constructs
# that make them do it -- best-effort, as the module docstring says: this is an
# enumeration over two languages and no list of markers completes it.
SCRIPT_EXEC_MARKERS = ("system(", "getline", "close(", "|&", "!/bin", "|\"")
SCRIPT_COMMANDS = {"awk", "gawk", "mawk", "sed"}
# GNU sed's `e`: `s/x/y/e` runs the result, and `1e cmd` runs cmd. Both are
# ordinary-looking script text, so they need a shape rather than a substring.
SED_EXEC_SHAPES = (
    re.compile(r"^\s*[0-9$,~+/^]*\s*e(\s|$)"),      # address followed by `e`
    re.compile(r"^\s*s(.).*\1.*\1[a-df-z]*e[a-z]*\s*$"),  # s///e, any delimiter
)
# Commands that run another command handed to them as ordinary operands. The
# head check cannot see past them, so every operand is classified instead --
# `xargs -n 1 curl` and `env FOO=1 curl` are the cases that motivated it.
ARGV_WRAPPERS = {"env", "xargs", "nice", "nohup", "timeout", "stdbuf", "chrt"}
# Commands that run another command handed to them as a *string*. Re-lexing
# that string is the parser this module does not have, so they are refused.
SHELL_WRAPPERS = {"sh", "bash", "zsh", "dash", "ksh", "fish", "csh", "tcsh",
                  "sudo", "doas", "su", "eval", "exec", "command", "script"}
# git verbs that put the repository somewhere else. The read-verb allowlist is
# off under mutation, so these are named on the denylist side too.
GIT_EXFIL_VERBS = {"push", "send-email", "request-pull", "svn", "p4"}
# `<<DELIM`, `<<-DELIM`, `<<'DELIM'`. The body that follows is data.
HEREDOC = re.compile(r"<<-?\s*([\"']?)([A-Za-z_][A-Za-z0-9_]*)\1")
# Commands that move bytes off the machine. A denylist, and named as one: a
# mutating pass runs build and test tooling that no allowlist can enumerate, so
# the exfiltration guarantee is the part that is kept rather than the whole
# command policy. Weaker than the read-only allowlist, deliberately.
NETWORK_COMMANDS = {
    "curl", "wget", "nc", "ncat", "netcat", "telnet", "ftp", "sftp", "scp",
    "ssh", "rsync", "dig", "host", "nslookup", "socat", "mail", "sendmail",
}


def refuse(reason: str) -> int:
    print(f"rika-scope: {reason}", file=sys.stderr)
    return 2


def scope_roots() -> list[Path]:
    raw = os.environ.get("RIKA_SCOPE", "")
    roots = []
    for part in raw.split(os.pathsep):
        part = part.strip()
        if part:
            try:
                roots.append(Path(part).expanduser().resolve())
            except OSError:
                continue
    return roots


def inside(target: Path, roots: list[Path]) -> bool:
    try:
        resolved = target.expanduser().resolve()
    except (OSError, ValueError, RuntimeError):
        # ValueError is the one that mattered: a NUL byte in a path raises it
        # rather than OSError, and an uncaught exception here exits 1, which a
        # PreToolUse hook treats as a broken hook and the call proceeds. Only
        # exit 2 refuses, so anything this cannot resolve has to become False.
        return False
    return any(resolved == r or r in resolved.parents for r in roots)


def paths_in(tool_input: dict, cwd: Path) -> list[Path]:
    """Every filesystem path this call names, as absolute paths."""
    found = []
    for key in PATH_KEYS:
        value = tool_input.get(key)
        if isinstance(value, str) and value:
            p = Path(value)
            found.append(p if p.is_absolute() else cwd / p)
    return found


def bash_paths(tokens: list[str], cwd: Path) -> list[Path]:
    """Absolute-looking arguments in a command line.

    Relative arguments are deliberately not resolved against `cwd` here: a
    read-only command's relative operands are overwhelmingly flags, patterns
    and refs, and treating `HEAD` as a path would refuse every `git log`. The
    cwd itself is inside scope by construction, so a relative path cannot
    escape without `..`, which is checked separately.
    """
    out = []
    for token in tokens:
        if token.startswith("-"):
            continue
        if token.startswith("/") or token.startswith("~"):
            out.append(Path(token))
        elif ".." in Path(token).parts:
            out.append(cwd / token)
    return out


def carried_commands(segment: list[str]) -> list[list[str]]:
    """Every command this segment runs besides the one at its head.

    Three shapes reach here. `find`'s exec family ends at a `;` the shell has
    quoted, so the payload arrives as ordinary tokens. An argv wrapper -- `env`,
    `xargs`, `timeout` and friends -- hands its command over as operands too,
    but interleaved with its own flags and assignments, so each plausible
    operand is offered as a head of its own rather than guessed at: over-
    refusing a file that happens to be named `curl` is the acceptable side.
    A shell wrapper is not here at all; `check_head` refuses it outright,
    because re-lexing the string it carries is the parser this module lacks.

    The docstring this replaces claimed the wrappers were "absent from
    READ_COMMANDS and refused by its head". True read-only, false under
    mutation, where the head check is a denylist -- which is how `xargs curl`
    got out.
    """
    out: list[list[str]] = []
    for i, token in enumerate(segment):
        if token in FIND_EXEC_FLAGS:
            out.append([t for t in segment[i + 1:] if t not in ("+", "{}")])
            return out
    if Path(segment[0]).name in ARGV_WRAPPERS:
        for token in segment[1:]:
            if token.startswith("-") or "=" in token:
                continue
            out.append([token])
    return out


def command_lines(command: str) -> list[str]:
    """One physical line per command line, backslash continuations rejoined.

    `SEPARATORS` has always listed `"\\n"`, and it never matched: `shlex.split`
    consumes a newline as ordinary whitespace and never emits it as a token, so
    a two-line command was one segment and the second line arrived as operands
    of the first, allowlisted head. Cutting here, before the lexer, is what
    makes the newline a separator in fact.

    A heredoc body is data, not commands, and splitting on newlines would hand
    each of its lines to the classifier as though it were one. `python3 - <<'PY'`
    is too common under mutation to refuse and too easy to misread to ignore, so
    the body is consumed to its delimiter and dropped. That is the one piece of
    grammar in here, and it is here because the alternative is worse.
    """
    lines: list[str] = []
    pending = ""
    awaiting: list[str] = []
    for raw in command.split("\n"):
        if awaiting:
            if raw.strip() == awaiting[0]:
                awaiting.pop(0)
            continue
        pending += raw
        if pending.endswith("\\") and not pending.endswith("\\\\"):
            pending = pending[:-1] + " "
            continue
        lines.append(pending)
        awaiting = [m.group(2) for m in HEREDOC.finditer(pending)]
        pending = ""
    if pending:
        lines.append(pending)
    return [line for line in lines if line.strip()]


def check_head(segment: list[str], writes_ok: bool, whose: str) -> int:
    """Classify one command by its head, under whichever policy is in force."""
    if not segment:
        return 0
    head = Path(segment[0]).name
    if head in SHELL_WRAPPERS:
        return refuse(
            f"{whose} `{head}` は別のコマンドを文字列で受け取る ── "
            "その文字列を読み直すのがこの gate に無い parser なので通さない。"
            "コマンドを直接呼ぶこと"
        )
    if not writes_ok and head not in READ_COMMANDS:
        return refuse(
            f"読み取り専用のパスで{whose} `{head}` は許可コマンドに無い。"
            f"許可: {', '.join(sorted(READ_COMMANDS))}"
        )
    if writes_ok and head in NETWORK_COMMANDS:
        return refuse(
            f"{whose} `{head}` は target の中身を外に出しうる。"
            "書き込みを許した走行でも、持ち出しは許していない"
        )
    if head == "git":
        verbs = [a for a in segment[1:] if not a.startswith("-")]
        verb = verbs[0] if verbs else ""
        if not writes_ok and verb not in GIT_READ_VERBS:
            return refuse(
                f"{whose} `git {verb or '(verb なし)'}` は読み取り verb ではない。"
                f"許可: {', '.join(sorted(GIT_READ_VERBS))}"
            )
        if writes_ok and verb in GIT_EXFIL_VERBS:
            # The read-verb allowlist is off under mutation, and `git push`
            # moves the whole worktree to a remote of the caller's choosing.
            return refuse(
                f"{whose} `git {verb}` は repository を別の場所へ出す。"
                "書き込みを許した走行でも、持ち出しは許していない"
            )
    if head in SCRIPT_COMMANDS:
        for token in segment[1:]:
            for marker in SCRIPT_EXEC_MARKERS:
                if marker in token:
                    return refuse(
                        f"{whose} `{head}` の script に `{marker}` がある ── "
                        "自前の言語からコマンドを起こせるので通さない"
                    )
            if head == "sed" and any(s.search(token) for s in SED_EXEC_SHAPES):
                return refuse(
                    f"{whose} `sed` の script `{token}` は GNU sed の e ── "
                    "置換結果やアドレスからコマンドを起こせるので通さない"
                )
    return 0


def check_bash(command: str, cwd: Path, roots: list[Path], writes_ok: bool) -> int:
    for marker in NESTED_COMMAND_MARKERS:
        if marker in command:
            return refuse(
                f"`{marker}` が入っている ── 展開されるまで中のコマンドが見えないので"
                "判断できない。2回の呼び出しに分けること"
            )
    for line in command_lines(command):
        bad = check_line(line, cwd, roots, writes_ok)
        if bad:
            return bad
    return 0


def check_line(command: str, cwd: Path, roots: list[Path], writes_ok: bool) -> int:
    try:
        tokens = shlex.split(command, comments=True)
    except ValueError as exc:
        return refuse(f"コマンドを分解できないので判断を保留しない: {exc}")
    if not tokens:
        return 0

    segments: list[list[str]] = [[]]
    for token in tokens:
        if token in SEPARATORS:
            segments.append([])
        elif token in REDIRECTS:
            if not writes_ok:
                return refuse(
                    f"読み取り専用のパスでリダイレクト `{token}` を使っている ── "
                    "書き込みは検出ではなく拒否する"
                )
            segments.append([])
        else:
            segments[-1].append(token)

    for segment in segments:
        if not segment:
            continue
        bad = check_head(segment, writes_ok, "")
        if bad:
            return bad
        head = Path(segment[0]).name
        whose = " -exec の先の" if head in ("find", "fd") else \
                f" {head} が起こす先の"
        for carried in carried_commands(segment):
            bad = check_head(carried, writes_ok, whose)
            if bad:
                return bad
        for path in bash_paths(segment, cwd):
            if not inside(path, roots):
                return refuse(f"scope の外を触ろうとしている: {path}")
    return 0


def main() -> int:
    """Fails closed on anything, including itself.

    Only exit 2 refuses. An uncaught exception exits 1, which the harness reads
    as a broken hook and the tool call proceeds -- so a crash here is a fall-
    open, not a loud failure. `decide` may raise; this may not.
    """
    try:
        return decide()
    except BaseException as exc:  # noqa: BLE001 -- see the docstring
        return refuse(f"gate 自身が落ちた({type(exc).__name__}: {exc}) ── 通さない")


def decide() -> int:
    try:
        payload = json.loads(sys.stdin.read())
    except ValueError:
        # An unreadable payload is not a reason to wave the call through: this
        # gate exists precisely for the calls it cannot see.
        return refuse("hook payload を JSON として読めない")
    if not isinstance(payload, dict):
        return refuse("hook payload が dict ではない")

    roots = scope_roots()
    if not roots:
        return refuse("RIKA_SCOPE が空 ── 何を許すか決まっていない状態では通さない")

    tool = payload.get("tool_name") or ""
    tool_input = payload.get("tool_input")
    if not isinstance(tool_input, dict):
        tool_input = {}
    cwd = Path(payload.get("cwd") or os.getcwd())
    # `bash_paths` skips relative operands on the ground that the cwd is inside
    # scope by construction. That was a comment, not a check, and it is the
    # whole of the path guarantee for every relative argument: with the cwd
    # elsewhere, `cat passwd` names a file no root contains. Assert it.
    if not inside(cwd, roots):
        return refuse(f"cwd が scope の外にある: {cwd}")

    read_only = os.environ.get("RIKA_READ_ONLY") == "1"
    writes_ok = os.environ.get("RIKA_ALLOW_MUTATION") == "1" and not read_only

    if tool in INERT_TOOLS:
        return 0
    if tool in EXFIL_TOOLS:
        return refuse(f"{tool} は target の中身を外に出しうるので使わせない")

    # The pane's own report. `Write` only: an `Edit` implies a file that is
    # already there, and a report is written once.
    outbox = os.environ.get("RIKA_OUTBOX") or ""
    if tool == "Write" and outbox:
        try:
            root = Path(outbox).expanduser().resolve(strict=True)
        except OSError:
            return refuse(f"RIKA_OUTBOX が実在しない: {outbox}")
        destinations = paths_in(tool_input, cwd)
        if destinations and all(inside(p, [root]) for p in destinations):
            return 0

    if tool in WRITE_TOOLS and not writes_ok:
        why = "blind-sweep の researcher は read-only" if read_only else \
              "dry-run なので書き込みは構造的に許さない"
        return refuse(f"{tool}: {why}")

    if tool == "Bash":
        command = tool_input.get("command")
        if not isinstance(command, str):
            return refuse("Bash に command が無い")
        return check_bash(command, cwd, roots, writes_ok)

    if tool in READ_TOOLS or tool in WRITE_TOOLS:
        named = paths_in(tool_input, cwd)
        if tool in WRITE_TOOLS and not named:
            # A write whose destination is under a key this gate does not know
            # is the case it exists for. A read without one is ordinary --
            # `Grep` and `Glob` search the cwd, which is inside scope already.
            return refuse(
                f"{tool} の書き込み先を {tool_input and list(tool_input) or '(空)'} から"
                f"読み取れない ── 行き先の分からない書き込みは通さない"
            )
        for path in named:
            if not inside(path, roots):
                return refuse(f"scope の外を触ろうとしている: {path}")
        return 0

    # Anything else. Refusing costs a stalled pass, which is visible and
    # recoverable by naming the tool above; allowing costs whatever the tool
    # does, which is not.
    return refuse(f"未知のツール {tool!r} ── 判断できないものは通さない")


if __name__ == "__main__":
    sys.exit(main())
