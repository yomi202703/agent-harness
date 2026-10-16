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
import tempfile
import tomllib
import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import render_harness
from skillctl import Manager, SkillError, expand_path, lexists
import skill_policy
from mutation_guard import (
    atomic_write_json,
    atomic_write_text,
    fingerprint,
    fingerprints_agree,
    mutation_lock,
)


GOOD_STATUSES = {"ok-link", "ok-copy", "ok-merge", "ok-disabled", "ok-policy", "not-managed"}
MCP_BEGIN = "# BEGIN agent-harness managed MCP"
MCP_END = "# END agent-harness managed MCP"
MIN_CODEX_VERSION = (0, 144, 4)
ENV_REFERENCE = re.compile(r"\{env:([A-Za-z_][A-Za-z0-9_]*)\}")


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


def merge_settings(
    settings: dict[str, Any], declared: dict[str, Any]
) -> dict[str, Any]:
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
        selected = [
            group
            for group in groups
            if isinstance(group, dict) and managed_hook_group(group)
        ]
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


def env_references(value: Any) -> set[str]:
    if isinstance(value, str):
        match = ENV_REFERENCE.fullmatch(value)
        return {match.group(1)} if match else set()
    if isinstance(value, dict):
        return (
            set().union(*(env_references(item) for item in value.values()))
            if value
            else set()
        )
    if isinstance(value, list):
        return (
            set().union(*(env_references(item) for item in value)) if value else set()
        )
    return set()


