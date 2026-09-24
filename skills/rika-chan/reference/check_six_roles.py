#!/usr/bin/env python3
"""Six-role detection for the rika-chan repo-shape pass.

Walks TODO / STATUS / decisions / archive / knowledge / rulings for
rule-break, stale, and unneeded findings. Does not write the target tree.

usage:
  python3 check_six_roles.py <repo>
  python3 check_six_roles.py --self-test
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
from contextlib import redirect_stderr, redirect_stdout
from difflib import SequenceMatcher
from io import StringIO
from pathlib import Path

KIND_RULE = "規則違反"
KIND_STALE = "陳腐化"
KIND_UNNEEDED = "不要"
KINDS = (KIND_RULE, KIND_STALE, KIND_UNNEEDED)
ROLES = ("TODO", "STATUS", "decisions", "archive", "knowledge", "rulings")

SKIP_DIRS = {
    ".git",
    ".worktrees",
    "node_modules",
    "__pycache__",
    ".venv",
    "venv",
    ".tox",
    ".mypy_cache",
    ".pytest_cache",
}

USAGE = "usage: check_six_roles.py <repo> | --self-test"

EXAMPLE_OTHER = "Until the other session's exsource lane is not live"

PROVENANCE_RE = re.compile(
    r"(続\d+|\d{4}-\d{2}-\d{2}|実測|archive|decisions|[dr]-[a-z]+-\d{8}-\d{3,})"
)
PRIORITY_RE = re.compile(r"^P[0-2]:\s*")
DATE_BULLET_RE = re.compile(r"^-\s+\d{4}-\d{2}-\d{2}")
DATE_START_RE = re.compile(r"^\d{4}-\d{2}-\d{2}\b")
UNIT_ID_RE = re.compile(r"\bd-[a-z]+-\d{8}-\d{3,}\b")
REL_ID_RE = re.compile(r"^r-[a-z]+-\d{8}-\d{3,}$")
UNIT_NAME_RE = re.compile(r"^d-[a-z]+-\d{8}-\d{3,}\.md$")
REL_NAME_RE = re.compile(r"^r-[a-z]+-\d{8}-\d{3,}\.md$")
FIELD_LINE_RE = re.compile(r"^- ([^:]+):(.*)$")
DATED_PROSE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}-.+\.md$")
LONG_TOKEN_RE = re.compile(r"[A-Za-z0-9_]{16,}")
CLOSURE_RE = re.compile(
    r"\b(closed|gone|deleted|retired|won't-do|won't do|is done|is closed)\b"
    r"|完了|削除した|退役",
    re.I,
)
WILL_SCOPE_RE = re.compile(
    r"owner ruled.{0,80}|owner forbids.{0,80}|standing will.{0,80}|オーナー裁定.{0,80}|owner\s*裁定.{0,80}",
    re.I,
)
WILL_LINE_RE = re.compile(
    r"owner forbids|owner ruled|standing will|オーナー裁定|owner\s*裁定",
    re.I,
)
FACT_LINE_RE = re.compile(
    r"measured|coefficient|\bfact\b|is a measured",
    re.I,
)
JP_FACT_RE = re.compile(r"評価の正本|一致率")
AS_CURRENT_RE = re.compile(
    r"\bas current(?: state)?\b|\bas the current\b|現況",
    re.I,
)
ARCHIVE_LEDGER_RE = re.compile(
    r"突合先|\bledger is\b|\bis the (?:current )?ledger\b|台帳は",
    re.I,
)
WONT_DO_RE = re.compile(
    r"won't-do|won't do|wont-do|復元しない|却下",
    re.I,
)
STATUS_ARCHIVE_FIELD = frozenset({"place", "value"})
ARCHIVE_LIVE_MARKERS = ("_dev/archive/", "成果物/archive/")
LIVE_DRAFT_RE = re.compile(r"^(\(draft\)|draft\b|未決\b)", re.I)

UNIT_REQUIRED = (
    "id",
    "question",
    "choice",
    "rejected",
    "unknown-then",
    "retrigger",
    "provenance",
)
UNIT_FORBIDDEN = frozenset(
    {
        "relations",
        "subject",
        "object",
        "type",
        "supersedes",
        "constrained-by",
        "enabled-by",
    }
)
CAP_DEFAULT = 80

GIT_TEST_ENV = {
    "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_AUTHOR_NAME": "t",
    "GIT_AUTHOR_EMAIL": "t@example.com",
    "GIT_COMMITTER_NAME": "t",
    "GIT_COMMITTER_EMAIL": "t@example.com",
}


def is_under(path: Path, root: Path) -> bool:
    try:
        resolved = path.resolve()
        base = root.resolve()
    except OSError:
        return False
    return resolved == base or resolved.is_relative_to(base)


def relpath(repo: Path, path: Path) -> str:
    return path.resolve().relative_to(repo.resolve()).as_posix()


def read_text(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None


def git_run(repo: Path, args: list[str], env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    run_env = os.environ.copy() if env is None else dict(env)
    run_env.pop("GIT_DIR", None)
    run_env.pop("GIT_WORK_TREE", None)
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        env=run_env,
    )


def git_log1(repo: Path, extra: list[str]) -> str:
    proc = git_run(repo, ["log", "-1", *extra])
    if proc.returncode != 0:
        return ""
    return proc.stdout.strip()


def git_diff(repo: Path, extra: list[str]) -> str:
    proc = git_run(repo, ["diff", *extra])
    if proc.returncode not in (0, 1):
        return ""
    return proc.stdout


def _line_retained(old: str, plus: list[str]) -> bool:
    if not old.strip():
        return True
    for new in plus:
        if old in new or new in old:
            return True
        if len(old) > 80 and len(new) > 80 and old[:80] == new[:80]:
            return True
        if SequenceMatcher(None, old, new).ratio() >= 0.8:
            return True
    return False


def patch_has_deletion(text: str) -> bool:
    """True when a patch removes a line that is not an append or typo-level edit."""
    minus: list[str] = []
    plus: list[str] = []
    in_diff = False

    def flush() -> bool:
        for old in minus:
            if not _line_retained(old, plus):
                return True
        return False

    for line in text.splitlines():
        if line.startswith("diff --git"):
            if flush():
                return True
            minus, plus = [], []
            in_diff = True
            continue
        if not in_diff:
            continue
        if line.startswith("@@"):
            if flush():
                return True
            minus, plus = [], []
            continue
        if line.startswith(("---", "+++", "index ", "diff ")):
            continue
        if line.startswith("-"):
            minus.append(line[1:])
        elif line.startswith("+"):
            plus.append(line[1:])
    return flush()


def patch_is_new_file(text: str) -> bool:
    return "new file mode" in text or "--- /dev/null" in text


def patch_has_addition(text: str) -> bool:
    in_diff = False
    for line in text.splitlines():
        if line.startswith("diff --git"):
            in_diff = True
            continue
        if not in_diff:
            continue
        if line.startswith(("---", "+++", "@@", "index ", "diff ")):
            continue
        if line.startswith("+"):
            return True
    return False


def added_lines(patch: str) -> list[str]:
    out: list[str] = []
    in_diff = False
    for line in patch.splitlines():
        if line.startswith("diff --git"):
            in_diff = True
            continue
        if not in_diff:
            continue
        if line.startswith("+++"):
            continue
        if line.startswith("+"):
            out.append(line[1:])
    return out


def finding(kind: str, path: str, line: int, quote: str, class_: str) -> dict:
    return {
        "kind": kind,
        "path": path,
        "line": line,
        "quote": quote,
        "class": class_,
    }


def add_finding(bucket: list[dict], seen: set[tuple], item: dict) -> None:
    key = (item["kind"], item["path"], item["line"], item["class"])
    if key in seen:
        return
    seen.add(key)
    bucket.append(item)


class Index:
    def __init__(self, repo: Path) -> None:
        self.repo = repo
        self.todo: list[Path] = []
        self.status: list[Path] = []
        self.decisions: list[Path] = []
        self.archive_dirs: list[Path] = []
        self.knowledge: list[Path] = []
        self.rulings: list[Path] = []

    def live(self, path: Path) -> bool:
        if not is_under(path, self.repo):
            return False
        for archive in self.archive_dirs:
            if is_under(path, archive):
                return False
        return True


def ignored_relpaths(repo: Path) -> tuple[set[str], tuple[str, ...]]:
    proc = git_run(
        repo,
        ["ls-files", "-z", "-o", "-i", "--exclude-standard", "--directory"],
    )
    files: set[str] = set()
    dirs: list[str] = []
    if proc.returncode not in (0, 1):
        return files, tuple(dirs)
    for raw in proc.stdout.split("\0"):
        if not raw:
            continue
        rel = raw.rstrip("/")
        if raw.endswith("/") or (repo / rel).is_dir():
            dirs.append(rel)
        else:
            files.add(rel)
    return files, tuple(dirs)


def is_ignored_rel(rel: str, files: set[str], dirs: tuple[str, ...]) -> bool:
    if not rel or rel == ".":
        return False
    if rel in files:
        return True
    for prefix in dirs:
        if rel == prefix or rel.startswith(prefix + "/"):
            return True
    return False


def nested_git(child: Path, repo: Path) -> bool:
    marker = child / ".git"
    if marker.is_file():
        return True
    if marker.is_dir():
        try:
            return child.resolve() != repo.resolve()
        except OSError:
            return True
    return False


def discover(repo: Path) -> Index:
    idx = Index(repo)
    archive_dirs: list[Path] = []
    pending_files: list[tuple[str, Path]] = []
    ign_files, ign_dirs = ignored_relpaths(repo)
    for dirpath, dirnames, filenames in os.walk(repo, followlinks=False):
        base = Path(dirpath)
        try:
            rel_dir = "" if base.resolve() == repo.resolve() else relpath(repo, base)
        except (OSError, ValueError):
            dirnames[:] = []
            continue
        keep: list[str] = []
        for name in dirnames:
            if name in SKIP_DIRS:
                continue
            child = base / name
            if child.is_symlink() or nested_git(child, repo):
                continue
            child_rel = name if not rel_dir else f"{rel_dir}/{name}"
            if is_ignored_rel(child_rel, ign_files, ign_dirs):
                continue
            keep.append(name)
        dirnames[:] = keep
        for name in dirnames:
            child = base / name
            if name == "archive" and is_under(child, repo):
                archive_dirs.append(child)
        for name in filenames:
            rel = name if not rel_dir else f"{rel_dir}/{name}"
            if is_ignored_rel(rel, ign_files, ign_dirs):
                continue
            pending_files.append((name, base / name))
    archive_dirs.sort(key=lambda p: relpath(repo, p))
    idx.archive_dirs = archive_dirs
    for name, path in pending_files:
        if path.is_symlink() and not is_under(path, repo):
            continue
        if not path.is_file() or not is_under(path, repo):
            continue
        if name == "TODO.md":
            idx.todo.append(path)
        elif name in {"STATUS.md", "台帳.md"}:
            idx.status.append(path)
        elif name == "README.md":
            continue
        elif name == "decisions.md" or name.endswith(".md") and (
            path.parent.name == "decisions"
            or path.parent.parent.name == "decisions"
            or "decisions" in path.resolve().relative_to(repo.resolve()).parts
        ):
            idx.decisions.append(path)
        elif name == "knowledge.md":
            idx.knowledge.append(path)
        elif name in {"owner-rulings.md", "rulings.md"}:
            idx.rulings.append(path)
    idx.todo = [p for p in idx.todo if idx.live(p)]
    idx.status = [p for p in idx.status if idx.live(p)]
    idx.decisions = [p for p in idx.decisions if idx.live(p)]
    idx.knowledge = [p for p in idx.knowledge if idx.live(p)]
    idx.rulings = [p for p in idx.rulings if idx.live(p)]
    idx.todo.sort(key=lambda p: relpath(repo, p))
    idx.status.sort(key=lambda p: relpath(repo, p))
    idx.decisions.sort(key=lambda p: relpath(repo, p))
    idx.knowledge.sort(key=lambda p: relpath(repo, p))
    idx.rulings.sort(key=lambda p: relpath(repo, p))
    return idx


def adoption(repo: Path) -> tuple[bool, bool]:
    """Detect state files named by a tracked SessionStart configuration."""
    proc = git_run(
        repo,
        ["ls-files", "-z", "--", "*.json", "*.toml", "*.yaml", "*.yml"],
    )
    listed = proc.stdout if proc.returncode == 0 else None
    if listed is None:
        candidates = [
            path
            for suffix in ("*.json", "*.toml", "*.yaml", "*.yml")
            for path in repo.rglob(suffix)
        ]
    else:
        candidates = [repo / name for name in listed.split("\0") if name]
    know = False
    rulings = False
    for path in candidates:
        if any(part in SKIP_DIRS for part in path.relative_to(repo).parts):
            continue
        text = read_text(path)
        if text is None:
            continue
        normalized = re.sub(r"[-_ ]", "", text.lower())
        if "sessionstart" not in normalized:
            continue
        know = know or "knowledge.md" in text
        rulings = rulings or any(
            name in text for name in ("owner-rulings.md", "rulings.md")
        )
    return know, rulings


def strip_bullet(line: str) -> str:
    if line.startswith("- "):
        return line[2:]
    return line


def todo_title(line: str) -> str:
    body = strip_bullet(line)
    body = PRIORITY_RE.sub("", body)
    return body[:20]


def is_completed(line: str) -> bool:
    body = PRIORITY_RE.sub("", strip_bullet(line)).lstrip()
    if body.startswith("済"):
        return True
    if body.startswith("[x]") or body.startswith("[X]"):
        return True
    if body.startswith("~~") and body.rstrip().endswith("~~"):
        return True
    return False


def todo_section_of(line: str) -> str | None:
    stripped = line.strip()
    if stripped.startswith("```"):
        return None
    heading = stripped.lstrip("#").strip()
    low = heading.lower()
    if low.startswith("active") and not low.startswith("inactive"):
        return "active"
    if low.startswith("deferred"):
        return "deferred"
    return None


def is_live_draft(text: str) -> bool:
    return bool(LIVE_DRAFT_RE.match(strip_bullet(text).strip()))


def leftover_wont_do(body: str) -> bool:
    """Japanese leftover won't-do sitting on the queue (裁定済 / 復元しない / 却下)."""
    if "復元しない" in body or "却下" in body or "〔裁定済" in body:
        return True
    stripped = PRIORITY_RE.sub("", strip_bullet(body)).lstrip()
    stripped = stripped.lstrip(">").lstrip()
    return stripped.startswith("裁定済")


