#!/usr/bin/env python3
"""PreToolUse Bash gate ── refuse a commit or push that no leak gate is watching.

The leak gate is a pair of git hooks (leak-check `hooks/pre-commit` and
`hooks/pre-push`). They are the layer that actually reads content, and they
fire for anyone, agent or owner, in any terminal. This script does not
duplicate that work. It closes the one window those hooks cannot cover
themselves: the window in which they are not installed yet.

On this machine that window is currently shut by machine config rather than by
anything in the repository: a global `core.hooksPath` points at
`scripts/git-hooks-global`, whose pre-commit and pre-push are leak-check hooks,
so a fresh `git init` inherits the gate without anyone doing step 4. Measured
2026-08-06. So this is an assertion, not a repair, and it should be read that
way — it earns its place in the cases where that machine-level setting is not
what is in force:

  - a machine, clone or CI checkout that has not had the global setting made;
  - a repository that sets its own core.hooksPath, which silently replaces the
    global one (4 local repositories do: agent-harness plus three that point at
    leak-check directly, all of them gated today, none of them guaranteed to
    stay gated by anything but habit);
  - hooks present but not executable, which git skips in silence;
  - a `pre-commit` belonging to some other tool holding the name.

None of those announce themselves. An assertion that costs one subprocess per
commit is the cheap way to hear about them.

Three rules, all about the gate rather than about content:

  hooks-absent    commit/push in a work tree whose pre-commit or pre-push is
                  missing, not executable, or not a leak-check hook.
  verify-bypassed commit/push carrying --no-verify, which turns the installed
                  hooks off for that call.
  hooks-replaced  commit/push setting core.hooksPath for that call (`-c`,
                  `--config-env`, or a GIT_CONFIG_* assignment), which replaces
                  the configured hooks for that call.

`--no-verify` is documented in the leak-check hooks as the emergency escape.
It is an escape for the owner, at the owner's keyboard, having looked at the
hit. An agent reaching for it is an agent routing around the only gate that
reads content, so it is refused here and stays available to a human, whose
terminal no hook watches.

Not gated: `git add`. Staging publishes nothing and commit is the narrower
choke point, so gating both only widens the false-positive surface.

Not detected by the commit/push patterns: a commit issued from inside a script
(`sh setup.sh`) or from a shell function. Accepted. The rules are matched on
repository state rather than on command spelling wherever possible for the same
reason: state survives rewording, patterns do not.

Fail direction: OPEN when this script cannot tell whether a git command was
issued at all (unparseable payload, no cwd, git unavailable) and CLOSED once it
has positively identified a commit or push inside a work tree. A parse failure
is already a deny at exec-guard, which shares this event and this matcher, so
repeating it here would only make one condition report as two. Keep it
stdlib-only: Claude Code treats only exit 2 as blocking, so a script that dies
on an import lets the call through.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys

# git's own options may sit between `git` and the verb, and some of them take a
# value (`-C dir`, `-c k=v`). Matching the value explicitly is what lets
# `git -C /some/repo commit` be recognised as a commit; a bare `(?:-\S+\s+)*`
# stops at the path and misses it.
# Keep quoted and escaped values together when inspecting individual options.
_GIT_WORD = r"(?:[^\s'\"\\;&|]|'[^']*'|\"[^\"]*\"|\\.)+"
# A redirection (`2>/dev/null`) may sit among them too, and a backslash-newline
# continuation counts as the space it stands for.
_WS = r"(?:\s|\\\n)+"
_REDIRECT = rf"(?:\d*|&)(?:>>?(?!>)|<)&?\s*{_GIT_WORD}"
# Each option has exactly one way to match, so a long run of them cannot
# backtrack exponentially: the patterns below are compiled with re.I, so `-c`
# and `-C` are pinned case-sensitive, a valued long option is kept out of the
# bare `--word` branch, and `-c`/`-C` are kept out of the bare `-x` branch.
_VALUED_LONG = r"(?:git-dir|work-tree|namespace|exec-path|config-env)"
_GIT_OPT = (
    rf"(?:(?-i:-c)(?:{_WS})?{_GIT_WORD}|(?-i:-C){_WS}{_GIT_WORD}"
    rf"|--{_VALUED_LONG}(?:=|{_WS}){_GIT_WORD}|--(?!{_VALUED_LONG}(?:=|{_WS})){_GIT_WORD}"
    rf"|-(?-i:[^\WcC])|{_REDIRECT})"
)
COMMIT_RE = re.compile(rf"\bgit{_WS}(?P<options>(?:{_GIT_OPT}{_WS})*)commit\b", re.I)
PUSH_RE = re.compile(rf"\bgit{_WS}(?P<options>(?:{_GIT_OPT}{_WS})*)push\b", re.I)

# `--no-verify` disables the hooks for both verbs. The short form does not:
# `-n` is --no-verify for commit and --dry-run for push, and a dry run publishes
# nothing, so the short form is only refused on the commit side.
NO_VERIFY_RE = re.compile(r"(?<![\w-])--no-verify(?![\w-])")
COMMIT_SHORT_N_RE = re.compile(r"(?<![\w-])-n(?![\w-])")

# Both flags are looked for only inside the git invocation's own argument list,
# which ends at the next shell separator. Searching the whole command line
# instead is wrong in a way that shows up immediately: `-n` is `head -n`,
# `sort -n`, `grep -n`, `sh -n`, and a line that syntax-checks a file and then
# commits carries a bare `-n` that belongs to neither the commit nor the
# bypass. The first command written against this hook after it went live was
# exactly that shape and it was refused. The same scoping keeps a command that
# merely mentions `--no-verify` (grepping for it, writing documentation that
# quotes it) out of the rule.
SEPARATOR_RE = re.compile(r"&&|\|\||[;\n|]")


def invocation_args(command: str, match: re.Match[str]) -> str:
    """The argument list belonging to this git call, verb excluded."""
    tail = command[match.end():]
    separator = SEPARATOR_RE.search(tail)
    return tail[: separator.start()] if separator else tail


# A per-call setting of core.hooksPath swaps the configured hooks out exactly as
# --no-verify turns them off: `-c core.hooksPath=dir`, `--config-env
# core.hooksPath=VAR`, or GIT_CONFIG_KEY_<n>/GIT_CONFIG_PARAMETERS assigned
# before the git call on the same line (a prefix, an earlier `export`, or an
# earlier bare assignment). Only assignments in command position count, so a
# line that merely prints such a string is not refused, and a prefix that
# belongs to another command (`K=v other; git commit`) never reaches git. A
# GIT_CONFIG_PARAMETERS value is read as one shell word, so an earlier entry
# whose value holds a space does not hide a later key. A config name may hold
# `-`, so `core.hooksPath-x` is another key.
HOOKS_PATH_RE = re.compile(r"(?<!\S)(?:-c|--config-env[= ])\s*core\.hookspath(?![\w.-])", re.I)
HOOKS_PATH_NAME_RE = re.compile(r"(?<![\w.-])core\.hookspath(?![\w.-])", re.I)
ASSIGN_CHAIN_RE = re.compile(
    rf"(?:^|[;\n|(&'\"])\s*(?P<export>export{_WS})?(?:env{_WS})?"
    rf"(?P<chain>(?:\w+=(?:{_GIT_WORD})?(?:{_WS}|$|(?=[;\n|&)])))+)")
ASSIGN_RE = re.compile(rf"(?P<name>\w+)=(?P<value>(?:{_GIT_WORD})?)")


def _strip_quotes(text: str) -> str:
    return re.sub(r"[\"'\\]", "", text)


# Text inside a quoted word is an argument (a commit message, a printed string)
# and runs nothing, unless that word is the script of `sh -c` or `eval`.
SHELL_SCRIPT_RE = re.compile(r"(?:\b(?:ba|z|da|k)?sh(?:\s+-\w+)*\s+-\w*c\w*|\beval)\s+$")


def _runs(command: str, pos: int) -> bool:
    """Whether the text at `pos` is in a position the shell would execute."""
    # `$(...)` and backticks inside double quotes still run, so a double quote
    # met within one does not close the outer word.
    quote, opened, i, depth, backtick = None, 0, 0, 0, False
    while i < pos:
        char = command[i]
        if char == "\\" and quote != "'":
            i += 2
            continue
        if quote == '"' and command.startswith("$(", i):
            depth += 1
            i += 1
        elif quote == '"' and char == ")" and depth:
            depth -= 1
        elif quote == '"' and char == "`":
            backtick = not backtick
        elif quote is None and char in "'\"":
            quote, opened = char, i
        elif char == quote and not (depth or backtick):
            quote = None
        i += 1
    if quote == '"' and (depth or backtick):
        return True
    return quote is None or bool(SHELL_SCRIPT_RE.search(command[:opened]))


def hooks_replaced(command: str, match: re.Match[str]) -> bool:
    """Whether this git call sets core.hooksPath for itself."""
    if HOOKS_PATH_RE.search(_strip_quotes(match.group("options"))):
        return True
    before = command[: match.start()]
    for chain in ASSIGN_CHAIN_RE.finditer(before):
        if not _runs(command, chain.start("chain")):
            continue
        if not chain.group("export") and re.match(r"[^;\n|&)]", before[chain.end():]):
            continue
        for found in ASSIGN_RE.finditer(chain.group("chain")):
            name, value = found.group("name"), _strip_quotes(found.group("value"))
            if re.fullmatch(r"GIT_CONFIG_KEY_\d+", name) and HOOKS_PATH_NAME_RE.fullmatch(value):
                return True
            if name == "GIT_CONFIG_PARAMETERS" and HOOKS_PATH_NAME_RE.search(value):
                return True
    return False


# Where the command says to run, when it says. Only a `cd` at the very front is
# read: a `cd` in the middle of a chain may be conditional on what ran before
# it, and guessing there would name the wrong repository.
QUOTED = r"'[^']*'|\"[^\"]*\"|\S+"
GIT_C_RE = re.compile(rf"\bgit\s+(?:{_GIT_OPT}\s+)*?-C\s+(?P<dir>{QUOTED})")
LEADING_CD_RE = re.compile(rf"^\s*cd\s+(?P<dir>{QUOTED})\s*(?:&&|;)")

REQUIRED_HOOKS = ("pre-commit", "pre-push")

# A hook file that does not mention leak-check is somebody else's hook (husky, a
# formatter) occupying the same name. It may be perfectly good at its own job
# and it is not this gate, so it does not satisfy the check.
HOOK_MARK = b"leak"

# Deliberate, per-clone, and untrackable because it lives inside .git. A gate
# with no way out is a gate that gets uninstalled; this leaves the way out where
# it takes a human act in the repository itself rather than a reworded command.
OPTOUT = "leak-check-optout"


def _unquote(value: str) -> str:
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
        return value[1:-1]
    return value


def _git(args: list[str], cwd: str) -> str | None:
    try:
        done = subprocess.run(
            ["git", *args],
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=3,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if done.returncode != 0:
        return None
    return done.stdout.strip()


def candidate_dirs(command: str, cwd: str) -> list[str]:
    """Directories the command might run git in, most specific first."""
    out: list[str] = []
    for match in (GIT_C_RE.search(command), LEADING_CD_RE.match(command)):
        if match is None:
            continue
        raw = os.path.expanduser(_unquote(match.group("dir")))
        out.append(raw if os.path.isabs(raw) else os.path.join(cwd, raw))
    out.append(cwd)
    return [d for d in out if os.path.isdir(d)]


def work_tree(command: str, cwd: str) -> str | None:
    for candidate in candidate_dirs(command, cwd):
        top = _git(["rev-parse", "--show-toplevel"], candidate)
        if top:
            return top
    return None


def hooks_dir(repo: str) -> str | None:
    """Where git would actually look for this repository's hooks.

    `rev-parse --git-path hooks` is the whole answer: it already honours
    core.hooksPath at every level, already expands a leading `~`, and already
    resolves a `.git` file (worktree, submodule) to the real git dir. Reading
    `config --get core.hooksPath` instead returns the raw config text, so a
    global `~/…/git-hooks-global` comes back with the tilde unexpanded and gets
    joined onto the repository path, producing `<repo>/~/…` — a directory that
    does not exist, which then reads as "no hooks installed" and blocks a
    repository that is in fact fully gated. That is how this was first written
    and what the test repositories caught.
    """
    resolved = _git(["rev-parse", "--git-path", "hooks"], repo)
    if not resolved:
        return None
    resolved = os.path.expanduser(resolved)
    return resolved if os.path.isabs(resolved) else os.path.join(repo, resolved)


def missing_gate(repo: str) -> list[str]:
    """Which required hooks are absent, unexecutable, or not the leak gate.

    The executable bit is checked because git skips a hook without it in
    silence: the file is sitting right there, the commit sails through, and
    nothing distinguishes that from a repository with no hook at all. It is the
    reason the install step carries a chmod.
    """
    directory = hooks_dir(repo)
    if directory is None:
        return list(REQUIRED_HOOKS)
    faults: list[str] = []
    for name in REQUIRED_HOOKS:
        path = os.path.join(directory, name)
        if not os.path.isfile(path):
            faults.append(f"{name} (missing)")
            continue
        if not os.access(path, os.X_OK):
            faults.append(f"{name} (not executable, so git skips it)")
            continue
        try:
            with open(path, "rb") as handle:
                body = handle.read()
        except OSError:
            faults.append(f"{name} (unreadable)")
            continue
        if HOOK_MARK not in body:
            faults.append(f"{name} (present but not a leak-check hook)")
    return faults


def opted_out(repo: str) -> bool:
    git_dir = _git(["rev-parse", "--absolute-git-dir"], repo)
    return bool(git_dir) and os.path.exists(os.path.join(git_dir, OPTOUT))


def main() -> int:
    try:
        payload = json.loads(sys.stdin.read())
    except ValueError:
        return 0
    if payload.get("tool_name") != "Bash":
        return 0

    tool_input = payload.get("tool_input")
    command = tool_input.get("command") if isinstance(tool_input, dict) else None
    if not isinstance(command, str):
        return 0

    commit_match = COMMIT_RE.search(command)
    push_match = PUSH_RE.search(command)
    is_commit = commit_match is not None
    is_push = push_match is not None
    if not (is_commit or is_push):
        return 0

    if any(hooks_replaced(command, match) for pattern in (COMMIT_RE, PUSH_RE)
           for match in pattern.finditer(command) if _runs(command, match.start())):
        print(
            "git-gate: blocked [hooks-replaced] ── this command sets "
            "core.hooksPath for the call, so the configured git hooks are "
            "replaced for the call. Remove the per-call override and let "
            "the configured hooks check the commit or push.",
            file=sys.stderr,
        )
        return 2

    bypassed = False
    if commit_match is not None:
        args = invocation_args(command, commit_match)
        bypassed = bool(NO_VERIFY_RE.search(args) or COMMIT_SHORT_N_RE.search(args))
    if not bypassed and push_match is not None:
        bypassed = bool(NO_VERIFY_RE.search(invocation_args(command, push_match)))

    if bypassed:
        print(
            "git-gate: blocked [verify-bypassed] ── this command turns the "
            "leak-check git hooks off for the call, which removes the only "
            "layer that reads the content being committed or pushed. Fix the "
            "hit the hooks reported instead: redact it, relativise the path, "
            "add real data to .gitignore, or mark a known false positive with "
            "a trailing `leak-ok`. If the bypass is genuinely right, the owner "
            "runs it in their own terminal after looking at the hit; do not "
            "reword this to get past the check, and tell the owner why you "
            "wanted it.",
            file=sys.stderr,
        )
        return 2

    cwd = payload.get("cwd")
    if not isinstance(cwd, str) or not os.path.isdir(cwd):
        return 0

    repo = work_tree(command, cwd)
    if repo is None:
        return 0
    if opted_out(repo):
        return 0

    faults = missing_gate(repo)
    if not faults:
        return 0

    verb = "commit" if is_commit else "push"
    print(
        f"git-gate: blocked [hooks-absent] ── {repo} would {verb} with no leak "
        f"gate watching it: {', '.join(faults)}. Nothing would read this "
        "content for secrets, PII or real data before it lands. Install the "
        "gate first (leak-check reference/gitignore-allowlist.md):\n"
        "  sh ~/harness/agent-harness/harness/leak-check/leak_scan.sh install\n"
        "which sets core.hooksPath (or `install --copy` to copy both hooks in "
        "and chmod +x them) and ends with `doctor`. Then audit what is already "
        "tracked before the first commit:\n"
        "  sh ~/harness/agent-harness/harness/leak-check/leak_scan.sh --tracked\n"
        "A repository that must genuinely run without the gate opts out with "
        f"`touch $(git rev-parse --absolute-git-dir)/{OPTOUT}`, which is the "
        "owner's call to make, not yours.",
        file=sys.stderr,
    )
    return 2


if __name__ == "__main__":
    sys.exit(main())
