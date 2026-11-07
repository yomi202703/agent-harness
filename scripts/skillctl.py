#!/usr/bin/env python3
"""Transactional manager for personal Agent Skills."""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import time
import tomllib
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

try:
    from mutation_guard import atomic_write_json, fingerprint
except ModuleNotFoundError:  # Direct importlib loading in the unit-test harness.
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from mutation_guard import atomic_write_json, fingerprint


IGNORED_NAMES = {".DS_Store", "__pycache__", ".git"}
# Litter a replace may take away; .git is not among it, since an owner's
# clone at a discovery path is owner content (d-ah-20261016-175537).
DISPOSABLE_NAMES = {".DS_Store", "__pycache__"}


def expand_path(value: str, home: Path | None = None) -> Path:
    """Expand a registry path, optionally against an isolated HOME."""
    expanded = os.path.expandvars(value)
    if home is not None and (expanded == "~" or expanded.startswith("~/")):
        expanded = str(home) + expanded[1:]
    else:
        expanded = os.path.expanduser(expanded)
    return Path(expanded).resolve()


def lexists(path: Path) -> bool:
    return os.path.lexists(path)


def within(path: Path, root: Path) -> bool:
    resolved = path.resolve()
    root = root.resolve()
    return resolved == root or root in resolved.parents


def remove_path(path: Path) -> None:
    if path.is_symlink() or path.is_file():
        path.unlink()
    elif path.exists():
        shutil.rmtree(path)


def tree_hash(root: Path) -> str:
    digest = hashlib.sha256()
    if root.is_file():
        digest.update(b"F")
        digest.update(root.read_bytes())
        return digest.hexdigest()
    digest.update(b"D")
    for path in sorted(root.rglob("*"), key=lambda item: item.as_posix()):
        if any(part in IGNORED_NAMES for part in path.relative_to(root).parts):
            continue
        rel = path.relative_to(root).as_posix().encode()
        digest.update(rel)
        if path.is_symlink():
            digest.update(b"L")
            digest.update(os.readlink(path).encode())
        elif path.is_file():
            digest.update(b"F")
            digest.update(path.read_bytes())
        elif path.is_dir():
            digest.update(b"D")
    return digest.hexdigest()


def runtime_only_files(dest: Path, source: Path) -> list[str]:
    """Files at dest that source lacks, which replacing dest would take away."""
    if dest.is_symlink():
        return []
    if not dest.is_dir():
        return [dest.name]
    missing: list[str] = []
    for path in sorted(dest.rglob("*"), key=lambda item: item.as_posix()):
        relative = path.relative_to(dest)
        if any(part in DISPOSABLE_NAMES for part in relative.parts):
            continue
        if path.is_dir() and not path.is_symlink():
            continue
        if not lexists(source / relative):
            missing.append(relative.as_posix())
    return missing


ALLOWED_FRONTMATTER_KEYS = (
    "name",
    "description",
    "license",
    "allowed-tools",
    "metadata",
    # Claude Code's own key: hooks live while the skill is in use (d-ah-20261003-095547).
    "hooks",
)


def read_frontmatter(skill_file: Path) -> tuple[dict, list[str]]:
    """Parse only the opening YAML block; a missing parser fails closed."""
    text = skill_file.read_text(encoding="utf-8")
    match = re.match(r"\A---\r?\n(.*?)\r?\n---(?:\r?\n|$)", text, re.DOTALL)
    if not match:
        return {}, ["frontmatter: missing or invalid opening block"]
    try:
        import yaml
    except ImportError:
        return {}, ["frontmatter: PyYAML is required; install PyYAML before validation"]
    try:
        data = yaml.safe_load(match.group(1))
    except yaml.YAMLError as exc:
        return {}, [f"frontmatter: invalid YAML: {exc}".splitlines()[0]]
    if not isinstance(data, dict):
        return {}, ["frontmatter: not a YAML mapping"]
    return data, []


def frontmatter_name(skill_file: Path) -> str | None:
    return read_frontmatter(skill_file)[0].get('name')


def frontmatter_keys(skill_file: Path) -> list[str]:
    return list(read_frontmatter(skill_file)[0])


MAX_SKILL_NAME_LENGTH = 64
MAX_DESCRIPTION_LENGTH = 1024


DECISION_ID_RE = re.compile(r"\b[dr]-[a-z]+-[0-9]{8}-[0-9]{3,6}\b")


def decision_id_errors(path: Path) -> list[str]:
    """Report each decision or relation id in a skill's documentation."""
    return [
        f"{path}:{line_number}: decision id {match.group()} is not allowed"
        for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
        for match in DECISION_ID_RE.finditer(line)
    ]


