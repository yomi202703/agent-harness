import json
import subprocess
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))

import pytest

import problem

FULL = {"context": "rationale.html の走行後", "quote": "なんとも言えん",
        "expected": "走行中に指摘が出れば閉じられる", "unknown": "ドラフトかどうか"}


def _run(*argv):
    return subprocess.run(
        [sys.executable, str(SCRIPTS / "problem.py"), *argv],
        capture_output=True, text=True)


def test_all_four_fields_are_required():
    """後から復元できない欄を空で通さない。

    出所・閉条件・未知は、問題が出た瞬間にしか正確に採れない。ここを任意に
    すると後で読む側が推測で埋めるか、会話を読み直すことになる。
    """
    for missing in problem.FIELDS:
        with pytest.raises(ValueError):
            problem.add(dict(FULL, **{missing: ""}),
                        dest=Path("/dev/null/never"))


def test_whitespace_is_not_a_value():
    with pytest.raises(ValueError):
        problem.add(dict(FULL, quote="   "), dest=Path("/dev/null/never"))


def test_a_full_record_is_written(tmp_path):
    """正の対照。上の 2 本が「常に落ちる」ので通っていないことを示す。"""
    dest = tmp_path / "problems.jsonl"
    problem.add(dict(FULL, date="2026-07-30"), dest=dest)
    got = json.loads(dest.read_text(encoding="utf-8").strip())
    assert got["quote"] == "なんとも言えん"
    assert got["kind"] == "problem"


def test_defaults_are_filled_by_add_not_by_the_caller(tmp_path):
    """`add` を直に呼んでも `list` から見える形になる。

    既定値を CLI 側にも置いていた時、`add` 経由の行は種別を持たず、`list` に
    一生出てこなかった。控えたのに見えない問題は、控えていないより悪い。
    """
    dest = tmp_path / "problems.jsonl"
    got = problem.add(dict(FULL), dest=dest)
    assert got["kind"] == "problem" and got["id"] and got["date"]
    assert problem.fold(problem.load(dest))[0]["status"] == "open"


def test_quote_is_stored_verbatim(tmp_path):
    """言い回しを触らない。迷いと断定は別の状態なので、均すと情報が消える。"""
    raw = "不満っていうか、問題っていうかだな。"
    dest = tmp_path / "problems.jsonl"
    problem.add(dict(FULL, quote=raw), dest=dest)
    assert problem.load(dest)[0]["quote"] == raw


def test_ids_do_not_collide_within_a_day(tmp_path):
    dest = tmp_path / "problems.jsonl"
    a = problem.add(dict(FULL, date="2026-07-30"), dest=dest)
    b = problem.add(dict(FULL, date="2026-07-30"), dest=dest)
    assert a["id"] != b["id"] == "2026-07-30-2"


def test_close_requires_evidence(tmp_path):
    """根拠を指せないものは閉じられない。不満と問題を分けているのはここ。"""
    dest = tmp_path / "problems.jsonl"
    p = problem.add(dict(FULL), dest=dest)
    with pytest.raises(ValueError):
        problem.close(p["id"], "fixed", "", dest=dest)
    with pytest.raises(ValueError):
        problem.close(p["id"], "fixed", "   ", dest=dest)
    assert problem.fold(problem.load(dest))[0]["status"] == "open"


def test_close_with_evidence_folds_into_the_status(tmp_path):
    """正の対照。根拠があれば閉じる ── 上が「常に落ちる」わけではない。"""
    dest = tmp_path / "problems.jsonl"
    p = problem.add(dict(FULL), dest=dest)
    problem.close(p["id"], "fixed", "decisions 2026-07-30 の entry", dest=dest)
    folded = problem.fold(problem.load(dest))
    assert folded[0]["status"] == "fixed"
    assert folded[0]["closed_by"]["ref"] == "decisions 2026-07-30 の entry"


def test_closing_never_rewrites_the_original_claim(tmp_path):
    """追記のみ。閉じても元の主張は原文のまま残る。"""
    dest = tmp_path / "problems.jsonl"
    p = problem.add(dict(FULL, quote="原文のまま"), dest=dest)
    problem.close(p["id"], "not-a-problem", "owner 判断", dest=dest)
    lines = problem.load(dest)
    assert len(lines) == 2                      # 書き換えではなく追記
    assert lines[0]["quote"] == "原文のまま"
    assert lines[0].get("status") is None       # 元の行に状態を書き込まない


def test_unknown_id_and_double_close_are_refused(tmp_path):
    dest = tmp_path / "problems.jsonl"
    p = problem.add(dict(FULL), dest=dest)
    with pytest.raises(ValueError):
        problem.close("2026-01-01-9", "fixed", "x", dest=dest)
    problem.close(p["id"], "fixed", "x", dest=dest)
    with pytest.raises(ValueError):
        problem.close(p["id"], "fixed", "y", dest=dest)


