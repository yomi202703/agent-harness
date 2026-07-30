import json
import subprocess
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))

import score

EM = "—"


def _unit(addr, text, kind="md"):
    return {"kind": kind, "addr": addr, "text": text}


def test_flag_on_a_fixed_sentence_is_a_hit():
    before = _unit("md:0", "前" + EM + "後の説明です。")
    after = _unit("md:0", "前と後の説明です。")
    paired = {"unchanged": [], "changed": [
        {"before": before, "after": after, "ratio": 0.9}],
        "added": [], "removed": []}
    flags = [{"rule": "R002", "addr": "md:0", "kind": "md",
              "text": before["text"], "match": EM, "note": "n"}]
    res = score.score(flags, paired)
    assert [f["rule"] for f in res["hit"]] == ["R002"]
    assert res["false_positive"] == []
    assert res["miss"] == []


def test_flag_on_an_untouched_sentence_is_a_false_positive():
    u = _unit("md:0", "前" + EM + "後の説明です。")
    paired = {"unchanged": [u], "changed": [], "added": [], "removed": []}
    flags = [{"rule": "R002", "addr": "md:0", "kind": "md",
              "text": u["text"], "match": EM, "note": "n"}]
    res = score.score(flags, paired)
    assert [f["rule"] for f in res["false_positive"]] == ["R002"]
    assert res["hit"] == []


def test_flag_surviving_the_rewrite_is_a_false_positive():
    before = _unit("md:0", "前" + EM + "後の説明です。")
    after = _unit("md:0", "前" + EM + "後の話です。")
    paired = {"unchanged": [], "changed": [
        {"before": before, "after": after, "ratio": 0.9}],
        "added": [], "removed": []}
    flags = [{"rule": "R002", "addr": "md:0", "kind": "md",
              "text": before["text"], "match": EM, "note": "n"}]
    res = score.score(flags, paired)
    assert [f["rule"] for f in res["false_positive"]] == ["R002"]
    assert res["hit"] == []


def test_unflagged_rewrite_is_a_miss():
    before = _unit("md:0", "担当者の処理状況を表示します。")
    after = _unit("md:0", "担当者がいま抱えている案件を出します。")
    paired = {"unchanged": [], "changed": [
        {"before": before, "after": after, "ratio": 0.5}],
        "added": [], "removed": []}
    res = score.score([], paired)
    assert len(res["miss"]) == 1
    assert res["miss"][0]["before"]["text"] == before["text"]


def test_ledger_pairs_start_pending_and_carry_the_six_fields():
    before = _unit("md:0", "あ。")
    after = _unit("md:0", "い。")
    paired = {"unchanged": [], "changed": [
        {"before": before, "after": after, "ratio": 0.5}],
        "added": [], "removed": []}
    scored = score.score([], paired)
    led = score.draft_ledger("art.html", "2026-07-29", 0.95, [], paired, scored)
    assert led["pairs"][0]["status"] == "pending"
    for field in ("before", "after", "kind", "reason", "layer",
                  "general", "source"):
        assert field in led["pairs"][0]
    assert led["pairs"][0]["kind"] is None
    assert led["pairs"][0]["source"] == "art.html"


def test_write_ledger_lands_one_file_per_artifact(tmp_path):
    led = {"artifact": "a/b/c.html", "captured_at": "2026-07-29", "pairs": []}
    p = score.write_ledger(led, tmp_path)
    assert p.parent == tmp_path
    assert p.suffix == ".json"
    assert "c" in p.name and "2026-07-29" in p.name
    assert json.loads(p.read_text(encoding="utf-8"))["artifact"] == "a/b/c.html"


def test_write_ledger_refuses_to_overwrite(tmp_path):
    led = {"artifact": "c.html", "captured_at": "2026-07-29", "pairs": []}
    score.write_ledger(led, tmp_path)
    try:
        score.write_ledger(led, tmp_path)
    except FileExistsError:
        return
    raise AssertionError("既存の台帳を黙って上書きしてはいけない")


def test_distinct_artifacts_sharing_a_stem_do_not_collide(tmp_path):
    """別の成果物が同じ台帳名に落ちないこと。

    stem だけで名前を作ると `a/c.html` と `b/c.md` が衝突し、2 本目が
    上書き拒否で止まる。拒否は同じ成果物の採り直しのためのもので、
    別物の衝突に使うと捕獲が「もう採点済み」に見えて止まる。
    """
    a = {"artifact": "a/c.html", "captured_at": "2026-07-29", "pairs": []}
    b = {"artifact": "b/c.md", "captured_at": "2026-07-29", "pairs": []}
    pa = score.write_ledger(a, tmp_path)
    pb = score.write_ledger(b, tmp_path)
    assert pa != pb
    assert json.loads(pa.read_text(encoding="utf-8"))["artifact"] == "a/c.html"
    assert json.loads(pb.read_text(encoding="utf-8"))["artifact"] == "b/c.md"