def frontmatter_errors(skill_file: Path, *, parsed=None) -> list[str]:
    """The checks codex's skill-creator `quick_validate.py` makes, done here.

    validate used to run `/usr/bin/python3 ~/.codex/skills/.system/
    skill-creator/scripts/quick_validate.py`, which is
    outside the work tree. A sandboxed worker running `scripts/check.py` stopped on it for
    approval (doc-roles-3 phase 5, 2026-09-30), and whether the check ran at
    all depended on what was installed under ~/.codex. The same rules now run
    in-tree: the frontmatter parses as a YAML mapping, the name is
    hyphen-case and at most 64 characters, and the description is a string
    of at most 1024 characters with no angle brackets and no `[TODO:`.
    """
    data, parse_errors = parsed if parsed is not None else read_frontmatter(skill_file)
    if parse_errors:
        return parse_errors
    errors: list[str] = []
    name = data.get("name")
    if name is None or name == "":
        errors.append("frontmatter missing name")
    else:
        if not isinstance(name, str):
            errors.append("frontmatter name must be a string")
        elif name.strip():
            name = name.strip()
            if (not re.fullmatch(r"[a-z0-9-]+", name) or name.startswith("-")
                    or name.endswith("-") or "--" in name):
                errors.append(f"frontmatter name {name!r} is not hyphen-case")
            if len(name) > MAX_SKILL_NAME_LENGTH:
                errors.append(f"frontmatter name is longer than {MAX_SKILL_NAME_LENGTH}")
    description = data.get("description")
    if description is not None:
        if not isinstance(description, str):
            errors.append("frontmatter description must be a string")
        else:
            description = description.strip()
            if description.startswith("[TODO:"):
                errors.append("frontmatter description is an unfinished TODO")
            if "<" in description or ">" in description:
                errors.append("frontmatter description contains angle brackets")
            if len(description) > MAX_DESCRIPTION_LENGTH:
                errors.append(
                    f"frontmatter description is longer than {MAX_DESCRIPTION_LENGTH}")
    return errors


@dataclass(frozen=True)
class Skill:
    name: str
    source: Path
    targets: tuple[str, ...]
    # Skills whose files this one runs, imports or links to at run time. A
    # link out of the skill must land in one of them, and each must be
    # installed on every target this one is, so a relative link resolves in
    # an install root exactly as it does in the repo.
    requires: tuple[str, ...] = ()
    enabled: bool = True


class SkillError(RuntimeError):
    pass


COMMANDS_START = "<!-- skillctl commands:start -->"
COMMANDS_END = "<!-- skillctl commands:end -->"
COMMANDS_RE = re.compile(re.escape(COMMANDS_START) + r".*?" + re.escape(COMMANDS_END), re.S)


def checked_markdown(text: str) -> list[tuple[int, str]]:
    """Keep source line numbers while excluding frontmatter, fences and generated help."""
    rows = []
    frontmatter = text.startswith(("---\n", "---\r\n"))
    fence = None
    generated = False
    for number, line in enumerate(text.splitlines(), 1):
        if frontmatter:
            if number > 1 and line == "---":
                frontmatter = False
            continue
        if line == COMMANDS_START:
            generated = True
            continue
        if generated:
            if line == COMMANDS_END:
                generated = False
            continue
        mark = re.match(r"^\s*(`{3,}|~{3,})", line)
        if fence:
            if mark and mark[1][0] == fence[0] and len(mark[1]) >= len(fence):
                fence = None
            continue
        if mark:
            fence = mark[1]
            continue
        rows.append((number, line))
    return rows


def command_doc_errors(skill: Skill, skip_dirs: frozenset) -> list[str]:
    errors = []
    segments: dict[str, tuple[Path, int]] = {}
    for path in sorted(skill.source.rglob("*")):
        if (not path.is_file() or not within(path, skill.source)
                or any(p in skip_dirs for p in path.relative_to(skill.source).parts)):
            continue
        if path.suffix == ".py":
            for number, line in enumerate(path.read_text().splitlines(), 1):
                for target in re.findall(r"\breference/[\w./-]+\.md", line):
                    if not (skill.source / target).exists():
                        errors.append(f"{path}:{number}: missing reference {target}")
            continue
        if path.suffix != ".md":
            continue
        if path != skill.source / "SKILL.md":
            errors.append(f"{path}:1: Markdown file other than SKILL.md")
        paragraph: list[tuple[int, str]] = []

        def flush():
            if not paragraph:
                return
            # Split before removing inline markers so table and sentence boundaries survive.
            text = "\n".join(line for _, line in paragraph)
            for match in re.finditer(r"[^|]+?(?:[.!?](?=\s)|(?=\||$))", text, re.S):
                segment = re.sub(r"\[([^]]+)\]\([^)]*\)", r"\1", match[0])
                segment = re.sub(r"^\s*(?:[-+*]|\d+[.)])\s+", "", segment)
                segment = re.sub(r"[`*_~]", "", segment)
                segment = " ".join(segment.split()).lower().rstrip(".!?")
                if len(segment.split()) < 8:
                    continue
                start = match.start() + len(match[0]) - len(match[0].lstrip())
                number = paragraph[0][0] + text[:start].count("\n")
                if segment in segments:
                    first, first_line = segments[segment]
                    errors.append(f"{path}:{number}: duplicate segment (first at {first}:{first_line}): {segment}")
                else:
                    segments[segment] = (path, number)
            paragraph.clear()

        previous = 0
        for number, line in checked_markdown(path.read_text()):
            if number != previous + 1 or not line.strip() or re.match(r"\s*(?:[-+*]|\d+[.)])\s", line):
                flush()
            previous = number
            paragraph.append((number, line))
            for match in DECISION_ID_RE.finditer(line):
                errors.append(f"{path}:{number}: decision id {match[0]} is not allowed")
            if re.search(r"moved verbatim|superseded by|since \d{4}-\d{2}-\d{2}|old SKILL\.md", line, re.I):
                errors.append(f"{path}:{number}: history phrase")
            if re.match(r"\s*\d+[.)]\s", line):
                errors.append(f"{path}:{number}: ordered list")
            links = re.findall(r"\[[^]]*\]\(([^)]+)\)", line)
            links += re.findall(r"^\s*\[[^]]+\]:\s*(<[^>]*>|\S+)", line)
            links += re.findall(r"`([^`\s]+/[^`\s]+\.(?:md|py))`", line)
            for target in links:
                angle = re.match(r"\s*<([^>]*)>", target)
                target = (angle[1] if angle else target.split()[0]).split("#", 1)[0]
                if not target or re.match(r"(?:[a-z]+:|/|~|\$)", target, re.I):
                    continue
                if not (path.parent / target).exists():
                    errors.append(f"{path}:{number}: broken relative path {target}")
        flush()
    return errors