def todo_rule_class(line: str, section: str) -> str | None:
    body = strip_bullet(line)
    low = body.lower()
    if (
        EXAMPLE_OTHER in body
        or "other-session" in low
        or "other-repo work" in low
        or "other repo work" in low
        or "do not edit from this repo" in low
        or "don't edit from this repo" in low
        or "do not edit from this tree" in low
    ):
        return "other-session"
    if "owner ratif" in low or "owner-ratifies" in low:
        return "owner-ratifies-default"
    if "done elsewhere" in low or "done-elsewhere" in low:
        return "done-elsewhere"
    if WONT_DO_RE.search(body) or leftover_wont_do(body):
        return "wont-do"
    if section == "active" and re.search(
        r"do not start|don't start|do not begin", low
    ):
        return "do-not-start"
    if re.search(r"freeze ritual|\bfreezes as\b|\bfreeze as\b|freeze pointer", low):
        return "freeze"
    return None


def iter_todo_bullets(text: str) -> list[tuple[int, str, str]]:
    """(line_no, line, section) for Active/Deferred bullets."""
    section = "active"
    in_fence = False
    rows: list[tuple[int, str, str]] = []
    for number, line in enumerate(text.splitlines(), start=1):
        stripped = line.strip()
        if stripped.startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        switched = todo_section_of(line)
        if switched is not None:
            section = switched
            continue
        if line.startswith("- "):
            rows.append((number, line, section))
        elif line.startswith(">") and (WONT_DO_RE.search(line) or leftover_wont_do(line)):
            rows.append((number, line, section))
    return rows


