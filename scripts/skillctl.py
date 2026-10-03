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
import tomllib
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

try:
    from mutation_guard import atomic_write_json, fingerprint, mutation_lock
except ModuleNotFoundError:  # Direct importlib loading in the unit-test harness.
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from mutation_guard import atomic_write_json, fingerprint, mutation_lock


IGNORED_NAMES = {".DS_Store", "__pycache__", ".git"}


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


ALLOWED_FRONTMATTER_KEYS = (
    "name",
    "description",
    "license",
    "allowed-tools",
    "metadata",
    # Claude Code's own key: hooks live while the skill is in use (d-ah-20261003-095547).
    "hooks",
)


def frontmatter_name(skill_file: Path) -> str | None:
    text = skill_file.read_text(encoding="utf-8")
    if not text.startswith("---"):
        return None
    match = re.search(r"(?m)^name:\s*['\"]?([a-z0-9-]+)['\"]?\s*$", text)
    return match.group(1) if match else None


def frontmatter_keys(skill_file: Path) -> list[str] | None:
    """Parse a flat `---` block as `key: value` lines. None if no frontmatter."""
    text = skill_file.read_text(encoding="utf-8")
    if not text.startswith("---"):
        return None
    keys: list[str] = []
    for line in text.splitlines()[1:]:
        if line.strip() == "---":
            break
        match = re.match(r"^([A-Za-z0-9_-]+):\s*", line)
        if match:
            keys.append(match.group(1))
    return keys


MAX_SKILL_NAME_LENGTH = 64
MAX_DESCRIPTION_LENGTH = 1024


def frontmatter_errors(skill_file: Path) -> list[str]:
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
    text = skill_file.read_text(encoding="utf-8")
    match = re.match(r"^---\n(.*?)\n---", text, re.DOTALL)
    if not match:
        return [] if not text.startswith("---") else ["frontmatter: invalid format"]
    try:
        import yaml
    except ImportError:
        return []
    try:
        data = yaml.safe_load(match.group(1))
    except yaml.YAMLError as exc:
        return [f"frontmatter: invalid YAML: {exc}".splitlines()[0]]
    if not isinstance(data, dict):
        return ["frontmatter: not a YAML mapping"]
    errors: list[str] = []
    name = data.get("name")
    if name is not None:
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


class SkillError(RuntimeError):
    pass