class Manager:
    def __init__(
        self,
        repo: Path,
        state_root: Path | None = None,
        home: Path | None = None,
        *, registry_text: str | None = None,
    ) -> None:
        self.repo = repo.resolve()
        self.home = (home or Path.home()).resolve()
        registry_path = self.repo / "registry.toml"
        if not registry_path.is_file():
            raise SkillError(f"registry missing: {registry_path}")
        self.registry = tomllib.loads(registry_text if registry_text is not None else registry_path.read_text(encoding="utf-8"))
        self.targets = {
            name: expand_path(config["root"], self.home)
            for name, config in self.registry.get("targets", {}).items()
        }
        self.inventory_roots = {
            name: expand_path(value, self.home)
            for name, value in self.registry.get("inventory_roots", {}).items()
        }
        self.skills = {
            name: Skill(
                name=name,
                source=(self.repo / config["source"]).resolve(),
                targets=tuple(config.get("targets", self.targets)),
                requires=tuple(config.get("requires", ())),
                enabled=config.get("enabled", True),
            )
            for name, config in self.registry.get("skills", {}).items()
        }
        self.protected_runtime_paths = tuple(
            self.registry.get("protected_runtime_paths", ("_dev",))
        )
        self.state_root = state_root or expand_path(
            os.environ.get("AGENT_HARNESS_STATE")
            or os.environ.get("AGENT_SKILLS_STATE", "~/.local/state/agent-harness"),
            self.home,
        )

    def identity_context(self, previous: dict | None = None):
        from skill_identity import SkillContext
        return SkillContext.build(self, previous)

    def selected(self, names: Iterable[str] | None = None) -> list[Skill]:
        requested = list(names or [])
        if not requested:
            return [self.skills[name] for name in sorted(self.skills)]
        missing = sorted(set(requested) - self.skills.keys())
        if missing:
            raise SkillError(f"unknown skill: {', '.join(missing)}")
        return [self.skills[name] for name in requested]

    def validate_skill(self, skill: Skill) -> list[str]:
        errors: list[str] = []
        if set(skill.targets) != set(self.targets):
            errors.append("skills must cover every declared target; remove the per-skill targets restriction")
        if not isinstance(skill.enabled, bool):
            errors.append("enabled must be a boolean")
        if not within(skill.source, self.repo):
            errors.append("source escapes canonical repo")
            return errors
        if not skill.source.is_dir():
            errors.append("source directory missing")
            return errors
        skill_file = skill.source / "SKILL.md"
        if not skill_file.is_file():
            errors.append("SKILL.md missing")
            return errors
        parsed = read_frontmatter(skill_file)
        declared = parsed[0].get("name")
        if declared != skill.name:
            errors.append(f"frontmatter name={declared!r}, expected {skill.name!r}")
        keys = list(parsed[0])
        if keys is not None:
            allowed = ", ".join(ALLOWED_FRONTMATTER_KEYS)
            for key in keys:
                if key not in ALLOWED_FRONTMATTER_KEYS:
                    errors.append(f"frontmatter key {key} not allowed (allowed: {allowed})")
            if "description" not in keys:
                errors.append("frontmatter missing description")
        errors.extend(frontmatter_errors(skill_file, parsed=parsed))
        if self.command_entrypoints(skill) is not None:
            try:
                block = self.command_block(skill)
                committed = COMMANDS_RE.findall(skill_file.read_text())
                if committed != [block]:
                    errors.append(f"{skill.name}: stale command list; run skillctl commands {skill.name} --write")
            except (SkillError, OSError, ValueError, subprocess.SubprocessError) as exc:
                errors.append(f"{skill.name}: command help failed: {exc}")
            errors.extend(command_doc_errors(skill, self.SKIP_DIRS))
        else:
            errors.extend(decision_id_errors(skill_file))
            for readme in sorted(skill.source.rglob("README.md")):
                if readme.is_file():
                    errors.extend(decision_id_errors(readme))
        if skill.source.name != skill.name:
            errors.append("source directory name does not match registry")
        if (skill.source / "vendor").exists():
            errors.append(
                "vendor/ is unsupported; add a mechanically verified provenance "
                "and content-integrity contract before vendoring"
            )
        nested = [
            path
            for path in skill.source.rglob("SKILL.md")
            if path != skill_file
            and ".git" not in path.parts
        ]
        if nested:
            errors.append(
                "nested SKILL.md: "
                + ", ".join(str(path.relative_to(skill.source)) for path in nested)
            )
        for target in skill.targets:
            if target not in self.targets:
                errors.append(f"unknown target {target!r}")
        errors.extend(self._requires_errors(skill))
        for path in (self.repo, skill.source):
            info = path.stat()
            if info.st_uid != os.getuid():
                errors.append(f"not owned by current user: {path}")
            if info.st_mode & stat.S_IWOTH:
                errors.append(f"world-writable canonical path: {path}")
        return errors

    SKIP_DIRS = frozenset({"_dev", "__pycache__", ".pytest_cache", ".venv"})

    def command_entrypoints(self, skill: Skill) -> list[dict] | None:
        record = skill.source / "scripts" / "script_ownership.json"
        return json.loads(record.read_text()).get("entrypoints") if record.is_file() else None

    def command_block(self, skill: Skill) -> str:
        entries = self.command_entrypoints(skill)
        if not entries:
            raise SkillError(f"{skill.name}: no command entrypoints declared")
        blocks = [COMMANDS_START]
        for entry in entries:
            script = (self.repo / entry["path"]).resolve()
            if not within(script, self.repo) or not script.is_file():
                raise SkillError(f"{skill.name}: invalid entrypoint {entry['path']}")
            initial = entry.get("args", [])

            def collect(arguments):
                call = subprocess.run([sys.executable, str(script), *arguments, "--help"],
                                      cwd=self.repo, capture_output=True, text=True, timeout=30,
                                      env={**os.environ, "COLUMNS": "80", "NO_COLOR": "1"})
                if call.returncode:
                    raise SkillError(f"{skill.name}: {entry['path']} {' '.join(arguments)} --help exited {call.returncode}: {call.stderr.strip()}")
                display = "python3 " + entry["display"]
                if arguments:
                    display += " " + " ".join(arguments)
                display += " --help"
                label = f" — {entry['label']}" if entry.get("label") else ""
                blocks.append(f"### `{display}`{label}\n\n```text\n{call.stdout.rstrip()}\n```")
                # argparse prints subparser choices as an indented positional row.
                for choices in re.findall(r"^  \{([^{}]+)\}(?:\s.*)?$", call.stdout, re.M):
                    for name in choices.split(","):
                        if not name.startswith("_"):
                            collect([*arguments, name])

            collect(initial)
        return "\n\n".join(blocks) + "\n\n" + COMMANDS_END

    def commands(self, name: str, *, write: bool = False) -> str:
        skill = self.selected([name])[0]
        block = self.command_block(skill)
        if write:
            path = skill.source / "SKILL.md"
            text = path.read_text()
            if len(COMMANDS_RE.findall(text)) != 1:
                raise SkillError(f"{name}: expected one generated command block")
            path.write_text(COMMANDS_RE.sub(lambda _: block, text))
        return block

    def _requires_errors(self, skill: Skill) -> list[str]:
        """`requires` names real skills that cover this one's targets, and
        every symlink in the skill is relative and lands inside the skill or
        inside a skill it requires."""
        errors: list[str] = []
        for name in skill.requires:
            required = self.skills.get(name)
            if required is None:
                errors.append(f"requires unknown skill {name!r}")
                continue
            if name == skill.name:
                errors.append("requires itself")
                continue
            if skill.enabled and not required.enabled:
                errors.append(f"requires disabled skill {name!r}; disable its consumers first")
            uncovered = sorted(set(skill.targets) - set(required.targets))
            if uncovered:
                errors.append(
                    f"requires {name!r}, which is not installed on target(s) "
                    f"{', '.join(uncovered)}"
                )
        if not skill.source.is_dir():
            return errors
        allowed = [skill.source] + [
            self.skills[name].source for name in skill.requires if name in self.skills
        ]
        for dirpath, dirnames, filenames in os.walk(skill.source):
            dirnames[:] = [d for d in dirnames if d not in self.SKIP_DIRS]
            for entry in dirnames + filenames:
                path = Path(dirpath) / entry
                if not path.is_symlink():
                    continue
                rel = path.relative_to(skill.source)
                link = os.readlink(path)
                if os.path.isabs(link):
                    errors.append(f"symlink {rel} is absolute ({link}); make it relative")
                    continue
                if not path.exists():
                    errors.append(f"symlink {rel} is dangling ({link})")
                    continue
                landed = path.resolve()
                if not any(within(landed, root) for root in allowed):
                    errors.append(
                        f"symlink {rel} leaves the skill for {landed}; add that "
                        "skill to requires"
                    )
        return errors

    def validate(self, names: Iterable[str] | None = None, *, include_unregistered: bool = True) -> dict[str, list[str]]:
        errors = {
            skill.name: errors
            for skill in self.selected(names)
            if (errors := self.validate_skill(skill))
        }
        if not include_unregistered:
            return errors
        registered = {skill.source for skill in self.skills.values()}
        roots = {self.repo / "skills", *(skill.source.parent for skill in self.skills.values())}
        for root in roots:
            for path in root.glob("*/SKILL.md"):
                if path.parent.resolve() not in registered:
                    errors.setdefault(path.parent.name, []).append(
                        "unregistered SKILL.md; register it before install or completion"
                    )
        return errors

    def inventory(self) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        canonical_by_realpath = {
            str(skill.source.resolve()): skill.name for skill in self.skills.values()
        }
        for root_name, root in sorted(self.inventory_roots.items()):
            if not root.is_dir():
                continue
            for entry in sorted(root.iterdir(), key=lambda item: item.name):
                if entry.name.startswith("."):
                    continue
                broken = entry.is_symlink() and not entry.exists()
                realpath = None if broken else str(entry.resolve())
                has_skill = False if broken else (entry / "SKILL.md").is_file()
                if not has_skill and not broken:
                    continue
                rows.append(
                    {
                        "root": root_name,
                        "name": entry.name,
                        "kind": "broken"
                        if broken
                        else "symlink"
                        if entry.is_symlink()
                        else "directory",
                        "realpath": realpath,
                        "canonical": canonical_by_realpath.get(realpath or ""),
                        "hash": None if broken else tree_hash(entry)[:12],
                    }
                )
        return rows

    def _new_transaction(self, operation: str) -> tuple[str, Path, dict[str, Any]]:
        transaction_id = (
            dt.datetime.now().strftime("%Y%m%dT%H%M%S") + "-" + uuid.uuid4().hex[:8]
        )
        txdir = self.state_root / "transactions" / transaction_id
        manifest = {"id": transaction_id, "operation": operation, "actions": []}
        return transaction_id, txdir, manifest

    def _last_discovery_action(self, dest: Path) -> str | None:
        """Kind of the last committed, unrestored link or disable action on dest."""
        last: tuple[tuple[int, str], str] | None = None
        for manifest_path in (self.state_root / "transactions").glob("*/manifest.json"):
            try:
                manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
                # Commit order, not file mtime: a manifest rewritten later
                # (marking an action restored, say) must not become the last.
                # Manifests from before committed_ns order by their id.
                stamp = (manifest.get("committed_ns", 0), manifest_path.parent.name)
            except (OSError, json.JSONDecodeError):
                continue
            if manifest.get("status") != "committed" or manifest.get("rolled_back"):
                continue
            for action in manifest.get("actions", []):
                kind = action.get("kind")
                if kind is None and manifest.get("operation") == "install" and "postimage" in action:
                    # Written before actions carried a kind: an install action
                    # that left nothing at dest was a disable.
                    kind = "disable" if action["postimage"] == {"kind": "absent"} else "link"
                if action.get("dest") == str(dest) and kind and not action.get("restored"):
                    if last is None or stamp >= last[0]:
                        last = (stamp, kind)
        return last[1] if last else None

    @staticmethod
    def _postimage_conflicts(actions: list[dict[str, Any]]) -> list[str]:
        return [
            action["dest"]
            for action in actions
            if not action.get("restored")
            and action.get("postimage") is not None
            and fingerprint(Path(action["dest"])) != action["postimage"]
        ]

    @staticmethod
    def _restore_actions(
        actions: list[dict[str, Any]], *, check_postimage: bool = False
    ) -> None:
        if check_postimage:
            conflicts = Manager._postimage_conflicts(actions)
            if conflicts:
                raise SkillError(
                    "rollback conflict; targets changed after transaction: "
                    + ", ".join(conflicts)
                )
        for action in reversed(actions):
            dest = Path(action["dest"])
            backup_value = action.get("backup")
            backup = Path(backup_value) if backup_value else None
            if (
                action.get("postimage") is None
                and action.get("preimage") is not None
                and fingerprint(dest) == action["preimage"]
                and (backup is None or not lexists(backup))
            ):
                continue
            if lexists(dest):
                remove_path(dest)
            if backup is not None and lexists(backup):
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(backup), str(dest))

    def install(
        self,
        names: Iterable[str] | None = None,
        *,
        replace: bool = False,
        copy_mode: bool = False,
        retire_legacy: bool = False,
        dry_run: bool = False,
        group_id: str | None = None,
        context=None,
        keep_foreign: frozenset[str] = frozenset(),
        rerun: str = "install",
    ) -> tuple[str | None, list[str]]:
        skills = self.selected(names)
        context = context or self.identity_context()
        errors = self.validate(skill.name for skill in skills)
        if errors:
            raise SkillError(
                "validation failed: " + json.dumps(errors, ensure_ascii=False)
            )
        selected_names = {skill.name for skill in skills}
        missing_required = [
            f"{skill.name} requires {name} on {target_name}; install it first"
            for skill in skills
            for name in skill.requires
            if name not in selected_names
            for target_name in skill.targets
            if not (self.targets[target_name] / name).exists()
        ]
        if missing_required:
            raise SkillError("; ".join(missing_required))
        protected_errors: list[str] = []
        for skill in skills:
            for target_name in skill.targets:
                dest = context.identities[skill.name].discovery_dir(target_name)
                if (
                    dest.is_symlink()
                    and dest.exists()
                    and dest.resolve() == skill.source
                ):
                    continue
                for relative in self.protected_runtime_paths:
                    runtime_path = dest / relative
                    canonical_path = skill.source / relative
                    if not runtime_path.exists():
                        continue
                    if not canonical_path.exists():
                        protected_errors.append(
                            f"{target_name}/{skill.name}/{relative} exists only in runtime; "
                            "preserve it in the canonical source before harnessctl install"
                        )
                    elif tree_hash(runtime_path) != tree_hash(canonical_path):
                        protected_errors.append(
                            f"{target_name}/{skill.name}/{relative} differs from canonical; "
                            "resolve it before install"
                        )
        if protected_errors:
            raise SkillError("protected runtime state: " + "; ".join(protected_errors))
        transaction_id, txdir, manifest = self._new_transaction("install")
        if group_id:
            manifest["group_id"] = group_id
        messages: list[str] = []
        if not dry_run:
            manifest["status"] = "prepared"
            atomic_write_json(txdir / "manifest.json", manifest)
        try:
            for skill in skills:
                for target_name in skill.targets:
                    root = self.targets[target_name]
                    dest = context.identities[skill.name].discovery_dir(target_name)
                    if not skill.enabled:
                        if not lexists(dest):
                            messages.append(f"OFF {target_name}/{skill.name}")
                            continue
                        if not (dest.is_symlink() and context.path_owner(dest.resolve(), directories=True) == skill.name):
                            raise SkillError(f"refusing to disable a foreign skill at {dest}")
                        messages.append(f"DISABLE {target_name}/{skill.name}")
                        if not dry_run:
                            backup = txdir / "backups" / target_name / skill.name
                            backup.parent.mkdir(parents=True, exist_ok=True)
                            action = {"dest": str(dest), "backup": str(backup), "preimage": fingerprint(dest), "kind": "disable"}
                            manifest["actions"].append(action)
                            atomic_write_json(txdir / "manifest.json", manifest)
                            shutil.move(str(dest), str(backup))
                            action["postimage"] = fingerprint(dest)
                            atomic_write_json(txdir / "manifest.json", manifest)
                        continue
                    if (
                        dest.is_symlink()
                        and dest.exists()
                        and dest.resolve() == skill.source
                    ):
                        messages.append(f"OK {target_name}/{skill.name} already linked")
                        continue
                    if lexists(dest) and not (dest.is_symlink() and context.path_owner(dest.resolve(), directories=True) == skill.name):
                        # A foreign entry where this harness last removed its
                        # own link was made while the skill was OFF; --replace
                        # does not claim it.
                        if self._last_discovery_action(dest) == "disable":
                            raise SkillError(
                                f"collision: {dest}; it was created after this harness turned "
                                f"{skill.name} off; move or remove it, then rerun {rerun}"
                            )
                        if skill.name in keep_foreign:
                            raise SkillError(
                                f"collision: {dest}; it is not this harness's link; "
                                f"move or remove it, then rerun {rerun}"
                            )
                        if not replace:
                            raise SkillError(f"collision: {dest}; rerun with --replace")
                        # Whatever history says, --replace claims only an entry
                        # whose files the canonical source also holds.
                        runtime_only = runtime_only_files(dest, skill.source)
                        if runtime_only:
                            raise SkillError(
                                f"collision: {dest}; it holds files the canonical source lacks "
                                f"({', '.join(runtime_only)}); move or remove them, then rerun {rerun}"
                            )
                    messages.append(
                        f"{'COPY' if copy_mode else 'LINK'} {target_name}/{skill.name} -> {skill.source}"
                    )
                    if dry_run:
                        continue
                    root.mkdir(parents=True, exist_ok=True)
                    backup: Path | None = None
                    preimage = fingerprint(dest)
                    if lexists(dest):
                        backup = txdir / "backups" / target_name / skill.name
                        backup.parent.mkdir(parents=True, exist_ok=True)
                    action = {
                        "dest": str(dest),
                        "backup": str(backup) if backup else None,
                        "preimage": preimage,
                        "kind": "link",
                    }
                    manifest["actions"].append(action)
                    atomic_write_json(txdir / "manifest.json", manifest)
                    if backup is not None:
                        shutil.move(str(dest), str(backup))
                    if copy_mode:
                        shutil.copytree(skill.source, dest, symlinks=True)
                    else:
                        temporary = root / f".{skill.name}.link-{uuid.uuid4().hex[:8]}"
                        os.symlink(skill.source, temporary, target_is_directory=True)
                        os.replace(temporary, dest)
                    action["postimage"] = fingerprint(dest)
                    atomic_write_json(txdir / "manifest.json", manifest)
                if retire_legacy and "codex_legacy" in self.inventory_roots:
                    legacy = self.inventory_roots["codex_legacy"] / skill.name
                    if lexists(legacy):
                        messages.append(f"RETIRE codex_legacy/{skill.name}")
                        if not dry_run:
                            backup = txdir / "backups" / "codex_legacy" / skill.name
                            backup.parent.mkdir(parents=True, exist_ok=True)
                            manifest["actions"].append(
                                {
                                    "dest": str(legacy),
                                    "backup": str(backup),
                                    "preimage": fingerprint(legacy),
                                }
                            )
                            atomic_write_json(txdir / "manifest.json", manifest)
                            shutil.move(str(legacy), str(backup))
                            manifest["actions"][-1]["postimage"] = fingerprint(legacy)
                            atomic_write_json(txdir / "manifest.json", manifest)
            if dry_run:
                return None, messages
            manifest["status"] = "committed"
            manifest["committed_ns"] = time.time_ns()
            atomic_write_json(txdir / "manifest.json", manifest)
            return transaction_id, messages
        except Exception:
            if not dry_run:
                self._restore_actions(manifest["actions"])
                manifest["status"] = "failed-restored"
                manifest["rolled_back"] = dt.datetime.now(dt.timezone.utc).isoformat()
                atomic_write_json(txdir / "manifest.json", manifest)
            raise

    def rollback(self, transaction_id: str) -> list[str]:
        manifest_path = (
            self.state_root / "transactions" / transaction_id / "manifest.json"
        )
        if not manifest_path.is_file():
            raise SkillError(f"transaction not found: {transaction_id}")
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if manifest.get("rolled_back"):
            raise SkillError(f"transaction already rolled back: {transaction_id}")
        conflicts = self._postimage_conflicts(manifest["actions"])
        if conflicts:
            raise SkillError(
                "rollback conflict; targets changed after transaction: "
                + ", ".join(conflicts)
            )
        for action in reversed(manifest["actions"]):
            if action.get("restored"):
                continue
            self._restore_actions([action])
            action["restored"] = True
            manifest["status"] = "rolling-back"
            atomic_write_json(manifest_path, manifest)
        manifest["rolled_back"] = dt.datetime.now(dt.timezone.utc).isoformat()
        manifest["status"] = "rolled-back"
        atomic_write_json(manifest_path, manifest)
        return [
            f"RESTORED {action['dest']}" for action in reversed(manifest["actions"])
        ]

    def rollback_conflicts(self, transaction_id: str) -> list[str]:
        manifest_path = (
            self.state_root / "transactions" / transaction_id / "manifest.json"
        )
        if not manifest_path.is_file():
            raise SkillError(f"transaction not found: {transaction_id}")
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        return self._postimage_conflicts(manifest.get("actions", []))

    def adopt_state(
        self,
        names: Iterable[str] | None = None,
        *,
        from_target: str = "claude",
        dry_run: bool = False,
        group_id: str | None = None,
    ) -> tuple[str | None, list[str]]:
        if from_target not in self.targets:
            raise SkillError(f"unknown target: {from_target}")
        candidates: list[tuple[Path, Path]] = []
        messages: list[str] = []
        for skill in self.selected(names):
            runtime_skill = self.targets[from_target] / skill.name
            for relative in self.protected_runtime_paths:
                source = runtime_skill / relative
                dest = skill.source / relative
                if not source.exists():
                    continue
                label = f"{from_target}/{skill.name}/{relative}"
                if dest.exists():
                    if tree_hash(source) != tree_hash(dest):
                        raise SkillError(f"protected state collision: {label}")
                    messages.append(f"UNCHANGED {label}")
                    continue
                messages.append(f"ADOPT-STATE {label} -> {dest}")
                candidates.append((source, dest))
        if dry_run or not candidates:
            return None, messages
        transaction_id, txdir, manifest = self._new_transaction("adopt-state")
        if group_id:
            manifest["group_id"] = group_id
        manifest["status"] = "prepared"
        atomic_write_json(txdir / "manifest.json", manifest)
        try:
            for source, dest in candidates:
                dest.parent.mkdir(parents=True, exist_ok=True)
                manifest["actions"].append(
                    {"dest": str(dest), "backup": None, "preimage": fingerprint(dest)}
                )
                atomic_write_json(txdir / "manifest.json", manifest)
                if source.is_dir():
                    shutil.copytree(source, dest, symlinks=True)
                else:
                    shutil.copy2(source, dest)
                manifest["actions"][-1]["postimage"] = fingerprint(dest)
                atomic_write_json(txdir / "manifest.json", manifest)
            manifest["status"] = "committed"
            manifest["committed_ns"] = time.time_ns()
            atomic_write_json(txdir / "manifest.json", manifest)
            return transaction_id, messages
        except Exception:
            self._restore_actions(manifest["actions"])
            manifest["status"] = "failed-restored"
            manifest["rolled_back"] = dt.datetime.now(dt.timezone.utc).isoformat()
            atomic_write_json(txdir / "manifest.json", manifest)
            raise

    def audit(self, names: Iterable[str] | None = None, *, context=None) -> list[dict[str, str]]:
        context = context or self.identity_context({})
        rows: list[dict[str, str]] = []
        for skill in self.selected(names):
            for target_name in skill.targets:
                dest = context.identities[skill.name].discovery_dir(target_name)
                if not skill.enabled:
                    status = "ok-disabled" if not lexists(dest) else "unexpected-enabled"
                elif not lexists(dest):
                    status = "missing"
                elif dest.is_symlink() and not dest.exists():
                    status = "broken"
                elif dest.is_symlink() and dest.resolve() == skill.source:
                    status = "ok-link"
                elif dest.is_dir() and tree_hash(dest) == tree_hash(skill.source):
                    status = "ok-copy"
                else:
                    status = "drift"
                rows.append(
                    {"target": target_name, "name": skill.name, "status": status}
                )
        return rows

    def adopt(
        self,
        name: str,
        from_root: str,
        *,
        replace_canonical: bool = False,
        dry_run: bool = False,
    ) -> str:
        skill = self.selected([name])[0]
        if from_root not in self.inventory_roots:
            raise SkillError(f"unknown inventory root: {from_root}")
        source = self.inventory_roots[from_root] / name
        if not (source / "SKILL.md").is_file():
            raise SkillError(f"source skill missing: {source}")
        if skill.source.exists() and tree_hash(skill.source) == tree_hash(source):
            return f"UNCHANGED {name} already matches {from_root}"
        if skill.source.exists() and not replace_canonical:
            raise SkillError(
                "canonical differs; rerun with --replace-canonical after review"
            )
        if dry_run:
            return f"ADOPT {from_root}/{name} -> {skill.source}"
        transaction_id, txdir, manifest = self._new_transaction("adopt")
        manifest["status"] = "prepared"
        atomic_write_json(txdir / "manifest.json", manifest)
        backup: Path | None = None
        preimage = fingerprint(skill.source)
        if skill.source.exists():
            backup = txdir / "canonical" / name
            backup.parent.mkdir(parents=True, exist_ok=True)
        action = {
            "dest": str(skill.source),
            "backup": str(backup) if backup else None,
            "preimage": preimage,
        }
        manifest["actions"].append(action)
        atomic_write_json(txdir / "manifest.json", manifest)
        if backup is not None:
            shutil.move(str(skill.source), str(backup))
        try:
            shutil.copytree(source, skill.source, symlinks=True)
            action["postimage"] = fingerprint(skill.source)
            manifest["status"] = "committed"
            manifest["committed_ns"] = time.time_ns()
            atomic_write_json(txdir / "manifest.json", manifest)
        except Exception:
            self._restore_actions(manifest["actions"])
            manifest["status"] = "failed-restored"
            manifest["rolled_back"] = dt.datetime.now(dt.timezone.utc).isoformat()
            atomic_write_json(txdir / "manifest.json", manifest)
            raise
        return f"ADOPTED {name} transaction={transaction_id}"