def decision_git_paths(repo: Path, files: list[Path]) -> list[str]:
    dirs: set[str] = set()
    loose: list[str] = []
    for path in files:
        rel = relpath(repo, path)
        parts = rel.split("/")
        if "decisions" in parts:
            dirs.add("/".join(parts[: parts.index("decisions") + 1]))
        else:
            loose.append(rel)
    return sorted(dirs) + sorted(loose)


def parse_fields(text: str) -> dict[str, tuple[str, int]]:
    fields: dict[str, tuple[str, int]] = {}
    current: str | None = None
    start = 0
    parts: list[str] = []

    def commit() -> None:
        nonlocal current, parts, start
        if current is None:
            return
        fields[current] = ("\n".join(parts).strip(), start)
        current = None
        parts = []

    for number, line in enumerate(text.splitlines(), start=1):
        if not line.strip() or line.startswith("#"):
            continue
        match = FIELD_LINE_RE.match(line)
        if match:
            commit()
            current = match.group(1).strip()
            start = number
            rest = match.group(2).strip()
            parts = [rest] if rest else []
            continue
        if current is not None and line[:1].isspace():
            parts.append(line.strip())
    commit()
    return fields


def nonempty_dir(path: Path) -> bool:
    try:
        next(path.iterdir())
    except (StopIteration, OSError):
        return False
    return True


def parent_has_four_roles(archive: Path) -> bool:
    parent = archive.parent
    try:
        names = {child.name for child in parent.iterdir()}
    except OSError:
        return False
    has_todo = "TODO.md" in names
    has_status = "STATUS.md" in names or "台帳.md" in names
    has_decisions = "decisions.md" in names or "decisions" in names
    return has_todo and has_status and has_decisions


def extract_archive_refs(line: str) -> list[str]:
    refs: list[str] = []
    for raw in re.findall(r"`([^`]*archive/[^`]+)`", line):
        refs.append(raw.strip())
    for raw in re.findall(r"(?<![`\w])([A-Za-z0-9_./\-]*archive/[A-Za-z0-9_./\-]+)", line):
        refs.append(raw.strip())
    return refs


def archive_ref_is_live_marker(ref: str) -> bool:
    return any(mark in ref for mark in ARCHIVE_LIVE_MARKERS) or "/archive/" in ref


def cites_archive_as_current(line: str, *, status_role: bool) -> bool:
    refs = extract_archive_refs(line)
    if not refs:
        return False
    if AS_CURRENT_RE.search(line):
        return True
    if not status_role:
        return False
    if ARCHIVE_LEDGER_RE.search(line):
        return True
    match = FIELD_LINE_RE.match(line)
    if match and match.group(1).strip().lower() in STATUS_ARCHIVE_FIELD:
        return any(archive_ref_is_live_marker(ref) for ref in refs)
    return False


def resolve_archive_ref(repo: Path, src: Path, ref: str) -> Path | None:
    raw = Path(ref)
    options: list[Path] = []
    if raw.is_absolute():
        options.append(raw)
    else:
        options.append(repo / ref)
        here = src.parent
        while True:
            options.append(here / ref)
            if here == repo or not is_under(here, repo):
                break
            parent = here.parent
            if parent == here:
                break
            here = parent
    seen: set[Path] = set()
    for cand in options:
        try:
            resolved = cand.resolve()
        except OSError:
            continue
        if resolved in seen:
            continue
        seen.add(resolved)
        if resolved.exists() and is_under(resolved, repo):
            return resolved
    return None


def scan_todo(repo: Path, idx: Index, findings: list[dict], seen: set[tuple]) -> None:
    decision_paths = decision_git_paths(repo, idx.decisions)
    titles: dict[str, tuple[str, int]] = {}
    for path in idx.todo:
        text = read_text(path)
        if text is None:
            continue
        rel = relpath(repo, path)
        for number, line, section in iter_todo_bullets(text):
            class_ = todo_rule_class(line, section)
            if class_ is not None:
                add_finding(
                    findings,
                    seen,
                    finding(KIND_RULE, rel, number, line, class_),
                )
                if class_ == "wont-do":
                    add_finding(
                        findings,
                        seen,
                        finding(KIND_UNNEEDED, rel, number, line, "leftover-wont-do"),
                    )
            title = todo_title(line)
            if title:
                if title in titles:
                    add_finding(
                        findings,
                        seen,
                        finding(KIND_UNNEEDED, rel, number, line, "duplicate"),
                    )
                else:
                    titles[title] = (rel, number)
            if section == "active" and is_completed(line):
                add_finding(
                    findings,
                    seen,
                    finding(KIND_STALE, rel, number, line, "completed"),
                )
                continue
            if section != "active" or is_completed(line) or not title or not decision_paths:
                continue
            newer = git_log1(
                repo,
                ["-S", title, "-1", "--format=%cI", "--fixed-strings", "--", *decision_paths],
            )
            if not newer:
                continue
            line_when = git_log1(
                repo,
                ["-L", f"{number},{number}:{rel}", "-1", "--format=%cI"],
            )
            if not line_when or newer > line_when:
                add_finding(
                    findings,
                    seen,
                    finding(KIND_STALE, rel, number, line, "done-in-decisions"),
                )


