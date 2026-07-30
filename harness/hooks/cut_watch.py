#!/usr/bin/env python3
"""Stop hook ── 1ターンに1回、セッションの機械的事実を marker へ置く。stdlib only.

なぜこの層が要るか: compact も session 終了も、ファイルには何も書かない。
compact が残すのは次の context window 向けの会話要約だけで、STATUS / TODO /
decisions は誰かが意図して書いた時にしか更新されない。だから「切っても失わない」
状態は、切る前に毎ターン置いておく以外に作れない。

このフックは判断をしない。閾値も通知も持たず、事実だけを置く。コストの層は
CLAUDE_AUTOCOMPACT_PCT_OVERRIDE に移した(docs/decisions/units/d-ah-20260730-021.md)。

marker はセッション1つにつき1ファイル。repo 単位の単一ポインタにすると、同一
repo で走る同時セッション(実測で agent-harness の tree だけで37組が1分以上重なる)
が互いを踏む。`## why` 節はモデルが書く領域で、このフックは触らない。
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = 1
TTL_HOURS = 72
STATE_ROOT = Path(os.path.expanduser("~/.local/state/agent-harness/session-cut"))
WHY_HEADING = "## why"
FOLD_RULE = "overwritten-by-next-stop-of-this-session"


def _git_toplevel(cwd: str) -> str | None:
    try:
        out = subprocess.run(
            ["git", "-C", cwd, "rev-parse", "--show-toplevel"],
            capture_output=True, text=True, timeout=5,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if out.returncode != 0:
        return None
    top = out.stdout.strip()
    return top or None


def slug_for(cwd: str) -> str:
    """repo 単位の索引名。worktree は toplevel が worktree 側を返すので分かれる。

    分かれるのは意図した挙動: worktree は独立した作業単位で、跨いで文脈を
    引き継ぐ方が事故になる(_dev/plan/session-cut-design.md の決定事項)。
    """
    root = _git_toplevel(cwd) or cwd
    name = re.sub(r"[^A-Za-z0-9._-]+", "-", Path(root).name) or "root"
    digest = hashlib.sha256(root.encode("utf-8")).hexdigest()[:10]
    return f"{name}-{digest}"


def marker_path(slug: str, session_id: str) -> Path:
    safe = re.sub(r"[^A-Za-z0-9._-]+", "-", session_id) or "unknown"
    return STATE_ROOT / slug / f"{safe}.md"


def existing_why(path: Path) -> str:
    """既存 marker の `## why` 以降を、見出しを除いて返す。無ければ空文字。"""
    try:
        body = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    idx = body.find(WHY_HEADING)
    if idx < 0:
        return ""
    rest = body[idx + len(WHY_HEADING):]
    return rest.lstrip("\n")


def render_marker(facts: dict, why: str) -> str:
    head = (
        f"<!-- session-cut schema={SCHEMA} writer=cut_watch "
        f"date={facts['updated']} ttl_hours={TTL_HOURS} "
        f"consumer=cut_sense fold={FOLD_RULE} -->"
    )
    lines = [
        head,
        f"# session-cut: {facts['slug']} / {facts['session_id']}",
        "",
        f"- cwd: {facts['cwd']}",
        f"- branch: {facts['branch']}",
        f"- context: {facts['context']} tokens (last turn)",
        f"- updated: {facts['updated']}",
        "",
        "## recent files",
    ]
    lines += [f"- {p}" for p in facts["files"]] or ["- (none)"]
    lines += ["", "## recent commands"]
    lines += [f"- {c}" for c in facts["commands"]] or ["- (none)"]
    lines += ["", WHY_HEADING, ""]
    tail = why.rstrip("\n")
    if tail:
        lines.append(tail)
    return "\n".join(lines) + "\n"


def deposit(path: Path, body: str) -> None:
    """tmp を同じディレクトリに書いて os.replace。torn な marker を残さない。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(body, encoding="utf-8")
    os.replace(tmp, path)


def main() -> int:
    try:
        payload = json.loads(sys.stdin.read())
    except ValueError:
        return 0
    if not isinstance(payload, dict):
        return 0
    session_id = str(payload.get("session_id") or "unknown")
    cwd = str(payload.get("cwd") or os.getcwd())
    slug = slug_for(cwd)
    path = marker_path(slug, session_id)
    facts = {
        "slug": slug,
        "session_id": session_id,
        "cwd": cwd,
        "branch": "(unknown)",
        "context": 0,
        "updated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "files": [],
        "commands": [],
    }
    deposit(path, render_marker(facts, existing_why(path)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
