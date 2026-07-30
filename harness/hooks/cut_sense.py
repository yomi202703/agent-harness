#!/usr/bin/env python3
"""SessionStart hook ── 生きた marker を冒頭へ出す。stdlib only, 作業は止めない。

cut_watch.py が毎ターン置いた marker を読み、この cwd のものを先頭に出す。
同じ repo で別セッションが走っている場合、その中身は出さず存在だけを1行伝える
── 他セッションの状態を自分の作業として読むと、直すより悪い混線になる。

期限切れは無視して cold start にする。ただし schema が読めない marker は黙って
捨てない: 腐敗を陳腐化として扱うと、実在する不具合が cold start に化ける
(docs/traces.md)。

cut_watch を import しない。フックは互いに独立して動く必要があるので、slug の
規則だけを同じ形で持つ。規則が片方だけ変わると marker が見つからなくなるため、
変更時は両方を同時に直すこと。
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

SCHEMA = 1
STATE_ROOT = Path(os.path.expanduser("~/.local/state/agent-harness/session-cut"))
CONTEXT_CAP_BYTES = 6000
HEADER_RE = re.compile(r"^<!--\s*session-cut\s+(?P<body>.*?)-->", re.S)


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
    """cut_watch.slug_for と同一の規則。片方だけ変えないこと。"""
    root = _git_toplevel(cwd) or cwd
    name = re.sub(r"[^A-Za-z0-9._-]+", "-", Path(root).name) or "root"
    digest = hashlib.sha256(root.encode("utf-8")).hexdigest()[:10]
    return f"{name}-{digest}"


def parse_header(body: str) -> dict | None:
    m = HEADER_RE.match(body)
    if not m:
        return None
    out: dict = {}
    for token in m.group("body").split():
        if "=" not in token:
            continue
        k, v = token.split("=", 1)
        out[k] = v
    for key in ("schema", "ttl_hours"):
        try:
            out[key] = int(out.get(key, ""))
        except ValueError:
            out[key] = -1
    return out


def is_expired(header: dict, now: datetime) -> bool:
    raw = header.get("date")
    if not isinstance(raw, str):
        return True
    try:
        when = datetime.strptime(raw, "%Y-%m-%dT%H:%M:%SZ").replace(
            tzinfo=timezone.utc)
    except ValueError:
        return True
    ttl = header.get("ttl_hours")
    if not isinstance(ttl, int) or ttl <= 0:
        return True
    return now > when + timedelta(hours=ttl)


def _cwd_of(body: str) -> str:
    for line in body.splitlines():
        if line.startswith("- cwd: "):
            return line[len("- cwd: "):].strip()
    return ""


def main() -> int:
    try:
        payload = json.loads(sys.stdin.read())
    except ValueError:
        return 0
    if not isinstance(payload, dict):
        return 0
    cwd = str(payload.get("cwd") or os.getcwd())
    session_id = str(payload.get("session_id") or "")
    slug = slug_for(cwd)
    d = STATE_ROOT / slug
    if not d.is_dir():
        return 0

    now = datetime.now(timezone.utc)
    mine: list[tuple[str, str, str]] = []
    others: list[str] = []
    bad_schema: list[str] = []

    for path in sorted(d.glob("*.md")):
        try:
            body = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        header = parse_header(body)
        if header is None:
            continue
        if header.get("schema") != SCHEMA:
            bad_schema.append(f"{path.name} (schema={header.get('schema')})")
            continue
        if is_expired(header, now):
            continue
        if _cwd_of(body) == cwd:
            mine.append((header.get("date", ""), path.stem, body))
        else:
            others.append(path.stem)

    out: dict = {}
    if bad_schema:
        out["systemMessage"] = (
            "session-cut: marker の schema が読めません ── "
            + ", ".join(bad_schema)
            + f"。この hook が読めるのは schema={SCHEMA} のみです。"
            "腐敗を cold start として扱わないため、無視ではなく報告しています。"
        )

    parts: list[str] = []
    if mine:
        mine.sort(key=lambda kv: kv[0])
        # This session's own marker wins over a newer sibling's. At a cold
        # startup no marker carries this id yet, so the newest same-cwd one is
        # the best guess. On the other four sources ── compact above all, and
        # resume, clear, fork ── the session continues under its own id and its
        # own marker exists, and handing it a sibling's state is the exact
        # mixing this layer was built to prevent. Compaction is where it would
        # have bitten: SessionStart fires with source=compact, and with four
        # sessions depositing every turn in one cwd the newest marker is
        # usually somebody else's.
        own = [row for row in mine if session_id and row[1] == session_id]
        chosen = own[-1] if own else mine[-1]
        clipped = chosen[2].encode("utf-8")[:CONTEXT_CAP_BYTES].decode(
            "utf-8", errors="ignore")
        lead = (
            "このセッション自身が直前まで残していた状態です。"
            "compact や resume で文脈が切れた場合の手掛かりとして読んでください。"
            if own else
            "前のセッションがこの作業ディレクトリに残した状態です。"
            "続きから入る場合の手掛かりとして読んでください。"
        )
        parts.append(lead + "\n\n" + clipped)
        # Siblings share the cwd, so cwd alone cannot tell "the previous work
        # here" from "another session working here right now". Only the chosen
        # marker is hoisted; the rest are announced by name. Dropping them
        # silently was the live behaviour on the first real run, where three
        # sessions of this repo shared one cwd and two vanished from the report.
        others = [stem for _, stem, _ in mine if stem != chosen[1]] + others
    if others:
        parts.append(
            "同じ repo で別セッションの marker もあります(中身は出しません): "
            + ", ".join(others))
    if parts:
        out["hookSpecificOutput"] = {
            "hookEventName": "SessionStart",
            "additionalContext": "\n\n".join(parts),
        }
    if out:
        print(json.dumps(out, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