def scan_status(repo: Path, idx: Index, findings: list[dict], seen: set[tuple]) -> None:
    todo_titles: list[str] = []
    for path in idx.todo:
        text = read_text(path)
        if text is None:
            continue
        for _number, line, section in iter_todo_bullets(text):
            if section != "active":
                continue
            title = todo_title(line)
            if len(title) >= 8:
                todo_titles.append(title)
    decision_paths = decision_git_paths(repo, idx.decisions)
    decisions_when = ""
    if decision_paths:
        decisions_when = git_log1(repo, ["--format=%cI", "--", *decision_paths])
    for path in idx.status:
        text = read_text(path)
        if text is None:
            continue
        rel = relpath(repo, path)
        for number, line in enumerate(text.splitlines(), start=1):
            if DATE_BULLET_RE.match(line):
                add_finding(
                    findings,
                    seen,
                    finding(KIND_RULE, rel, number, line, "history"),
                )
            if CLOSURE_RE.search(line):
                for title in todo_titles:
                    if title in line:
                        add_finding(
                            findings,
                            seen,
                            finding(KIND_RULE, rel, number, line, "status-todo-conflict"),
                        )
                        break
        status_when = git_log1(repo, ["--format=%cI", "--", rel])
        if not status_when:
            add_finding(
                findings,
                seen,
                finding(KIND_STALE, rel, 1, rel, "履歴なし"),
            )
        elif decisions_when and status_when < decisions_when:
            add_finding(
                findings,
                seen,
                finding(KIND_STALE, rel, 1, rel, "older-than-decisions"),
            )
    if len(idx.status) > 1:
        for path in idx.status[1:]:
            rel = relpath(repo, path)
            add_finding(
                findings,
                seen,
                finding(KIND_UNNEEDED, rel, 1, rel, "second-status"),
            )


def scan_decisions(repo: Path, idx: Index, findings: list[dict], seen: set[tuple]) -> None:
    has_units = any(UNIT_NAME_RE.match(path.name) for path in idx.decisions)
    todo_status_text = ""
    for path in idx.todo + idx.status:
        text = read_text(path)
        if text:
            todo_status_text += "\n" + text
    objects: dict[str, str] = {}
    supersedes: list[tuple[Path, str, str]] = []
    for path in idx.decisions:
        rel = relpath(repo, path)
        text = read_text(path)
        if text is None:
            continue
        diff = git_diff(repo, ["--", rel])
        logp = git_log1(repo, ["-p", "--", rel])
        if patch_has_deletion(diff) or patch_has_deletion(logp):
            quote = next(
                (ln for ln in (read_text(path) or "").splitlines() if ln.strip()),
                rel,
            )
            add_finding(
                findings,
                seen,
                finding(KIND_RULE, rel, 1, quote, "rewrite"),
            )
        if has_units and (
            path.name == "decisions.md" or DATED_PROSE_RE.match(path.name)
        ):
            log_append = patch_has_addition(logp) and not patch_is_new_file(logp)
            if patch_has_addition(diff) or log_append:
                add_finding(
                    findings,
                    seen,
                    finding(KIND_RULE, rel, 1, rel, "frozen-prose-append"),
                )
        if UNIT_NAME_RE.match(path.name):
            fields = parse_fields(text)
            for forbidden in UNIT_FORBIDDEN:
                if forbidden in fields:
                    value, line_no = fields[forbidden]
                    add_finding(
                        findings,
                        seen,
                        finding(
                            KIND_RULE,
                            rel,
                            line_no,
                            f"- {forbidden}: {value}".rstrip(),
                            "nested-relation",
                        ),
                    )
            for name in UNIT_REQUIRED:
                if name not in fields or fields[name][0] == "":
                    line_no = fields[name][1] if name in fields else 1
                    quote = f"- {name}:" if name in fields else path.name
                    add_finding(
                        findings,
                        seen,
                        finding(KIND_RULE, rel, line_no, quote, "empty-field"),
                    )
            choice = fields.get("choice", ("", 1))[0]
            objects[fields.get("id", (path.stem, 1))[0]] = choice or text
            if is_live_draft(choice):
                add_finding(
                    findings,
                    seen,
                    finding(KIND_UNNEEDED, rel, fields.get("choice", ("", 1))[1], choice or rel, "draft"),
                )
        elif REL_NAME_RE.match(path.name):
            fields = parse_fields(text)
            if fields.get("type", ("", 0))[0].strip() == "supersedes":
                subject = fields.get("subject", ("", 0))[0].strip()
                obj = fields.get("object", ("", 0))[0].strip()
                if subject and obj:
                    supersedes.append((path, subject, obj))
        else:
            for number, line in enumerate(text.splitlines(), start=1):
                if line.startswith("- ") and is_live_draft(line):
                    add_finding(
                        findings,
                        seen,
                        finding(KIND_UNNEEDED, rel, number, line, "draft"),
                    )
    for path, _subject, obj in supersedes:
        claim = objects.get(obj, "")
        needles: list[str] = []
        if obj:
            needles.append(obj)
        first = claim.strip().splitlines()[0][:40] if claim.strip() else ""
        if first and first not in needles:
            needles.append(first)
        needle = next((item for item in needles if item and item in todo_status_text), "")
        if not needle:
            continue
        rel = relpath(repo, path)
        later = git_log1(repo, ["--format=%cI", "--", rel])
        quote = needle
        if not later:
            add_finding(
                findings,
                seen,
                finding(KIND_STALE, rel, 1, quote, "履歴なし"),
            )
            continue
        obj_rel = next(
            (
                relpath(repo, cand)
                for cand in idx.decisions
                if cand.stem == obj or cand.name.startswith(obj + ".")
            ),
            "",
        )
        obj_when = git_log1(repo, ["--format=%cI", "--", obj_rel]) if obj_rel else ""
        if not obj_when or later >= obj_when:
            add_finding(
                findings,
                seen,
                finding(KIND_STALE, rel, 1, quote, "superseded-still-claimed"),
            )