class HarnessManager:
    def __init__(
        self,
        repo: Path,
        home: Path | None = None,
        state_root: Path | None = None,
        machine: str | None = None,
        render_runtime: bool = True,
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
        if render_runtime:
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
            # The Tabby attention hook was declared here until 2026-07-30.
            # Tabby is gone from this fleet; its records are in
            # docs/archive/tabby-retirement-2026-07/.
        ]
        for source in sorted(
            (self.repo / "harness" / "agents" / "claude").glob("*.md")
        ):
            result.append(
                SurfaceEntry(
                    f"claude/agent/{source.stem}",
                    source,
                    self.home / ".claude" / "agents" / source.name,
                )
            )
        for source in sorted(
            (self.repo / "harness" / "agents" / "codex").glob("*.toml")
        ):
            result.append(
                SurfaceEntry(
                    f"codex/agent/{source.stem}",
                    source,
                    self.home / ".codex" / "agents" / source.name,
                )
            )
        return result

    def _new_transaction(self, operation: str) -> tuple[str, Path, dict[str, Any]]:
        transaction_id = (
            dt.datetime.now().strftime("%Y%m%dT%H%M%S") + "-" + uuid.uuid4().hex[:8]
        )
        txdir = self.state_root / "transactions" / transaction_id
        return (
            transaction_id,
            txdir,
            {"id": transaction_id, "operation": operation, "actions": []},
        )

    @staticmethod
    def _restore(actions: list[dict[str, Any]]) -> None:
        Manager._restore_actions(actions)

    @staticmethod
    def _same_content(source: Path, dest: Path) -> bool:
        try:
            return (
                source.is_file()
                and dest.is_file()
                and source.read_bytes() == dest.read_bytes()
            )
        except OSError:
            return False

    def _surface_status(self, entry: SurfaceEntry) -> str:
        if not lexists(entry.dest):
            return "missing"
        if entry.dest.is_symlink() and not entry.dest.exists():
            return "broken"
        if entry.dest.is_symlink():
            if entry.label == "codex/hooks":
                # Each manager renders into a new immutable version directory.
                # Its target path changes on every audit, while equal bytes mean
                # the installed version is still exactly the desired hooks.
                return (
                    "ok-link"
                    if self._same_content(entry.source, entry.dest)
                    else "drift"
                )
            if entry.dest.resolve() == entry.source.resolve():
                return "ok-link"
        return "drift"

    @staticmethod
    def _backup_and_write(
        dest: Path,
        text: str,
        *,
        backup: Path,
        manifest: dict[str, Any],
        manifest_path: Path,
        mode: int | None = None,
    ) -> None:
        dest.parent.mkdir(parents=True, exist_ok=True)
        saved: Path | None = None
        preimage = fingerprint(dest)
        if lexists(dest):
            saved = backup
            saved.parent.mkdir(parents=True, exist_ok=True)
        manifest["actions"].append(
            {
                "dest": str(dest),
                "backup": str(saved) if saved else None,
                "preimage": preimage,
            }
        )
        atomic_write_json(manifest_path, manifest)
        if saved is not None:
            shutil.move(str(dest), str(saved))
        temporary = dest.parent / f".{dest.name}.write-{uuid.uuid4().hex[:8]}"
        temporary.write_text(text, encoding="utf-8")
        if mode is not None:
            temporary.chmod(mode)
        os.replace(temporary, dest)
        manifest["actions"][-1]["postimage"] = fingerprint(dest)
        atomic_write_json(manifest_path, manifest)

    def _mutable_expected(
        self,
    ) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any], str, list[str]]:
        claude_hooks = read_json(self.render_dir / "claude-hooks.json", {"hooks": {}})
        claude_settings = read_json(self.render_dir / "claude-settings.json", {})
        claude_mcp = read_json(self.render_dir / "claude-mcp.json", {"mcpServers": {}})
        codex_mcp = (self.render_dir / "codex-mcp.toml").read_text(encoding="utf-8")
        manifest = read_json(self.render_dir / "manifest.json", {})
        return (
            claude_hooks,
            claude_settings,
            claude_mcp,
            codex_mcp,
            manifest.get("managed_mcp", []),
        )

    @property
    def managed_state_path(self) -> Path:
        # These destinations are per-user, not per renderer overlay. One shared
        # ownership record prevents a machine-name change from orphaning entries.
        return self.state_root / "managed" / "surfaces.json"

    def _desired_managed_paths(
        self, entries: list[SurfaceEntry], context=None
    ) -> dict[str, dict[str, str]]:
        desired = {
            str(entry.dest): {"kind": "symlink", "target": str(entry.source)}
            for entry in entries
        }
        context = context or self.skills.identity_context({})
        for skill in context.current:
            if not skill.enabled:
                continue
            for target_name in context.roots:
                dest = skill.discovery_dir(target_name)
                desired[str(dest)] = {"kind": "symlink", "target": str(skill.current_source)}
        return desired

    def _managed_path_allowed(
        self, path: Path, previously_managed: Iterable[Path] = ()
    ) -> bool:
        """Is this a directory the harness itself puts files in?

        `previously_managed` carries the parents of paths recorded in managed
        state. Without it the roots came only from entries that still exist, so
        removing the last entry under a directory removed the authority to
        clean that directory: whatever the harness had installed there could
        never be retired. `tabby/claude-hook` was the only entry under
        ~/.local/bin and hit exactly that. Widening to what was managed before
        keeps the guard's meaning, since the harness had to have placed a file
        there for it to be in the record at all.
        """
        roots = [
            *self.skills.targets.values(),
            self.home / ".claude" / "agents",
            self.home / ".codex" / "agents",
            *previously_managed,
        ]
        roots.extend(entry.dest.parent for entry in self.entries())
        absolute = Path(os.path.abspath(path))
        return any(absolute != root and root in absolute.parents for root in roots)

    def install_surfaces(
        self, *, replace: bool, dry_run: bool, group_id: str | None = None, context=None
    ) -> tuple[str | None, list[str]]:
        entries = self.entries()
        previous_managed = read_json(
            self.managed_state_path, {"paths": {}, "claude_mcp": {}}
        )
        context = context or self.skills.identity_context(previous_managed)
        desired_paths = self._desired_managed_paths(entries, context)
        managed_roots = [
            Path(raw).parent for raw in previous_managed.get("paths", {})
        ]
        stale_paths: list[Path] = []
        for raw_path, expected in previous_managed.get("paths", {}).items():
            if raw_path in desired_paths:
                continue
            path = Path(raw_path)
            if not self._managed_path_allowed(path, managed_roots):
                raise SkillError(f"refusing unsafe managed retirement path: {path}")
            if lexists(path) and not fingerprints_agree(
                path, fingerprint(path), expected
            ):
                raise SkillError(f"managed retirement collision: {path}")
            if lexists(path):
                stale_paths.append(path)
        for entry in entries:
            if not entry.source.is_file():
                raise SkillError(f"surface source missing: {entry.source}")
            if self._surface_status(entry) == "ok-link":
                continue
            if lexists(entry.dest) and not replace:
                raise SkillError(f"collision: {entry.dest}; rerun with --replace")

        claude_hooks, claude_settings, claude_mcp, codex_mcp, managed_mcp = (
            self._mutable_expected()
        )
        missing_env = sorted(
            name for name in env_references(claude_mcp) if name not in os.environ
        )
        if missing_env:
            raise SkillError(
                "undefined MCP environment references: " + ", ".join(missing_env)
            )
        settings_path = skill_policy.client('claude').path(self.home)
        settings = read_json(settings_path, {})
        merged_settings = merge_settings(
            merge_hooks(settings, claude_hooks), claude_settings
        )
        skill_modes = {name: mode for name, mode in previous_managed.get('claude_skill_modes', {}).items()
                       if name in self.skills.skills}
        for skill in self.skills.skills.values():
            mode = settings.get('skillOverrides', {}).get(skill.name)
            if mode and mode != 'off':
                skill_modes[skill.name] = mode
            elif mode is None and skill.enabled:
                skill_modes.pop(skill.name, None)
        claude_state_path = self.home / ".claude.json"
        claude_state = read_json(claude_state_path, {})
        merged_claude_state = json.loads(json.dumps(claude_state))
        mcp_changed = False
        previous_mcp = previous_managed.get("claude_mcp", {})
        servers = merged_claude_state.setdefault("mcpServers", {})
        for name, expected in previous_mcp.items():
            if name in managed_mcp:
                continue
            if name in servers and servers[name] != expected:
                raise SkillError(f"Claude MCP retirement collision: {name}")
            if name in servers:
                del servers[name]
                mcp_changed = True
        if managed_mcp:
            for name in managed_mcp:
                desired = claude_mcp["mcpServers"][name]
                if name in servers and servers[name] != desired and not replace:
                    raise SkillError(
                        f"Claude MCP collision: {name}; rerun with --replace"
                    )
                if servers.get(name) != desired:
                    servers[name] = desired
                    mcp_changed = True

        codex_config_path = skill_policy.client('codex').path(self.home)
        codex_config = (
            codex_config_path.read_text(encoding="utf-8")
            if codex_config_path.is_file()
            else ""
        )
        merged_codex_config = replace_managed_mcp_block(codex_config, codex_mcp)
        native_plans = skill_policy.native_plans(
            context, skill_modes,
            documents={'claude': merged_settings, 'codex': merged_codex_config},
            originals={'claude': settings, 'codex': codex_config},
        )
        merged_codex_config = next((plan.after for plan in native_plans
                                    if plan.client.name == 'codex' and not plan.local), codex_config)
        try:
            if merged_codex_config.strip():
                tomllib.loads(merged_codex_config)
        except tomllib.TOMLDecodeError as error:
            raise SkillError(
                f"Codex configuration merge produced invalid TOML: {error}"
            ) from error

        messages = [
            f"OK {entry.label} already linked"
            if self._surface_status(entry) == "ok-link"
            else f"LINK {entry.label} -> {entry.source}"
            for entry in entries
        ]
        messages.extend(f"RETIRE managed {path}" for path in stale_paths)
        messages.extend(f'{"MERGE" if plan.changed else "OK"} {plan.client.name}/{"local switches" if plan.local else "settings"}'
                        for plan in native_plans)
        if managed_mcp:
            messages.append("MERGE claude MCP" if mcp_changed else "OK claude MCP")
        if dry_run:
            return None, messages

        transaction_id, txdir, manifest = self._new_transaction("install-surfaces")
        if group_id:
            manifest["group_id"] = group_id
        manifest["status"] = "prepared"
        atomic_write_json(txdir / "manifest.json", manifest)
        try:
            for index, stale in enumerate(stale_paths):
                backup = txdir / "backups" / "retired" / str(index)
                backup.parent.mkdir(parents=True, exist_ok=True)
                action = {
                    "dest": str(stale),
                    "backup": str(backup),
                    "preimage": fingerprint(stale),
                }
                manifest["actions"].append(action)
                atomic_write_json(txdir / "manifest.json", manifest)
                shutil.move(str(stale), str(backup))
                action["postimage"] = fingerprint(stale)
                atomic_write_json(txdir / "manifest.json", manifest)
            for entry in entries:
                if self._surface_status(entry) == "ok-link":
                    continue
                entry.dest.parent.mkdir(parents=True, exist_ok=True)
                backup = None
                preimage = fingerprint(entry.dest)
                if lexists(entry.dest):
                    backup = txdir / "backups" / entry.label
                    backup.parent.mkdir(parents=True, exist_ok=True)
                manifest["actions"].append(
                    {
                        "dest": str(entry.dest),
                        "backup": str(backup) if backup else None,
                        "preimage": preimage,
                    }
                )
                atomic_write_json(txdir / "manifest.json", manifest)
                if backup is not None:
                    shutil.move(str(entry.dest), str(backup))
                temporary = (
                    entry.dest.parent
                    / f".{entry.dest.name}.link-{uuid.uuid4().hex[:8]}"
                )
                os.symlink(entry.source, temporary)
                os.replace(temporary, entry.dest)
                manifest["actions"][-1]["postimage"] = fingerprint(entry.dest)
                atomic_write_json(txdir / "manifest.json", manifest)
            if mcp_changed:
                self._backup_and_write(
                    claude_state_path,
                    json.dumps(merged_claude_state, ensure_ascii=False, indent=2)
                    + "\n",
                    backup=txdir / "backups" / "claude" / "state.json",
                    manifest=manifest,
                    manifest_path=txdir / "manifest.json",
                    mode=0o600,
                )
            for index, plan in enumerate(native_plans):
                if plan.changed:
                    self._backup_and_write(
                        plan.path, plan.client.serialize(plan.after),
                        backup=txdir / 'backups/native' / str(index),
                        manifest=manifest, manifest_path=txdir / 'manifest.json', mode=0o600,
                    )
            # Keep previous ownership until the same projection observes no
            # remaining native changes, including retired and moved aliases.
            drift = [row for row in skill_policy.audit_native(context) if row['status'] != 'ok-policy']
            if drift:
                raise SkillError('native policy did not converge: ' + json.dumps(drift))
            managed_state = {
                "version": 1,
                "machine": self.machine,
                "paths": desired_paths,
                "claude_mcp": claude_mcp.get("mcpServers", {}),
                "claude_skill_modes": skill_modes,
                "managed_skills": context.ledger(),
                "skill_discovery": context.discovery_ledger(),
                "skill_history": context.history_ledger(),
            }
            desired_managed_text = (
                json.dumps(managed_state, ensure_ascii=False, indent=2) + "\n"
            )
            current_managed_text = (
                self.managed_state_path.read_text(encoding="utf-8")
                if self.managed_state_path.is_file()
                else ""
            )
            if current_managed_text != desired_managed_text:
                self._backup_and_write(
                    self.managed_state_path,
                    desired_managed_text,
                    backup=txdir / "backups" / "managed-state.json",
                    manifest=manifest,
                    manifest_path=txdir / "manifest.json",
                    mode=0o600,
                )
            manifest["status"] = "committed"
            atomic_write_json(txdir / "manifest.json", manifest)
            return transaction_id, messages
        except Exception:
            self._restore(manifest["actions"])
            manifest["status"] = "failed-restored"
            manifest["rolled_back"] = dt.datetime.now(dt.timezone.utc).isoformat()
            atomic_write_json(txdir / "manifest.json", manifest)
            raise

    def _prepare_group(self, *, dry_run: bool = False, registry_edit: dict | None = None) -> dict:
        group = {
            'id': dt.datetime.now().strftime('%Y%m%dT%H%M%S') + '-' + uuid.uuid4().hex[:8],
            'status': 'dry-run' if dry_run else 'prepared',
            'skill_transaction': None,
            'surface_transaction': None,
        }
        if registry_edit:
            group['registry_edit'] = registry_edit
        if not dry_run:
            atomic_write_json(self.state_root / 'groups' / f"{group['id']}.json", group)
        return group

    def _apply_registry(self, original: str, proposed: str):
        path = self.repo / 'registry.toml'
        if path.read_text() != original:
            raise SkillError('registry changed while preparing the skill operation')
        # Durable recovery record precedes the first source mutation, including
        # constructor/render/validation failures and process death in those stages.
        group = self._prepare_group(registry_edit={'path': str(path), 'before': original, 'after': proposed})
        try:
            atomic_write_text(path, proposed, mode=path.stat().st_mode & 0o777)
            self.skills = Manager(self.repo, self.state_root, self.home)
            return self.install(replace=True, retire_legacy=True, dry_run=False, prepared_group=group)
        except Exception:
            self.recover_incomplete_groups()
            raise

    def install(
        self, *, replace: bool, retire_legacy: bool, dry_run: bool, prepared_group: dict | None = None
    ) -> tuple[str | None, list[str]]:
        render = subprocess.run(
            [
                sys.executable,
                str(self.repo / "scripts" / "render_harness.py"),
                "--check",
            ],
            text=True,
            capture_output=True,
            check=False,
        )
        if render.returncode:
            raise SkillError(
                "generated harness is stale; run scripts/render_harness.py"
            )
        validation = self.skills.validate()
        if validation:
            raise SkillError(
                "skill validation failed: " + json.dumps(validation, ensure_ascii=False)
            )
        context = self.skills.identity_context()
        group = prepared_group or self._prepare_group(dry_run=dry_run)
        group_id = group['id']
        path = self.state_root / "groups" / f"{group_id}.json"
        try:
            skill_tx, skill_messages = self.skills.install(
                replace=replace,
                retire_legacy=retire_legacy,
                dry_run=dry_run,
                group_id=None if dry_run else group_id,
                context=context,
            )
            if not dry_run:
                group["skill_transaction"] = skill_tx
                group["status"] = "skills-committed"
                atomic_write_json(path, group)
            surface_tx, surface_messages = self.install_surfaces(
                replace=replace, dry_run=dry_run, group_id=None if dry_run else group_id, context=context
            )
            if not dry_run:
                group['surface_transaction'] = surface_tx
                group['status'] = 'surfaces-committed'
                atomic_write_json(path, group)
            hooks_messages = self._install_global_hooks(dry_run=dry_run, group=group)
            if dry_run:
                return None, skill_messages + surface_messages + hooks_messages
            group['status'] = 'committed'
            atomic_write_json(path, group)
            return group_id, skill_messages + surface_messages + hooks_messages
        except Exception:
            if not dry_run:
                self.recover_incomplete_groups()
            raise

    def _global_hooks_config(self, action: dict, *args: str) -> subprocess.CompletedProcess:
        # An explicit file keeps rollback bound to the original mutation even
        # if global selectors or candidate file existence have since changed.
        return subprocess.run(
            ['git', 'config', '--file', action['config_file'], *args], cwd=self.repo,
            text=True, capture_output=True, check=False,
        )

    def _global_hooks_values(self, action: dict) -> list[str]:
        result = self._global_hooks_config(action, '--null', '--get-all', 'core.hooksPath')
        if result.returncode == 1:
            return []
        if result.returncode:
            raise SkillError('cannot read global core.hooksPath')
        return result.stdout.removesuffix('\0').split('\0')

    def _global_hooks_entries(self, action: dict) -> list[tuple[str, str]]:
        result = self._global_hooks_config(
            action, '--includes', '--show-origin', '--null', '--get-all', 'core.hooksPath'
        )
        if result.returncode == 1:
            return []
        if result.returncode:
            raise SkillError('cannot read included global core.hooksPath')
        fields = result.stdout.removesuffix('\0').split('\0')
        if len(fields) % 2:
            raise SkillError('invalid Git configuration origin output')
        return list(zip(fields[::2], fields[1::2]))

    def _install_global_hooks(self, *, dry_run: bool, group: dict) -> list[str]:
        """Point global core.hooksPath at this repo's dispatcher if unset.

        A foreign value is left alone even with --replace. replace overwrites
        collisions at managed surface destinations and same-name MCP servers.
        Only a value written by this group is journaled and restorable.
        """
        desired = self.repo / "scripts" / "git-hooks-global"
        # Git's --global write target can change when ~/.gitconfig appears.
        # Pin the actual file once, then use that same file for every action.
        explicit = os.environ.get('GIT_CONFIG_GLOBAL')
        if explicit is not None:
            if not explicit:
                raise SkillError('GIT_CONFIG_GLOBAL must name a configuration file')
            config_file = Path(explicit)
            global_files = [config_file]
        else:
            home = Path(os.environ['HOME'])
            config_file = home / '.gitconfig'
            xdg = Path(os.environ.get('XDG_CONFIG_HOME') or home / '.config') / 'git/config'
            global_files = [xdg, config_file]
            if not config_file.exists() and xdg.exists():
                config_file = xdg
        action = {'config_file': str(config_file.resolve())}
        values = self._global_hooks_values(action)
        # Git's effective global state can also come from its other global
        # file. Preserve that foreign setting even when the write target has
        # no key of its own (some Git versions' --global query omits it).
        global_values = []
        for path in dict.fromkeys(str(path.resolve()) for path in global_files):
            for origin, value in self._global_hooks_entries({'config_file': path}):
                if not origin.startswith('file:') or Path(origin[5:]).resolve() != Path(path):
                    return ['HOOKS-FOREIGN included core.hooksPath']
                global_values.append(value)
        if len(global_values) > 1:
            return ['HOOKS-FOREIGN multiple global core.hooksPath values']
        current = global_values[0] if global_values else ''
        if not current:
            if not dry_run:
                action.update(before=values, after=[str(desired)])
                group['global_hooks_edit'] = action
                atomic_write_json(self.state_root / 'groups' / f"{group['id']}.json", group)
                self._global_hooks_config(action, '--replace-all', 'core.hooksPath', str(desired)).check_returncode()
            return [f"LINK git-hooks-global -> {desired}"]
        current_path = Path(os.path.expanduser(current))
        if current_path.is_absolute() and current_path.resolve() == desired.resolve():
            return ["OK git-hooks-global already wired"]
        return [f"HOOKS-FOREIGN {current}"]

    def _check_global_hooks_rollback(self, group: dict) -> None:
        action = group.get('global_hooks_edit')
        if action and self._global_hooks_values(action) not in (action['before'], action['after']):
            raise SkillError('global hooks rollback conflict: core.hooksPath changed after installation')

    def _restore_global_hooks(self, group: dict) -> list[str]:
        action = group.get('global_hooks_edit')
        if not action or self._global_hooks_values(action) == action['before']:
            return []
        self._check_global_hooks_rollback(group)
        if action['before']:
            result = self._global_hooks_config(action, '--replace-all', 'core.hooksPath', action['before'][0])
        else:
            result = self._global_hooks_config(action, '--unset-all', 'core.hooksPath')
        result.check_returncode()
        return ['RESTORED global core.hooksPath']

    def recover_incomplete_groups(self) -> list[str]:
        """Restore mutations left by a process that died before group commit."""
        messages: list[str] = []
        groups_dir = self.state_root / "groups"
        if not groups_dir.is_dir():
            return messages
        for path in sorted(groups_dir.glob("*.json")):
            group = read_json(path, {})
            # Version-0 groups were written only after both child transactions
            # committed. Their missing status therefore means committed, not
            # interrupted. Recovery applies only to the new prepared-first form.
            if "status" not in group:
                continue
            if group.get("status") in {"committed", "rolled-back", "failed-restored"}:
                continue
            self._check_registry_rollback(group)
            self._check_global_hooks_rollback(group)
            group_id = group.get("id")
            transactions: list[tuple[str, str]] = []
            transaction_root = self.state_root / "transactions"
            if transaction_root.is_dir():
                for manifest_path in transaction_root.glob("*/manifest.json"):
                    manifest = read_json(manifest_path, {})
                    if manifest.get("group_id") != group_id or manifest.get(
                        "rolled_back"
                    ):
                        continue
                    rank = 0 if manifest.get("operation") == "install-surfaces" else 1
                    transactions.append((str(rank), str(manifest.get("id"))))
            for _, transaction_id in sorted(transactions):
                conflicts = self.skills.rollback_conflicts(transaction_id)
                if conflicts:
                    raise SkillError(
                        f"recovery conflict in {transaction_id}: "
                        + ", ".join(conflicts)
                    )
            messages.extend(self._restore_global_hooks(group))
            for _, transaction_id in sorted(transactions):
                messages.extend(self.skills.rollback(transaction_id))
            self._restore_registry_edit(group)
            group["status"] = "failed-restored"
            group["recovered_at"] = dt.datetime.now(dt.timezone.utc).isoformat()
            atomic_write_json(path, group)
            messages.append(f"RECOVERED {group_id}")
        return messages

    def _check_registry_rollback(self, group: dict) -> None:
        edit = group.get('registry_edit')
        if edit:
            path = self.repo / 'registry.toml'
            if str(path) != edit['path'] or path.read_text() not in (edit['before'], edit['after']):
                raise SkillError('registry rollback conflict: registry.toml changed after the skill operation')

    def _restore_registry_edit(self, group: dict) -> None:
        edit = group.get('registry_edit')
        if edit:
            path = self.repo / 'registry.toml'
            atomic_write_text(path, edit['before'], mode=path.stat().st_mode & 0o777)
            self.skills = Manager(self.repo, self.state_root, self.home)

    def rollback(self, group_id: str) -> list[str]:
        path = self.state_root / "groups" / f"{group_id}.json"
        if not path.is_file():
            raise SkillError(f"harness transaction not found: {group_id}")
        group = json.loads(path.read_text(encoding="utf-8"))
        if group.get("rolled_back"):
            return [f"ALREADY RESTORED {group_id}"]
        self._check_registry_rollback(group)
        self._check_global_hooks_rollback(group)
        messages: list[str] = []
        pending = [
            group[key]
            for key in ("surface_transaction", "skill_transaction")
            if group.get(key) and not group.get(f"{key}_rolled_back")
        ]
        conflicts = {
            transaction: found
            for transaction in pending
            if (found := self.skills.rollback_conflicts(transaction))
        }
        if conflicts:
            detail = "; ".join(
                f"{transaction}: {', '.join(paths)}"
                for transaction, paths in conflicts.items()
            )
            raise SkillError(f"harness rollback conflict: {detail}")
        group['status'] = 'rolling-back'
        atomic_write_json(path, group)
        messages.extend(self._restore_global_hooks(group))
        for key in ("surface_transaction", "skill_transaction"):
            done_key = f"{key}_rolled_back"
            if group.get(key) and not group.get(done_key):
                messages.extend(self.skills.rollback(group[key]))
                group[done_key] = True
                group["status"] = "rolling-back"
                atomic_write_json(path, group)
        self._restore_registry_edit(group)
        group["rolled_back"] = dt.datetime.now(dt.timezone.utc).isoformat()
        group["status"] = "rolled-back"
        atomic_write_json(path, group)
        return messages

    def audit(self) -> list[dict[str, str]]:
        context = self.skills.identity_context()
        rows = self.skills.audit(context=context)
        rows.extend(skill_policy.audit_native(context))
        for entry in self.entries():
            rows.append(
                {
                    "target": "surface",
                    "name": entry.label,
                    "status": self._surface_status(entry),
                }
            )
        claude_hooks, claude_settings, claude_mcp, codex_mcp, managed_mcp = (
            self._mutable_expected()
        )
        settings = read_json(skill_policy.client('claude').path(self.home), {})
        hook_status = (
            "ok-merge" if managed_hook_projection(settings) == claude_hooks else "drift"
        )
        rows.append(
            {
                "target": "surface",
                "name": "claude/settings-hooks",
                "status": hook_status,
            }
        )
        # A row per declared key, not one for the file: a seized statusLine and
        # an injected env are different incidents, and the row has to name which.
        for key, declared in claude_settings.items():
            status = (
                "ok-merge" if settings_key_matches(settings, key, declared) else "drift"
            )
            rows.append(
                {
                    "target": "surface",
                    "name": f"claude/settings-{key}",
                    "status": status,
                }
            )
        if managed_mcp:
            state = read_json(self.home / ".claude.json", {})
            desired = claude_mcp.get("mcpServers", {})
            actual = state.get("mcpServers", {})
            status = (
                "ok-merge"
                if all(actual.get(name) == desired[name] for name in managed_mcp)
                else "drift"
            )
            rows.append({"target": "surface", "name": "claude/mcp", "status": status})
            codex_text = (
                skill_policy.client('codex').path(self.home).read_text(encoding="utf-8")
                if skill_policy.client('codex').path(self.home).is_file()
                else ""
            )
            status = (
                "ok-merge"
                if replace_managed_mcp_block("", codex_mcp).strip() in codex_text
                else "drift"
            )
            rows.append({"target": "surface", "name": "codex/mcp", "status": status})
        else:
            rows.append({"target": "surface", "name": "mcp", "status": "not-managed"})
        return rows

    def reconcile_claude_project(self, directory: Path):
        """Enroll first use and reconcile only Claude through the common journal."""
        context = self.skills.identity_context()
        spec = skill_policy.client('claude')
        inventory = self.state_root / 'managed/claude-projects.json'
        directories = read_json(inventory, [])
        if not isinstance(directories, list) or any(not isinstance(p, str) or not Path(p).is_absolute() for p in directories):
            raise SkillError('invalid Claude project inventory')
        directories = sorted(set([*directories, str(directory.resolve())]))
        paths = {spec.path(self.home): False}
        for project in directories:
            paths.update((p, True) for p in skill_policy.local_override_paths(spec, self.home, Path(project)))
        plans = [spec.prepare(spec.read(p), context, path=p, local=local) for p, local in paths.items()]
        group = self._prepare_group()
        group_path = self.state_root / 'groups' / f"{group['id']}.json"
        txid, txdir, manifest = self.skills._new_transaction('install-surfaces')
        manifest.update(group_id=group['id'], status='prepared')
        manifest_path = txdir / 'manifest.json'
        atomic_write_json(manifest_path, manifest)
        try:
            writes = [(plan.path, spec.serialize(plan.after)) for plan in plans if plan.changed]
            inventory_text = json.dumps(directories, indent=2) + '\n'
            if not inventory.is_file() or inventory.read_text() != inventory_text:
                writes.append((inventory, inventory_text))
            for index, (path, value) in enumerate(writes):
                self._backup_and_write(path, value, backup=txdir / 'backups' / str(index),
                                       manifest=manifest, manifest_path=manifest_path, mode=0o600)
            manifest['status'] = 'committed'
            atomic_write_json(manifest_path, manifest)
            group.update(surface_transaction=txid, status='committed')
            atomic_write_json(group_path, group)
        except Exception:
            self.recover_incomplete_groups()
            raise

    def claude_project_drift(self, directory: Path) -> list[str]:
        context = self.skills.identity_context()
        spec = skill_policy.client('claude')
        paths = [(spec.path(self.home), False), *(
            (p, True) for p in skill_policy.local_override_paths(spec, self.home, directory))]
        return [str(p) for p, local in paths
                if spec.prepare(spec.read(p), context, path=p, local=local).changed]

    def _validate_proposed_registry(self, proposed: str):
        proposed_manager = Manager(self.repo, self.state_root, self.home, registry_text=proposed)
        errors = proposed_manager.validate()
        if errors:
            raise SkillError("skill validation failed: " + json.dumps(errors))

    def adopt_skill_state(self, names, *, from_target="claude", dry_run=False):
        """Preserve runtime-only protected data through the common group journal."""
        if dry_run:
            return self.skills.adopt_state(names, from_target=from_target, dry_run=True)
        group = self._prepare_group()
        path = self.state_root / "groups" / f"{group['id']}.json"
        try:
            txid, messages = self.skills.adopt_state(names, from_target=from_target, group_id=group['id'])
            group['skill_transaction'] = txid
            group['status'] = 'committed'
            atomic_write_json(path, group)
            return group['id'], messages
        except Exception:
            self.recover_incomplete_groups()
            raise

    def set_skill_enabled(self, name: str, enabled: bool, *, dry_run: bool = False):
        if name not in self.skills.skills:
            raise SkillError(f"unknown skill: {name}")
        path = self.repo / "registry.toml"
        original = path.read_text()
        proposed = skill_policy.set_enabled(original, name, enabled)
        self._validate_proposed_registry(proposed)
        if dry_run:
            return None, [f"SET {name} {'on' if enabled else 'off'} on every target"]
        return self._apply_registry(original, proposed)

    def register_skill(self, name: str, requires: list[str], *, dry_run: bool = False):
        if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", name):
            raise SkillError("skill name must be hyphen-case")
        if name in self.skills.skills:
            raise SkillError(f"skill already registered: {name}")
        if not (self.repo / "skills" / name / "SKILL.md").is_file():
            raise SkillError(f"create skills/{name}/SKILL.md before registration")
        if any(dep not in self.skills.skills for dep in requires):
            raise SkillError("register required skills first")
        path = self.repo / "registry.toml"
        original = path.read_text()
        proposed = original.rstrip() + (
            f'\n\n[skills.{name}]\nsource = "skills/{name}"\nenabled = true\n'
        )
        if requires:
            proposed += f"requires = {json.dumps(requires)}\n"
        self._validate_proposed_registry(proposed)
        if dry_run:
            return None, [f"REGISTER {name} on every target, then validate and install"]
        return self._apply_registry(original, proposed)

    def probe_opencode(self) -> list[str]:
        executable = shutil.which("opencode")
        if not executable:
            return ["opencode executable is not installed"]
        failures: list[str] = []
        environment = {**os.environ, "OPENCODE_DISABLE_CLAUDE_CODE_SKILLS": "1"}
        version = subprocess.run(
            [executable, "--version"],
            text=True,
            capture_output=True,
            check=False,
            timeout=10,
            env=environment,
        )
        if version.returncode:
            failures.append("opencode --version failed")
        # OpenCode 1.18.3 can exit before Bun flushes a large JSON catalog to a
        # pipe. A regular file preserves the complete output while retaining
        # stderr separately for diagnostics.
        with tempfile.TemporaryFile(mode="w+", encoding="utf-8") as skill_stdout:
            skills = subprocess.run(
                [executable, "debug", "skill"],
                text=True,
                stdout=skill_stdout,
                stderr=subprocess.PIPE,
                check=False,
                timeout=20,
                env=environment,
            )
            skill_stdout.seek(0)
            skills_text = skill_stdout.read()
        if skills.returncode:
            failures.append("opencode debug skill failed")
        else:
            try:
                payload = json.loads(skills_text)
                records = (
                    payload.get("skills", []) if isinstance(payload, dict) else payload
                )
                if not isinstance(records, list):
                    raise ValueError("skill payload is not a list")
                found: dict[str, list[Path]] = {}
                for record in records:
                    if not isinstance(record, dict):
                        continue
                    name = record.get("name")
                    location = (
                        record.get("location")
                        or record.get("path")
                        or record.get("directory")
                    )
                    if isinstance(name, str) and isinstance(location, str):
                        found.setdefault(name, []).append(Path(location))
                context = self.skills.identity_context({})
                spec = skill_policy.client('opencode')
                expected = context.current if spec.target in context.roots else ()
                for item in expected:
                    name = item.name
                    locations = found.get(name, [])
                    owned = [path for path in locations if context.path_owner(path, directories=True) == name]
                    if not item.enabled:
                        if locations:
                            failures.append(f'opencode disabled skill still discovered: {name}; ' + ('managed entry' if owned else 'foreign name conflict') + ': ' + ', '.join(map(str, locations)))
                        continue
                    if not locations:
                        failures.append(f"opencode skill missing: {name}")
                    elif not owned:
                        failures.append(
                            f"opencode skill {name} resolved outside canonical source: "
                            + ", ".join(str(path) for path in locations)
                        )
                    if len(locations) > 1:
                        failures.append(f"opencode skill duplicate: {name}")
            except (json.JSONDecodeError, ValueError) as error:
                failures.append(f"opencode debug skill returned invalid JSON: {error}")
        config = subprocess.run(
            [executable, "debug", "config"],
            text=True,
            capture_output=True,
            check=False,
            timeout=20,
            env=environment,
        )
        if config.returncode:
            failures.append("opencode debug config failed")
        else:
            try:
                json.loads(config.stdout)
            except json.JSONDecodeError as error:
                failures.append(f"opencode debug config returned invalid JSON: {error}")
        return failures

    def probe(
        self, *, check_binaries: bool = False, surface: str = "installed"
    ) -> list[str]:
        if surface == "opencode":
            return self.probe_opencode()
        failures: list[str] = []
        for path in (
            self.home / ".claude" / "CLAUDE.md",
            self.home / ".codex" / "AGENTS.md",
            self.home / ".codex" / "hooks.json",
        ):
            if not path.is_file():
                failures.append(f"missing {path}")
        try:
            claude_settings = read_json(skill_policy.client('claude').path(self.home), {})
            read_json(self.home / ".codex" / "hooks.json", {})
            config = skill_policy.client('codex').path(self.home)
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
                    failures.append(
                        "claude statusLine command timed out after 5 seconds"
                    )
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
                        failures.append(
                            f"claude {event} hook references missing {path}"
                        )
        bad = [row for row in self.audit() if row["status"] not in GOOD_STATUSES]
        failures.extend(f"{row['target']}/{row['name']}={row['status']}" for row in bad)
        if check_binaries:
            for command in ("claude", "codex"):
                executable = shutil.which(command)
                if not executable:
                    failures.append(f"{command} executable is not installed")
                    continue
                result = subprocess.run(
                    [executable, "--version"],
                    text=True,
                    capture_output=True,
                    check=False,
                )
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
        if surface == "all":
            failures.extend(self.probe_opencode())
        return failures


