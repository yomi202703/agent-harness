import subprocess
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"

import run


def _run(*argv):
    return subprocess.run([sys.executable, str(SCRIPTS / "run.py"), *argv],
                          capture_output=True, text=True)


def test_vault_is_one_per_artifact_per_day():
    a = run.vault_for("/x/y/報告書.md", "2026-07-30")
    b = run.vault_for("/other/報告書.md", "2026-07-31")
    assert a.name == "報告書-2026-07-30"
    assert b.name == "報告書-2026-07-31"
    assert a.parent == b.parent == run.VAULT_ROOT


def test_a_missing_artifact_stops_before_making_a_vault(tmp_path, monkeypatch):
    """子 process なので HOME で縛る。`monkeypatch.setattr` は届かない ──
    届かないまま「作られていない」を主張すると、常に真の空振りになる。"""
    monkeypatch.setenv("HOME", str(tmp_path))
    r = _run("start", str(tmp_path / "nope.md"))
    assert r.returncode == 2
    assert not (tmp_path / "research" / "ai-tone").exists()


def test_start_writes_both_intermediates(tmp_path, monkeypatch):
    """正の対照。手順1と2が続けて走り、両方の実体が vault に残る。"""
    monkeypatch.setenv("HOME", str(tmp_path))
    r = _run("start", str(FIXTURES / "sample.md"), "--date", "2026-07-30")
    assert r.returncode == 0, r.stderr
    vault = tmp_path / "research" / "ai-tone" / "sample-2026-07-30"
    assert (vault / "before.json").exists()
    assert (vault / "flags.json").exists()


def test_check_flags_without_making_a_baseline(tmp_path, monkeypatch):
    """作成後の経路。指摘は出るが、控え(before.json)は作らない。"""
    monkeypatch.setenv("HOME", str(tmp_path))
    r = _run("check", str(FIXTURES / "sample.md"), "--date", "2026-07-30")
    assert r.returncode == 0, r.stderr
    vault = tmp_path / "research" / "ai-tone" / "sample-2026-07-30"
    assert (vault / "check-1.json").exists()
    assert (vault / "check-1.flags.json").exists()
    assert not (vault / "before.json").exists()
    assert "対は採れない" in r.stdout


def test_check_does_not_touch_an_existing_capture(tmp_path, monkeypatch):
    """既に控えがある成果物に当てても、控えと指摘は書き換わらない。

    作成後の成果物には owner の手が入っている可能性がある。それで before を
    上書きすると、控えが「手直しの前」でなくなり、対が嘘になる。
    """
    monkeypatch.setenv("HOME", str(tmp_path))
    assert _run("start", str(FIXTURES / "sample.md"),
                "--date", "2026-07-30").returncode == 0
    vault = tmp_path / "research" / "ai-tone" / "sample-2026-07-30"
    before = (vault / "before.json").read_text(encoding="utf-8")
    flags = (vault / "flags.json").read_text(encoding="utf-8")

    assert _run("check", str(FIXTURES / "sample.md"),
                "--date", "2026-07-30").returncode == 0
    assert (vault / "before.json").read_text(encoding="utf-8") == before
    assert (vault / "flags.json").read_text(encoding="utf-8") == flags
    assert (vault / "check-1.json").exists()


def test_repeated_checks_do_not_overwrite_each_other(tmp_path, monkeypatch):
    """直しながら何度も当てるのが check の使い方。前回の指摘を消さない。"""
    monkeypatch.setenv("HOME", str(tmp_path))
    for _ in range(2):
        assert _run("check", str(FIXTURES / "sample.md"),
                    "--date", "2026-07-30").returncode == 0
    vault = tmp_path / "research" / "ai-tone" / "sample-2026-07-30"
    assert (vault / "check-1.json").exists()
    assert (vault / "check-2.json").exists()


def test_check_stops_on_a_missing_artifact(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    r = _run("check", str(tmp_path / "nope.html"))
    assert r.returncode == 2
    assert not (tmp_path / "research" / "ai-tone").exists()


def test_below_floor_stops_before_flagging(tmp_path, monkeypatch):
    """床を割ったら指摘に進まない。控えも指摘も残さない。

    取り出せていない本文がある状態の 0 件は、綺麗なのか見ていないのかを
    区別できない。ここで止めるのが `extract` の床の意味である。
    """
    monkeypatch.setenv("HOME", str(tmp_path))
    src = tmp_path / "js.html"
    src.write_text(
        '<html><body><p>本文です。</p><script>\n// %s\n</script></body></html>'
        % ("かなが山ほど入った註釈です。" * 40), encoding="utf-8")
    r = _run("start", str(src), "--date", "2026-07-30")
    assert r.returncode == 2
    vault = tmp_path / "research" / "ai-tone" / "js-2026-07-30"
    assert not (vault / "before.json").exists()
    assert not (vault / "flags.json").exists()
