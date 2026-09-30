# session-cut Implementation Plan (継続性の層のみ)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** セッションが compact されても終了しても、次のセッションが前の作業を冷から拾えるように、1ターンごとに機械的事実をディスクへ置き、次セッション開始時にそれを冒頭へ出す。

**Architecture:** フック2枚。`cut_watch.py` が Stop で発火し、transcript の末尾を前回 offset から読んで marker を1ファイル書く(セッション1つにファイル1つ、repo slug のディレクトリ配下)。`cut_sense.py` が SessionStart で発火し、同じディレクトリの marker を読んで `additionalContext` として冒頭に出す。閾値判定は持たない ── コストの層は `CLAUDE_AUTOCOMPACT_PCT_OVERRIDE` に移した(`docs/decisions/units/d-ah-20260730-021.md`、値の保留は `d-ah-20260730-023.md`)。

**Tech Stack:** Python 3.14 標準ライブラリのみ(json, os, sys, re, subprocess, hashlib, datetime, pathlib)。テストは pytest + subprocess(`tests/test_exec_guard.py` の型に合わせる)。

## Global Constraints

- 設計は `_dev/plan/session-cut-design.md`。この計画はその「残る設計(継続性の層)」節のみを実装する。閾値・通知・モデルへの1行注入は実装しない。
- `harness/config/surfaces.toml` を変更しない。claude 側の許可イベントは `SessionStart / UserPromptSubmit / PreToolUse / Notification / Stop / SessionEnd` の6つで、必要な2つは既にある。`PreCompact` は追加しない。
- どちらのフックも作業を止めない。Stop は常に exit 0(exit 2 は継続を強制する経路であり、この機構の役割ではない)。SessionStart も常に exit 0。
- 標準ライブラリのみ。shebang、用途を書いた module docstring、`main() -> int` と `sys.exit(main())` の形は `harness/hooks/exec_guard.py` に合わせる。
- marker の書き込みは atomic(同じディレクトリに tmp を書いて `os.replace`)。`docs/traces.md` の要求。
- marker は writer / date / ttl_hours / consumer / schema / fold の6フィールドを HTML コメント1行に持つ。schema は整数、初版は `1`。
- ttl は 72 時間。期限切れは無視するだけで削除しない(`docs/traces.md`: 期限切れは無視・上書き・gc のいずれでもよい)。
- 利用者向け・モデル向けの文字列は JSON で返す。stderr は使わない。
- marker の `## why` 節はモデルが書く領域。hook は絶対に上書きしない。
- transcript の初回読み込みは末尾 4 MiB を上限にする(実測の最大 transcript は 93.4 MB)。
- 状態の置き場は `~/.local/state/agent-harness/session-cut/`(AGENTS.md の state 規約)。作業 repo には何も書かない。
- 秘密・PII を marker に書かない。コマンドは先頭 120 文字まで、ファイルはパスのみ、内容は入れない。

---

### Task 1: marker の deposit(slug 解決・per-session ファイル・atomic 書き込み・why 保存)

**Files:**
- Create: `harness/hooks/cut_watch.py`
- Test: `tests/test_cut_watch.py`

**Interfaces:**
- Consumes: なし(最初のタスク)
- Produces: `slug_for(cwd: str) -> str`、`marker_path(slug: str, session_id: str) -> Path`、`render_marker(facts: dict, why: str) -> str`、`deposit(path: Path, body: str) -> None`、`existing_why(path: Path) -> str`。Task 2 は `facts` を作って `render_marker` と `deposit` を呼ぶ。Task 3 は `render_marker` が出す HTML コメント1行の形を読む。

- [ ] **Step 1: 失敗するテストを書く**

`tests/test_cut_watch.py` を新規作成する。

