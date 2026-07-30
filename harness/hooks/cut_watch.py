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
TAIL_CAP_BYTES = 4 * 1024 * 1024
MAX_FILES = 12
MAX_COMMANDS = 8
CMD_CLIP = 120
FILE_TOOLS = ("Read", "Edit", "Write", "NotebookEdit")


def offset_path(slug: str, session_id: str) -> Path:
    safe = re.sub(r"[^A-Za-z0-9._-]+", "-", session_id) or "unknown"
    return STATE_ROOT / slug / f".offset-{safe}.json"


def read_tail(transcript: Path, state: dict) -> tuple[str, dict]:
    """前回 offset から末尾まで読む。初回と縮小時は末尾 TAIL_CAP_BYTES に限る。"""
    try:
        size = transcript.stat().st_size
    except OSError:
        return "", dict(state)
    offset = state.get("offset")
    if not isinstance(offset, int) or offset > size:
        offset = max(0, size - TAIL_CAP_BYTES)
    if offset == size:
        return "", {"schema": SCHEMA, "offset": size}
    try:
        with transcript.open("rb") as fh:
            fh.seek(offset)
            raw = fh.read(size - offset)
    except OSError:
        return "", {"schema": SCHEMA, "offset": size}
    return raw.decode("utf-8", errors="replace"), {"schema": SCHEMA, "offset": size}


def extract(chunk: str) -> dict:
    """メインループのターンだけから事実を取る。sidechain は数えない。"""
    files: list[str] = []
    commands: list[str] = []
    context = 0
    for line in chunk.splitlines():
        line = line.strip()
        if not line or not line.startswith("{"):
            continue
        try:
            rec = json.loads(line)
        except ValueError:
            continue
        if not isinstance(rec, dict) or rec.get("isSidechain"):
            continue
        msg = rec.get("message")
        if not isinstance(msg, dict):
            continue
        usage = msg.get("usage")
        if isinstance(usage, dict):
            context = (
                (usage.get("input_tokens") or 0)
                + (usage.get("cache_creation_input_tokens") or 0)
                + (usage.get("cache_read_input_tokens") or 0)
            )
        content = msg.get("content")
        if not isinstance(content, list):
            continue
        for block in content:
            if not isinstance(block, dict) or block.get("type") != "tool_use":
                continue
            name = block.get("name")
            inp = block.get("input")
            if not isinstance(inp, dict):
                continue
            if name in FILE_TOOLS:
                p = inp.get("file_path")
                if isinstance(p, str) and p not in files:
                    files.append(p)
            elif name == "Bash":
                c = inp.get("command")
                if isinstance(c, str):
                    clipped = c.strip().replace("\n", " ")[:CMD_CLIP]
                    if clipped and clipped not in commands:
                        commands.append(clipped)
    return {
        "context": context,
        "files": files[-MAX_FILES:],
        "commands": commands[-MAX_COMMANDS:],
    }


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
    ofs = offset_path(slug, session_id)

    state: dict = {}
    try:
        state = json.loads(ofs.read_text(encoding="utf-8"))
        if not isinstance(state, dict) or state.get("schema") != SCHEMA:
            state = {}
    except (OSError, ValueError):
        state = {}

    facts = {
        "context": 0,
        "files": [],
        "commands": [],
    }
    tp = payload.get("transcript_path")
    if isinstance(tp, str) and tp:
        chunk, state = read_tail(Path(tp), state)
        if chunk:
            facts = extract(chunk)

    branch = "(unknown)"
    top = _git_toplevel(cwd)
    if top:
        try:
            out = subprocess.run(
                ["git", "-C", cwd, "rev-parse", "--abbrev-ref", "HEAD"],
                capture_output=True, text=True, timeout=5,
            )
            if out.returncode == 0 and out.stdout.strip():
                branch = out.stdout.strip()
        except (OSError, subprocess.SubprocessError):
            pass

    facts.update({
        "slug": slug,
        "session_id": session_id,
        "cwd": cwd,
        "branch": branch,
        "updated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    })
    deposit(path, render_marker(facts, existing_why(path)))
    ofs.parent.mkdir(parents=True, exist_ok=True)
    tmp = ofs.with_name(ofs.name + ".tmp")
    tmp.write_text(json.dumps(state), encoding="utf-8")
    os.replace(tmp, ofs)
    return 0


if __name__ == "__main__":
    sys.exit(main())
