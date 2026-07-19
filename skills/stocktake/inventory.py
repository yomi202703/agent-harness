#!/usr/bin/env python3
"""stocktake inventory ── installed-tool census plus update-lag check. stdlib only.

Collects this machine's tool inventory with installed versions: Homebrew
formulae and casks, global npm packages, uv tools, standalone CLIs (Claude
Code, Codex), and Tabby plugins. With --check it also asks brew and npm which
of them trail upstream. Writes ~/.claude/stocktake-lib/inventory.json and
prints a human digest.

The population is the owner's own inventory, so every reported line is
relevant by construction. Discovering tools not yet installed is out of
scope, never this script's job.

Usage:
  python3 inventory.py            # offline census
  python3 inventory.py --check    # census + network lag check (brew/npm outdated)
  python3 inventory.py mark       # record sweep completion (trace read by lag-sense)
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import datetime, timezone

LIB = os.path.expanduser("~/.claude/stocktake-lib")
INVENTORY = os.path.join(LIB, "inventory.json")
LAST_SWEEP = os.path.join(LIB, "last-sweep.json")
TABBY_PLUGINS = os.path.expanduser(
    "~/Library/Application Support/tabby/plugins/package.json"
)

# Core tools: the ones whose release notes get read (not just version-bumped).
# (name, version command or None, github repo). A None command means the
# version comes from the brew-cask or npm census instead.
CORE = [
    ("claude-code", ["claude", "--version"], "anthropics/claude-code"),
    ("codex", ["codex", "--version"], "openai/codex"),
    ("tabby", None, "eugeny/tabby"),
    ("gemini-cli", None, "google-gemini/gemini-cli"),
]


def today() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def run(cmd: list[str], timeout: int = 120, ok_codes: tuple[int, ...] = (0,)) -> str | None:
    try:
        proc = subprocess.run(
            cmd, capture_output=True, text=True, timeout=timeout, check=False
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if proc.returncode not in ok_codes:
        return None
    return proc.stdout


def versions_from_lines(out: str | None) -> dict[str, str]:
    """Parse `brew list --versions` style output: `name v1 [v2 ...]` per line."""
    result: dict[str, str] = {}
    for line in (out or "").splitlines():
        parts = line.split()
        if len(parts) >= 2:
            result[parts[0]] = parts[-1]
    return result


def collect_brew() -> tuple[dict[str, str], dict[str, str]]:
    formulae = versions_from_lines(run(["brew", "list", "--formula", "--versions"]))
    casks = versions_from_lines(run(["brew", "list", "--cask", "--versions"]))
    return formulae, casks


def brew_outdated() -> list[dict]:
    out = run(["brew", "outdated", "--json=v2"], timeout=300)
    if not out:
        return []
    try:
        data = json.loads(out)
    except ValueError:
        return []
    items = []
    for f in data.get("formulae", []):
        items.append(
            {
                "name": f.get("name"),
                "kind": "formula",
                "installed": (f.get("installed_versions") or [None])[-1],
                "latest": f.get("current_version"),
            }
        )
    for c in data.get("casks", []):
        items.append(
            {
                "name": c.get("name"),
                "kind": "cask",
                "installed": (c.get("installed_versions") or [None])[-1],
                "latest": c.get("current_version"),
            }
        )
    return items


def collect_npm() -> dict[str, str]:
    out = run(["npm", "ls", "-g", "--depth=0", "--json"], ok_codes=(0, 1))
    try:
        deps = json.loads(out or "{}").get("dependencies", {})
    except ValueError:
        return {}
    return {name: info.get("version", "?") for name, info in deps.items()}


def npm_outdated() -> list[dict]:
    # npm exits 1 when anything is outdated; that is the interesting case.
    out = run(["npm", "outdated", "-g", "--json"], timeout=300, ok_codes=(0, 1))
    try:
        data = json.loads(out or "{}")
    except ValueError:
        return []
    return [
        {
            "name": name,
            "kind": "npm",
            "installed": info.get("current"),
            "latest": info.get("latest"),
        }
        for name, info in data.items()
        if info.get("current") != info.get("latest")
    ]


def collect_uv() -> dict[str, str]:
    out = run(["uv", "tool", "list"])
    result: dict[str, str] = {}
    for line in (out or "").splitlines():
        parts = line.split()
        # top-level lines look like `ruff v0.6.2`; entry-point lines start with `-`
        if len(parts) >= 2 and not line.startswith("-") and parts[1].startswith("v"):
            result[parts[0]] = parts[1].lstrip("v")
    return result


def collect_core(casks: dict[str, str], npm: dict[str, str]) -> list[dict]:
    items = []
    for name, cmd, repo in CORE:
        installed = None
        if cmd is not None:
            out = run(cmd, timeout=30)
            if out:
                # `2.1.212 (Claude Code)` / `codex-cli 0.144.4`
                tokens = [t for t in out.split() if t[:1].isdigit()]
                installed = tokens[0] if tokens else out.strip()
        elif name == "tabby":
            installed = casks.get("tabby")
        elif name == "gemini-cli":
            installed = npm.get("@google/gemini-cli")
        items.append(
            {
                "name": name,
                "installed": installed,
                "repo": repo,
                "releases": f"https://github.com/{repo}/releases",
            }
        )
    return items


def collect_tabby_plugins() -> dict[str, str]:
    try:
        with open(TABBY_PLUGINS) as f:
            deps = json.load(f).get("dependencies", {})
    except (OSError, ValueError):
        return {}
    return dict(deps)


def cmd_census(check: bool) -> None:
    formulae, casks = collect_brew()
    npm = collect_npm()
    inventory = {
        "generated_at": today(),
        "brew_formulae": formulae,
        "brew_casks": casks,
        "npm_global": npm,
        "uv_tools": collect_uv(),
        "tabby_plugins": collect_tabby_plugins(),
        "core": collect_core(casks, npm),
        "checked": check,
        "outdated": [],
    }
    if check:
        inventory["outdated"] = brew_outdated() + npm_outdated()
    os.makedirs(LIB, exist_ok=True)
    with open(INVENTORY, "w") as f:
        json.dump(inventory, f, ensure_ascii=False, indent=1)

    counts = (
        f"{len(formulae)} formulae / {len(casks)} casks / "
        f"{len(npm)} npm / {len(inventory['uv_tools'])} uv / "
        f"{len(inventory['tabby_plugins'])} tabby plugins"
    )
    print(f"stocktake census {inventory['generated_at']}: {counts}")
    print(f"written: {INVENTORY}")
    prev_core = {}
    if os.path.exists(LAST_SWEEP):
        try:
            with open(LAST_SWEEP) as f:
                last = json.load(f)
            prev_core = last.get("core", {})
            print(f"last sweep: {last.get('date')}")
        except (OSError, ValueError):
            pass
    print("core tools (read release notes between installed and latest):")
    for item in inventory["core"]:
        moved = ""
        prev = prev_core.get(item["name"])
        if prev and prev != item["installed"]:
            moved = f"  (moved since last sweep: {prev} -> {item['installed']})"
        print(f"  {item['name']}: installed {item['installed']}{moved}")
        print(f"    releases: {item['releases']}")
    if check:
        if inventory["outdated"]:
            print(f"behind upstream ({len(inventory['outdated'])}):")
            for item in inventory["outdated"]:
                print(
                    f"  {item['name']} ({item['kind']}): "
                    f"{item['installed']} -> {item['latest']}"
                )
        else:
            print("behind upstream: nothing (brew/npm)")
    else:
        print("offline census only; rerun with --check for the lag check")


def cmd_mark() -> None:
    core = {}
    try:
        with open(INVENTORY) as f:
            core = {
                item["name"]: item["installed"]
                for item in json.load(f).get("core", [])
            }
    except (OSError, ValueError):
        pass
    os.makedirs(LIB, exist_ok=True)
    trace = {
        "writer": "stocktake",
        "date": today(),
        "ttl_days": 7,
        "consumer": "lag-sense session-start hook + next sweep's delta",
        "core": core,
    }
    with open(LAST_SWEEP, "w") as f:
        json.dump(trace, f, ensure_ascii=False, indent=1)
    print(f"sweep marked complete {trace['date']}: {LAST_SWEEP}")


def main() -> None:
    argv = sys.argv[1:]
    if argv and argv[0] == "mark":
        cmd_mark()
    else:
        cmd_census(check="--check" in argv)


if __name__ == "__main__":
    main()