def print_rows(rows: list[dict[str, Any]], json_mode: bool) -> None:
    if json_mode:
        print(json.dumps(rows, ensure_ascii=False, indent=2))
        return
    for row in rows:
        print(" ".join(f"{key}={value}" for key, value in row.items()))


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(
        description="Inspect skill sources. Manage installation, native state and audit with harnessctl.py.")
    result.add_argument("--repo", type=Path, default=Path(__file__).resolve().parents[1])
    sub = result.add_subparsers(dest="command", required=True)
    inventory = sub.add_parser("inventory")
    inventory.add_argument("--json", action="store_true")
    validate = sub.add_parser("validate")
    validate.add_argument("names", nargs="*")
    validate.add_argument("--all", action="store_true")
    commands = sub.add_parser("commands", help="generate a skill's caller commands from --help")
    commands.add_argument("name")
    commands.add_argument("--write", action="store_true")
    return result


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    try:
        manager = Manager(args.repo)
        if args.command == "inventory":
            print_rows(manager.inventory(), args.json)
        elif args.command == "commands":
            block = manager.commands(args.name, write=args.write)
            print(f"WROTE {args.name}" if args.write else block)
        elif args.command == "validate":
            errors = manager.validate(args.names or None)
            if errors:
                print(json.dumps(errors, ensure_ascii=False, indent=2))
                return 1
            print(f"VALID {len(manager.skills) if not args.names else len(args.names)} skills")
        return 0
    except (SkillError, TimeoutError) as error:
        print(f"ERROR {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
