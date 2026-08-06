import json
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))

import pytest

import verdict


def _flags(n=3):
    return [{"rule": "R00%d" % (i + 1), "origin": "owner", "source": "CLAUDE.md",
             "addr": "md:%d" % i, "kind": "md", "match": "—",
             "text": "文 %d です。" % i, "note": "note %d" % i}
            for i in range(n)]


def _read(path):
    return [json.loads(l) for l in
            path.read_text(encoding="utf-8").splitlines() if l.strip()]


def test_spec_takes_the_form_the_owner_answers_in():
    assert verdict.parse_spec("1,3-5") == {1, 3, 4, 5}
    assert verdict.parse_spec("") == set()


def test_a_number_cannot_be_both_fix_and_leave():
    """矛盾を黙って片方に倒さない。どちらを勝たせても嘘の証拠になる。"""
    with pytest.raises(ValueError):
        verdict.build(_flags(), "a.md", {1}, {1}, "2026-07-31")


def test_a_number_outside_the_flags_is_refused():
    with pytest.raises(ValueError):
        verdict.build(_flags(2), "a.md", {3}, set(), "2026-07-31")


def test_verdicts_carry_the_flag_and_its_origin():
    recs = verdict.build(_flags(), "a.md", {1}, {2}, "2026-07-31")
    assert [r["verdict"] for r in recs] == ["fix", "leave"]
    assert recs[0]["rule"] == "R001"
    assert recs[0]["origin"] == "owner"
    # 実文を持たせるのは、vault が消えても台帳だけで読めるようにするため。
    assert recs[0]["text"] == "文 0 です。"


def test_unanswered_flags_are_not_recorded_as_leave(tmp_path):
    """答えていないことと「直さない」は別の状態。均すと証拠が水増しされる。"""
    dest = tmp_path / "verdicts.jsonl"
    verdict.append(verdict.build(_flags(3), "a.md", {1}, set(), "2026-07-31"),
                   dest)
    assert len(_read(dest)) == 1


def test_a_changed_mind_is_appended_and_marked(tmp_path):
    """上書きしない。揺れたこと自体がデータで、消すと一度で決まったのと
    区別できなくなる。"""
    dest = tmp_path / "verdicts.jsonl"
    first = verdict.build(_flags(1), "a.md", {1}, set(), "2026-07-31")
    verdict.append(first, dest)
    again = verdict.build(_flags(1), "a.md", set(), {1}, "2026-08-01",
                          [verdict.key_of(r) for r in verdict.load(dest)])
    verdict.append(again, dest)
    rows = _read(dest)
    assert [r["verdict"] for r in rows] == ["fix", "leave"]
    assert [r["repeat"] for r in rows] == [False, True]


def test_the_same_flag_in_another_artifact_is_not_a_repeat(tmp_path):
    dest = tmp_path / "verdicts.jsonl"
    verdict.append(verdict.build(_flags(1), "a.md", {1}, set(), "2026-07-31"),
                   dest)
    other = verdict.build(_flags(1), "b.md", {1}, set(), "2026-07-31",
                          [verdict.key_of(r) for r in verdict.load(dest)])
    assert other[0]["repeat"] is False


def test_tally_counts_per_rule_not_per_run():
    recs = (verdict.build(_flags(2), "a.md", {1}, {2}, "2026-07-31")
            + verdict.build(_flags(2), "b.md", {1}, set(), "2026-07-31"))
    t = verdict.tally(recs)
    assert t["R001"] == {"origin": "owner", "fix": 2, "leave": 0}
    assert t["R002"] == {"origin": "owner", "fix": 0, "leave": 1}


def test_the_ledger_is_append_only(tmp_path):
    dest = tmp_path / "verdicts.jsonl"
    verdict.append(verdict.build(_flags(2), "a.md", {1}, set(), "2026-07-31"),
                   dest)
    verdict.append(verdict.build(_flags(2), "a.md", set(), {2}, "2026-07-31"),
                   dest)
    assert len(_read(dest)) == 2


def test_the_default_ledger_sits_with_the_dictionary():
    """中間物ではなく辞書の側に置く。実文が入るので扱いは辞書と同じ。"""
    assert verdict.DEST.parent == Path.home() / ".claude" / "tone-dict"
