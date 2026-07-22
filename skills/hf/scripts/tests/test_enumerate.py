import importlib
import json
import os
import sys
import urllib.error
import urllib.parse

HERE = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(HERE, ".."))

enumerate_mod = importlib.import_module("enumerate")


def _rec(i, created):
    return {"id": i, "createdAt": created, "downloads": 0, "likes": 0, "tags": []}


def _fetcher(by_tag):
    def fake(url):
        # hfapi.models_url percent-encodes the filter value (":" -> "%3A"),
        # so arxiv: arms must be unquoted before the by_tag lookup.
        tag = urllib.parse.unquote_plus(url.split("filter=")[1].split("&")[0])
        return by_tag[tag], {}
    return fake


def test_sweep_records_total_unique_and_watermark_per_arm():
    by_tag = {
        "eagle3": [_rec("a/1", "2026-05-01T00:00:00.000Z"),
                   _rec("a/2", "2026-06-01T00:00:00.000Z")],
        "dflash": [_rec("a/2", "2026-06-01T00:00:00.000Z"),
                   _rec("a/3", "2026-07-01T00:00:00.000Z")],
    }
    recs, man = enumerate_mod.sweep(["eagle3", "dflash"], fetch=_fetcher(by_tag))
    assert len(recs) == 3
    arms = {a["tag"]: a for a in man["arms"]}
    assert arms["eagle3"]["total"] == 2 and arms["eagle3"]["unique"] == 2
    assert arms["dflash"]["total"] == 2 and arms["dflash"]["unique"] == 1
    # the watermark is the newest createdAt the walk actually observed
    assert arms["dflash"]["watermark"] == "2026-07-01T00:00:00.000Z"
    assert man["gross"] == 4 and man["union"] == 3


def test_sweep_raises_on_an_arm_that_returns_nothing():
    # A typo'd tag returns HTTP 200 with an empty array. Silent, and it reads
    # as "no model does this" rather than as a mistake.
    by_tag = {"eagle3": [_rec("a/1", "2026-05-01T00:00:00.000Z")], "Speculators": []}
    try:
        enumerate_mod.sweep(["eagle3", "Speculators"], fetch=_fetcher(by_tag))
    except enumerate_mod.EmptyArm as exc:
        assert "Speculators" in str(exc)
    else:
        raise AssertionError("expected EmptyArm")


def test_sweep_raises_on_an_empty_arm_list():
    # An empty arms.json otherwise walks nothing, reports union 0, and bakes a
    # fully rendered report of nothing that reads as "the topic is empty".
    try:
        enumerate_mod.sweep([], fetch=_fetcher({}))
    except enumerate_mod.EmptyArm as exc:
        assert "arms.json" in str(exc)
    else:
        raise AssertionError("expected EmptyArm")


def test_sweep_refuses_an_approved_set_over_the_ceiling_before_walking():
    # Plan, Phase 2: over 20,000 records the run goes back to the owner rather
    # than walking. The refusal must name the arms so the owner knows which to
    # drop, and must not spend a request first.
    calls = []

    def fake(url):
        calls.append(url)
        return [], {}

    try:
        enumerate_mod.sweep(["eagle3", "text-generation"], fetch=fake,
                            live={"eagle3": 164, "text-generation": 480000})
    except enumerate_mod.TooBroad as exc:
        assert "text-generation=480000" in str(exc)
        assert str(enumerate_mod.MAX_APPROVED) in str(exc)
    else:
        raise AssertionError("expected TooBroad")
    assert calls == []


def test_sweep_allows_an_approved_set_under_the_ceiling():
    by_tag = {"eagle3": [_rec("a/1", "2026-05-01T00:00:00.000Z")]}
    recs, man = enumerate_mod.sweep(["eagle3"], fetch=_fetcher(by_tag),
                                    live={"eagle3": 164})
    assert man["union"] == 1
    assert "partial" not in man