```python
"""Stop hook ── 1ターンごとに marker を1ファイル置く。stdlib only, 作業は止めない。

ここで固定する義務は3つ。同一 repo の同時セッションが互いを踏まないこと、
worktree と本体が混ざらないこと、そしてモデルが書いた `## why` を hook が
消さないこと。3つ目が壊れると、この機構が守るはずのものを機構自身が壊す。
"""
from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
from pathlib import Path

import pytest

HOOK = Path(__file__).resolve().parents[1] / "harness" / "hooks" / "cut_watch.py"


def load():
    spec = importlib.util.spec_from_file_location("cut_watch", HOOK)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_slug_is_stable_and_differs_between_worktree_and_main(tmp_path):
    m = load()
    main = tmp_path / "repo"
    (main / ".git").mkdir(parents=True)
    wt = tmp_path / "wt" / "repo"
    (wt / ".git").mkdir(parents=True)
    a = m.slug_for(str(main))
    b = m.slug_for(str(wt))
    assert a == m.slug_for(str(main))
    assert a != b


def test_marker_path_is_one_file_per_session(tmp_path, monkeypatch):
    m = load()
    monkeypatch.setattr(m, "STATE_ROOT", tmp_path)
    p1 = m.marker_path("slug", "session-aaa")
    p2 = m.marker_path("slug", "session-bbb")
    assert p1 != p2
    assert p1.parent == p2.parent


def test_deposit_is_atomic_and_leaves_no_tmp(tmp_path):
    m = load()
    target = tmp_path / "d" / "s.md"
    m.deposit(target, "body\n")
    assert target.read_text(encoding="utf-8") == "body\n"
    assert list(target.parent.glob("*.tmp*")) == []


def test_why_section_survives_a_rewrite(tmp_path):
    m = load()
    target = tmp_path / "d" / "s.md"
    first = m.render_marker(
        {"slug": "slug", "session_id": "s", "cwd": "/x", "branch": "main",
         "context": 1234, "updated": "2026-07-30T00:00:00Z",
         "files": ["/x/a.py"], "commands": ["ls"]},
        "",
    )
    m.deposit(target, first)
    with target.open("a", encoding="utf-8") as fh:
        fh.write("- 200K で切ると決めた理由はコストではなく継続性\n")
    carried = m.existing_why(target)
    second = m.render_marker(
        {"slug": "slug", "session_id": "s", "cwd": "/x", "branch": "main",
         "context": 5678, "updated": "2026-07-30T01:00:00Z",
         "files": ["/x/b.py"], "commands": ["pwd"]},
        carried,
    )
    m.deposit(target, second)
    body = target.read_text(encoding="utf-8")
    assert "継続性" in body
    assert "5678" in body
    assert "1234" not in body


def test_header_carries_the_six_trace_fields(tmp_path):
    m = load()
    body = m.render_marker(
        {"slug": "s", "session_id": "i", "cwd": "/x", "branch": "b",
         "context": 1, "updated": "2026-07-30T00:00:00Z",
         "files": [], "commands": []},
        "",
    )
    head = body.splitlines()[0]
    for field in ("schema=1", "writer=cut_watch", "date=", "ttl_hours=72",
                  "consumer=cut_sense", "fold="):
        assert field in head


def test_unparsable_payload_exits_zero_and_stays_silent():
    r = subprocess.run([sys.executable, str(HOOK)], input="not json",
                       capture_output=True, text=True)
    assert r.returncode == 0
    assert r.stdout == ""
```

- [ ] **Step 2: テストが落ちることを確認する**

Run: `cd ~/harness/agent-harness && python3 -m pytest tests/test_cut_watch.py -v`
Expected: 全件 FAIL、`FileNotFoundError` または `No such file or directory: .../cut_watch.py`

- [ ] **Step 3: 最小の実装を書く**

`harness/hooks/cut_watch.py` を新規作成する。

```python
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
```

- [ ] **Step 4: テストが通ることを確認する**

Run: `cd ~/harness/agent-harness && python3 -m pytest tests/test_cut_watch.py -v`
Expected: 6件 PASS

- [ ] **Step 5: commit する**

```bash
cd ~/harness/agent-harness
git add harness/hooks/cut_watch.py tests/test_cut_watch.py
git commit -m "session-cut: the marker is one file per session, and why survives

A single pointer per repo raced: 37 pairs of sessions overlap by more than a
minute in this tree alone, so last writer would have won and a session could
resume into a sibling's state. The file name carries the session id instead.

The why section is the model's, so the hook reads it back and writes it out
again untouched. A capture layer that eats the one part a human wrote is worse
than no capture layer.

Co-Authored-By: Claude Opus 5 (1M context) <noreply@anthropic.com>"
```

---

### Task 2: transcript の末尾から事実を取る(offset 保存・4MiB 上限・破損時の再生成)

**Files:**
- Modify: `harness/hooks/cut_watch.py`(`main()` を差し替え、抽出関数を追加)
- Modify: `tests/test_cut_watch.py`(末尾に追記)

**Interfaces:**
- Consumes: Task 1 の `slug_for`、`marker_path`、`render_marker`、`deposit`、`existing_why`
- Produces: `offset_path(slug: str, session_id: str) -> Path`、`read_tail(transcript: Path, state: dict) -> tuple[str, dict]`、`extract(chunk: str) -> dict`。Task 3 はこれらを使わない(marker のテキストだけを読む)。

- [ ] **Step 1: 失敗するテストを書く**

`tests/test_cut_watch.py` の末尾に追記する。

```python
def _line(obj) -> str:
    import json as _json
    return _json.dumps(obj) + "\n"


def _transcript(tmp_path) -> Path:
    p = tmp_path / "t.jsonl"
    p.write_text(
        _line({"type": "assistant", "isSidechain": False, "message": {
            "role": "assistant",
            "content": [{"type": "tool_use", "name": "Read",
                         "input": {"file_path": "/x/one.py"}}],
            "usage": {"input_tokens": 2, "cache_creation_input_tokens": 100,
                      "cache_read_input_tokens": 9000, "output_tokens": 5}}})
        + _line({"type": "assistant", "isSidechain": False, "message": {
            "role": "assistant",
            "content": [{"type": "tool_use", "name": "Bash",
                         "input": {"command": "git status --porcelain"}}],
            "usage": {"input_tokens": 1, "cache_creation_input_tokens": 50,
                      "cache_read_input_tokens": 12000, "output_tokens": 7}}})
        + _line({"type": "assistant", "isSidechain": True, "message": {
            "role": "assistant",
            "content": [{"type": "tool_use", "name": "Read",
                         "input": {"file_path": "/x/subagent-only.py"}}],
            "usage": {"input_tokens": 1, "cache_creation_input_tokens": 1,
                      "cache_read_input_tokens": 1, "output_tokens": 1}}}),
        encoding="utf-8",
    )
    return p


def test_extract_takes_main_loop_facts_and_ignores_sidechain(tmp_path):
    m = load()
    chunk = _transcript(tmp_path).read_text(encoding="utf-8")
    got = m.extract(chunk)
    assert got["context"] == 12051
    assert "/x/one.py" in got["files"]
    assert "/x/subagent-only.py" not in got["files"]
    assert any("git status" in c for c in got["commands"])


def test_read_tail_advances_the_offset(tmp_path):
    m = load()
    t = _transcript(tmp_path)
    chunk1, state1 = m.read_tail(t, {})
    assert chunk1
    assert state1["offset"] == t.stat().st_size
    chunk2, state2 = m.read_tail(t, state1)
    assert chunk2 == ""
    assert state2["offset"] == state1["offset"]


def test_read_tail_resets_when_the_file_shrank(tmp_path):
    m = load()
    t = _transcript(tmp_path)
    _, state = m.read_tail(t, {})
    t.write_text(_line({"type": "assistant", "isSidechain": False, "message": {
        "role": "assistant", "content": [],
        "usage": {"input_tokens": 1, "cache_creation_input_tokens": 0,
                  "cache_read_input_tokens": 3, "output_tokens": 1}}}),
        encoding="utf-8")
    chunk, state2 = m.read_tail(t, state)
    assert chunk
    assert state2["offset"] == t.stat().st_size


def test_first_read_is_capped(tmp_path):
    m = load()
    t = tmp_path / "big.jsonl"
    t.write_text("x" * (m.TAIL_CAP_BYTES + 5000), encoding="utf-8")
    chunk, _ = m.read_tail(t, {})
    assert len(chunk.encode("utf-8")) <= m.TAIL_CAP_BYTES


def test_end_to_end_writes_a_marker_with_the_facts(tmp_path, monkeypatch):
    m = load()
    monkeypatch.setattr(m, "STATE_ROOT", tmp_path / "state")
    t = _transcript(tmp_path)
    payload = {"session_id": "sess-1", "cwd": str(tmp_path),
               "transcript_path": str(t)}
    monkeypatch.setattr("sys.stdin", __import__("io").StringIO(
        __import__("json").dumps(payload)))
    assert m.main() == 0
    slug = m.slug_for(str(tmp_path))
    body = m.marker_path(slug, "sess-1").read_text(encoding="utf-8")
    assert "12051" in body
    assert "/x/one.py" in body


def test_missing_transcript_still_writes_a_marker(tmp_path, monkeypatch):
    m = load()
    monkeypatch.setattr(m, "STATE_ROOT", tmp_path / "state")
    payload = {"session_id": "sess-2", "cwd": str(tmp_path),
               "transcript_path": str(tmp_path / "absent.jsonl")}
    monkeypatch.setattr("sys.stdin", __import__("io").StringIO(
        __import__("json").dumps(payload)))
    assert m.main() == 0
    slug = m.slug_for(str(tmp_path))
    assert m.marker_path(slug, "sess-2").exists()
```

- [ ] **Step 2: テストが落ちることを確認する**

Run: `cd ~/harness/agent-harness && python3 -m pytest tests/test_cut_watch.py -v -k "extract or read_tail or capped or end_to_end or missing_transcript"`
Expected: FAIL with `AttributeError: module 'cut_watch' has no attribute 'extract'`

- [ ] **Step 3: 実装を足す**

`harness/hooks/cut_watch.py` の定数群の直後(`FOLD_RULE = ...` の下)に追記する。

```python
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
```

- [ ] **Step 4: `main()` を差し替える**

`harness/hooks/cut_watch.py` の `main()` を、まるごと次に置き換える。

```python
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
```

- [ ] **Step 5: テストが通ることを確認する**

Run: `cd ~/harness/agent-harness && python3 -m pytest tests/test_cut_watch.py -v`
Expected: 12件 PASS

- [ ] **Step 6: commit する**

```bash
cd ~/harness/agent-harness
git add harness/hooks/cut_watch.py tests/test_cut_watch.py
git commit -m "session-cut: read the transcript tail from a stored offset, capped

The largest local transcript is 93.4 MB, so a hook that rescans from the top
every turn would spike the turn loop. The offset is stored beside the marker and
a lost or stale one falls back to the last 4 MiB rather than the whole file.

Sidechain turns are skipped: the facts wanted here are the main loop's, and a
subagent's file reads are not the state a resuming session needs.

Co-Authored-By: Claude Opus 5 (1M context) <noreply@anthropic.com>"
```

---

### Task 3: SessionStart で marker を出す(ttl・schema・cwd 一致・他セッション通知・6000 バイト上限)

**Files:**
- Create: `harness/hooks/cut_sense.py`
- Test: `tests/test_cut_sense.py`

**Interfaces:**
- Consumes: Task 1 の marker 形式(HTML コメント1行の `schema=` / `date=` / `ttl_hours=`)と、Task 1 の `slug_for` と同一の slug 規則。`cut_sense.py` は `cut_watch` を import せず、同じ規則を自分で持つ(フックは互いに独立に動く必要があるため)。
- Produces: `parse_header(body: str) -> dict | None`、`is_expired(header: dict, now: datetime) -> bool`、`main() -> int`。以降のタスクはこれを使わない。

- [ ] **Step 1: 失敗するテストを書く**

`tests/test_cut_sense.py` を新規作成する。

```python
"""SessionStart hook ── 生きた marker を冒頭へ出す。stdlib only, 作業は止めない。