def scan_archive(repo: Path, idx: Index, findings: list[dict], seen: set[tuple]) -> None:
    live_lines: list[tuple[Path, str, int, str, bool]] = []
    for path in idx.todo:
        text = read_text(path)
        if text is None:
            continue
        rel = relpath(repo, path)
        for number, line in enumerate(text.splitlines(), start=1):
            live_lines.append((path, rel, number, line, False))
    for path in idx.status:
        text = read_text(path)
        if text is None:
            continue
        rel = relpath(repo, path)
        for number, line in enumerate(text.splitlines(), start=1):
            live_lines.append((path, rel, number, line, True))
    role_archives = [
        path
        for path in idx.archive_dirs
        if nonempty_dir(path)
        and parent_has_four_roles(path)
        and not any(
            path != other and is_under(path, other) for other in idx.archive_dirs
        )
    ]
    for archive in idx.archive_dirs:
        rel = relpath(repo, archive)
        diff = git_diff(repo, ["--", rel])
        logp = git_log1(repo, ["-p", "--", rel])
        if patch_has_deletion(diff) or patch_has_deletion(logp):
            add_finding(
                findings,
                seen,
                finding(KIND_RULE, rel, 1, rel, "rewrite"),
            )
        for src_path, src_rel, _number, line, status_role in live_lines:
            if not cites_archive_as_current(line, status_role=status_role):
                continue
            for ref in extract_archive_refs(line):
                candidate = resolve_archive_ref(repo, src_path, ref)
                if candidate is None:
                    continue
                if is_under(candidate, archive):
                    cand_rel = relpath(repo, candidate)
                    when = git_log1(repo, ["--format=%cI", "--", cand_rel])
                    live_when = git_log1(repo, ["--format=%cI", "--", src_rel])
                    if not when:
                        add_finding(
                            findings,
                            seen,
                            finding(KIND_STALE, cand_rel, 1, line, "履歴なし"),
                        )
                    elif not live_when or live_when >= when:
                        add_finding(
                            findings,
                            seen,
                            finding(KIND_STALE, cand_rel, 1, line, "archive-as-current"),
                        )
    if len(role_archives) > 1:
        for archive in role_archives[1:]:
            rel = relpath(repo, archive)
            add_finding(
                findings,
                seen,
                finding(KIND_UNNEEDED, rel, 1, rel, "second-archive"),
            )


def state_bullets(text: str) -> list[tuple[int, str]]:
    in_fence = False
    rows: list[tuple[int, str]] = []
    for number, line in enumerate(text.splitlines(), start=1):
        if line.strip().startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        if line.startswith("- "):
            rows.append((number, line))
    return rows


def over_cap(text: str) -> int | None:
    lines = text.splitlines()
    if len(lines) > CAP_DEFAULT:
        return CAP_DEFAULT + 1
    return None


def scan_state_layer(
    repo: Path,
    files: list[Path],
    findings: list[dict],
    seen: set[tuple],
    *,
    will_unneeded: bool,
    fact_unneeded: bool,
    scope: str,
    scope_added: str,
    decision_files: list[Path],
) -> None:
    combined = ""
    first_rel = ""
    for path in files:
        text = read_text(path)
        if text is None:
            continue
        rel = relpath(repo, path)
        if not first_rel:
            first_rel = rel
        combined += "\n" + text
        cap_line = over_cap(text)
        if cap_line is not None:
            quote = text.splitlines()[cap_line - 1] if len(text.splitlines()) >= cap_line else rel
            add_finding(
                findings,
                seen,
                finding(KIND_RULE, rel, cap_line, quote, "over-cap"),
            )
        for number, line in state_bullets(text):
            body = strip_bullet(line).lstrip()
            if DATE_START_RE.match(body):
                add_finding(
                    findings,
                    seen,
                    finding(KIND_RULE, rel, number, line, "dated-entry"),
                )
                continue
            if not PROVENANCE_RE.search(line):
                add_finding(
                    findings,
                    seen,
                    finding(KIND_RULE, rel, number, line, "pointerless"),
                )
            if will_unneeded and WILL_LINE_RE.search(line):
                add_finding(
                    findings,
                    seen,
                    finding(KIND_UNNEEDED, rel, number, line, "will-in-knowledge"),
                )
            if fact_unneeded and (
                JP_FACT_RE.search(line)
                or (
                    FACT_LINE_RE.search(line) and not WILL_LINE_RE.search(line)
                )
            ):
                add_finding(
                    findings,
                    seen,
                    finding(KIND_UNNEEDED, rel, number, line, "fact-in-rulings"),
                )
    if not first_rel:
        return
    if will_unneeded:
        added_tokens = set(LONG_TOKEN_RE.findall(scope_added))
        have = set(LONG_TOKEN_RE.findall(combined))
        missing = sorted(added_tokens - have)
        if missing:
            add_finding(
                findings,
                seen,
                finding(KIND_STALE, first_rel, 1, missing[0], "missing-pointer"),
            )
        elif UNIT_ID_RE.findall(scope) and not any(
            uid in combined for uid in UNIT_ID_RE.findall(scope)
        ):
            add_finding(
                findings,
                seen,
                finding(KIND_STALE, first_rel, 1, UNIT_ID_RE.findall(scope)[0], "missing-pointer"),
            )
    if fact_unneeded:
        for path in decision_files:
            text = read_text(path)
            if text is None:
                continue
            rel_d = relpath(repo, path)
            for match in WILL_SCOPE_RE.finditer(text):
                span = match.group(0).strip()
                if not span or span.lower() in combined.lower():
                    continue
                when = git_log1(repo, ["--format=%cI", "--", rel_d])
                class_ = "履歴なし" if not when else "will-only-in-decisions"
                add_finding(
                    findings,
                    seen,
                    finding(KIND_STALE, first_rel, 1, span, class_),
                )
                return


def decisions_scope(repo: Path, idx: Index) -> tuple[str, str]:
    paths = decision_git_paths(repo, idx.decisions)
    if not paths:
        return "", ""
    logp = git_log1(repo, ["-p", "--", *paths])
    diff = git_diff(repo, ["HEAD", "--", *paths])
    scope = logp + "\n" + diff
    return scope, "\n".join(added_lines(scope))


def scan(repo: Path) -> dict:
    idx = discover(repo)
    know_on, rulings_on = adoption(repo)
    if not idx.knowledge:
        know_on = False
    if not idx.rulings:
        rulings_on = False
    scope, scope_added = decisions_scope(repo, idx)
    roles: dict[str, dict] = {}
    for role in ROLES:
        findings: list[dict] = []
        seen: set[tuple] = set()
        if role == "TODO":
            scan_todo(repo, idx, findings, seen)
            roles[role] = {"status": "ran", "findings": findings}
        elif role == "STATUS":
            scan_status(repo, idx, findings, seen)
            roles[role] = {"status": "ran", "findings": findings}
        elif role == "decisions":
            scan_decisions(repo, idx, findings, seen)
            roles[role] = {"status": "ran", "findings": findings}
        elif role == "archive":
            scan_archive(repo, idx, findings, seen)
            roles[role] = {"status": "ran", "findings": findings}
        elif role == "knowledge":
            if not know_on:
                roles[role] = {"status": "unadopted", "findings": []}
            else:
                scan_state_layer(
                    repo,
                    idx.knowledge,
                    findings,
                    seen,
                    will_unneeded=True,
                    fact_unneeded=False,
                    scope=scope,
                    scope_added=scope_added,
                    decision_files=idx.decisions,
                )
                roles[role] = {"status": "ran", "findings": findings}
        elif role == "rulings":
            if not rulings_on:
                roles[role] = {"status": "unadopted", "findings": []}
            else:
                scan_state_layer(
                    repo,
                    idx.rulings,
                    findings,
                    seen,
                    will_unneeded=False,
                    fact_unneeded=True,
                    scope=scope,
                    scope_added=scope_added,
                    decision_files=idx.decisions,
                )
                roles[role] = {"status": "ran", "findings": findings}
    return {"repo": str(repo.resolve()), "roles": roles}