def git_sync(repo: Path, action: str, dry_run: bool) -> list[str]:
    repo = repo.resolve()
    status = subprocess.run(
        ["git", "status", "--porcelain"],
        cwd=repo,
        text=True,
        capture_output=True,
        check=True,
    ).stdout
    branch = subprocess.run(
        ["git", "branch", "--show-current"],
        cwd=repo,
        text=True,
        capture_output=True,
        check=True,
    ).stdout.strip()
    if action == "status":
        return [f"branch={branch}", f"dirty={'yes' if status else 'no'}"]
    if status:
        raise SkillError("sync requires a clean worktree")
    command = ["git", "pull", "--ff-only"] if action == "pull" else ["git", "push"]
    if dry_run:
        return ["DRY-RUN " + " ".join(command)]
    result = subprocess.run(
        command, cwd=repo, text=True, capture_output=True, check=False
    )
    if result.returncode:
        raise SkillError((result.stderr or result.stdout).strip())
    return [(result.stdout or result.stderr).strip() or "OK"]


def reconcile_after_pull(manager: HarnessManager, dry_run: bool) -> list[str]:
    """Install the pulled tree, retire removed entries, and prove live parity."""
    messages: list[str] = []
    if dry_run:
        _, planned = manager.install(
            replace=False, retire_legacy=True, dry_run=True
        )
        return [*planned, "DRY-RUN audit after install"]
    messages.extend(manager.recover_incomplete_groups())
    transaction, installed = manager.install(
        replace=False, retire_legacy=True, dry_run=False
    )
    messages.extend(installed)
    if transaction:
        messages.append(f"transaction={transaction}")
    rows = manager.audit()
    messages.extend(
        " ".join(f"{key}={value}" for key, value in row.items()) for row in rows
    )
    bad = [row for row in rows if row["status"] not in GOOD_STATUSES]
    if bad:
        raise SkillError(f"post-pull audit failed: {len(bad)} target(s)")
    return messages


