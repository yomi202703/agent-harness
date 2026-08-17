import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"

import re

import pytest

import extract
import rules

EM = "—"


def test_owner_rules_are_still_the_two_proven_ones():
    """house 側は推測で増やさない。owner 由来はこの 2 件のまま。

    2026-07-31 に外部由来を入れたが、それは `origin="external"` として別に
    数える。混ぜると「owner の手直しから育った規則が何件か」が読めなくなる。
    """
    owner = [r for r in rules.RULES if r["origin"] == "owner"]
    assert [r["id"] for r in owner] == ["R001", "R002"]


def test_external_rules_point_at_where_they_came_from():
    """流用した規則は出所を持つ。false_positive を上流に返せなくなるため。

    2026-08-17 まではここが `rules.UPSTREAM in source` だった。上流が 1 つしか
    無い間は同じことを言えていたが、2 つ目(coji/natural-japanese)を入れた時点で
    「出所がある」ではなく「出所が textlint である」を検査していたと分かったので、
    宣言済みの上流の集合に対する所属に直した。集合を閉じておくのは、出所欄に何か
    書いてあれば通る検査が、書き間違えた出所を捕まえられないため。
    """
    ext = [r for r in rules.RULES if r["origin"] == "external"]
    assert ext, "外部由来が 1 件も無い"
    for r in ext:
        assert any(u in r["source"] for u in rules.EXTERNAL_UPSTREAMS), r["id"]


def test_type_rules_say_they_are_only_type_derived():
    """型のみ由来は流用と別に数える。表層形は house が書いたもので、上流の
    証拠はその日本語の文字列には付いていない。"""
    typed = [r for r in rules.RULES if r["origin"] == "type"]
    assert typed, "型由来が 1 件も無い"
    assert all(rules.TYPE_UPSTREAM in r["source"] for r in typed)
    assert all("型のみ由来" in r["note"] for r in typed)


def test_every_rule_has_a_unique_id_and_a_valid_pattern():
    ids = [r["id"] for r in rules.RULES]
    assert len(ids) == len(set(ids))
    for r in rules.RULES:
        re.compile(r["pattern"])            # 壊れた規則は黙って 0 件になる
        assert set(r["kinds"]) <= set(extract.KINDS), r["id"]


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
    assert set(f) == {"rule", "origin", "source",
                      "addr", "kind", "text", "match", "note"}
    assert f["origin"] == "owner"
    assert f["note"] == rules.RULES[0]["note"]


def test_external_rule_fires_and_says_it_is_external():
    units = [{"kind": "md", "addr": "md:0", "text": "これは革命的な仕組みです。"}]
    got = rules.flag(units)
    assert [(f["rule"], f["origin"]) for f in got] == [("E001", "external")]


def test_external_prose_rules_reach_html_but_md_only_ones_do_not():
    """誇張表現は文字なので HTML にも出る。箇条書きの型は markdown の記法。"""
    text = "- **注意**: 完全に効率的な仕組みです。"
    md = rules.flag([{"kind": "md", "addr": "md:0", "text": text}])
    html = rules.flag([{"kind": "html-body", "addr": "html-body:0", "text": text}])
    assert {"E005", "E039"} <= {f["rule"] for f in md}
    assert {"E005", "E039"} <= {f["rule"] for f in html}
    assert "E049" in {f["rule"] for f in md}
    assert "E049" not in {f["rule"] for f in html}


def test_by_origin_counts_the_three_systems_separately():
    counts = rules.by_origin(rules.RULES)
    assert counts["owner"] == 2
    assert set(counts) == {"owner", "external", "type"}
    assert sum(counts.values()) == len(rules.RULES)


def test_type_rule_fires_on_the_form_it_was_written_for():
    """否定の対句。owner が指示した書き換えで rationale から 10 件消えた型。"""
    units = [{"kind": "html-body", "addr": "html-body:0",
              "text": "これは単なる改善ではなく、土台の入れ替えです。"}]
    got = [f for f in rules.flag(units) if f["origin"] == "type"]
    assert [f["rule"] for f in got] == ["T001"]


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