def inability(repo: Path) -> str | None:
    if not repo.exists() or not repo.is_dir():
        return f"not a directory: {repo}"
    git = repo / ".git"
    if not git.exists() and not git.is_file() and not git.is_dir():
        return f"no .git: {repo}"
    return None


def emit(payload: dict) -> None:
    sys.stdout.write(json.dumps(payload, ensure_ascii=False) + "\n")


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _git(repo: Path, args: list[str], date: str | None = None) -> None:
    env = os.environ.copy()
    env.update(GIT_TEST_ENV)
    env["GIT_DIR"] = str((repo / ".git").resolve())
    env["GIT_WORK_TREE"] = str(repo.resolve())
    if date:
        env["GIT_AUTHOR_DATE"] = date
        env["GIT_COMMITTER_DATE"] = date
    proc = subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        env=env,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"git {args} failed: {proc.stderr or proc.stdout}")


def _init_git(repo: Path) -> None:
    repo.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env.update(GIT_TEST_ENV)
    proc = subprocess.run(
        ["git", "-c", "init.templatedir=", "-C", str(repo), "init"],
        capture_output=True,
        text=True,
        env=env,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"git init failed: {proc.stderr}")
    _git(repo, ["config", "user.name", "t"])
    _git(repo, ["config", "user.email", "t@example.com"])
    _git(repo, ["config", "commit.gpgsign", "false"])
    _git(repo, ["config", "core.hooksPath", os.devnull])


def _commit(repo: Path, message: str, date: str) -> None:
    _git(repo, ["add", "-A"])
    _git(repo, ["commit", "-m", message], date=date)


def _capture(argv: list[str]) -> tuple[int, str, str]:
    stdout = StringIO()
    stderr = StringIO()
    with redirect_stdout(stdout), redirect_stderr(stderr):
        rc = main(argv)
    return rc, stdout.getvalue(), stderr.getvalue()


def _kinds(payload: dict, role: str) -> set[str]:
    return {item["kind"] for item in payload["roles"][role]["findings"]}