def current_global_hooks_path() -> str:
    completed = subprocess.run(
        ["git", "config", "--global", "core.hooksPath"],
        text=True,
        capture_output=True,
        check=False,
    )
    return (completed.stdout or "").strip()


def global_hooks_report() -> tuple[bool, str]:
    """Whether the configured global core.hooksPath is a usable dispatcher.

    Unset is not this check's defect. A set path that is missing, or that
    lacks executable pre-commit/pre-push, is: git then runs no hooks and
    prints nothing (d-ah-20260806-014).
    """
    raw = current_global_hooks_path()
    if not raw:
        return True, "HOOKS unset"
    path = Path(os.path.expanduser(raw))
    if not path.is_dir():
        return False, f"HOOKS-MISSING {path}"
    for hook in ("pre-commit", "pre-push"):
        hook_path = path / hook
        if not (hook_path.is_file() and os.access(hook_path, os.X_OK)):
            return False, f"HOOKS-NOT-EXECUTABLE {hook_path}"
    return True, f"HOOKS ok {path}"


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(description=__doc__)
    result.add_argument(
        "--repo", type=Path, default=Path(__file__).resolve().parents[1]
    )
    result.add_argument("--home", type=Path)
    result.add_argument("--state-root", type=Path)
    result.add_argument("--machine")
    sub = result.add_subparsers(dest="command", required=True)
    install = sub.add_parser("install")
    install.add_argument("--replace", action="store_true")
    install.add_argument("--retire-legacy", action="store_true")
    install.add_argument("--dry-run", action="store_true")
    sub.add_parser("audit")
    switch = sub.add_parser("skill", help="set one common ON/OFF state and reconcile every target")
    switch.add_argument("name")
    switch.add_argument("state", choices=("on", "off"))
    switch.add_argument("--dry-run", action="store_true")
    register = sub.add_parser("register", help="register and install a completed skill on every target")
    register.add_argument("name")
    register.add_argument("--requires", action="append", default=[])
    register.add_argument("--dry-run", action="store_true")
    adopt = sub.add_parser("adopt-state", help="preserve runtime-only protected data in canonical sources")
    adopt.add_argument("names", nargs="+")
    adopt.add_argument("--from-target", default="claude")
    adopt.add_argument("--dry-run", action="store_true")
    rollback = sub.add_parser("rollback")
    rollback.add_argument("transaction_id")
    doctor = sub.add_parser("doctor")
    doctor.add_argument("--source-only", action="store_true")
    probe = sub.add_parser("probe")
    probe.add_argument("--check-binaries", action="store_true")
    probe.add_argument(
        "--surface", choices=("installed", "opencode", "all"), default="installed"
    )
    sync = sub.add_parser("sync")
    sync.add_argument("action", choices=("status", "pull", "push"))
    sync.add_argument("--dry-run", action="store_true")
    return result


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    guard = None
    try:
        if args.command == "sync":
            if args.action == "pull":
                if not (args.machine or os.environ.get("AGENT_HARNESS_MACHINE")):
                    raise SkillError(
                        "sync pull requires --machine or AGENT_HARNESS_MACHINE"
                    )
            messages = git_sync(args.repo, args.action, args.dry_run)
            if args.action == "pull":
                manager = HarnessManager(
                    args.repo,
                    args.home,
                    args.state_root,
                    args.machine,
                )
                if args.dry_run:
                    messages.extend(reconcile_after_pull(manager, True))
                else:
                    with mutation_lock(manager.state_root):
                        messages.extend(reconcile_after_pull(manager, False))
            print("\n".join(messages))
            return 0
        manager = HarnessManager(
            args.repo,
            args.home,
            args.state_root,
            args.machine,
            render_runtime=not (args.command == "probe" and args.surface == "opencode"),
        )
        if args.command in {"install", "rollback", "skill", "register", "adopt-state"} and not getattr(
            args, "dry_run", False
        ):
            guard = mutation_lock(manager.state_root)
            guard.__enter__()
            if args.command in {"install", "skill", "register", "adopt-state"}:
                recovered = manager.recover_incomplete_groups()
                if recovered:
                    print("\n".join(recovered))
        if args.command == "install":
            txid, messages = manager.install(
                replace=args.replace,
                retire_legacy=args.retire_legacy,
                dry_run=args.dry_run,
            )
            print("\n".join(messages))
            if txid:
                print(f"transaction={txid}")
        elif args.command == "skill":
            txid, messages = manager.set_skill_enabled(
                args.name, args.state == "on", dry_run=args.dry_run
            )
            print("\n".join(messages))
            if txid:
                print(f"transaction={txid}")
        elif args.command == "register":
            txid, messages = manager.register_skill(args.name, args.requires, dry_run=args.dry_run)
            print("\n".join(messages))
            if txid:
                print(f"transaction={txid}")
        elif args.command == "adopt-state":
            txid, messages = manager.adopt_skill_state(args.names, from_target=args.from_target, dry_run=args.dry_run)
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
                [
                    sys.executable,
                    str(manager.repo / "scripts" / "render_harness.py"),
                    "--check",
                ],
                check=False,
            )
            if render.returncode:
                return render.returncode
            validation = manager.skills.validate()
            if validation:
                print(
                    json.dumps(validation, ensure_ascii=False, indent=2),
                    file=sys.stderr,
                )
                return 1
            hooks_ok, hooks_message = global_hooks_report()
            print(hooks_message)
            if args.source_only:
                print("SOURCE valid")
                return 0 if hooks_ok else 1
            rows = manager.audit()
            counts: dict[str, int] = {}
            for row in rows:
                counts[row["status"]] = counts.get(row["status"], 0) + 1
            print(
                "AUDIT "
                + " ".join(f"{key}={value}" for key, value in sorted(counts.items()))
            )
            if any(row["status"] not in GOOD_STATUSES for row in rows) or not hooks_ok:
                return 1
        elif args.command == "probe":
            failures = manager.probe(
                check_binaries=args.check_binaries,
                surface=args.surface,
            )
            if failures:
                print(
                    "\n".join(f"FAIL {failure}" for failure in failures),
                    file=sys.stderr,
                )
                return 1
            print("PROBE ok")
        return 0
    except (
        SkillError,
        ValueError,
        subprocess.CalledProcessError,
        subprocess.TimeoutExpired,
        FileNotFoundError,
        TimeoutError,
    ) as error:
        print(f"ERROR {error}", file=sys.stderr)
        return 2
    finally:
        if guard is not None:
            guard.__exit__(None, None, None)


if __name__ == "__main__":
    raise SystemExit(main())
