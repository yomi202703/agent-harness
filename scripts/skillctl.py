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


def frontmatter_name(skill_file: Path) -> str | None:
    text = skill_file.read_text(encoding="utf-8")
    if not text.startswith("---"):
        return None
    match = re.search(r"(?m)^name:\s*['\"]?([a-z0-9-]+)['\"]?\s*$", text)
    return match.group(1) if match else None


@dataclass(frozen=True)
class Skill:
    name: str
    source: Path
    targets: tuple[str, ...]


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
            )
            for name, config in self.registry.get("skills", {}).items()
        }
        self.protected_runtime_paths = tuple(
            self.registry.get("protected_runtime_paths", ("_dev",))
        )
        self.state_root = (
            state_root
            or expand_path(
                os.environ.get("AGENT_HARNESS_STATE")
                or os.environ.get("AGENT_SKILLS_STATE", "~/.local/state/agent-harness"),
                self.home,
            )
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
        validator = expand_path(
            "~/.codex/skills/.system/skill-creator/scripts/quick_validate.py"
        )
        system_python = Path("/usr/bin/python3")
        if validator.is_file() and system_python.is_file():
            completed = subprocess.run(
                [str(system_python), str(validator), str(skill.source)],
                text=True,
                capture_output=True,
                check=False,
            )
            if completed.returncode:
                message = (completed.stdout or completed.stderr).strip()
                errors.append(f"skill-creator validation: {message}")
        if skill.source.name != skill.name:
            errors.append("source directory name does not match registry")
        nested = [
            path
            for path in skill.source.rglob("SKILL.md")
            if path != skill_file and ".git" not in path.parts
        ]
        if nested:
            errors.append(
                "nested SKILL.md: "
                + ", ".join(str(path.relative_to(skill.source)) for path in nested)
            )
        for target in skill.targets:
            if target not in self.targets:
                errors.append(f"unknown target {target!r}")
        for path in (self.repo, skill.source):
            info = path.stat()
            if info.st_uid != os.getuid():
                errors.append(f"not owned by current user: {path}")
            if info.st_mode & stat.S_IWOTH:
                errors.append(f"world-writable canonical path: {path}")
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
                        "kind": "broken" if broken else "symlink" if entry.is_symlink() else "directory",
                        "realpath": realpath,
                        "canonical": canonical_by_realpath.get(realpath or ""),
                        "hash": None if broken else tree_hash(entry)[:12],
                    }
                )
        return rows

    def _new_transaction(self, operation: str) -> tuple[str, Path, dict[str, Any]]:
        transaction_id = dt.datetime.now().strftime("%Y%m%dT%H%M%S") + "-" + uuid.uuid4().hex[:8]
        txdir = self.state_root / "transactions" / transaction_id
        manifest = {"id": transaction_id, "operation": operation, "actions": []}
        return transaction_id, txdir, manifest

    @staticmethod
    def _restore_actions(actions: list[dict[str, Any]]) -> None:
        for action in reversed(actions):
            dest = Path(action["dest"])
            if lexists(dest):
                remove_path(dest)
            backup_value = action.get("backup")
            if backup_value:
                backup = Path(backup_value)
                if lexists(backup):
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
    ) -> tuple[str | None, list[str]]:
        skills = self.selected(names)
        errors = self.validate(skill.name for skill in skills)
        if errors:
            raise SkillError("validation failed: " + json.dumps(errors, ensure_ascii=False))
        protected_errors: list[str] = []
        for skill in skills:
            for target_name in skill.targets:
                dest = self.targets[target_name] / skill.name
                if dest.is_symlink() and dest.exists() and dest.resolve() == skill.source:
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
        messages: list[str] = []
        try:
            for skill in skills:
                for target_name in skill.targets:
                    root = self.targets[target_name]
                    dest = root / skill.name
                    if dest.is_symlink() and dest.exists() and dest.resolve() == skill.source:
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
                    if lexists(dest):
                        backup = txdir / "backups" / target_name / skill.name
                        backup.parent.mkdir(parents=True, exist_ok=True)
                        shutil.move(str(dest), str(backup))
                    action = {"dest": str(dest), "backup": str(backup) if backup else None}
                    manifest["actions"].append(action)
                    if copy_mode:
                        shutil.copytree(skill.source, dest, symlinks=True)
                    else:
                        temporary = root / f".{skill.name}.link-{uuid.uuid4().hex[:8]}"
                        os.symlink(skill.source, temporary, target_is_directory=True)
                        os.replace(temporary, dest)
                if retire_legacy and "codex_legacy" in self.inventory_roots:
                    legacy = self.inventory_roots["codex_legacy"] / skill.name
                    if lexists(legacy):
                        messages.append(f"RETIRE codex_legacy/{skill.name}")
                        if not dry_run:
                            backup = txdir / "backups" / "codex_legacy" / skill.name
                            backup.parent.mkdir(parents=True, exist_ok=True)
                            shutil.move(str(legacy), str(backup))
                            manifest["actions"].append(
                                {"dest": str(legacy), "backup": str(backup)}
                            )
            if dry_run:
                return None, messages
            txdir.mkdir(parents=True, exist_ok=True)
            (txdir / "manifest.json").write_text(
                json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
            )
            return transaction_id, messages
        except Exception:
            if not dry_run:
                self._restore_actions(manifest["actions"])
            raise

    def rollback(self, transaction_id: str) -> list[str]:
        manifest_path = self.state_root / "transactions" / transaction_id / "manifest.json"
        if not manifest_path.is_file():
            raise SkillError(f"transaction not found: {transaction_id}")
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if manifest.get("rolled_back"):
            raise SkillError(f"transaction already rolled back: {transaction_id}")
        self._restore_actions(manifest["actions"])
        manifest["rolled_back"] = dt.datetime.now(dt.timezone.utc).isoformat()
        manifest_path.write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        return [f"RESTORED {action['dest']}" for action in reversed(manifest["actions"])]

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
        try:
            for source, dest in candidates:
                dest.parent.mkdir(parents=True, exist_ok=True)
                manifest["actions"].append({"dest": str(dest), "backup": None})
                if source.is_dir():
                    shutil.copytree(source, dest, symlinks=True)
                else:
                    shutil.copy2(source, dest)
            txdir.mkdir(parents=True, exist_ok=True)
            (txdir / "manifest.json").write_text(
                json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
            )
            return transaction_id, messages
        except Exception:
            self._restore_actions(manifest["actions"])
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
                rows.append({"target": target_name, "name": skill.name, "status": status})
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
            raise SkillError("canonical differs; rerun with --replace-canonical after review")
        if dry_run:
            return f"ADOPT {from_root}/{name} -> {skill.source}"
        transaction_id, txdir, manifest = self._new_transaction("adopt")
        backup: Path | None = None
        if skill.source.exists():
            backup = txdir / "canonical" / name
            backup.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(skill.source), str(backup))
        action = {"dest": str(skill.source), "backup": str(backup) if backup else None}
        manifest["actions"].append(action)
        try:
            shutil.copytree(source, skill.source, symlinks=True)
            txdir.mkdir(parents=True, exist_ok=True)
            (txdir / "manifest.json").write_text(
                json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
            )
        except Exception:
            self._restore_actions(manifest["actions"])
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
    result.add_argument("--repo", type=Path, default=Path(__file__).resolve().parents[1])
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
    try:
        manager = Manager(args.repo)
        if args.command == "inventory":
            print_rows(manager.inventory(), args.json)
        elif args.command == "validate":
            errors = manager.validate(args.names or None)
            if errors:
                print(json.dumps(errors, ensure_ascii=False, indent=2))
                return 1
            print(f"VALID {len(manager.skills) if not args.names else len(args.names)} skills")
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
                    [executable, "--version"], text=True, capture_output=True, check=False
                )
                version = (completed.stdout or completed.stderr).strip().splitlines()[0]
                print(f"OK {command}: {version}")
            rows = manager.audit()
            counts: dict[str, int] = {}
            for row in rows:
                counts[row["status"]] = counts.get(row["status"], 0) + 1
            print("AUDIT " + " ".join(f"{key}={value}" for key, value in sorted(counts.items())))
            print("NEXT restart Claude/Codex if a newly installed skill is absent")
        return 0
    except SkillError as error:
        print(f"ERROR {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