def _self_test() -> int:
    failures = 0

    def fail(note: str) -> None:
        nonlocal failures
        failures += 1
        print(f"FAIL {note}", file=sys.stderr)

    rc, out, err = _capture([])
    if rc != 2 or out:
        fail(f"usage rc={rc} out={out!r} err={err!r}")

    with tempfile.TemporaryDirectory() as td:
        root = Path(td)

        # (4) no .git → exit 1
        no_git = root / "no-git"
        no_git.mkdir()
        rc, out, err = _capture([str(no_git)])
        if rc != 1 or out or err.count("\n") != 1 or not err.endswith("\n"):
            fail(f"no-git rc={rc} out={out!r} err={err!r}")

        # (2) no AGENTS/CLAUDE → unadopted, exit 0
        bare = root / "bare"
        _init_git(bare)
        _write(bare / "README.md", "x\n")
        _commit(bare, "init", "2026-01-01T00:00:00+00:00")
        rc, out, err = _capture([str(bare)])
        if rc != 0 or err:
            fail(f"bare rc={rc} err={err!r}")
        else:
            payload = json.loads(out)
            if payload["roles"]["knowledge"]["status"] != "unadopted":
                fail(f"bare knowledge {payload['roles']['knowledge']}")
            if payload["roles"]["rulings"]["status"] != "unadopted":
                fail(f"bare rulings {payload['roles']['rulings']}")

        # (1) symlink out → TODO findings 0
        outside = root / "outside"
        _write(
            outside / "TODO.md",
            "# Active\n\n- Until the other session's exsource lane is not live\n",
        )
        linked = root / "linked"
        _init_git(linked)
        os.symlink(outside, linked / "out")
        _write(linked / "README.md", "x\n")
        _commit(linked, "init", "2026-01-01T00:00:00+00:00")
        rc, out, err = _capture([str(linked)])
        if rc != 0:
            fail(f"symlink-out rc={rc} err={err!r}")
        else:
            payload = json.loads(out)
            if payload["roles"]["TODO"]["findings"]:
                fail(f"symlink-out TODO {payload['roles']['TODO']['findings']}")

        # (3) 済 Active is 陳腐化
        done = root / "done"
        _init_git(done)
        _write(done / "TODO.md", "# Active\n\n- 済 leftover item moved out\n")
        _commit(done, "todo", "2026-01-01T00:00:00+00:00")
        rc, out, err = _capture([str(done)])
        if rc != 0:
            fail(f"済 rc={rc} err={err!r}")
        else:
            payload = json.loads(out)
            hits = [
                item
                for item in payload["roles"]["TODO"]["findings"]
                if item["kind"] == KIND_STALE
            ]
            if not hits:
                fail(f"済 missing stale {payload['roles']['TODO']}")

        # (5) STATUS %cI older than decisions
        stale_st = root / "stale-status"
        _init_git(stale_st)
        _write(stale_st / "STATUS.md", "# STATUS\nnow\n")
        _commit(stale_st, "status", "2026-01-01T00:00:00+00:00")
        _write(stale_st / "decisions.md", "# decisions\nlater\n")
        _commit(stale_st, "decisions", "2026-06-01T00:00:00+00:00")
        rc, out, err = _capture([str(stale_st)])
        if rc != 0:
            fail(f"status-older rc={rc} err={err!r}")
        else:
            payload = json.loads(out)
            hits = [
                item
                for item in payload["roles"]["STATUS"]["findings"]
                if item["kind"] == KIND_STALE
            ]
            if not hits:
                fail(f"status-older missing stale {payload['roles']['STATUS']}")
            classes = {item["class"] for item in hits}
            if "older-than-decisions" not in classes:
                fail(f"status-older class {hits}")
            if "履歴なし" in classes:
                fail(f"status-older unexpected 履歴なし {hits}")
            git_when_s = git_log1(stale_st, ["--format=%cI", "--", "STATUS.md"])
            git_when_d = git_log1(stale_st, ["--format=%cI", "--", "decisions.md"])
            if not git_when_s or not git_when_d or git_when_s >= git_when_d:
                fail(f"status-older fixture dates {git_when_s} {git_when_d}")

        no_hist = root / "status-no-hist"
        _init_git(no_hist)
        _write(no_hist / "decisions.md", "# decisions\nlater\n")
        _commit(no_hist, "decisions", "2026-06-01T00:00:00+00:00")
        _write(no_hist / "STATUS.md", "# STATUS\nnow\n")
        rc, out, err = _capture([str(no_hist)])
        if rc != 0:
            fail(f"status-no-hist rc={rc} err={err!r}")
        else:
            payload = json.loads(out)
            hits = [
                item
                for item in payload["roles"]["STATUS"]["findings"]
                if item["kind"] == KIND_STALE
            ]
            classes = {item["class"] for item in hits}
            if "履歴なし" not in classes:
                fail(f"status-no-hist class {hits}")
            if "older-than-decisions" in classes:
                fail(f"status-no-hist unexpected older-than-decisions {hits}")

        # (6) all 6 roles × 3 kinds, knowledge/rulings adopted
        fx = root / "fx18"
        _init_git(fx)
        _write(
            fx / "hooks.json",
            '{"SessionStart":"load knowledge.md and owner-rulings.md"}\n',
        )
        _write(
            fx / "docs/TODO.md",
            "\n".join(
                [
                    "# Active",
                    "",
                    f"- {EXAMPLE_OTHER}",
                    "- 済 leftover item that should have been moved",
                    "- P1: same title duplicate",
                    "- P2: same title duplicate",
                    "- implement use the purple widget protocol",
                    "- See docs/archive/note.md as current state",
                    "- measure ensure_temporary (the one probe coincided with another session's send)",
                    "- 〔裁定済 2026-01-01〕old path 復元しない",
                    "",
                    "> won't-do index of rejected items stays here",
                    "",
                    "# Deferred",
                    "",
                ]
            )
            + "\n",
        )
        _write(
            fx / "docs/STATUS.md",
            "# STATUS\n"
            "- 2026-01-01 leftover item is closed d-ah-20260101-001\n"
            "- 2026-02-01 history continues\n"
            "- place: docs/archive/ledger.md\n",
        )
        _write(fx / "docs/decisions.md", "# decisions\n- keep the purple widget protocol\n")
        _write(fx / "docs/archive/note.md", "frozen note\n")
        _write(fx / "docs/archive/ledger.md", "frozen ledger\n")
        _write(fx / ".gitignore", "/.worktrees/\n/aaa-ignored/\n")
        _write(fx / "extra/STATUS.md", "# STATUS\nsecond\n")
        _write(fx / "other/TODO.md", "# Active\n- other queue\n")
        _write(fx / "other/STATUS.md", "# STATUS\nother now\n")
        _write(fx / "other/decisions.md", "# decisions\nother\n")
        _write(fx / "other/archive/x.md", "x\n")
        _commit(fx, "t1", "2026-01-01T00:00:00+00:00")
        _write(
            fx / "docs/decisions/README.md",
            "Old prose is frozen. New decisions go to units/.\n",
        )
        _write(
            fx / "docs/decisions/units/d-ah-20260101-001.md",
            "\n".join(
                [
                    "# d-ah-20260101-001",
                    "- id: d-ah-20260101-001",
                    "- question: purple protocol?",
                    "- choice: use the purple widget protocol",
                    "- rejected: none",
                    "- unknown-then: UNKNOWN",
                    "- retrigger: UNKNOWN",
                    "- provenance: date=2026-01-01; actor=t; model=t; basis=t; kind=code",
                    "- type: supersedes",
                    "",
                ]
            ),
        )
        _write(
            fx / "docs/decisions/units/d-ah-20260201-002.md",
            "\n".join(
                [
                    "# d-ah-20260201-002",
                    "- id: d-ah-20260201-002",
                    "- question: empty choice unit",
                    "- choice:",
                    "- rejected: UNKNOWN",
                    "- unknown-then: UNKNOWN",
                    "- retrigger: UNKNOWN",
                    "- provenance: date=2026-02-01; actor=t; model=t; basis=t; kind=code",
                    "",
                ]
            ),
        )
        _write(
            fx / "docs/decisions/units/d-ah-20260301-003.md",
            "\n".join(
                [
                    "# d-ah-20260301-003",
                    "- id: d-ah-20260301-003",
                    "- question: replace purple?",
                    "- choice: do not use the purple widget protocol. DURABLE_FACT_COEFFICIENT_SEVEN is a measured constant. owner ruled never ship unsigned builds",
                    "- rejected: keep purple",
                    "- unknown-then: UNKNOWN",
                    "- retrigger: UNKNOWN",
                    "- provenance: date=2026-03-01; actor=t; model=t; basis=t; kind=code",
                    "",
                ]
            ),
        )
        _write(
            fx / "docs/decisions/units/d-ah-20260401-004.md",
            "\n".join(
                [
                    "# d-ah-20260401-004",
                    "- id: d-ah-20260401-004",
                    "- question: should we paint it",
                    "- choice: (draft) still open",
                    "- rejected: UNKNOWN",
                    "- unknown-then: UNKNOWN",
                    "- retrigger: UNKNOWN",
                    "- provenance: date=2026-04-01; actor=t; model=t; basis=t; kind=code",
                    "",
                ]
            ),
        )
        _write(
            fx / "docs/decisions/relations/r-ah-20260301-001.md",
            "\n".join(
                [
                    "# r-ah-20260301-001",
                    "- id: r-ah-20260301-001",
                    "- subject: d-ah-20260301-003",
                    "- type: supersedes",
                    "- object: d-ah-20260101-001",
                    "- provenance: date=2026-03-01; actor=t; model=t; basis=t; kind=code",
                    "",
                ]
            ),
        )
        _write(
            fx / "knowledge.md",
            "\n".join(
                [
                    "# knowledge",
                    "- pointerless fact with no provenance at all",
                    "- 2026-03-03 dated diary entry that should have been merged (decisions 2026-03-03)",
                    "- Owner forbids using the red button. owner 裁定 (d-ah-20260101-001)",
                    "",
                ]
            ),
        )
        _write(
            fx / "owner-rulings.md",
            "\n".join(
                [
                    "# rulings",
                    "- pointerless will with no provenance at all",
                    "- The widget coefficient is 7 measured on bench. 評価の正本 一致率",
                    "",
                ]
            ),
        )
        _commit(fx, "t2", "2026-06-01T00:00:00+00:00")
        _write(fx / "docs/decisions.md", "# decisions\n- KEEP the purple widget protocol\n- extra frozen append\n")
        _write(fx / "docs/archive/note.md", "this frozen file was replaced wholesale\n")
        _write(
            fx / "docs/archive/skill-retirement-2026-07/grill/TODO.md",
            "# Active\n- frozen retirement dump\n",
        )
        _write(
            fx / "docs/archive/skill-retirement-2026-07/grill/STATUS.md",
            "# STATUS\nfrozen\n",
        )
        _write(
            fx / "docs/archive/skill-retirement-2026-07/grill/decisions.md",
            "# decisions\nfrozen\n",
        )
        _write(
            fx / "docs/archive/skill-retirement-2026-07/grill/archive/note.md",
            "nested archive inside archive\n",
        )
        _write(fx / ".worktrees/task-agent/.git", "gitdir: /tmp/fake-worktree\n")
        _write(fx / ".worktrees/task-agent/docs/STATUS.md", "# STATUS\nworktree copy\n")
        _write(fx / ".worktrees/task-agent/docs/TODO.md", "# Active\n- wt\n")
        _write(fx / ".worktrees/task-agent/docs/decisions.md", "# d\n")
        _write(fx / ".worktrees/task-agent/docs/archive/x.md", "x\n")
        _write(fx / "aaa-ignored/STATUS.md", "# STATUS\nignored copy\n")
        _write(fx / "aaa-wt/.git", "gitdir: /tmp/fake-gitfile\n")
        _write(fx / "aaa-wt/STATUS.md", "# STATUS\nnested gitfile worktree\n")
        names_before = {p.name for p in fx.iterdir()}
        rc, out, err = _capture([str(fx)])
        names_after = {p.name for p in fx.iterdir()}
        if names_before != names_after:
            fail(f"wrote target tree {names_after - names_before}")
        if rc != 0:
            fail(f"fx18 rc={rc} err={err!r} out={out[:400]!r}")
        else:
            payload = json.loads(out)
            if not out.endswith("\n") or out[:-1] != json.dumps(payload, ensure_ascii=False):
                # compact vs default spacing: require single object + newline
                try:
                    json.loads(out)
                    if out.count("\n") != 1 or not out.endswith("\n"):
                        fail("fx18 stdout not one json object with one trailing newline")
                except json.JSONDecodeError:
                    fail("fx18 stdout is not json")
            if payload["roles"]["knowledge"]["status"] != "ran":
                fail(f"fx18 knowledge status {payload['roles']['knowledge']['status']}")
            if payload["roles"]["rulings"]["status"] != "ran":
                fail(f"fx18 rulings status {payload['roles']['rulings']['status']}")
            for role in ROLES:
                missing = set(KINDS) - _kinds(payload, role)
                if missing:
                    fail(f"fx18 {role} missing {sorted(missing)} got {payload['roles'][role]}")
            for role in ROLES:
                for item in payload["roles"][role]["findings"]:
                    for key in ("kind", "path", "line", "quote", "class"):
                        if key not in item:
                            fail(f"fx18 {role} finding missing {key}")
                    if item["kind"] not in KINDS:
                        fail(f"fx18 bad kind {item['kind']}")
                    if item["path"].startswith("/") or ".." in item["path"].split("/"):
                        fail(f"fx18 path escaped {item['path']}")
            other_hits = [
                item
                for item in payload["roles"]["TODO"]["findings"]
                if EXAMPLE_OTHER in item["quote"]
            ]
            if not any(
                item["kind"] == KIND_RULE and item["class"] == "other-session"
                for item in other_hits
            ):
                fail(f"fx18 EXAMPLE_OTHER class {other_hits}")
            send_hits = [
                item
                for item in payload["roles"]["TODO"]["findings"]
                if "another session's send" in item["quote"] and item["class"] == "other-session"
            ]
            if send_hits:
                fail(f"fx18 another-session FP {send_hits}")
            second_status = {
                item["path"]
                for item in payload["roles"]["STATUS"]["findings"]
                if item["class"] == "second-status"
            }
            if "docs/STATUS.md" in second_status:
                fail(f"fx18 canonical STATUS flagged latter {second_status}")
            for banned in (
                ".worktrees/task-agent/docs/STATUS.md",
                "aaa-ignored/STATUS.md",
                "aaa-wt/STATUS.md",
            ):
                if banned in second_status or any(
                    item["path"] == banned
                    for role in ROLES
                    for item in payload["roles"][role]["findings"]
                ):
                    fail(f"fx18 scanned skipped STATUS {banned}")
            if "extra/STATUS.md" not in second_status and "other/STATUS.md" not in second_status:
                fail(f"fx18 missing latter STATUS {second_status}")
            second_archive = {
                item["path"]
                for item in payload["roles"]["archive"]["findings"]
                if item["class"] == "second-archive"
            }
            nested_arch = "docs/archive/skill-retirement-2026-07/grill/archive"
            if nested_arch in second_archive:
                fail(f"fx18 nested archive flagged latter {second_archive}")
            if "other/archive" not in second_archive:
                fail(f"fx18 missing sibling second-archive {second_archive}")
            leftover = [
                item
                for item in payload["roles"]["TODO"]["findings"]
                if item["class"] == "leftover-wont-do"
            ]
            if not any("裁定済" in item["quote"] and "復元しない" in item["quote"] for item in leftover):
                fail(f"fx18 leftover 裁定済 {leftover}")
            if not any(item["quote"].lstrip().startswith(">") and "won't-do" in item["quote"].lower() for item in leftover):
                fail(f"fx18 leftover blockquote {leftover}")
            hist = [
                item
                for item in payload["roles"]["STATUS"]["findings"]
                if item["class"] == "history" and "history continues" not in item["quote"]
            ]
            if not hist:
                fail(f"fx18 date bullet without changelog tokens {payload['roles']['STATUS']}")
            superseded = [
                item
                for item in payload["roles"]["decisions"]["findings"]
                if item["class"] == "superseded-still-claimed"
            ]
            if not any("d-ah-20260101-001" in item["quote"] or "purple widget protocol" in item["quote"] for item in superseded):
                fail(f"fx18 superseded id {superseded}")
            arch_cur = [
                item
                for item in payload["roles"]["archive"]["findings"]
                if item["class"] == "archive-as-current"
            ]
            if not any("place:" in item["quote"] and "archive/ledger.md" in item["quote"] for item in arch_cur):
                fail(f"fx18 archive place-as-current {arch_cur}")
            know_will = [
                item
                for item in payload["roles"]["knowledge"]["findings"]
                if item["class"] == "will-in-knowledge" and "owner 裁定" in item["quote"]
            ]
            if not know_will:
                fail(f"fx18 owner 裁定 knowledge {payload['roles']['knowledge']}")
            rule_fact = [
                item
                for item in payload["roles"]["rulings"]["findings"]
                if item["class"] == "fact-in-rulings"
                and "評価の正本" in item["quote"]
                and "一致率" in item["quote"]
            ]
            if not rule_fact:
                fail(f"fx18 評価の正本 rulings {payload['roles']['rulings']}")

        retired = root / "retired-know"
        _init_git(retired)
        _write(
            retired / "hooks.json",
            '{"note":"knowledge.md and rulings.md were retired"}\n',
        )
        _write(retired / "README.md", "x\n")
        _commit(retired, "init", "2026-01-01T00:00:00+00:00")
        rc, out, err = _capture([str(retired)])
        if rc != 0:
            fail(f"retired-know rc={rc} err={err!r}")
        else:
            payload = json.loads(out)
            if payload["roles"]["knowledge"]["status"] != "unadopted":
                fail(f"retired-know knowledge {payload['roles']['knowledge']}")
            if payload["roles"]["rulings"]["status"] != "unadopted":
                fail(f"retired-know rulings {payload['roles']['rulings']}")

    if failures:
        print(f"{failures} failed", file=sys.stderr)
        return 1
    print("ok")
    return 0


def main(argv: list[str]) -> int:
    if argv == ["--self-test"]:
        return _self_test()
    if len(argv) != 1 or argv[0].startswith("-"):
        print(USAGE, file=sys.stderr)
        return 2
    raw = Path(argv[0]).expanduser()
    try:
        repo = raw.resolve()
    except OSError as exc:
        print(f"cannot resolve: {exc}", file=sys.stderr)
        return 1
    reason = inability(raw if raw.exists() else repo)
    if reason is None and not repo.is_dir():
        reason = f"not a directory: {argv[0]}"
    if reason is None:
        git = repo / ".git"
        if not git.exists():
            reason = f"no .git: {argv[0]}"
    if reason is not None:
        print(reason, file=sys.stderr)
        return 1
    try:
        payload = scan(repo)
    except Exception as exc:  # inability: do not fold into UNKNOWN
        print(f"cannot run: {exc}", file=sys.stderr)
        return 1
    emit(payload)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