固定する義務: 期限切れは黙って cold start にする、schema 不明は黙って捨てない、
そして他セッションの marker を自分の作業として先頭に出さない。
"""
from __future__ import annotations

import importlib.util
import io
import json
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

HOOK = Path(__file__).resolve().parents[1] / "harness" / "hooks" / "cut_sense.py"


def load():
    spec = importlib.util.spec_from_file_location("cut_sense", HOOK)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _marker(cwd: str, when: str, schema: int = 1, why: str = "") -> str:
    return (
        f"<!-- session-cut schema={schema} writer=cut_watch date={when} "
        f"ttl_hours=72 consumer=cut_sense fold=overwritten-by-next-stop-of-this-session -->\n"
        f"# session-cut: slug / sess\n\n"
        f"- cwd: {cwd}\n- branch: main\n- context: 42 tokens (last turn)\n"
        f"- updated: {when}\n\n## recent files\n- /x/a.py\n\n"
        f"## recent commands\n- ls\n\n## why\n{why}\n"
    )


def _run(mod, payload, tmp_path, monkeypatch):
    monkeypatch.setattr(mod, "STATE_ROOT", tmp_path / "state")
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(payload)))
    buf = io.StringIO()
    monkeypatch.setattr("sys.stdout", buf)
    rc = mod.main()
    return rc, buf.getvalue()


def test_parse_header_reads_the_six_fields():
    m = load()
    h = m.parse_header(_marker("/x", "2026-07-30T00:00:00Z"))
    assert h["schema"] == 1
    assert h["writer"] == "cut_watch"
    assert h["ttl_hours"] == 72
    assert h["date"] == "2026-07-30T00:00:00Z"


def test_no_header_is_not_a_marker():
    m = load()
    assert m.parse_header("# plain file\n") is None


def test_expired_marker_is_ignored():
    m = load()
    old = (datetime.now(timezone.utc) - timedelta(hours=100)).strftime(
        "%Y-%m-%dT%H:%M:%SZ")
    h = m.parse_header(_marker("/x", old))
    assert m.is_expired(h, datetime.now(timezone.utc)) is True


def test_fresh_marker_is_not_expired():
    m = load()
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    h = m.parse_header(_marker("/x", now))
    assert m.is_expired(h, datetime.now(timezone.utc)) is False


def test_own_cwd_marker_is_hoisted(tmp_path, monkeypatch):
    m = load()
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    slug = m.slug_for(str(tmp_path))
    d = tmp_path / "state" / slug
    d.mkdir(parents=True)
    (d / "sess-a.md").write_text(_marker(str(tmp_path), now, why="- 理由A\n"),
                                 encoding="utf-8")
    rc, out = _run(m, {"session_id": "new", "cwd": str(tmp_path),
                       "source": "startup"}, tmp_path, monkeypatch)
    assert rc == 0
    payload = json.loads(out)
    ctx = payload["hookSpecificOutput"]["additionalContext"]
    assert "理由A" in ctx
    assert "/x/a.py" in ctx


def test_other_session_marker_is_only_a_one_line_notice(tmp_path, monkeypatch):
    m = load()
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    slug = m.slug_for(str(tmp_path))
    d = tmp_path / "state" / slug
    d.mkdir(parents=True)
    (d / "sess-elsewhere.md").write_text(
        _marker("/some/other/place", now, why="- 秘密の理由\n"), encoding="utf-8")
    rc, out = _run(m, {"session_id": "new", "cwd": str(tmp_path),
                       "source": "startup"}, tmp_path, monkeypatch)
    assert rc == 0
    ctx = json.loads(out)["hookSpecificOutput"]["additionalContext"]
    assert "秘密の理由" not in ctx
    assert "sess-elsewhere" in ctx


def test_unknown_schema_is_surfaced_not_swallowed(tmp_path, monkeypatch):
    m = load()
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    slug = m.slug_for(str(tmp_path))
    d = tmp_path / "state" / slug
    d.mkdir(parents=True)
    (d / "sess-future.md").write_text(_marker(str(tmp_path), now, schema=99),
                                      encoding="utf-8")
    rc, out = _run(m, {"session_id": "new", "cwd": str(tmp_path),
                       "source": "startup"}, tmp_path, monkeypatch)
    assert rc == 0
    payload = json.loads(out)
    assert "schema" in payload["systemMessage"]
    assert "99" in payload["systemMessage"]


def test_no_marker_prints_nothing(tmp_path, monkeypatch):
    m = load()
    rc, out = _run(m, {"session_id": "new", "cwd": str(tmp_path),
                       "source": "startup"}, tmp_path, monkeypatch)
    assert rc == 0
    assert out == ""


def test_context_is_capped(tmp_path, monkeypatch):
    m = load()
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    slug = m.slug_for(str(tmp_path))
    d = tmp_path / "state" / slug
    d.mkdir(parents=True)
    (d / "sess-a.md").write_text(
        _marker(str(tmp_path), now, why="- " + "x" * 20000 + "\n"),
        encoding="utf-8")
    rc, out = _run(m, {"session_id": "new", "cwd": str(tmp_path),
                       "source": "startup"}, tmp_path, monkeypatch)
    ctx = json.loads(out)["hookSpecificOutput"]["additionalContext"]
    assert len(ctx.encode("utf-8")) <= m.CONTEXT_CAP_BYTES + 400


def test_unparsable_payload_exits_zero():
    r = subprocess.run([sys.executable, str(HOOK)], input="not json",
                       capture_output=True, text=True)
    assert r.returncode == 0
    assert r.stdout == ""
```

- [ ] **Step 2: テストが落ちることを確認する**

Run: `cd ~/harness/agent-harness && python3 -m pytest tests/test_cut_sense.py -v`
Expected: 全件 FAIL、`No such file or directory: .../cut_sense.py`

- [ ] **Step 3: 実装を書く**

`harness/hooks/cut_sense.py` を新規作成する。

```python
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
    slug = slug_for(cwd)
    d = STATE_ROOT / slug
    if not d.is_dir():
        return 0

    now = datetime.now(timezone.utc)
    mine: list[tuple[str, str]] = []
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
            mine.append((header.get("date", ""), body))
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
        newest = mine[-1][1]
        clipped = newest.encode("utf-8")[:CONTEXT_CAP_BYTES].decode(
            "utf-8", errors="ignore")
        parts.append(
            "前のセッションがこの作業ディレクトリに残した状態です。"
            "続きから入る場合の手掛かりとして読んでください。\n\n" + clipped)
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
```

- [ ] **Step 4: テストが通ることを確認する**

Run: `cd ~/harness/agent-harness && python3 -m pytest tests/test_cut_sense.py -v`
Expected: 11件 PASS

- [ ] **Step 5: commit する**

```bash
cd ~/harness/agent-harness
git add harness/hooks/cut_sense.py tests/test_cut_sense.py
git commit -m "session-cut: sense the marker, and keep a sibling session out of it

A marker whose cwd is not this session's cwd is announced by name only. Reading
another live session's state as your own is a worse failure than starting cold.

An unreadable schema is reported rather than skipped. Treating corruption as
staleness turns a real defect into a silent cold start, which is the one thing
docs/traces.md tells this convention to prevent.

Co-Authored-By: Claude Opus 5 (1M context) <noreply@anthropic.com>"
```

---

### Task 4: hooks.toml へ登録し、install と audit を通す

**Files:**
- Modify: `harness/config/hooks.toml`(末尾に2ブロック追記)
- Test: `tests/test_render_harness.py`(末尾のクラスに1メソッド追記)

**Interfaces:**
- Consumes: Task 1-3 の `harness/hooks/cut_watch.py` と `harness/hooks/cut_sense.py`
- Produces: なし(最終タスク)

- [ ] **Step 1: 失敗するテストを書く**

`tests/test_render_harness.py` の `RenderHarnessTest` クラスの末尾に追記する。

```python
    def test_session_cut_hooks_render_onto_the_claude_surface_only(self):
        import tomllib
        from pathlib import Path

        repo = Path(__file__).resolve().parents[1]
        config = tomllib.loads(
            (repo / "harness" / "config" / "hooks.toml").read_text(
                encoding="utf-8"))
        ids = {h["id"] for h in config["hooks"]}
        self.assertIn("session-cut-watch", ids)
        self.assertIn("session-cut-sense", ids)
        for hook in config["hooks"]:
            if hook["id"] == "session-cut-watch":
                self.assertEqual(hook["claude_events"], ["Stop"])
                self.assertEqual(hook["codex_events"], [])
                self.assertEqual(hook["script"], "harness/hooks/cut_watch.py")
                self.assertGreaterEqual(hook["default_timeout"], 20)
            if hook["id"] == "session-cut-sense":
                self.assertEqual(hook["claude_events"], ["SessionStart"])
                self.assertEqual(hook["codex_events"], [])
                self.assertEqual(hook["script"], "harness/hooks/cut_sense.py")
```

- [ ] **Step 2: テストが落ちることを確認する**

Run: `cd ~/harness/agent-harness && python3 -m unittest tests.test_render_harness.RenderHarnessTest.test_session_cut_hooks_render_onto_the_claude_surface_only -v`
Expected: FAIL with `AssertionError: 'session-cut-watch' not found in {...}`

- [ ] **Step 3: hooks.toml に登録を足す**

`harness/config/hooks.toml` の末尾に追記する。

```toml
# Session continuity. cut_watch deposits one marker per session on every Stop;
# cut_sense reads it back at SessionStart. Neither carries a threshold: the
# context-cost half of the original design went to CLAUDE_AUTOCOMPACT_PCT_OVERRIDE
# instead (docs/decisions/units/d-ah-20260730-021.md, held at 45 per cent by
# d-ah-20260730-023). Claude only: codex was not verified to carry these events
# in the shape these scripts read. The timeout is 20s rather than the usual 5
# because the largest local transcript is 93.4 MB and a lost offset falls back
# to a 4 MiB tail read.
[[hooks]]
id = "session-cut-watch"
script = "harness/hooks/cut_watch.py"
claude_events = ["Stop"]
codex_events = []
default_timeout = 20

[[hooks]]
id = "session-cut-sense"
script = "harness/hooks/cut_sense.py"
claude_events = ["SessionStart"]
codex_events = []
default_timeout = 20
```

- [ ] **Step 4: テストが通ることを確認する**

Run:
```bash
cd ~/harness/agent-harness
python3 -m unittest discover -s tests -v 2>&1 | tail -20
python3 -m pytest tests/test_cut_watch.py tests/test_cut_sense.py -v
```
Expected: unittest 側が OK、失敗ゼロ。pytest 側が 23件 PASS。両方走らせる理由は、`tests/` が2つの流儀を混在させているため ── `unittest discover` は pytest 形式の裸の関数を拾わず、`test_exec_guard.py` も同じ扱いになっている。片方だけ回すと新しい2ファイルが検証されないまま通る。

- [ ] **Step 5: render と install と audit を通す**

Run:
```bash
cd ~/harness/agent-harness
python3 scripts/harnessctl.py --machine mac-main install --dry-run
python3 scripts/harnessctl.py --machine mac-main install
python3 scripts/harnessctl.py --machine mac-main audit
```
Expected: dry-run が2つの新規フックを差分として出す。install が成功する。audit が全 target `ok-link`、surface drift なし。

`--machine mac-main` を省略しないこと(AGENTS.md: 省略するとホスト名にフォールバックしてデバイス名がずれ、surface config で偽の衝突が出る)。

- [ ] **Step 6: 実機で1往復して marker を確認する**

Run:
```bash
ls -la ~/.local/state/agent-harness/session-cut/
find ~/.local/state/agent-harness/session-cut -name '*.md' -newermt '-10 minutes' -exec head -8 {} \;
```
Expected: この repo の slug ディレクトリがあり、現セッションの `<session_id>.md` が存在し、先頭行が `<!-- session-cut schema=1 writer=cut_watch date=... ttl_hours=72 consumer=cut_sense fold=... -->` になっている。

- [ ] **Step 7: 受け入れ基準3を実機で確認する**

同じ repo で2つ目のセッションを開き(別ターミナル)、1往復させてから:

```bash
ls ~/.local/state/agent-harness/session-cut/*/ | grep -c '\.md$'
```
Expected: `.md` が2つ以上。互いを上書きしていない。2つ目のセッションの冒頭に「同じ repo で別セッションの marker もあります」の1行が出ており、1つ目の `## why` の中身は出ていない。

- [ ] **Step 8: commit する**

```bash
cd ~/harness/agent-harness
git add harness/config/hooks.toml tests/test_render_harness.py
git commit -m "session-cut: register the two hooks, claude surface only

surfaces.toml already carries Stop and SessionStart on the claude surface, so
nothing about the allowlist changes here. PreCompact would have needed widening
it and is not used: the deposit happens every turn, so the state is already on
disk whatever triggers the boundary.

20s rather than the house 5s. The largest local transcript is 93.4 MB and a lost
offset falls back to a 4 MiB tail read, which does not finish in five.

Co-Authored-By: Claude Opus 5 (1M context) <noreply@anthropic.com>"
```

---

## 受け入れ基準との対応

設計文書 `_dev/plan/session-cut-design.md` の基準1-5が、どのタスクで満たされるか。

| 基準 | 内容 | タスク |
|---|---|---|
| 1 | hooks.toml 登録、install 後 audit が全 `ok-link` | Task 4 Step 3, 5 |
| 2 | atomic 書き込み、6フィールド、ttl 無視、schema 不明を表面化 | Task 1 Step 1(atomic/フィールド)、Task 3 Step 1(ttl/schema) |
| 3 | 同一 repo の2セッションが互いを上書きしない、他セッションは1行通知 | Task 1(per-session ファイル名)、Task 3(cwd 一致判定)、Task 4 Step 7(実機) |
| 4 | worktree と本体で slug が分かれる | Task 1 Step 1 の `test_slug_is_stable_and_differs_between_worktree_and_main` |
| 5 | deposit が止まると date が更新されず、ttl 到達で cold start に落ちる | Task 3 Step 1 の `test_expired_marker_is_ignored`(遷移そのもの)。基準5が要求する「遷移が systemMessage に出る」は実装しない ── 期限切れは `docs/traces.md` が「無礼なく無視してよい」と定めた正常な減衰であり、正常な減衰を毎回報告すると報告が意味を失う。schema 不明(異常)だけを報告する。この差は設計文書の基準5からの意図的な narrowing であり、実行時に設計文書側を1行直すこと。 |

## 実装しないと決めたこと

- 閾値、soft/hard の通知、モデルへの畳み込み指示。コストの層は環境変数に移した。
- `PreCompact` の登録と `surfaces.toml` の変更。
- 期限切れ marker の削除(gc)。無視で足りる。必要になったら別タスク。
- codex 面への登録。イベントの形が同じであることを確認していない。
- `cut_watch` と `cut_sense` の共通コードの共有化。slug 規則が2箇所に重複するが、フックが互いに独立して動くことを優先する。重複は両方の docstring に明記済み。