# ---- coji/natural-japanese 由来(2026-08-17 に吸収) --------------------------

def test_natural_japanese_rules_carry_their_own_upstream():
    """3 つ目の上流。textlint 由来と混ぜて数えない。

    件数を固定するのは、上流が語を足した時にこちらが黙って増えないようにする
    ため。増やすなら pin した commit を上げて、この数も一緒に動かす。
    """
    nj = [r for r in rules.RULES if r["id"].startswith("N")]
    assert len(nj) == 55
    assert all(r["origin"] == "external" for r in nj)
    assert all(rules.NJ_UPSTREAM in r["source"] for r in nj)
    assert all(r["id"] not in {x["id"] for x in rules.RULES if x is not r}
               for r in nj)


def test_weak_signal_rules_admit_they_are_weak():
    """上流がコーパスで severity を下げた 5 語。弱いと書いていないと、owner が
    「直さない」と答えた時に規則が元から弱いのか owner の趣味なのか読めない。"""
    weak_ids = {"N006", "N008", "N019", "N021", "N036"}
    for r in rules.RULES:
        if r["id"] in weak_ids:
            assert "弱いシグナル" in r["note"], r["id"]
        elif r["id"].startswith("N"):
            assert "弱いシグナル" not in r["note"], r["id"]


def test_transitive_source_is_named_but_not_claimed_as_the_upstream():
    """正面から系・空虚な形容・空虚な動詞は coji が k16shikano から取ったもの。

    note には書くが source は coji で止める。false_positive を返す相手は、
    こちらが実際に流用した先であって、その先の先ではない。
    """
    nj = [r for r in rules.RULES if r["id"].startswith("N")]
    transitive = [r for r in nj if "k16shikano" in r["note"]]
    assert {r["id"] for r in transitive} == {
        "N031", "N032", "N033", "N034", "N035",          # 正面から系
        "N036", "N037", "N038", "N039", "N040", "N041", "N042",  # 空虚な形容
        "N043", "N044", "N045", "N046", "N047",          # 空虚な動詞・予告口調
    }
    assert all("k16shikano" not in r["source"] for r in transitive)


def test_absorbed_phrases_do_not_double_up_on_rules_we_already_had():
    """上流の一覧と既存の辞書が同じ語を持っていた 2 件は入れていない。

    二重に入れると一つの当たりに二つの規則が付き、owner が同じ箇所へ二度答える。
    3 列は規則ごとに付くので、それは規則が生き残った証拠の水増しになる。
    """
    for text, owner_id in (("言うまでもなく", "E030"),
                           ("することができます", "E028")):
        units = [{"kind": "md", "addr": "md:0", "text": text}]
        assert [f["rule"] for f in rules.flag(units)] == [owner_id], text


def test_absorbed_phrase_rules_fire_on_prose_the_old_dictionary_missed():
    """吸収の理由そのもの。同じ文に対して旧 62 規則は 0 件だった。"""
    text = "結論として、この取り組みは不可欠だと言えるでしょう。"
    units = [{"kind": "md", "addr": "md:0", "text": text}]
    got = rules.flag(units)
    assert {f["rule"] for f in got} == {"N010", "N036", "N001"}
    old = [r for r in rules.RULES if not r["id"].startswith("N")]
    assert rules.flag(units, rules=old) == []


def test_absorbed_translationese_reaches_every_kind():
    """翻訳調は記法ではなく文の組み立てなので、どの kind でも出る。"""
    for kind in ("md", "html-body", "html-attr", "js-string"):
        units = [{"kind": kind, "addr": kind + ":0",
                  "text": "柔軟性を持つことは、標準化することによって実現できる。"}]
        got = {f["rule"] for f in rules.flag(units)}
        assert {"N052", "N053"} <= got, kind
