#!/usr/bin/env python3
"""Structural gate for the rika-chan passes: the checks that need no judgment.

This script is the authority on every rule it implements. A reference doc that
states such a rule in prose states it twice, and the copy drifts; the doc keeps
only what this gate cannot check. Rules whose verdict depends on reading a line
in context (use-versus-mention, is this WHY load-bearing) are not here and stay
in the docs by design.

Every rule below decides on a structural fact, so a hit is a violation rather
than a candidate and there is nothing for a suppression marker to do. A check
that cannot reach a reading reports unobserved instead of clean, matching the
run's own vocabulary.

usage:
  shape_gate.py <path>                  auto-detect skill or repo
  shape_gate.py skill <skill-dir>
  shape_gate.py repo <repo-root>
  shape_gate.py --self-test
  add --json for machine-readable output

exit: 0 clean, 1 violations, 2 usage error
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

DESCRIPTION_CAP = 1024
BODY_CAP = 30 * 1024
TOC_REQUIRED_OVER = 100
TOC_WINDOW = 15
SKIP_DIRS = frozenset({".git", "__pycache__", "node_modules", ".venv", "venv"})
TOC_RE = re.compile(r"^(節[:：]|##\s*(Contents|目次|TOC)\b)")
LINK_RE = re.compile(r"\[[^\]\n]+\]\(([^)\s]+)\)")
CODE_SPAN_RE = re.compile(r"`[^`]*`")
IMPORT_RE = re.compile(r"(?<![\w`])@([./][^\s`)\]]+)")


class Finding:
    __slots__ = ("rule", "where", "message", "kind")

    def __init__(self, rule: str, where: str, message: str, kind: str = "violation"):
        self.rule = rule
        self.where = where
        self.message = message
        self.kind = kind

    def as_dict(self) -> dict:
        return {"rule": self.rule, "where": self.where,
                "message": self.message, "kind": self.kind}


def violation(rule: str, where: str, message: str) -> Finding:
    return Finding(rule, where, message, "violation")


def unobserved(rule: str, where: str, message: str) -> Finding:
    return Finding(rule, where, message, "unobserved")


# --- frontmatter -----------------------------------------------------------

def split_frontmatter(text: str) -> tuple[dict | None, str]:
    """Return (keys, body). keys is None when there is no frontmatter block.

    Values are unfolded: a block scalar's continuation lines join with a space,
    which is what the platform's description cap measures.
    """
    if not text.startswith("---\n"):
        return None, text
    end = text.find("\n---", 3)
    if end == -1:
        return None, text
    block = text[4:end]
    body = text[end + 4:].lstrip("\n")
    keys: dict[str, str] = {}
    current: str | None = None
    for line in block.split("\n"):
        m = re.match(r"^([A-Za-z_][A-Za-z0-9_-]*):(.*)$", line)
        if m:
            current = m.group(1) or ""
            value = m.group(2).strip()
            if value in (">", ">-", "|", "|-", ">+", "|+"):
                value = ""
            keys[current] = value
        elif current is not None and line.strip():
            keys[current] = (keys[current] + " " + line.strip()).strip()
    return keys, body


# --- skill rules -----------------------------------------------------------

def check_skill(skill_dir: Path) -> list[Finding]:
    out: list[Finding] = []
    skill_md = skill_dir / "SKILL.md"
    if not skill_md.is_file():
        return [unobserved("S0", str(skill_dir), "no SKILL.md, not a skill directory")]

    raw = skill_md.read_text(encoding="utf-8", errors="replace")
    keys, body = split_frontmatter(raw)

    if keys is None:
        out.append(violation("S1", f"{skill_md}:1", "no frontmatter block"))
    else:
        extra = sorted(set(keys) - {"name", "description"})
        missing = sorted({"name", "description"} - set(keys))
        if extra:
            out.append(violation("S1", f"{skill_md}:1",
                                 f"frontmatter carries {', '.join(extra)}; "
                                 "exactly name + description"))
        if missing:
            out.append(violation("S1", f"{skill_md}:1",
                                 f"frontmatter missing {', '.join(missing)}"))
        name = keys.get("name", "")
        if name and name != skill_dir.name:
            out.append(violation("S2", f"{skill_md}:1",
                                 f"name {name!r} is not the directory name "
                                 f"{skill_dir.name!r}"))
        if name and not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", name):
            out.append(violation("S2", f"{skill_md}:1",
                                 f"name {name!r} is not kebab-case"))
        desc = keys.get("description", "")
        if len(desc) > DESCRIPTION_CAP:
            out.append(violation("S3", f"{skill_md}:1",
                                 f"description {len(desc)} chars, cap {DESCRIPTION_CAP}"))

    body_bytes = len(body.encode("utf-8"))
    if body_bytes > BODY_CAP:
        out.append(violation("S4", str(skill_md),
                             f"body {body_bytes} B over the {BODY_CAP} B marker; "
                             "the overflow is reference material"))

    ref = skill_dir / "reference"
    if ref.is_dir():
        for path in sorted(ref.rglob("*")):
            if any(part in SKIP_DIRS for part in path.parts):
                continue
            if path.is_file() and path.parent != ref:
                out.append(violation("S5", str(path),
                                     "reference/ is one level deep from SKILL.md"))
        for path in sorted(ref.glob("*.md")):
            lines = path.read_text(encoding="utf-8", errors="replace").split("\n")
            if len(lines) > TOC_REQUIRED_OVER:
                head = lines[:TOC_WINDOW]
                if not any(TOC_RE.match(line) for line in head):
                    out.append(violation("S7", str(path),
                                         f"{len(lines)} lines and no table of "
                                         "contents in the first "
                                         f"{TOC_WINDOW}"))

    out.extend(_empty_dirs("S6", skill_dir))
    out.extend(check_links(skill_dir))
    return out


def _empty_dirs(rule: str, root: Path) -> list[Finding]:
    out: list[Finding] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        if Path(dirpath) == root:
            continue
        if not filenames and not dirnames:
            out.append(violation(rule, dirpath, "empty directory, no scaffolding"))
    return out


# --- link resolution (shared) ---------------------------------------------

OWNED_NAMES = frozenset({"AGENTS.md", "CLAUDE.md", "README.md", "SKILL.md",
                         "STATUS.md", "TODO.md"})


def _owned_markdown(root: Path) -> list[Path]:
    """The markdown this path owns, which is what a link finding can indict.

    Tracked files only: an untracked or vendored copy under the tree (a
    virtualenv, a worktree checkout, a third-party package) is evidence about
    its own author. Within those, the entry file, the four-role ledgers, and
    instruction docs. `archive/` is frozen-old by design and out of scope, and
    a document captured from elsewhere and parked under a plan directory is
    material this repo holds rather than text it wrote.
    """
    listed = _git(root, "ls-files", "-z", "--", "*.md")
    if listed is not None:
        candidates = [root / n for n in listed.split("\0") if n]
    else:
        candidates = list(root.rglob("*.md"))

    owned = []
    for p in candidates:
        if not p.is_file():
            continue
        parts = p.parts
        if any(part in SKIP_DIRS for part in parts):
            continue
        if "archive" in parts:
            continue
        if "research" in parts or "probes" in parts:
            continue
        if p.name in OWNED_NAMES or "reference" in parts or "decisions" in parts:
            owned.append(p)
    return sorted(owned)


def check_links(root: Path) -> list[Finding]:
    """Every relative markdown link and @import target resolves to a real file."""
    out: list[Finding] = []
    for path in _owned_markdown(root):
        try:
            lines = path.read_text(encoding="utf-8", errors="replace").split("\n")
        except OSError:
            out.append(unobserved("C1", str(path), "unreadable"))
            continue
        in_fence = False
        for n, line in enumerate(lines, 1):
            if line.lstrip().startswith("```"):
                in_fence = not in_fence
                continue
            if in_fence:
                continue
            line = CODE_SPAN_RE.sub(" ", line)
            targets = [m.group(1) for m in LINK_RE.finditer(line)]
            targets += [m.group(1) for m in IMPORT_RE.finditer(line)]
            for target in targets:
                if _is_external(target):
                    continue
                if not _names_a_file(target):
                    continue
                clean = target.split("#", 1)[0].strip()
                resolved = (path.parent / clean).expanduser()
                if not resolved.exists():
                    out.append(violation("C1", f"{path}:{n}",
                                         f"link target does not resolve: {clean}"))
    return out


DOC_EXT = (".md", ".markdown", ".txt", ".json", ".toml", ".yaml", ".yml",
           ".py", ".sh", ".js", ".ts", ".html", ".csv", ".png", ".svg", ".pdf")


def _is_external(target: str) -> bool:
    lowered = target.lower()
    return (lowered.startswith(("http://", "https://", "mailto:", "#", "<"))
            or "://" in lowered)


def _names_a_file(target: str) -> bool:
    """Whether this target claims to be a path at all.

    Japanese prose puts a bracketed phrase next to a parenthesised gloss
    (`[gap21](実224)`), which has the shape of a link and names no file. The
    rule is that a relative link to a file resolves, so a target that never
    claimed to be a file is outside it rather than a hit inside it.
    """
    clean = target.split("#", 1)[0].strip()
    if not clean:
        return False
    return "/" in clean or clean.lower().endswith(DOC_EXT)


# --- repo rules ------------------------------------------------------------

def _git(repo: Path, *args: str) -> str | None:
    try:
        proc = subprocess.run(("git", "-C", str(repo)) + args,
                              capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0:
        return None
    return proc.stdout.strip()


def check_repo(repo: Path, since: str | None = None) -> list[Finding]:
    """Link resolution and secret discipline.

    The six governance roles (TODO / STATUS / decisions / archive / knowledge /
    rulings) belong to check_six_roles.py and the entry pair to
    check_entry_pair.py; both are run by their own passes. Restating one of
    their rules here would put the same rule in two places, which is the drift
    this pass exists to catch.
    """
    del since
    out: list[Finding] = []
    out.extend(_check_secrets(repo))
    out.extend(check_links(repo))
    return out


def _check_secrets(repo: Path) -> list[Finding]:
    out: list[Finding] = []
    gitignore = repo / ".gitignore"
    env = repo / ".env"
    example = repo / ".env.example"
    # git is the authority on whether a path is ignored. A hand-written pattern
    # list re-implements gitignore matching and misses the forms it did not
    # think of (`**/.env` among them), which reads as a secret-discipline gap
    # that is not there.
    is_repo = _git(repo, "rev-parse", "--git-dir") is not None
    if not is_repo:
        if env.is_file():
            out.append(unobserved("C4", str(env),
                                  "not a git repository, so whether .env is "
                                  "ignored could not be read"))
    else:
        ignored = _git(repo, "check-ignore", "-q", "--", ".env") is not None
        if _git(repo, "ls-files", "--error-unmatch", ".env"):
            out.append(violation("C4", str(env), ".env is tracked in git"))
        if env.is_file() and not ignored:
            out.append(violation("C4", str(gitignore),
                                 ".env exists and git does not ignore it"))
    if env.is_file() and not example.is_file():
        out.append(violation("C4", str(repo),
                             ".env exists with no .env.example template"))
    return out


# --- driver ----------------------------------------------------------------

def run(target: Path, mode: str, since: str | None) -> list[Finding]:
    if mode == "skill":
        return check_skill(target)
    if mode == "repo":
        return check_repo(target, since)
    if (target / "SKILL.md").is_file():
        return check_skill(target)
    return check_repo(target, since)


def report(findings: list[Finding], as_json: bool) -> int:
    violations = [f for f in findings if f.kind == "violation"]
    unseen = [f for f in findings if f.kind == "unobserved"]
    if as_json:
        print(json.dumps({"violations": [f.as_dict() for f in violations],
                          "unobserved": [f.as_dict() for f in unseen]},
                         ensure_ascii=False, indent=2))
        return 1 if violations else 0
    if not violations:
        print(f"shape_gate: clean ── 未観測 {len(unseen)}")
    else:
        print(f"shape_gate: {len(violations)} violations ── 未観測 {len(unseen)}")
        for f in violations:
            print(f"  [{f.rule}] {f.where}")
            print(f"        {f.message}")
    for f in unseen:
        print(f"  [未観測 {f.rule}] {f.where}: {f.message}")
    return 1 if violations else 0


def _self_test() -> int:
    failures = 0

    def expect(got: list[Finding], rule: str, present: bool, note: str) -> None:
        nonlocal failures
        hit = any(f.rule == rule and f.kind == "violation" for f in got)
        if hit != present:
            failures += 1
            rules = sorted({f.rule for f in got if f.kind == "violation"})
            print(f"FAIL {note}: {rule} present={hit} want={present} "
                  f"(saw {rules})", file=sys.stderr)

    keys, body = split_frontmatter("---\nname: x\ndescription: >-\n  a\n  b\n---\nBODY\n")
    if keys != {"name": "x", "description": "a b"} or body != "BODY\n":
        failures += 1
        print(f"FAIL frontmatter: {keys!r} {body!r}", file=sys.stderr)

    with tempfile.TemporaryDirectory() as td:
        root = Path(td)

        good = root / "good-skill"
        (good / "reference").mkdir(parents=True)
        (good / "SKILL.md").write_text(
            "---\nname: good-skill\ndescription: does a thing\n---\nBody\n",
            encoding="utf-8")
        (good / "reference" / "r.md").write_text("# r\n", encoding="utf-8")
        got = check_skill(good)
        for rule in ("S1", "S2", "S3", "S4", "S5", "S6", "S7", "C1"):
            expect(got, rule, False, f"good-skill/{rule}")

        bad = root / "bad_Skill"
        (bad / "reference" / "deep").mkdir(parents=True)
        (bad / "empty").mkdir()
        (bad / "SKILL.md").write_text(
            "---\nname: wrong-name\ndescription: " + "x" * 1100
            + "\nversion: 3\n---\nsee [gone](nope.md)\n", encoding="utf-8")
        (bad / "reference" / "deep" / "d.md").write_text("# d\n", encoding="utf-8")
        (bad / "reference" / "long.md").write_text(
            "# long\n" + "\n".join(f"line {i}" for i in range(120)),
            encoding="utf-8")
        got = check_skill(bad)
        for rule in ("S1", "S2", "S3", "S5", "S6", "S7", "C1"):
            expect(got, rule, True, f"bad_Skill/{rule}")

        # C1 must read the owned doc and ignore the three shapes that look like
        # links but are not defects here.
        linky = root / "linky"
        (linky / "reference").mkdir(parents=True)
        (linky / "archive").mkdir()
        (linky / "SKILL.md").write_text(
            "```\n[x](fenced-away.md)\n```\n"
            "inline `[y](spanned-away.md)` stays\n"
            "a field is string[](1件以上) here\n"
            "prose brackets [gap21](実224) name no file\n"
            "and a real [link](really-gone.md)\n", encoding="utf-8")
        (linky / "archive" / "SKILL.md").write_text(
            "[old](vanished.md)\n", encoding="utf-8")
        (linky / "reference" / "r.md").write_text(
            "[ref](also-gone.md)\n", encoding="utf-8")
        got = check_links(linky)
        targets = sorted(f.message.rsplit(": ", 1)[1] for f in got
                         if f.rule == "C1")
        if targets != ["also-gone.md", "really-gone.md"]:
            failures += 1
            print(f"FAIL links: want the two real dead links, got {targets}",
                  file=sys.stderr)

        secret = root / "secret"
        secret.mkdir()
        (secret / ".env").write_text("K=v\n", encoding="utf-8")
        (secret / ".gitignore").write_text("node_modules\n", encoding="utf-8")
        got = _check_secrets(secret)
        vio = [f for f in got if f.rule == "C4" and f.kind == "violation"]
        uno = [f for f in got if f.rule == "C4" and f.kind == "unobserved"]
        if len(vio) != 1 or len(uno) != 1:
            failures += 1
            print(f"FAIL secrets: want 1 violation (no example) + 1 unobserved "
                  f"(not a repo), got {[(f.kind, f.message) for f in got]}",
                  file=sys.stderr)

    if failures:
        print(f"{failures} failed", file=sys.stderr)
        return 1
    print("ok")
    return 0


def main(argv: list[str]) -> int:
    if argv == ["--self-test"]:
        return _self_test()
    as_json = "--json" in argv
    argv = [a for a in argv if a != "--json"]
    since = None
    mode = "auto"
    if argv and argv[0] in ("skill", "repo"):
        mode = argv.pop(0)
    if len(argv) != 1:
        print((__doc__ or "").strip().split("usage:")[1], file=sys.stderr)
        return 2
    target = Path(argv[0]).expanduser().resolve()
    if not target.is_dir():
        print(f"not a directory: {target}", file=sys.stderr)
        return 2
    return report(run(target, mode, since), as_json)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
