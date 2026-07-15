#!/usr/bin/env python3
"""Install and audit the shared Claude and Codex harness transactionally."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import shutil
import subprocess
import sys
import uuid
from dataclasses import dataclass
from pathlib import Path

from skillctl import Manager, SkillError, expand_path, lexists, remove_path


@dataclass(frozen=True)
class SurfaceEntry:
    label: str
    source: Path
    dest: Path


class HarnessManager:
    def __init__(self, repo: Path, home: Path | None = None, state_root: Path | None = None) -> None:
        self.repo = repo.resolve()
        self.home = (home or Path.home()).resolve()
        self.state_root = state_root or expand_path(
            os.environ.get("AGENT_HARNESS_STATE", "~/.local/state/agent-harness")
        )
        self.skills = Manager(self.repo, self.state_root)

    def entries(self) -> list[SurfaceEntry]:
        result = [
            SurfaceEntry(
                "claude/global",
                self.repo / "harness" / "global" / "CLAUDE.md",
                self.home / ".claude" / "CLAUDE.md",
            ),
            SurfaceEntry(
                "codex/global",
                self.repo / "harness" / "generated" / "AGENTS.md",
                self.home / ".codex" / "AGENTS.md",
            ),
            SurfaceEntry(
                "codex/hooks",
                self.repo / "harness" / "hooks" / "codex" / "hooks.json",
                self.home / ".codex" / "hooks.json",
            ),
        ]
        for source in sorted((self.repo / "harness" / "agents" / "claude").glob("*.md")):
            result.append(SurfaceEntry(f"claude/agent/{source.stem}", source, self.home / ".claude" / "agents" / source.name))
        for source in sorted((self.repo / "harness" / "agents" / "codex").glob("*.toml")):
            result.append(SurfaceEntry(f"codex/agent/{source.stem}", source, self.home / ".codex" / "agents" / source.name))
        return result

    def _new_transaction(self, operation: str) -> tuple[str, Path, dict]:
        transaction_id = dt.datetime.now().strftime("%Y%m%dT%H%M%S") + "-" + uuid.uuid4().hex[:8]
        txdir = self.state_root / "transactions" / transaction_id
        return transaction_id, txdir, {"id": transaction_id, "operation": operation, "actions": []}

    @staticmethod
    def _restore(actions: list[dict]) -> None:
        Manager._restore_actions(actions)

    def install_surfaces(self, *, replace: bool, dry_run: bool) -> tuple[str | None, list[str]]:
        entries = self.entries()
        for entry in entries:
            if not entry.source.is_file():
                raise SkillError(f"surface source missing: {entry.source}")
            if entry.dest.is_symlink() and entry.dest.exists() and entry.dest.resolve() == entry.source.resolve():
                continue
            if lexists(entry.dest) and not replace:
                raise SkillError(f"collision: {entry.dest}; rerun with --replace")
        messages = [
            f"OK {entry.label} already linked"
            if entry.dest.is_symlink() and entry.dest.exists() and entry.dest.resolve() == entry.source.resolve()
            else f"LINK {entry.label} -> {entry.source}"
            for entry in entries
        ]
        if dry_run:
            return None, messages
        transaction_id, txdir, manifest = self._new_transaction("install-surfaces")
        try:
            for entry in entries:
                if entry.dest.is_symlink() and entry.dest.exists() and entry.dest.resolve() == entry.source.resolve():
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
            if not lexists(entry.dest):
                status = "missing"
            elif entry.dest.is_symlink() and not entry.dest.exists():
                status = "broken"
            elif entry.dest.is_symlink() and entry.dest.resolve() == entry.source.resolve():
                status = "ok-link"
            else:
                status = "drift"
            rows.append({"target": "surface", "name": entry.label, "status": status})
        return rows


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(description=__doc__)
    result.add_argument("--repo", type=Path, default=Path(__file__).resolve().parents[1])
    sub = result.add_subparsers(dest="command", required=True)
    install = sub.add_parser("install")
    install.add_argument("--replace", action="store_true")
    install.add_argument("--retire-legacy", action="store_true")
    install.add_argument("--dry-run", action="store_true")
    sub.add_parser("audit")
    rollback = sub.add_parser("rollback")
    rollback.add_argument("transaction_id")
    sub.add_parser("doctor")
    return result


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    try:
        manager = HarnessManager(args.repo)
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
            if any(row["status"] not in {"ok-link", "ok-copy"} for row in rows):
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
            rows = manager.audit()
            counts: dict[str, int] = {}
            for row in rows:
                counts[row["status"]] = counts.get(row["status"], 0) + 1
            print("AUDIT " + " ".join(f"{key}={value}" for key, value in sorted(counts.items())))
        return 0
    except SkillError as error:
        print(f"ERROR {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
