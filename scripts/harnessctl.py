#!/usr/bin/env python3
"""Render, install, audit, sync, and roll back the shared agent harness."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tomllib
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import render_harness
from skillctl import Manager, SkillError, expand_path, lexists


GOOD_STATUSES = {"ok-link", "ok-copy", "ok-merge", "not-managed"}
MCP_BEGIN = "# BEGIN agent-harness managed MCP"
MCP_END = "# END agent-harness managed MCP"
MIN_CODEX_VERSION = (0, 144, 4)


@dataclass(frozen=True)
class SurfaceEntry:
    label: str
    source: Path
    dest: Path


def read_json(path: Path, default: Any) -> Any:
    if not path.is_file():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as error:
        raise SkillError(f"invalid JSON: {path}: {error}") from error


def hook_commands(group: dict[str, Any]) -> list[str]:
    return [
        str(hook.get("command", ""))
        for hook in group.get("hooks", [])
        if isinstance(hook, dict)
    ]


def managed_hook_group(group: dict[str, Any]) -> bool:
    commands = hook_commands(group)
    return any(
        "AGENT_HARNESS_HOOK=" in command
        or (
            "hook_collect.py" in command
            and ("personal-ops-skill" in command or "/stream/scripts/" in command)
        )
        for command in commands
    )


def merge_hooks(settings: dict[str, Any], fragment: dict[str, Any]) -> dict[str, Any]:
    result = json.loads(json.dumps(settings))
    hooks = result.setdefault("hooks", {})
    for event in set(hooks) | set(fragment.get("hooks", {})):
        preserved = [
            group
            for group in hooks.get(event, [])
            if isinstance(group, dict) and not managed_hook_group(group)
        ]
        managed = fragment.get("hooks", {}).get(event, [])
        combined = preserved + managed
        if combined:
            hooks[event] = combined
        else:
            hooks.pop(event, None)
    return result


def settings_key_matches(settings: dict[str, Any], key: str, declared: Any) -> bool:
    """Whether a declared settings key stands as declared in a live file.

    An empty declaration claims the key and says it must carry nothing, which
    absence satisfies and an empty value does not: `env` is declared and gone,
    not declared and `{}`. This is the same rule merge_settings applies, so a
    key matches exactly when install would leave it alone.
    """
    if not declared:
        return key not in settings
    return settings.get(key) == declared


def merge_settings(settings: dict[str, Any], declared: dict[str, Any]) -> dict[str, Any]:
    """Take the declared keys outright, leaving every undeclared key untouched.

    Hooks are merged rather than taken because their list is shared: unrelated
    projects register their own groups, so the marker tells ours from theirs.
    These keys hold one value between all comers, so there is nothing to mark
    and no way to share. The choice is only who owns them, and an owner that
    yields to a foreign value cannot report drift against it.
    """
    result = json.loads(json.dumps(settings))
    for key, value in declared.items():
        if value:
            result[key] = value
        else:
            result.pop(key, None)
    return result


def managed_hook_projection(settings: dict[str, Any]) -> dict[str, Any]:
    hooks: dict[str, Any] = {}
    for event, groups in settings.get("hooks", {}).items():
        selected = [group for group in groups if isinstance(group, dict) and managed_hook_group(group)]
        if selected:
            hooks[event] = selected
    return {"hooks": hooks}


def replace_managed_mcp_block(text: str, block: str) -> str:
    pattern = re.compile(
        rf"(?ms)^\s*{re.escape(MCP_BEGIN)}\n.*?^\s*{re.escape(MCP_END)}\n?"
    )
    stripped = pattern.sub("", text).rstrip()
    if not block.strip():
        return stripped + ("\n" if stripped else "")
    suffix = f"{MCP_BEGIN}\n{block.rstrip()}\n{MCP_END}\n"
    return (stripped + "\n\n" if stripped else "") + suffix


def parse_semantic_version(text: str) -> tuple[int, int, int] | None:
    match = re.search(r"\b(\d+)\.(\d+)\.(\d+)\b", text)
    if not match:
        return None
    return tuple(int(part) for part in match.groups())


def missing_local_command_paths(command: str, home: Path) -> list[Path]:
    """Return missing explicit local files referenced by a shell command."""
    try:
        tokens = shlex.split(command)
    except ValueError:
        return []
    missing: list[Path] = []
    for token in tokens:
        expanded = token.replace("${HOME}", str(home)).replace("$HOME", str(home))
        if expanded.startswith("~/"):
            expanded = str(home / expanded[2:])
        candidate = Path(expanded)
        if not candidate.is_absolute():
            continue
        if not (
            "$HOME" in token
            or "${HOME}" in token
            or candidate.suffix.lower() in {".py", ".sh", ".ps1"}
            or candidate.name == "_python"
        ):
            continue
        if not candidate.exists() and candidate not in missing:
            missing.append(candidate)
    return missing


class HarnessManager:
    def __init__(
        self,
        repo: Path,
        home: Path | None = None,
        state_root: Path | None = None,
        machine: str | None = None,
    ) -> None:
        self.repo = repo.resolve()
        self.home = (home or Path.home()).resolve()
        self.state_root = (
            state_root
            or expand_path(
                os.environ.get("AGENT_HARNESS_STATE", "~/.local/state/agent-harness"),
                self.home,
            )
        ).resolve()
        self.machine = machine or os.environ.get("AGENT_HARNESS_MACHINE") or "default"
        self.skills = Manager(self.repo, self.state_root, self.home)
        self.render_dir = (
            self.state_root
            / "rendered"
            / self.machine
            / (dt.datetime.now().strftime("%Y%m%dT%H%M%S") + "-" + uuid.uuid4().hex[:8])
        )
        try:
            context = render_harness.machine_context(
                self.machine, repo=self.repo, home=self.home
            )
            render_harness.write_values(
                render_harness.runtime_expected(self.render_dir, context)
            )
        except (ValueError, KeyError, tomllib.TOMLDecodeError) as error:
            raise SkillError(f"render failed: {error}") from error

    def entries(self) -> list[SurfaceEntry]:
        result = [
            SurfaceEntry(
                "claude/global",
                self.repo / "harness" / "global" / "CLAUDE.md",
                self.home / ".claude" / "CLAUDE.md",
            ),
            # Both quota scripts import quota_common as a sibling, which resolves
            # only because the dest is a symlink and Python takes sys.path[0] from
            # the resolved script dir. Keep the sources in one directory.
            SurfaceEntry(
                "claude/statusline",
                self.repo / "harness" / "quota" / "statusline.py",
                self.home / ".claude" / "statusline.py",
            ),
            SurfaceEntry(
                "claude/agent-quota",
                self.repo / "harness" / "quota" / "agent-quota.py",
                self.home / ".claude" / "agent-quota.py",
            ),
            SurfaceEntry(
                "claude/governor",
                self.repo / "harness" / "quota" / "governor.py",
                self.home / ".claude" / "governor.py",
            ),
            SurfaceEntry(
                "codex/global",
                self.repo / "harness" / "generated" / "AGENTS.md",
                self.home / ".codex" / "AGENTS.md",
            ),
            SurfaceEntry(
                "codex/hooks",
                self.render_dir / "codex-hooks.json",
                self.home / ".codex" / "hooks.json",
            ),
            # The Tabby attention hook, whose settings.json registration lives in
            # hooks.toml as an external_script under $HOME. Owning the script body
            # here is what lets probe report it missing instead of it being an
            # unowned hand-written file, which is how the glow was silently lost.
            SurfaceEntry(
                "tabby/claude-hook",
                self.repo / "packages" / "tabby-claude-status" / "hooks" / "tabby-claude-hook",
                self.home / ".local" / "bin" / "tabby-claude-hook",
            ),
        ]
        for source in sorted((self.repo / "harness" / "agents" / "claude").glob("*.md")):
            result.append(
                SurfaceEntry(
                    f"claude/agent/{source.stem}",
                    source,
                    self.home / ".claude" / "agents" / source.name,
                )
            )
        for source in sorted((self.repo / "harness" / "agents" / "codex").glob("*.toml")):
            result.append(
                SurfaceEntry(
                    f"codex/agent/{source.stem}",
                    source,
                    self.home / ".codex" / "agents" / source.name,
                )
            )
        return result

    def _new_transaction(self, operation: str) -> tuple[str, Path, dict[str, Any]]:
        transaction_id = dt.datetime.now().strftime("%Y%m%dT%H%M%S") + "-" + uuid.uuid4().hex[:8]
        txdir = self.state_root / "transactions" / transaction_id
        return transaction_id, txdir, {"id": transaction_id, "operation": operation, "actions": []}

    @staticmethod
    def _restore(actions: list[dict[str, Any]]) -> None:
        Manager._restore_actions(actions)

    @staticmethod
    def _same_content(source: Path, dest: Path) -> bool:
        try:
            return source.is_file() and dest.is_file() and source.read_bytes() == dest.read_bytes()
        except OSError:
            return False

    def _surface_status(self, entry: SurfaceEntry) -> str:
        if not lexists(entry.dest):
            return "missing"
        if entry.dest.is_symlink() and not entry.dest.exists():
            return "broken"
        if entry.dest.is_symlink() and self._same_content(entry.source, entry.dest):
            return "ok-link"
        return "drift"

    @staticmethod
    def _backup_and_write(
        dest: Path,
        text: str,
        *,
        backup: Path,
        manifest: dict[str, Any],
        mode: int | None = None,
    ) -> None:
        dest.parent.mkdir(parents=True, exist_ok=True)
        saved: Path | None = None
        if lexists(dest):
            saved = backup
            saved.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(dest), str(saved))
        manifest["actions"].append({"dest": str(dest), "backup": str(saved) if saved else None})
        temporary = dest.parent / f".{dest.name}.write-{uuid.uuid4().hex[:8]}"
        temporary.write_text(text, encoding="utf-8")
        if mode is not None:
            temporary.chmod(mode)
        os.replace(temporary, dest)

    def _mutable_expected(
        self,
    ) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any], str, list[str]]:
        claude_hooks = read_json(self.render_dir / "claude-hooks.json", {"hooks": {}})
        claude_settings = read_json(self.render_dir / "claude-settings.json", {})
        claude_mcp = read_json(self.render_dir / "claude-mcp.json", {"mcpServers": {}})
        codex_mcp = (self.render_dir / "codex-mcp.toml").read_text(encoding="utf-8")
        manifest = read_json(self.render_dir / "manifest.json", {})
        return claude_hooks, claude_settings, claude_mcp, codex_mcp, manifest.get("managed_mcp", [])

    def install_surfaces(self, *, replace: bool, dry_run: bool) -> tuple[str | None, list[str]]:
        entries = self.entries()
        for entry in entries:
            if not entry.source.is_file():
                raise SkillError(f"surface source missing: {entry.source}")
            if self._surface_status(entry) == "ok-link":
                continue
            if lexists(entry.dest) and not replace:
                raise SkillError(f"collision: {entry.dest}; rerun with --replace")

        claude_hooks, claude_settings, claude_mcp, codex_mcp, managed_mcp = self._mutable_expected()
        settings_path = self.home / ".claude" / "settings.json"
        settings = read_json(settings_path, {})
        merged_settings = merge_settings(merge_hooks(settings, claude_hooks), claude_settings)
        settings_changed = merged_settings != settings

        claude_state_path = self.home / ".claude.json"
        claude_state = read_json(claude_state_path, {})
        merged_claude_state = json.loads(json.dumps(claude_state))
        mcp_changed = False
        if managed_mcp:
            servers = merged_claude_state.setdefault("mcpServers", {})
            for name in managed_mcp:
                desired = claude_mcp["mcpServers"][name]
                if name in servers and servers[name] != desired and not replace:
                    raise SkillError(f"Claude MCP collision: {name}; rerun with --replace")
                if servers.get(name) != desired:
                    servers[name] = desired
                    mcp_changed = True

        codex_config_path = self.home / ".codex" / "config.toml"
        codex_config = codex_config_path.read_text(encoding="utf-8") if codex_config_path.is_file() else ""
        merged_codex_config = replace_managed_mcp_block(codex_config, codex_mcp)
        codex_mcp_changed = merged_codex_config != codex_config
        try:
            if merged_codex_config.strip():
                tomllib.loads(merged_codex_config)
        except tomllib.TOMLDecodeError as error:
            raise SkillError(f"Codex MCP merge produced invalid TOML: {error}") from error

        messages = [
            f"OK {entry.label} already linked"
            if self._surface_status(entry) == "ok-link"
            else f"LINK {entry.label} -> {entry.source}"
            for entry in entries
        ]
        messages.append("MERGE claude/settings" if settings_changed else "OK claude/settings")
        if managed_mcp:
            messages.append("MERGE claude MCP" if mcp_changed else "OK claude MCP")
            messages.append("MERGE codex MCP" if codex_mcp_changed else "OK codex MCP")
        if dry_run:
            return None, messages

        transaction_id, txdir, manifest = self._new_transaction("install-surfaces")
        try:
            for entry in entries:
                if self._surface_status(entry) == "ok-link":
                    continue
                entry.dest.parent.mkdir(parents=True, exist_ok=True)
                backup = None
                if lexists(entry.dest):
                    backup = txdir / "backups" / entry.label
                    backup.parent.mkdir(parents=True, exist_ok=True)
                    shutil.move(str(entry.dest), str(backup))
                manifest["actions"].append(
                    {"dest": str(entry.dest), "backup": str(backup) if backup else None}
                )
                temporary = entry.dest.parent / f".{entry.dest.name}.link-{uuid.uuid4().hex[:8]}"
                os.symlink(entry.source, temporary)
                os.replace(temporary, entry.dest)
            if settings_changed:
                self._backup_and_write(
                    settings_path,
                    json.dumps(merged_settings, ensure_ascii=False, indent=2) + "\n",
                    backup=txdir / "backups" / "claude" / "settings.json",
                    manifest=manifest,
                )
            if mcp_changed:
                self._backup_and_write(
                    claude_state_path,
                    json.dumps(merged_claude_state, ensure_ascii=False, indent=2) + "\n",
                    backup=txdir / "backups" / "claude" / "state.json",
                    manifest=manifest,
                    mode=0o600,
                )
            if codex_mcp_changed:
                self._backup_and_write(
                    codex_config_path,
                    merged_codex_config,
                    backup=txdir / "backups" / "codex" / "config.toml",
                    manifest=manifest,
                    mode=0o600,
                )
            txdir.mkdir(parents=True, exist_ok=True)
            (txdir / "manifest.json").write_text(
                json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
            )
            return transaction_id, messages
        except Exception:
            self._restore(manifest["actions"])
            raise

    def install(self, *, replace: bool, retire_legacy: bool, dry_run: bool) -> tuple[str | None, list[str]]:
        render = subprocess.run(
            [sys.executable, str(self.repo / "scripts" / "render_harness.py"), "--check"],
            text=True,
            capture_output=True,
            check=False,
        )
        if render.returncode:
            raise SkillError("generated harness is stale; run scripts/render_harness.py")
        validation = self.skills.validate()
        if validation:
            raise SkillError("skill validation failed: " + json.dumps(validation, ensure_ascii=False))
        skill_tx, skill_messages = self.skills.install(
            replace=replace,
            retire_legacy=retire_legacy,
            dry_run=dry_run,
        )
        try:
            surface_tx, surface_messages = self.install_surfaces(replace=replace, dry_run=dry_run)
        except Exception:
            if skill_tx:
                self.skills.rollback(skill_tx)
            raise
        if dry_run:
            return None, skill_messages + surface_messages
        group_id = dt.datetime.now().strftime("%Y%m%dT%H%M%S") + "-" + uuid.uuid4().hex[:8]
        group = {"id": group_id, "skill_transaction": skill_tx, "surface_transaction": surface_tx}
        path = self.state_root / "groups" / f"{group_id}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(group, indent=2) + "\n", encoding="utf-8")
        return group_id, skill_messages + surface_messages

    def rollback(self, group_id: str) -> list[str]:
        path = self.state_root / "groups" / f"{group_id}.json"
        if not path.is_file():
            raise SkillError(f"harness transaction not found: {group_id}")
        group = json.loads(path.read_text(encoding="utf-8"))
        if group.get("rolled_back"):
            raise SkillError(f"harness transaction already rolled back: {group_id}")
        messages: list[str] = []
        for key in ("surface_transaction", "skill_transaction"):
            if group.get(key):
                messages.extend(self.skills.rollback(group[key]))
        group["rolled_back"] = dt.datetime.now(dt.timezone.utc).isoformat()
        path.write_text(json.dumps(group, indent=2) + "\n", encoding="utf-8")
        return messages

    def audit(self) -> list[dict[str, str]]:
        rows = self.skills.audit()
        for entry in self.entries():
            rows.append({"target": "surface", "name": entry.label, "status": self._surface_status(entry)})
        claude_hooks, claude_settings, claude_mcp, codex_mcp, managed_mcp = self._mutable_expected()
        settings = read_json(self.home / ".claude" / "settings.json", {})
        hook_status = "ok-merge" if managed_hook_projection(settings) == claude_hooks else "drift"
        rows.append({"target": "surface", "name": "claude/settings-hooks", "status": hook_status})
        # A row per declared key, not one for the file: a seized statusLine and
        # an injected env are different incidents, and the row has to name which.
        for key, declared in claude_settings.items():
            status = "ok-merge" if settings_key_matches(settings, key, declared) else "drift"
            rows.append({"target": "surface", "name": f"claude/settings-{key}", "status": status})
        if managed_mcp:
            state = read_json(self.home / ".claude.json", {})
            desired = claude_mcp.get("mcpServers", {})
            actual = state.get("mcpServers", {})
            status = "ok-merge" if all(actual.get(name) == desired[name] for name in managed_mcp) else "drift"
            rows.append({"target": "surface", "name": "claude/mcp", "status": status})
            codex_text = (self.home / ".codex" / "config.toml").read_text(encoding="utf-8") if (self.home / ".codex" / "config.toml").is_file() else ""
            status = "ok-merge" if replace_managed_mcp_block("", codex_mcp).strip() in codex_text else "drift"
            rows.append({"target": "surface", "name": "codex/mcp", "status": status})
        else:
            rows.append({"target": "surface", "name": "mcp", "status": "not-managed"})
        return rows

    def probe(self, *, check_binaries: bool = False) -> list[str]:
        failures: list[str] = []
        for path in (
            self.home / ".claude" / "CLAUDE.md",
            self.home / ".codex" / "AGENTS.md",
            self.home / ".codex" / "hooks.json",
        ):
            if not path.is_file():
                failures.append(f"missing {path}")
        try:
            claude_settings = read_json(self.home / ".claude" / "settings.json", {})
            read_json(self.home / ".codex" / "hooks.json", {})
            config = self.home / ".codex" / "config.toml"
            if config.is_file() and config.read_text(encoding="utf-8").strip():
                tomllib.loads(config.read_text(encoding="utf-8"))
        except (SkillError, tomllib.TOMLDecodeError) as error:
            failures.append(str(error))
            claude_settings = {}
        status_line = claude_settings.get("statusLine")
        if isinstance(status_line, dict) and status_line.get("type") == "command":
            command = status_line.get("command")
            if not isinstance(command, str) or not command.strip():
                failures.append("claude statusLine command is empty")
            else:
                sample = json.dumps(
                    {
                        "model": {"display_name": "harness-probe"},
                        "workspace": {"current_dir": str(self.repo)},
                        "context_window": {"used_percentage": 0},
                    }
                )
                try:
                    result = subprocess.run(
                        command,
                        shell=True,
                        executable="/bin/sh",
                        input=sample,
                        text=True,
                        capture_output=True,
                        check=False,
                        timeout=5,
                        env={**os.environ, "HOME": str(self.home)},
                    )
                    if result.returncode:
                        detail = (result.stderr or result.stdout).strip().splitlines()
                        suffix = f": {detail[0]}" if detail else ""
                        failures.append(
                            f"claude statusLine command failed with {result.returncode}{suffix}"
                        )
                except subprocess.TimeoutExpired:
                    failures.append("claude statusLine command timed out after 5 seconds")
        for event, groups in claude_settings.get("hooks", {}).items():
            for group in groups if isinstance(groups, list) else []:
                if not isinstance(group, dict):
                    continue
                for hook in group.get("hooks", []):
                    if not isinstance(hook, dict) or hook.get("type") != "command":
                        continue
                    command = hook.get("command")
                    if not isinstance(command, str):
                        continue
                    for path in missing_local_command_paths(command, self.home):
                        failures.append(f"claude {event} hook references missing {path}")
        bad = [row for row in self.audit() if row["status"] not in GOOD_STATUSES]
        failures.extend(f"{row['target']}/{row['name']}={row['status']}" for row in bad)
        if check_binaries:
            for command in ("claude", "codex"):
                result = subprocess.run([command, "--version"], text=True, capture_output=True, check=False)
                if result.returncode:
                    failures.append(f"{command} --version failed")
                    continue
                if command == "codex":
                    version = parse_semantic_version(result.stdout + result.stderr)
                    if version is None:
                        failures.append("could not parse codex version")
                    elif version < MIN_CODEX_VERSION:
                        required = ".".join(str(part) for part in MIN_CODEX_VERSION)
                        actual = ".".join(str(part) for part in version)
                        failures.append(
                            f"codex {actual} is older than required {required}; "
                            "upgrade Codex so hooks and configured models work"
                        )
        return failures


def git_sync(repo: Path, action: str, dry_run: bool) -> list[str]:
    repo = repo.resolve()
    status = subprocess.run(
        ["git", "status", "--porcelain"], cwd=repo, text=True, capture_output=True, check=True
    ).stdout
    branch = subprocess.run(
        ["git", "branch", "--show-current"], cwd=repo, text=True, capture_output=True, check=True
    ).stdout.strip()
    if action == "status":
        return [f"branch={branch}", f"dirty={'yes' if status else 'no'}"]
    if status:
        raise SkillError("sync requires a clean worktree")
    command = ["git", "pull", "--ff-only"] if action == "pull" else ["git", "push"]
    if dry_run:
        return ["DRY-RUN " + " ".join(command)]
    result = subprocess.run(command, cwd=repo, text=True, capture_output=True, check=False)
    if result.returncode:
        raise SkillError((result.stderr or result.stdout).strip())
    return [(result.stdout or result.stderr).strip() or "OK"]


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(description=__doc__)
    result.add_argument("--repo", type=Path, default=Path(__file__).resolve().parents[1])
    result.add_argument("--home", type=Path)
    result.add_argument("--state-root", type=Path)
    result.add_argument("--machine")
    sub = result.add_subparsers(dest="command", required=True)
    install = sub.add_parser("install")
    install.add_argument("--replace", action="store_true")
    install.add_argument("--retire-legacy", action="store_true")
    install.add_argument("--dry-run", action="store_true")
    sub.add_parser("audit")
    rollback = sub.add_parser("rollback")
    rollback.add_argument("transaction_id")
    doctor = sub.add_parser("doctor")
    doctor.add_argument("--source-only", action="store_true")
    probe = sub.add_parser("probe")
    probe.add_argument("--check-binaries", action="store_true")
    sync = sub.add_parser("sync")
    sync.add_argument("action", choices=("status", "pull", "push"))
    sync.add_argument("--dry-run", action="store_true")
    return result


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    try:
        if args.command == "sync":
            print("\n".join(git_sync(args.repo, args.action, args.dry_run)))
            return 0
        manager = HarnessManager(args.repo, args.home, args.state_root, args.machine)
        if args.command == "install":
            txid, messages = manager.install(
                replace=args.replace,
                retire_legacy=args.retire_legacy,
                dry_run=args.dry_run,
            )
            print("\n".join(messages))
            if txid:
                print(f"transaction={txid}")
        elif args.command == "audit":
            rows = manager.audit()
            for row in rows:
                print(" ".join(f"{key}={value}" for key, value in row.items()))
            if any(row["status"] not in GOOD_STATUSES for row in rows):
                return 1
        elif args.command == "rollback":
            print("\n".join(manager.rollback(args.transaction_id)))
        elif args.command == "doctor":
            render = subprocess.run(
                [sys.executable, str(manager.repo / "scripts" / "render_harness.py"), "--check"],
                check=False,
            )
            if render.returncode:
                return render.returncode
            validation = manager.skills.validate()
            if validation:
                print(json.dumps(validation, ensure_ascii=False, indent=2), file=sys.stderr)
                return 1
            if args.source_only:
                print("SOURCE valid")
                return 0
            rows = manager.audit()
            counts: dict[str, int] = {}
            for row in rows:
                counts[row["status"]] = counts.get(row["status"], 0) + 1
            print("AUDIT " + " ".join(f"{key}={value}" for key, value in sorted(counts.items())))
            if any(row["status"] not in GOOD_STATUSES for row in rows):
                return 1
        elif args.command == "probe":
            failures = manager.probe(check_binaries=args.check_binaries)
            if failures:
                print("\n".join(f"FAIL {failure}" for failure in failures), file=sys.stderr)
                return 1
            print("PROBE ok")
        return 0
    except (SkillError, subprocess.CalledProcessError, FileNotFoundError) as error:
        print(f"ERROR {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
