"""deep lane ── vendored な natural-japanese の指摘を ai-tone の形に写す層。

lint.py 自体は上流の 89 本の対照試験が見ている。ここが見るのは写し方だけで、
検出器の正しさは見ない ── 上流の検体をこちらで採点し直すと、上流が閾値を直した
時にこちらが理由なく赤くなる。
"""
import json
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))

import pytest

import deep
import rules


def _finding(**kw):
    base = {"line": 12, "category": "low_burstiness", "excerpt": "burstiness=-0.36",
            "severity": "warn", "detail": "閾値未満", "related_lines": None}
    base.update(kw)
    return base


def test_the_vendored_linter_is_actually_there():
    """呼び出しであって移植ではないので、vendor が消えるとこの層は死ぬ。"""
    assert deep.LINT.is_file(), deep.LINT


def test_mapped_flag_has_exactly_the_eight_fields_verdict_reads():
    """欄を増やすと片方の lane でしか使えない flag ができる。"""
    got = deep.to_flags({"findings": [_finding()]})
    assert len(got) == 1
    assert set(got[0]) == {"rule", "origin", "source",
                           "addr", "kind", "text", "match", "note"}


def test_rule_id_is_the_upstream_category():
    """上流が閾値を校正した単位が category なので、返す単位もそこに合わせる。"""
    got = deep.to_flags({"findings": [_finding()]})
    assert got[0]["rule"] == "NJ-low_burstiness"
    assert got[0]["origin"] == "external"
    assert deep.NJ_UPSTREAM in got[0]["source"]


def test_deep_addr_does_not_collide_with_the_regex_lane_namespace():
    """`md:0` は unit の序数、`deep:L20` は行番号。同じ名前空間に置くと、
    verdict の同一性キー (artifact, rule, addr, match) が別物を同じと見る。"""
    got = deep.to_flags({"findings": [_finding(line=20)]})
    assert got[0]["addr"] == "deep:L20"
    assert not got[0]["addr"].startswith("md:")


def test_severity_survives_the_mapping():
    """落とすと、owner が「直さない」と答えた時に上流が弱いと判定していたのか
    どうかが読めなくなる。"""
    got = deep.to_flags({"findings": [_finding(severity="info")]})
    assert "severity=info" in got[0]["note"]


def test_related_lines_survive_when_present():
    got = deep.to_flags({"findings": [_finding(related_lines=[20, 22, 24])]})
    assert "関連行: 20, 22, 24" in got[0]["note"]


def test_categories_the_regex_lane_already_owns_are_dropped_by_default():
    """N001〜N055 が同じ一覧を持っている。両方出すと owner が二度答える。"""
    findings = [_finding(category="forbidden_phrase"),
                _finding(category="translationese"),
                _finding(category="low_burstiness")]
    kept = deep.to_flags({"findings": findings})
    assert [f["rule"] for f in kept] == ["NJ-low_burstiness"]
    every = deep.to_flags({"findings": findings}, keep_all=True)
    assert len(every) == 3


def test_the_dropped_categories_are_the_ones_the_regex_lane_really_has():
    """落とす判断が本当かを規則側から確かめる。片方だけ直すと黙って穴が空く。"""
    assert deep.OWNED_BY_REGEX_LANE == ("forbidden_phrase", "translationese")
    nj = [r for r in rules.RULES if r["id"].startswith("N")]
    assert any("FORBIDDEN_PHRASES" in r["source"] for r in nj)
    assert any("TRANSLATIONESE_PATTERNS" in r["source"] for r in nj)


def test_statistical_finding_without_a_hit_string_still_has_a_match():
    """統計由来には「当たった文字列」が無い。空にすると同一性キーが潰れる。"""
    got = deep.to_flags({"findings": [_finding(excerpt="")]})
    assert got[0]["match"] == "low_burstiness"


def test_empty_report_maps_to_no_flags():
    assert deep.to_flags({"findings": []}) == []
    assert deep.to_flags({}) == []


def test_running_the_donor_leaves_no_generated_files_behind():
    """走らせるだけで vendor が汚れないこと。

    python は import した先の隣に `__pycache__/*.pyc` を書く。無改変を約束した
    木にそれが増えると NOTICE.md の主張が嘘になる。2026-08-17 の最初の走行で実際に
    1 件出て、leak-check の DATAFILE が拾って気付いた ── vendoring 時の照合は
    upstream の 100 blob が在ることだけを見ていて、余分なファイルを見ていなかった。
    照合は両向きでないと「無改変」を言えない。
    """
    vendor = deep.LINT.parents[2]
    generated = [str(p.relative_to(vendor))
                 for p in vendor.rglob("*")
                 if p.is_dir() and p.name == "__pycache__"]
    assert generated == [], generated


def test_the_donor_is_run_with_bytecode_writing_off():
    """上の性質を保つ 1 行が消えていないこと。"""
    src = (Path(deep.__file__)).read_text(encoding="utf-8")
    assert "PYTHONDONTWRITEBYTECODE" in src
