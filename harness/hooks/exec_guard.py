#!/usr/bin/env python3
"""PreToolUse Bash guard ── refuse concealed-execution command shapes. stdlib only.

Why this layer exists: `permissions.allow` carries a bare `Bash`, so every shell
command the model issues is auto-approved and no permission rule ever sees it.
PreToolUse runs BEFORE permission evaluation and an exit 2 blocks even an
allowed call, which makes this the only point where a Bash command string is
actually read before it runs.

Scope is deliberately narrow: the concealed-execution vocabulary, nothing else.
These are shapes that hide what is being executed (encoded payloads, piping a
network fetch straight into a shell, elevating with the window hidden).
It is NOT a destructive-command classifier: `rm -rf` and friends stay with the
existing `permissions.ask` rules, which already cover them.

Read every rule below as "this exact spelling", not as "this class of
command", and that is measured rather than assumed. A seats panel on
2026-08-12 put fourteen command strings through find_violation that reach the
outcome a rule is positioned to stop, and all fourteen passed: an absolute
path to the shell rather than a bare name, a flag between the elevation verb
and the shell, a standard abbreviation of a flag spelled out here, a
substitution in place of a pipe, a newline inside the command. Eleven of them
need no reshaping at all -- they are how the same act is ordinarily written --
so a cooperative agent writing the normal form is not stopped by this file at
all. Enumerated in d-ah-20260812-003, and not widened there, because the same
widening buys more of the cost below.

That cost is measured too, and the claim this docstring used to make -- that
the shapes carry near-zero legitimate use, so blocking rather than prompting
would not become friction -- is false as written. A rule cannot tell running a
command from writing about one or searching for it. In the session that
measured the gaps above, this hook twice refused ordinary work: a search whose
pattern contained a blocked string, and a file write whose test fixture did.
PreToolUse denies before the permission layer, so there is no prompt and
nothing to approve; the run stops there. Anyone documenting this vocabulary,
these records included, pays that.
The farm rule is the one exception to the concealed-execution scope: it is
there because integration without the gate is the failure this harness is
being rebuilt to prevent, and because this hook sees only Claude Bash calls,
it is the weaker of the two layers that enforce it.

Grounded in a real donor: the 2026-07-21 agents-council harvest found an
installer that ran `powershell -ExecutionPolicy Bypass -WindowStyle Hidden
-Verb RunAs` on a renamed updater binary. Every pattern below is drawn from
that class, not invented.

The block stops the AGENT, not the owner. A human who genuinely needs one of
these runs it in their own terminal, where no hook applies.

Fail direction: an unreadable payload exits 2 (deny), because a guard that
cannot tell what it is about to permit must not permit it. Note the residual
platform behaviour this cannot close: Claude Code treats only exit 2 as
blocking, so if this script itself dies (import error, syntax error) the tool
call proceeds. Keep it stdlib-only and dependency-free for that reason.
"""
from __future__ import annotations

import json
import re
import sys

