import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"

import extract
import pair


def _load():
    b = extract.extract(FIXTURES / "sample_before.html")
    a = extract.extract(FIXTURES / "sample_after.html")
    return pair.pair(b, a)


def test_identical_text_is_unchanged():
    res = _load()
    texts = [u["text"] for u in res["unchanged"]]
    assert "受付フォルダから本日分を取り込みました。" in texts
    assert "ログインIDを入力してください" in texts


def test_reworded_sentence_becomes_a_changed_pair():
    res = _load()
    pairs = [(c["before"]["text"], c["after"]["text"]) for c in res["changed"]]
    assert ("担当者の処理状況を表示します。",
            "担当者の対応状況を表示します。") in pairs


def test_a_rewrite_below_threshold_is_not_paired():
    """人間には言い換えでも、閾値に届かなければ対にしない。

    この 2 文の類似度は 0.471。閾値 0.6 を下げれば対になるが、下げる根拠は
    まだ無い(実際の手直しがどの帯域に出るかは第1段が集めるまで不明)。
    対を捏造するより取りこぼす側に倒す、という設計判断をここで固定する。
    """
    b = [{"kind": "md", "addr": "md:0", "text": "担当者の処理状況を表示します。"}]
    a = [{"kind": "md", "addr": "md:0",
          "text": "担当者がいま抱えている案件を出します。"}]
    res = pair.pair(b, a)
    assert res["changed"] == []
    assert [x["text"] for x in res["removed"]] == ["担当者の処理状況を表示します。"]
    assert [x["text"] for x in res["added"]] == ["担当者がいま抱えている案件を出します。"]
    assert res["removed"][0] is b[0]


def test_new_sentence_is_added_not_paired():
    res = _load()
    assert "あとから足した段落です。" in [u["text"] for u in res["added"]]
    assert all(c["after"]["text"] != "あとから足した段落です。"
               for c in res["changed"])


def test_deleted_sentence_is_removed_not_paired():
    res = _load()
    assert "要確認：登記事項証明書が見当たりません。" in [
        u["text"] for u in res["removed"]]


def test_every_before_unit_lands_in_exactly_one_bucket_by_identity():
    """保存則をオブジェクトの同一性で固定する。

    件数だけを見ていると、unit が返り値から消えていても和が合ってしまう
    (実際にレビューでその穴が見つかった)。`is` で数える。
    """
    b = extract.extract(FIXTURES / "sample_before.html")
    a = extract.extract(FIXTURES / "sample_after.html")
    res = pair.pair(b, a)
    for u in b:
        hits = (sum(1 for x in res["unchanged"] if x is u)
                + sum(1 for c in res["changed"] if c["before"] is u)
                + sum(1 for x in res["removed"] if x is u))
        assert hits == 1, u["text"]
    assert len(res["unchanged"]) + len(res["changed"]) + len(res["removed"]) == len(b)


def test_after_units_are_returned_by_identity_where_they_appear():
    """手直し後の unit も、返るときは呼び出し側の dict そのもの。

    `unchanged` は手直し前側だけなので、同一文の手直し後 unit はどこにも
    現れない。これは仕様であって取りこぼしではない。
    """
    b = extract.extract(FIXTURES / "sample_before.html")
    a = extract.extract(FIXTURES / "sample_after.html")
    res = pair.pair(b, a)
    for c in res["changed"]:
        assert any(v is c["after"] for v in a)
    for v in res["added"]:
        assert any(x is v for x in a)
    unchanged_texts = {u["text"] for u in res["unchanged"]}
    accounted = (len(res["changed"]) + len(res["added"])
                 + len([v for v in a if v["text"] in unchanged_texts]))
    assert accounted == len(a)



def test_dissimilar_pair_below_threshold_is_not_matched():
    b = [{"kind": "md", "addr": "md:0", "text": "犬が走っています。"}]
    a = [{"kind": "md", "addr": "md:0", "text": "会計年度は四月に始まります。"}]
    res = pair.pair(b, a)
    assert res["changed"] == []
    assert len(res["removed"]) == 1
    assert len(res["added"]) == 1
