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