def test_sweep_hands_back_the_pages_it_already_fetched_when_a_walk_dies():
    # Nothing is written until the last arm finishes, so one rate-limit
    # response used to discard every page already fetched. The pages are the
    # expensive part of this skill.
    by_tag = {"eagle3": [_rec("a/1", "2026-05-01T00:00:00.000Z"),
                         _rec("a/2", "2026-06-01T00:00:00.000Z")]}

    def fake(url):
        tag = urllib.parse.unquote_plus(url.split("filter=")[1].split("&")[0])
        if tag == "dflash":
            raise urllib.error.HTTPError(url, 429, "Too Many Requests", {}, None)
        return by_tag[tag], {}

    try:
        enumerate_mod.sweep(["eagle3", "dflash"], fetch=fake)
    except enumerate_mod.SweepFailed as exc:
        assert exc.tag == "dflash"
        assert sorted(exc.records) == ["a/1", "a/2"]
        assert exc.manifest["partial"] is True
        assert exc.manifest["failed_arm"] == "dflash"
        assert "429" in exc.manifest["failure"]
        # only the arms that actually finished are described
        assert [a["tag"] for a in exc.manifest["arms"]] == ["eagle3"]
    else:
        raise AssertionError("expected SweepFailed")


def test_sweep_stops_when_the_rows_gathered_pass_the_ceiling():
    # The size guard without a live count to check up front: the walk itself
    # notices, and what it fetched is still handed back rather than thrown away.
    big = [_rec("a/%d" % i, "2026-05-01T00:00:00.000Z")
           for i in range(enumerate_mod.MAX_APPROVED + 1)]
    try:
        enumerate_mod.sweep(["broad"], fetch=_fetcher({"broad": big}))
    except enumerate_mod.SweepFailed as exc:
        assert exc.manifest["partial"] is True
        assert str(enumerate_mod.MAX_APPROVED) in exc.manifest["failure"]
        assert len(exc.records) == enumerate_mod.MAX_APPROVED + 1
    else:
        raise AssertionError("expected SweepFailed")


def test_cmd_sweep_writes_the_partial_result_and_exits_non_zero(tmp_path,
                                                               monkeypatch):
    import argparse

    arms = tmp_path / "arms.json"
    arms.write_text(json.dumps(["eagle3", "dflash"]), encoding="utf-8")
    out = tmp_path / "recs.json"
    manifest = tmp_path / "manifest.json"

    def fake_walk(url, fetch=None):
        tag = urllib.parse.unquote_plus(url.split("filter=")[1].split("&")[0])
        if tag == "dflash":
            raise urllib.error.HTTPError(url, 503, "Service Unavailable", {}, None)
        return [_rec("a/1", "2026-05-01T00:00:00.000Z")]

    monkeypatch.setattr(enumerate_mod.hfapi, "walk", fake_walk)
    args = argparse.Namespace(arms=str(arms), out=str(out),
                              manifest=str(manifest), live=None)
    assert enumerate_mod.cmd_sweep(args) != 0

    written = json.loads(out.read_text(encoding="utf-8"))
    assert [r["id"] for r in written] == ["a/1"]
    man = json.loads(manifest.read_text(encoding="utf-8"))
    assert man["partial"] is True and man["failed_arm"] == "dflash"


def test_cmd_sweep_refuses_an_oversized_set_without_writing_anything(tmp_path):
    import argparse

    arms = tmp_path / "arms.json"
    arms.write_text(json.dumps(["text-generation"]), encoding="utf-8")
    live = tmp_path / "live.json"
    live.write_text(json.dumps({"text-generation": 480000}), encoding="utf-8")
    out = tmp_path / "recs.json"
    manifest = tmp_path / "manifest.json"
    args = argparse.Namespace(arms=str(arms), out=str(out),
                              manifest=str(manifest), live=str(live))
    assert enumerate_mod.cmd_sweep(args) == 2
    assert not out.exists()
    assert not manifest.exists()


def test_arm_class_separates_paper_ids_from_tags():
    assert enumerate_mod.arm_class("arxiv:2503.01840") == "arxiv"
    assert enumerate_mod.arm_class("eagle3") == "tag"


