import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"

import pytest

import extract
import rules

EM = "—"


def test_only_two_proven_rules_exist():
    """推測で規則を足さない。増やす時は decisions に根拠を書いてから。"""
    assert [r["id"] for r in rules.RULES] == ["R001", "R002"]


def test_bold_rule_fires_on_markdown():
    units = [{"kind": "md", "addr": "md:0", "text": "これは**強調**です。"}]
    got = rules.flag(units)
    assert [f["rule"] for f in got] == ["R001"]
    assert got[0]["match"] == "**強調**"


def test_bold_rule_does_not_fire_on_html():
    """HTML では ** が <strong> になっており出現しない。"""
    units = [{"kind": "html-body", "addr": "html-body:0",
              "text": "これは**強調**です。"}]
    assert [f["rule"] for f in rules.flag(units)] == []


def test_emdash_rule_fires_on_every_kind():
    """em dash は記法ではなく文字なので HTML でも markdown でも出る。"""
    for kind in ("md", "html-body", "html-attr", "js-string"):
        units = [{"kind": kind, "addr": kind + ":0",
                  "text": "前" + EM + "後"}]
        assert [f["rule"] for f in rules.flag(units)] == ["R002"], kind


def test_clean_text_produces_no_flags():
    units = [{"kind": "md", "addr": "md:0", "text": "ふつうの文です。"}]
    assert rules.flag(units) == []


def test_flag_carries_addr_and_note():
    units = [{"kind": "md", "addr": "md:7", "text": "これは**強調**です。"}]
    f = rules.flag(units)[0]
    assert f["addr"] == "md:7"
    assert f["kind"] == "md"
    assert set(f) == {"rule", "addr", "kind", "text", "match", "note"}
    assert f["note"] == rules.RULES[0]["note"]


def test_one_unit_can_produce_several_flags():
    """1 文に複数の一致があれば、一致ごとに 1 件ずつ出る(文ごとではない)。"""
    units = [{"kind": "md", "addr": "md:0", "text": "**あ**と**い**です。"}]
    got = rules.flag(units)
    assert [f["rule"] for f in got] == ["R001", "R001"]
    assert [f["match"] for f in got] == ["**あ**", "**い**"]


def test_two_rules_can_fire_on_the_same_unit():
    units = [{"kind": "md", "addr": "md:0",
              "text": "**強調**と" + EM + "です。"}]
    got = rules.flag(units)
    assert sorted(f["rule"] for f in got) == ["R001", "R002"]
    assert all(f["addr"] == "md:0" for f in got)


def test_kind_vocabulary_has_one_definition():
    """辞書の kind 語彙は取り出し層のものと同一。書き写しではない。

    2026-07-30 まで両者が独立に同じ 4 語を持っており、extract に 5 つ目を
    足した時 ALL_KINDS が追従せず、`kinds: ALL_KINDS` の規則がその kind を
    素通りする経路があった。素通りは 0 件として出るので、綺麗なのか見て
    いないのかが区別できない。
    """
    assert rules.ALL_KINDS == list(extract.KINDS)
    assert rules.RULES[1]["kinds"] == list(extract.KINDS)   # R002 は全 kind


def test_extract_refuses_a_kind_the_dictionary_does_not_know():
    """宣言していない kind で unit を作れない。ずれる状態そのものを塞ぐ。"""
    seen, units, tally = set(), [], [0]
    with pytest.raises(ValueError):
        extract._collect(["日本語の文です。"], "html-title", seen, units, tally)
    assert units == []              # 拒んだ後に何も残らない


def test_declared_kinds_are_all_reachable():
    """正の対照。KINDS の 4 語は実際に fixture から出る ── 上の 2 本が
    「誰も通らない語を守っている」だけでないことをここで示す。"""
    seen = set()
    for fx in ("sample.md", "sample_before.html"):
        seen |= {u["kind"] for u in extract.extract(FIXTURES / fx)}
    assert seen == set(extract.KINDS)