# (name, compiled pattern, what the shape does). Case-insensitive throughout;
# real command lines vary the casing and an attacker will.
RULES: list[tuple[str, re.Pattern[str], str]] = [
    (
        "powershell-encoded",
        # Unique prefixes of -EncodedCommand from -e up, anchored on
        # powershell/pwsh so a bare `echo -e` or `ls -e` stays clean.
        # `\\\n` is a bash line continuation; a bare newline is not.
        re.compile(
            r"-encodedcommand\b|"
            r"(?:powershell|pwsh)\b(?:\\\n|[^\n])*?"
            r"(?:[ \t]+|[ \t]*\\\n[ \t]*|['\"])"
            r"-e(?:ncodedcommand|ncoded|nc|c)?\b",
            re.I),
        "runs a base64-encoded PowerShell payload, so the command text is not readable",
    ),
    (
        "executionpolicy-bypass",
        re.compile(r"-?executionpolicy\s+bypass\b", re.I),
        "disables PowerShell script policy for the call",
    ),
    (
        "hidden-elevation",
        # Unique prefixes of -WindowStyle from -w up, value Hidden / H / 1,
        # and -Verb RunAs, including colon binding and a quoted value.
        # Anchored on powershell/pwsh/Start-Process so `curl -w` stays clean.
        # Residual (not a bug): a PowerShell variable or splat hides the
        # trigger word from the command string, so these stay unmatched:
        # $verb = 'RunAs'; Start-Process -FilePath x.exe -Verb $verb
        # $ws = 'Hidden'; powershell -WindowStyle $ws -Command foo
        # $p = @{FilePath='x.exe'; Verb='RunAs'}; Start-Process @p
        re.compile(
            r"(?:powershell|pwsh|start-process)\b(?:\\\n|[^\n])*?"
            r"(?:"
            r"-w(?:indowstyle|indowstyl|indowsty|indowst|indows|indow|"
            r"indo|ind|in|i)?\b"
            r"(?:[ \t]*:[ \t]*|[ \t]+|[ \t]*\\\n[ \t]*)['\"]?"
            r"(?:h(?:idden)?|1)\b"
            r"|"
            r"-verb\b(?:[ \t]*:[ \t]*|[ \t]+|[ \t]*\\\n[ \t]*)['\"]?runas\b"
            r")",
            re.I),
        "elevates or hides the window, concealing the execution from the owner",
    ),
    (
        "fetch-piped-to-shell",
        re.compile(r"\b(?:curl|wget)\b[^|;&\n]*\|\s*(?:sudo\s+)?(?:ba|z|k|da)?sh\b", re.I),
        "pipes a network fetch straight into a shell, executing code never written to disk",
    ),
    (
        "decode-piped-to-shell",
        re.compile(r"\bbase64\b[^|;&\n]*(?:-d|-D|--decode)[^|;&\n]*\|\s*(?:sudo\s+)?(?:ba|z|k|da)?sh\b", re.I),
        "decodes and executes an encoded payload in one step",
    ),
    (
        "invoke-expression",
        re.compile(r"\binvoke-expression\b|\|\s*iex\b", re.I),
        "evaluates a fetched string as code (the PowerShell download-cradle shape)",
    ),
    (
        "farm-bare-merge",
        # The negative lookahead after the verb keeps the maintenance forms out:
        # `--abort`, `--continue`, `--quit` and `--skip` end or resume a merge
        # that is already underway and integrate nothing. Blocking them strands
        # the caller mid-merge with the only way out refused, which is how a
        # guard turns into something people disable. Measured: this rule fired
        # on the command that was fixing the message telling people to abort.
        re.compile(
            r"\bgit\s+(?:-[^\s]+\s+)*(?:merge|rebase)\b(?!-)"
            r"(?!\s+--(?:abort|continue|quit|skip))", re.I),
        "integrates without the contract gate; lane work goes through "
        "~/harness/agent-harness/harness/farm/integrate.sh --repo <repository>, "
        "which checks the contract hash, the diff scope and the receipts before "
        "anything moves",
    ),
]


def find_violation(command: str) -> tuple[str, str] | None:
    for name, pattern, why in RULES:
        if pattern.search(command):
            return name, why
    return None


def main() -> int:
    raw = sys.stdin.read()
    try:
        payload = json.loads(raw)
    except ValueError:
        print(
            "exec-guard: check_failed ── could not parse the PreToolUse payload, "
            "so the command was not inspected. Denying rather than guessing.",
            file=sys.stderr,
        )
        return 2

    if payload.get("tool_name") != "Bash":
        return 0

    tool_input = payload.get("tool_input")
    if not isinstance(tool_input, dict):
        print(
            "exec-guard: check_failed ── Bash call carried no readable tool_input. "
            "Denying rather than guessing.",
            file=sys.stderr,
        )
        return 2

    command = tool_input.get("command")
    if not isinstance(command, str):
        print(
            "exec-guard: check_failed ── Bash call carried no command string. "
            "Denying rather than guessing.",
            file=sys.stderr,
        )
        return 2

    hit = find_violation(command)
    if hit is None:
        return 0

    name, why = hit
    print(
        f"exec-guard: blocked [{name}] ── this command {why}. "
        "Concealed-execution shapes are refused before the permission layer. "
        "If this is genuinely needed, the owner runs it in their own terminal; "
        "do not try to reword it to get past this check, and tell the owner "
        "what you were trying to run and why.",
        file=sys.stderr,
    )
    return 2


if __name__ == "__main__":
    sys.exit(main())