def test_deleted_flagged_sentence_is_a_hit():
    """文ごと消された指摘は hit。指摘した文字列は成果物から出て行った。"""
    u = _unit("md:0", "前" + EM + "後の説明です。")
    paired = {"unchanged": [], "changed": [], "added": [], "removed": [u]}
    flags = [{"rule": "R002", "addr": "md:0", "kind": "md",
              "text": u["text"], "match": EM, "note": "n"}]
    res = score.score(flags, paired)
    assert [f["rule"] for f in res["hit"]] == ["R002"]
    assert res["false_positive"] == []


def test_every_flag_lands_in_exactly_one_bucket():
    """指摘の分割。1 つの文が複数の指摘を持つ場合も取りこぼさない。

    同じ文に 2 つの指摘があり、書き換えで片方だけが消えた場合、
    hit と false_positive に 1 つずつ入り、合計は指摘の数と一致する。
    """
    before = _unit("md:0", "前" + EM + "後の**強調**です。")
    after = _unit("md:0", "前と後の**強調**です。")
    paired = {"unchanged": [], "changed": [
        {"before": before, "after": after, "ratio": 0.9}],
        "added": [], "removed": []}
    flags = [
        {"rule": "R002", "addr": "md:0", "kind": "md",
         "text": before["text"], "match": EM, "note": "n"},
        {"rule": "R001", "addr": "md:0", "kind": "md",
         "text": before["text"], "match": "**強調**", "note": "n"},
    ]
    res = score.score(flags, paired)
    assert len(res["hit"]) + len(res["false_positive"]) == len(flags)
    assert [f["rule"] for f in res["hit"]] == ["R002"]
    assert [f["rule"] for f in res["false_positive"]] == ["R001"]
    assert res["miss"] == []


def _cli(*argv):
    return subprocess.run(
        [sys.executable, str(SCRIPTS / "score.py"), *argv],
        capture_output=True, text=True)


def _fixture_run(tmp_path):
    """flags と pairs を最小限で用意する。中身より書き込みの有無を見る。"""
    flags = tmp_path / "flags.json"
    pairs = tmp_path / "pairs.json"
    flags.write_text(json.dumps([]), encoding="utf-8")
    pairs.write_text(json.dumps({"changed": [], "added": [], "removed": [],
                                 "unchanged": []}, ensure_ascii=False),
                     encoding="utf-8")
    return flags, pairs


def test_dry_run_writes_no_ledger(tmp_path):
    """試し走行が辞書を汚さない。

    2026-07-30 に実演で走らせた対が `~/.claude/tone-dict/` に入り、手で消した。
    辞書は証拠しか持たない ── 合成の対が混ざると、後から証拠と区別できない。
    """
    flags, pairs = _fixture_run(tmp_path)
    dest = tmp_path / "dict"
    r = _cli("run", "--flags", str(flags), "--pairs", str(pairs),
             "--artifact", "/x/y.md", "--captured-at", "2026-07-30",
             "--coverage", "1.0", "--dry-run")
    assert r.returncode == 0
    assert "書かない" in r.stdout
    assert not dest.exists()


def test_without_dry_run_it_does_write(tmp_path):
    """正の対照。上が「常に書かない」わけではないことを示す。"""
    flags, pairs = _fixture_run(tmp_path)
    dest = tmp_path / "dict"
    r = _cli("run", "--flags", str(flags), "--pairs", str(pairs),
             "--artifact", "/x/y.md", "--captured-at", "2026-07-30",
             "--coverage", "1.0", "--dest", str(dest))
    assert r.returncode == 0
    assert list(dest.glob("*.json"))


def test_dest_and_dry_run_cannot_be_given_together(tmp_path):
    """「どこに書くか」と「書かない」は同時に言えない。黙って片方を勝たせない。"""
    flags, pairs = _fixture_run(tmp_path)
    r = _cli("run", "--flags", str(flags), "--pairs", str(pairs),
             "--artifact", "/x/y.md", "--captured-at", "2026-07-30",
             "--coverage", "1.0", "--dest", str(tmp_path / "d"), "--dry-run")
    assert r.returncode != 0
