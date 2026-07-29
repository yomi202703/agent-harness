import json
import subprocess
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))

import pytest

import gripe

FULL = {"context": "rationale.html の走行後", "quote": "なんとも言えん",
        "expected": "その場で指摘が出てほしかった", "unknown": "ドラフトかどうか"}


def _run(*argv):
    return subprocess.run(
        [sys.executable, str(SCRIPTS / "gripe.py"), *argv],
        capture_output=True, text=True)


def test_all_four_fields_are_required():
    """後から復元できない欄を空で通さない。

    状況・期待・未知は、不満が出た瞬間にしか正確に採れない。ここを任意に
    すると後で読む側が推測で埋めるか、corpus を読み直すことになる。
    """
    for missing in gripe.FIELDS:
        rec = dict(FULL)
        rec[missing] = ""
        with pytest.raises(ValueError):
            gripe.add(rec, dest=Path("/dev/null/never"))


def test_whitespace_is_not_a_value():
    rec = dict(FULL, quote="   ")
    with pytest.raises(ValueError):
        gripe.add(rec, dest=Path("/dev/null/never"))


def test_a_full_record_is_written(tmp_path):
    """正の対照。上の 2 本が「常に落ちる」ので通っていないことを示す。"""
    dest = tmp_path / "friction.jsonl"
    gripe.add(dict(FULL, date="2026-07-30"), dest=dest)
    got = json.loads(dest.read_text(encoding="utf-8").strip())
    assert got["quote"] == "なんとも言えん"


def test_defaults_are_filled_by_add_not_by_the_caller(tmp_path):
    """`add` を直に呼んでも `list` から見える形になる。

    既定値を CLI 側にも置いていた時、`add` 経由の行は `status` を持たず、
    `list` の既定(open のみ)に一生出てこなかった。控えたのに見えない不満は、
    控えていないより悪い。record の形は `add` の 1 箇所だけが決める。
    """
    dest = tmp_path / "friction.jsonl"
    got = gripe.add(dict(FULL), dest=dest)
    assert got["status"] == "open"
    assert got["promoted_to"] is None
    assert got["date"]                       # 自動で入る
    assert gripe.load(dest)[0]["status"] == "open"


def test_append_never_overwrites(tmp_path):
    """台帳は追記のみ。2 件目が 1 件目を消さない。"""
    dest = tmp_path / "friction.jsonl"
    gripe.add(dict(FULL, quote="一件目"), dest=dest)
    gripe.add(dict(FULL, quote="二件目"), dest=dest)
    assert [r["quote"] for r in gripe.load(dest)] == ["一件目", "二件目"]


def test_quote_is_stored_verbatim(tmp_path):
    """言い回しを触らない。迷いと断定は別の状態なので、均すと情報が消える。"""
    raw = "うーん。なんとも言えん。──で区切る方が「綺麗」だと思うんだけど、どう？"
    dest = tmp_path / "friction.jsonl"
    gripe.add(dict(FULL, quote=raw), dest=dest)
    assert gripe.load(dest)[0]["quote"] == raw


def test_list_shows_open_by_default(tmp_path):
    dest = tmp_path / "friction.jsonl"
    gripe.add(dict(FULL, quote="開いている"), dest=dest)
    gripe.add(dict(FULL, quote="閉じた", status="closed"), dest=dest)
    r = _run("list", "--dest", str(dest))
    assert r.returncode == 0
    assert "開いている" in r.stdout
    assert "閉じた" not in r.stdout          # 既定は open だけ
    r_all = _run("list", "--all", "--dest", str(dest))
    assert "閉じた" in r_all.stdout          # 正の対照: --all なら出る


def test_cli_refuses_a_missing_field(tmp_path):
    dest = tmp_path / "friction.jsonl"
    r = _run("add", "--context", "x", "--quote", "y", "--expected", "z",
             "--dest", str(dest))
    assert r.returncode != 0
    assert "--unknown" in r.stderr
    assert not dest.exists()                 # 拒んだ後に台帳を作らない


def test_ledger_is_bound_to_the_package_not_the_cwd():
    """既定の置き場は起動位置で変わらない。

    cwd 相対にすると、repo 直下から走らせた時とパッケージ直下から走らせた時で
    別の台帳に書き分かれ、どちらにも全部が無い状態になる。
    """
    assert gripe.DEST == SCRIPTS.parent / "_dev" / "friction.jsonl"
    assert gripe.DEST.is_absolute()
