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


def test_sibling_sessions_sharing_the_cwd_are_named_not_dropped(
        tmp_path, monkeypatch):
    """同時セッションは cwd を共有する。最新以外を黙って捨てないこと。

    実機の初回走行で、同じ repo の3セッションが同じ cwd を報告し、cwd 一致だけを
    見る判定では2つが報告から消えていた。混線を防ぐための1行通知が、混線が最も
    起きる場合に出ないという裏返しになる。
    """
    m = load()
    now = datetime.now(timezone.utc)
    slug = m.slug_for(str(tmp_path))
    d = tmp_path / "state" / slug
    d.mkdir(parents=True)
    for name, minutes, why in (("sess-old", 30, "- 古い理由\n"),
                               ("sess-mid", 20, "- 中間の理由\n"),
                               ("sess-new", 1, "- 最新の理由\n")):
        when = (now - timedelta(minutes=minutes)).strftime("%Y-%m-%dT%H:%M:%SZ")
        (d / f"{name}.md").write_text(_marker(str(tmp_path), when, why=why),
                                      encoding="utf-8")
    rc, out = _run(m, {"session_id": "new", "cwd": str(tmp_path),
                       "source": "startup"}, tmp_path, monkeypatch)
    assert rc == 0
    ctx = json.loads(out)["hookSpecificOutput"]["additionalContext"]
    assert "最新の理由" in ctx
    assert "古い理由" not in ctx
    assert "中間の理由" not in ctx
    assert "sess-old" in ctx
    assert "sess-mid" in ctx


def test_own_marker_beats_a_newer_sibling_on_compact(tmp_path, monkeypatch):
    """compact は同じ session_id で SessionStart を撃つ。自分の marker を返すこと。

    `SessionStart:compact` はローカル transcript 全体で166回発火している実在の経路。
    同じ cwd に4本走っていると最新 marker はたいてい他人のもので、date だけで選ぶと
    compact のたびに隣のセッションの状態を自分の作業として読むことになる。
    """
    m = load()
    now = datetime.now(timezone.utc)
    slug = m.slug_for(str(tmp_path))
    d = tmp_path / "state" / slug
    d.mkdir(parents=True)
    for name, minutes, why in (("me", 10, "- 自分の理由\n"),
                               ("sibling", 1, "- 隣の理由\n")):
        when = (now - timedelta(minutes=minutes)).strftime("%Y-%m-%dT%H:%M:%SZ")
        (d / f"{name}.md").write_text(_marker(str(tmp_path), when, why=why),
                                      encoding="utf-8")
    rc, out = _run(m, {"session_id": "me", "cwd": str(tmp_path),
                       "source": "compact"}, tmp_path, monkeypatch)
    assert rc == 0
    ctx = json.loads(out)["hookSpecificOutput"]["additionalContext"]
    assert "自分の理由" in ctx
    assert "隣の理由" not in ctx
    assert "sibling" in ctx


def test_cold_startup_with_no_own_marker_takes_the_newest(tmp_path, monkeypatch):
    m = load()
    now = datetime.now(timezone.utc)
    slug = m.slug_for(str(tmp_path))
    d = tmp_path / "state" / slug
    d.mkdir(parents=True)
    for name, minutes, why in (("older", 10, "- 古い理由\n"),
                               ("newer", 1, "- 新しい理由\n")):
        when = (now - timedelta(minutes=minutes)).strftime("%Y-%m-%dT%H:%M:%SZ")
        (d / f"{name}.md").write_text(_marker(str(tmp_path), when, why=why),
                                      encoding="utf-8")
    rc, out = _run(m, {"session_id": "brand-new", "cwd": str(tmp_path),
                       "source": "startup"}, tmp_path, monkeypatch)
    assert rc == 0
    ctx = json.loads(out)["hookSpecificOutput"]["additionalContext"]
    assert "新しい理由" in ctx
    assert "古い理由" not in ctx
    assert "older" in ctx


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
    assert rc == 0
    ctx = json.loads(out)["hookSpecificOutput"]["additionalContext"]
    assert len(ctx.encode("utf-8")) <= m.CONTEXT_CAP_BYTES + 400


def test_unparsable_payload_exits_zero():
    r = subprocess.run([sys.executable, str(HOOK)], input="not json",
                       capture_output=True, text=True)
    assert r.returncode == 0
    assert r.stdout == ""