def test_sweep_flags_a_run_that_used_only_one_instrument():
    # Tag arms alone missed the EAGLE authors' own reference checkpoints at
    # 619,972 and 395,881 downloads, whose tags carry only arxiv: ids. A run
    # with no paper arm cannot claim to have looked from two directions.
    by_tag = {"eagle3": [_rec("a/1", "2026-05-01T00:00:00.000Z")]}
    _recs, man = enumerate_mod.sweep(["eagle3"], fetch=_fetcher(by_tag))
    assert man["single_instrument"] is True

    by_tag["arxiv:2503.01840"] = [_rec("a/2", "2025-03-03T00:00:00.000Z")]
    _recs, man = enumerate_mod.sweep(
        ["eagle3", "arxiv:2503.01840"], fetch=_fetcher(by_tag))
    assert man["single_instrument"] is False
    assert man["classes"] == {"tag": 1, "arxiv": 1}


def test_sweep_unique_is_a_function_of_arm_order_not_of_the_tag():
    # Same two overlapping arms, swept in both orders. "unique" counts only
    # records not already produced by an earlier arm in the list, so the two
    # arms' unique figures must swap when the order swaps -- while gross and
    # union, which do not depend on order, stay the same. If unique were
    # computed per-tag (e.g. "records this tag alone would have produced"),
    # both arms would keep the same unique figure in both orders and this
    # assertion would fail.
    by_tag = {
        "eagle3": [_rec("a/1", "2026-05-01T00:00:00.000Z"),
                   _rec("a/2", "2026-06-01T00:00:00.000Z")],
        "dflash": [_rec("a/2", "2026-06-01T00:00:00.000Z"),
                   _rec("a/3", "2026-07-01T00:00:00.000Z")],
    }
    _recs1, man1 = enumerate_mod.sweep(["eagle3", "dflash"], fetch=_fetcher(by_tag))
    _recs2, man2 = enumerate_mod.sweep(["dflash", "eagle3"], fetch=_fetcher(by_tag))
    arms1 = {a["tag"]: a for a in man1["arms"]}
    arms2 = {a["tag"]: a for a in man2["arms"]}
    assert arms1["eagle3"]["unique"] == 2 and arms1["dflash"]["unique"] == 1
    assert arms2["dflash"]["unique"] == 2 and arms2["eagle3"]["unique"] == 1
    assert man1["gross"] == man2["gross"] == 4
    assert man1["union"] == man2["union"] == 3


def test_sweep_keeps_arm_membership_on_each_record():
    by_tag = {
        "eagle3": [_rec("a/1", "2026-05-01T00:00:00.000Z")],
        "dflash": [_rec("a/1", "2026-05-01T00:00:00.000Z")],
    }
    recs, _man = enumerate_mod.sweep(["eagle3", "dflash"], fetch=_fetcher(by_tag))
    assert sorted(recs["a/1"]["_arms"]) == ["dflash", "eagle3"]


def test_lineage_reads_base_models_and_keeps_every_parent():
    # 8.6% of the population declares more than one base_model. Taking [0]
    # silently discards merge and multi-target lineage.
    records = [
        {"id": "a/1", "baseModels": {"relation": "finetune",
                                     "models": [{"id": "Qwen/Qwen3.6-27B"}]}},
        {"id": "a/2", "baseModels": {"relation": "merge",
                                     "models": [{"id": "x/p"}, {"id": "y/q"}]}},
        {"id": "a/3"},
    ]
    got = enumerate_mod.lineage(records)
    assert got["a/1"] == {"relation": "finetune",
                          "parents": ["Qwen/Qwen3.6-27B"], "resolved": True}
    assert got["a/2"]["parents"] == ["x/p", "y/q"]
    assert got["a/3"] == {"relation": None, "parents": [], "resolved": False}


