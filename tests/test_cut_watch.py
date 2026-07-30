"""Stop hook ── 1ターンごとに marker を1ファイル置く。stdlib only, 作業は止めない。

ここで固定する義務は3つ。同一 repo の同時セッションが互いを踏まないこと、
worktree と本体が混ざらないこと、そしてモデルが書いた `## why` を hook が
消さないこと。3つ目が壊れると、この機構が守るはずのものを機構自身が壊す。
"""
from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path

HOOK = Path(__file__).resolve().parents[1] / "harness" / "hooks" / "cut_watch.py"


def load():
    spec = importlib.util.spec_from_file_location("cut_watch", HOOK)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _git(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args],
        capture_output=True, text=True, check=True,
    )


def test_slug_is_stable_and_differs_between_worktree_and_main(tmp_path):
    """本物の `git worktree add` で確かめる。

    空の `.git` ディレクトリでは git が repo と認めず `_git_toplevel` が None を
    返すので、cwd フォールバックだけを通って slug が分かれ、受け入れ基準4が主張
    する「toplevel が worktree 側を返す」は検査されないまま合格する。
    """
    m = load()
    main = tmp_path / "repo"
    main.mkdir()
    _git("init", "-q", str(main))
    _git("-C", str(main), "commit", "-q", "--allow-empty", "-m", "seed")
    wt = tmp_path / "wt"
    _git("-C", str(main), "worktree", "add", "-q", "-b", "side", str(wt))

    a = m.slug_for(str(main))
    b = m.slug_for(str(wt))
    assert a == m.slug_for(str(main))
    assert a != b
    assert m._git_toplevel(str(wt)) == str(wt)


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


def test_header_carries_the_six_trace_fields():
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