def test_close_kind_is_constrained(tmp_path):
    dest = tmp_path / "problems.jsonl"
    p = problem.add(dict(FULL), dest=dest)
    with pytest.raises(ValueError):
        problem.close(p["id"], "closed", "x", dest=dest)


def test_list_shows_open_by_default(tmp_path):
    dest = tmp_path / "problems.jsonl"
    a = problem.add(dict(FULL, quote="開いている"), dest=dest)
    b = problem.add(dict(FULL, quote="閉じた"), dest=dest)
    problem.close(b["id"], "fixed", "根拠あり", dest=dest)
    r = _run("list", "--dest", str(dest))
    assert r.returncode == 0 and a["id"] in r.stdout
    assert "開いている" in r.stdout
    assert "閉じた" not in r.stdout
    assert "閉じた" in _run("list", "--all", "--dest", str(dest)).stdout


def test_cli_refuses_a_missing_field(tmp_path):
    dest = tmp_path / "problems.jsonl"
    r = _run("add", "--context", "x", "--quote", "y", "--expected", "z",
             "--dest", str(dest))
    assert r.returncode != 0 and "--unknown" in r.stderr
    assert not dest.exists()                    # 拒んだ後に台帳を作らない


def test_ledger_is_bound_to_the_package_not_the_cwd():
    """既定の置き場は起動位置で変わらない。

    cwd 相対にすると、repo 直下から走らせた時とパッケージ直下から走らせた時で
    別の台帳に書き分かれ、どちらにも全部が無い状態になる。
    """
    assert problem.DEST == SCRIPTS.parent / "_dev" / "problems.jsonl"
    assert problem.DEST.is_absolute()


def test_raised_by_defaults_to_owner_and_is_constrained(tmp_path):
    """誰が言い出したかを欄に持つ。

    台帳は owner の異議を受けるために作ったが、使っていて私が見つける問題も
    ある(実演で辞書を汚した件)。それを `quote` に自分の言葉で入れると、
    「言い出した側の言葉そのまま」という欄の意味が壊れる。
    """
    dest = tmp_path / "problems.jsonl"
    assert problem.add(dict(FULL), dest=dest)["raised_by"] == "owner"
    mine = problem.add(dict(FULL, raised_by="claude"), dest=dest)
    assert mine["raised_by"] == "claude"
    with pytest.raises(ValueError):
        problem.add(dict(FULL, raised_by="somebody"), dest=dest)


def test_list_shows_who_raised_it(tmp_path):
    dest = tmp_path / "problems.jsonl"
    problem.add(dict(FULL, quote="私が見つけた", raised_by="claude"), dest=dest)
    out = _run("list", "--dest", str(dest)).stdout
    assert "by claude" in out


def test_an_opinion_can_be_adopted_or_declined(tmp_path):
    """意見にも自然に言える閉じ方がある。

    2026-07-30-1 と -5 は壊れたものではなく「そうしたい」という意見で、
    `fixed` とも `not-a-problem` とも言えなかった。控える時に型を聞かず、
    閉じる時に何が起きたかを言う。
    """
    dest = tmp_path / "problems.jsonl"
    a = problem.add(dict(FULL, quote="この形の方が良い"), dest=dest)
    b = problem.add(dict(FULL, quote="こうしたい"), dest=dest)
    problem.close(a["id"], "adopted", "SKILL.md に入れた", dest=dest)
    problem.close(b["id"], "declined", "owner 判断で見送り", dest=dest)
    got = {r["id"]: r["status"] for r in problem.fold(problem.load(dest))}
    assert got[a["id"]] == "adopted"
    assert got[b["id"]] == "declined"


def test_the_retired_word_is_refused_for_new_closes(tmp_path):
    """`decided` は 4 語に置き換えたので、新しくは使えない。"""
    dest = tmp_path / "problems.jsonl"
    p = problem.add(dict(FULL), dest=dest)
    with pytest.raises(ValueError):
        problem.close(p["id"], "decided", "x", dest=dest)


def test_a_historical_close_word_still_reads(tmp_path):
    """過去の行は壊れない。読む側は保存された値をそのまま出す。

    2026-07-30-2 は `decided` で閉じてある。語彙を絞った時に既存の台帳が
    読めなくなると、追記のみで残した意味が無くなる。
    """
    dest = tmp_path / "problems.jsonl"
    p = problem.add(dict(FULL), dest=dest)
    with dest.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps({"id": p["id"], "kind": "close",
                             "date": "2026-07-30", "as": "decided",
                             "ref": "古い語"}, ensure_ascii=False) + "\n")
    assert problem.fold(problem.load(dest))[0]["status"] == "decided"