def test_lineage_does_not_normalise_case_because_the_api_returns_canonical_ids():
    # baseModels ids are server-resolved, so Qwen/ vs qwen/ never appears here.
    # Lowercasing would merge two genuinely distinct owners.
    records = [{"id": "a/1", "baseModels": {"relation": "quantized",
                                            "models": [{"id": "Qwen/Qwen3.6-27B"}]}}]
    got = enumerate_mod.lineage(records)
    assert got["a/1"]["parents"] == ["Qwen/Qwen3.6-27B"]


def test_lineage_summary_counts_relations_roots_and_unresolved():
    resolved = {
        "a/1": {"relation": "quantized", "parents": ["p/1"], "resolved": True},
        "a/2": {"relation": "quantized", "parents": ["p/1"], "resolved": True},
        "a/3": {"relation": "finetune", "parents": ["p/2"], "resolved": True},
        "a/4": {"relation": None, "parents": [], "resolved": False},
        "a/5": {"relation": "merge", "parents": ["p/3", "p/4"], "resolved": True},
    }
    s = enumerate_mod.lineage_summary(resolved)
    assert s["resolved"] == 4 and s["unresolved"] == 1
    assert s["relations"] == {"quantized": 2, "finetune": 1, "merge": 1}
    assert s["roots"] == 4
    assert s["multi_parent"] == 1


def test_lineage_summary_does_not_count_a_repeated_parent_as_multi_parent():
    # ["p/1", "p/1"] is one distinct parent declared twice, not a merge. The
    # sibling `roots` count already dedupes, so multi_parent must agree.
    resolved = {
        "a/1": {"relation": "quantized", "parents": ["p/1", "p/1"], "resolved": True},
    }
    s = enumerate_mod.lineage_summary(resolved)
    assert s["multi_parent"] == 0


def test_lineage_marks_a_non_dict_base_models_unresolved_without_aborting_the_batch():
    # A truthy non-dict baseModels (string, list) must not reach base.get() and
    # blow up the whole batch; it is treated the same as a missing value.
    records = [
        {"id": "a/1", "baseModels": "gated"},
        {"id": "a/2", "baseModels": ["not", "a", "dict"]},
        {"id": "a/3", "baseModels": None},
        {"id": "a/4", "baseModels": {"relation": "finetune",
                                     "models": [{"id": "x/p"}]}},
    ]
    got = enumerate_mod.lineage(records)
    unresolved = {"relation": None, "parents": [], "resolved": False}
    assert got["a/1"] == unresolved
    assert got["a/2"] == unresolved
    assert got["a/3"] == unresolved
    assert got["a/4"] == {"relation": "finetune", "parents": ["x/p"], "resolved": True}


def test_an_arm_the_sheet_could_not_walk_is_refused_rather_than_scored_zero():
    # mine records an unwalkable arm as null. Omitting it, as it once did, let
    # check_size score it as nothing, so the ceiling stayed silent for exactly
    # the arm that would blow past it.
    try:
        enumerate_mod.check_size(["eagle3", "text-generation"],
                                 {"eagle3": 164, "text-generation": None})
    except enumerate_mod.TooBroad as exc:
        assert "text-generation" in str(exc)
    else:
        raise AssertionError("an arm the sheet refused to walk must not be approved")


def test_an_arm_absent_from_the_sheet_is_reported_as_unmeasured():
    # An arm the owner adds by hand, such as a paper id, was never measured, so
    # the guard must say so rather than imply it bounded the whole set.
    total, unmeasured = enumerate_mod.check_size(
        ["eagle3", "arxiv:2503.01840"], {"eagle3": 164})
    assert total == 164
    assert unmeasured == ["arxiv:2503.01840"]


def test_the_manifest_carries_what_the_size_guard_could_not_measure():
    by_tag = {"eagle3": [_rec("a/1", "2026-05-01T00:00:00.000Z")],
              "arxiv:2503.01840": [_rec("a/2", "2026-05-02T00:00:00.000Z")]}
    _recs, man = enumerate_mod.sweep(["eagle3", "arxiv:2503.01840"],
                                     fetch=_fetcher(by_tag),
                                     live={"eagle3": 164})
    assert man["unmeasured"] == ["arxiv:2503.01840"]