class Manager:
    def __init__(
        self,
        repo: Path,
        state_root: Path | None = None,
        home: Path | None = None,
    ) -> None:
        self.repo = repo.resolve()
        self.home = (home or Path.home()).resolve()
        registry_path = self.repo / "registry.toml"
        if not registry_path.is_file():
            raise SkillError(f"registry missing: {registry_path}")
        self.registry = tomllib.loads(registry_path.read_text(encoding="utf-8"))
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
                targets=tuple(config.get("targets", ())),
                requires=tuple(config.get("requires", ())),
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
        declared = frontmatter_name(skill_file)
        if declared != skill.name:
            errors.append(f"frontmatter name={declared!r}, expected {skill.name!r}")
        keys = frontmatter_keys(skill_file)
        if keys is not None:
            allowed = ", ".join(ALLOWED_FRONTMATTER_KEYS)
            for key in keys:
                if key not in ALLOWED_FRONTMATTER_KEYS:
                    errors.append(f"frontmatter key {key} not allowed (allowed: {allowed})")
            if "description" not in keys:
                errors.append("frontmatter missing description")
        errors.extend(frontmatter_errors(skill_file))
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

    def validate(self, names: Iterable[str] | None = None) -> dict[str, list[str]]:
        return {
            skill.name: errors
            for skill in self.selected(names)
            if (errors := self.validate_skill(skill))
        }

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
    ) -> tuple[str | None, list[str]]:
        skills = self.selected(names)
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
                dest = self.targets[target_name] / skill.name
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
                            "run adopt-state before install"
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
                    dest = root / skill.name
                    if (
                        dest.is_symlink()
                        and dest.exists()
                        and dest.resolve() == skill.source
                    ):
                        messages.append(f"OK {target_name}/{skill.name} already linked")
                        continue
                    if lexists(dest) and not replace:
                        raise SkillError(f"collision: {dest}; rerun with --replace")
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
            atomic_write_json(txdir / "manifest.json", manifest)
            return transaction_id, messages
        except Exception:
            self._restore_actions(manifest["actions"])
            manifest["status"] = "failed-restored"
            manifest["rolled_back"] = dt.datetime.now(dt.timezone.utc).isoformat()
            atomic_write_json(txdir / "manifest.json", manifest)
            raise

    def audit(self, names: Iterable[str] | None = None) -> list[dict[str, str]]:
        rows: list[dict[str, str]] = []
        for skill in self.selected(names):
            for target_name in skill.targets:
                dest = self.targets[target_name] / skill.name
                if not lexists(dest):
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
    result = argparse.ArgumentParser(description=__doc__)
    result.add_argument(
        "--repo", type=Path, default=Path(__file__).resolve().parents[1]
    )
    sub = result.add_subparsers(dest="command", required=True)

    inventory = sub.add_parser("inventory")
    inventory.add_argument("--json", action="store_true")

    validate = sub.add_parser("validate")
    validate.add_argument("names", nargs="*")
    validate.add_argument("--all", action="store_true")

    install = sub.add_parser("install")
    install.add_argument("names", nargs="*")
    install.add_argument("--all", action="store_true")
    install.add_argument("--replace", action="store_true")
    install.add_argument("--copy", action="store_true")
    install.add_argument("--retire-legacy", action="store_true")
    install.add_argument("--dry-run", action="store_true")

    audit = sub.add_parser("audit")
    audit.add_argument("names", nargs="*")
    audit.add_argument("--all", action="store_true")
    audit.add_argument("--json", action="store_true")

    rollback = sub.add_parser("rollback")
    rollback.add_argument("transaction_id")

    adopt = sub.add_parser("adopt")
    adopt.add_argument("name")
    adopt.add_argument("--from", dest="from_root", required=True)
    adopt.add_argument("--replace-canonical", action="store_true")
    adopt.add_argument("--dry-run", action="store_true")

    adopt_state = sub.add_parser("adopt-state")
    adopt_state.add_argument("names", nargs="*")
    adopt_state.add_argument("--all", action="store_true")
    adopt_state.add_argument("--from", dest="from_target", default="claude")
    adopt_state.add_argument("--dry-run", action="store_true")

    sub.add_parser("doctor")
    return result


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    guard = None
    try:
        manager = Manager(args.repo)
        dry_run = bool(getattr(args, "dry_run", False))
        if (
            args.command in {"install", "rollback", "adopt", "adopt-state"}
            and not dry_run
        ):
            guard = mutation_lock(manager.state_root)
            guard.__enter__()
        if args.command == "inventory":
            print_rows(manager.inventory(), args.json)
        elif args.command == "validate":
            errors = manager.validate(args.names or None)
            if errors:
                print(json.dumps(errors, ensure_ascii=False, indent=2))
                return 1
            print(
                f"VALID {len(manager.skills) if not args.names else len(args.names)} skills"
            )
        elif args.command == "install":
            txid, messages = manager.install(
                args.names or None,
                replace=args.replace,
                copy_mode=args.copy,
                retire_legacy=args.retire_legacy,
                dry_run=args.dry_run,
            )
            print("\n".join(messages))
            if txid:
                print(f"transaction={txid}")
        elif args.command == "audit":
            rows = manager.audit(args.names or None)
            print_rows(rows, args.json)
            if any(row["status"] not in {"ok-link", "ok-copy"} for row in rows):
                return 1
        elif args.command == "rollback":
            print("\n".join(manager.rollback(args.transaction_id)))
        elif args.command == "adopt":
            print(
                manager.adopt(
                    args.name,
                    args.from_root,
                    replace_canonical=args.replace_canonical,
                    dry_run=args.dry_run,
                )
            )
        elif args.command == "adopt-state":
            txid, messages = manager.adopt_state(
                args.names or None,
                from_target=args.from_target,
                dry_run=args.dry_run,
            )
            print("\n".join(messages))
            if txid:
                print(f"transaction={txid}")
        elif args.command == "doctor":
            for command in ("claude", "codex", "python3", "git"):
                executable = shutil.which(command)
                if not executable:
                    print(f"MISSING {command}")
                    continue
                completed = subprocess.run(
                    [executable, "--version"],
                    text=True,
                    capture_output=True,
                    check=False,
                )
                version = (completed.stdout or completed.stderr).strip().splitlines()[0]
                print(f"OK {command}: {version}")
            rows = manager.audit()
            counts: dict[str, int] = {}
            for row in rows:
                counts[row["status"]] = counts.get(row["status"], 0) + 1
            print(
                "AUDIT "
                + " ".join(f"{key}={value}" for key, value in sorted(counts.items()))
            )
            print("NEXT restart Claude/Codex if a newly installed skill is absent")
        return 0
    except (SkillError, TimeoutError) as error:
        print(f"ERROR {error}", file=sys.stderr)
        return 2
    finally:
        if guard is not None:
            guard.__exit__(None, None, None)


if __name__ == "__main__":
    raise SystemExit(main())
