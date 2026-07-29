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
