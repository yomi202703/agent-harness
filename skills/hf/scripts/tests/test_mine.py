import argparse
import json
import os
import sys

HERE = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(HERE, ".."))

import mine


def _hit(name, tags):
    # full-text returns `tags` as a comma-joined string, unlike /api/models
    # which returns a list. Mining reads the string form.
    return {"name": name, "tags": ", ".join(tags), "likes": 0}


def test_refuse_broken_params():
    # filter= is accepted by full-text and always matches nothing; the others
    # are accepted and silently ignored, returning the identical hit list.
    for bad in ["filter", "pipeline_tag", "author", "library", "sort",
                "language", "license", "matchingStrategy"]:
        try:
            mine.refuse_broken({bad: "anything"})
        except ValueError as exc:
            assert bad in str(exc)
        else:
            raise AssertionError("expected refusal for %s" % bad)


def test_refuse_broken_allows_the_three_that_work():
    mine.refuse_broken({"q": "speculative decoding", "limit": 100, "skip": 0})
    mine.refuse_broken({"type": "model"})


def test_cmd_harvest_only_forwards_the_query_text_to_refuse_broken():
    # A later subcommand can legitimately add a --language or --sort flag for
    # its own purposes (e.g. a language_codes helper for `sheet`); its name
    # colliding with BROKEN_PARAMS must not make `harvest` refuse a namespace
    # that never sends that flag anywhere near full-text search.
    ns = argparse.Namespace(query="speculative decoding", want=300,
                             out="mined.json", language="ja", sort="downloads")
    mine.refuse_broken(mine._fulltext_params(ns))  # must not raise

    # refuse_broken itself is unchanged: a real attempt to hand it a broken
    # full-text query parameter still trips the refusal.
    real_params = dict(mine._fulltext_params(
        argparse.Namespace(query="speculative decoding")))
    real_params["language"] = "ja"
    try:
        mine.refuse_broken(real_params)
    except ValueError as exc:
        assert "language" in str(exc)
    else:
        raise AssertionError("expected refusal for a real language= query param")


def test_fulltext_url_encodes_query_and_caps_limit_at_100():
    url = mine.fulltext_url("speculative decoding", limit=1000)
    assert "q=speculative+decoding" in url or "q=speculative%20decoding" in url
    assert "limit=100" in url
    assert "type=model" in url


def test_harvest_pages_until_want_and_reports_saturation():
    calls = []

    def fake(url):
        calls.append(url)
        skip = int(url.split("skip=")[1].split("&")[0])
        hits = [_hit("o/m%d" % (skip + i), ["eagle3"]) for i in range(100)]
        return {"estimatedTotalHits": 1000, "hits": hits}, {}

    got = mine.harvest("speculative decoding", want=300, fetch=fake)
    assert len(got["hits"]) == 300
    assert got["estimated"] == 1000
    assert got["saturated"] is True

    # The paging loop must actually advance: each request's skip strictly
    # greater than the last, not the same page fetched over and over.
    skips = [int(u.split("skip=")[1].split("&")[0]) for u in calls]
    assert skips == sorted(skips)
    assert len(skips) == len(set(skips))
    assert all(b > a for a, b in zip(skips, skips[1:]))

    # A user relies on getting 300 distinct models, not 3 copies of page zero.
    names = [h["name"] for h in got["hits"]]
    assert len(names) == len(set(names))


def test_harvest_reports_not_saturated_below_the_cap():
    def fake(url):
        return {"estimatedTotalHits": 432, "hits": [_hit("o/m", ["bert"])]}, {}

    got = mine.harvest("sanskrit ner", want=500, fetch=fake)
    assert got["saturated"] is False
    assert got["estimated"] == 432


def test_harvest_stops_when_a_page_comes_back_empty():
    calls = []

    def fake(url):
        calls.append(url)
        return {"estimatedTotalHits": 5, "hits": []}, {}

    got = mine.harvest("nothing", want=500, fetch=fake)
    assert got["hits"] == []
    assert len(calls) == 1


def test_tag_frequency_counts_and_drops_structural_tags():
    hits = [
        _hit("a/b", ["eagle3", "safetensors", "license:mit", "region:us",
                     "base_model:x/y", "arxiv:2503.01840"]),
        _hit("c/d", ["eagle3", "mtp", "transformers", "dataset:x/y"]),
    ]
    got = dict(mine.tag_frequency(hits))
    assert got["eagle3"] == 2
    assert got["mtp"] == 1
    # library / license / region / lineage / dataset tags are not candidate arms
    for noise in ["safetensors", "transformers", "license:mit", "region:us",
                  "base_model:x/y", "dataset:x/y"]:
        assert noise not in got


def test_tag_frequency_keeps_arxiv_ids_separately():
    # arxiv: tags are the second, orthogonal arm class. They must survive
    # mining even though every other prefixed tag is dropped.
    hits = [_hit("a/b", ["arxiv:2503.01840", "eagle3"])]
    got = dict(mine.tag_frequency(hits))
    assert got["arxiv:2503.01840"] == 1


def test_tag_frequency_is_ordered_by_count_desc():
    hits = [_hit("a/b", ["x"]), _hit("c/d", ["x", "y"]), _hit("e/f", ["x"])]
    assert mine.tag_frequency(hits)[0] == ("x", 3)


def test_neighbourhood_covers_case_and_separator_variants():
    got = set(mine.neighbourhood("speculative-decoding"))
    # Eagle3 (13), MTP (55) and DFlash (4) are disjoint populations from their
    # lowercase forms and hold NVIDIA's official line. Mining cannot see them:
    # they appear 0, 2 and 1 times in the top 500 full-text hits.
    assert "Speculative-Decoding" in got
    assert "SPECULATIVE-DECODING" in got
    assert "speculative_decoding" in got
    assert "speculative decoding" in got
    assert "speculative-decoding" not in got     # the original is not a variant


def test_neighbourhood_is_empty_for_arxiv_ids():
    # A paper id has no case or separator variants; probing them wastes requests.
    assert mine.neighbourhood("arxiv:2503.01840") == []


def test_overlap_matrix_reports_containment_of_column_by_row():
    members = {"big": {"a", "b", "c", "d"}, "small": {"a", "b"}}
    m = mine.overlap_matrix(members)
    assert m["big"]["small"] == 1.0        # big swallows all of small
    assert m["small"]["big"] == 0.5        # small covers half of big


def test_render_sheet_names_saturation_union_and_rows(tmp_path):
    mined = {"query": "speculative decoding", "estimated": 1000,
             "saturated": True, "hits": [],
             "candidates": [{"tag": "eagle3", "mined": 65}]}
    members = {"eagle3": {"a/1", "a/2"}, "dflash": {"a/2", "a/3"}}
    sheet = mine.render_sheet(
        mined,
        live={"eagle3": 164, "dflash": 244},
        variants={"eagle3": {"Eagle3": 13}, "dflash": {"DFlash": 4}},
        collisions=set(),
        members=members,
    )
    assert "SATURATED" in sheet
    assert "union: 3 distinct models" in sheet        # |{a/1,a/2,a/3}| == 3
    assert "rows if every arm gets its own section: 4" in sheet
    assert "Eagle3=13" in sheet


def test_cmd_sheet_only_renders_the_probed_window(tmp_path, monkeypatch):
    # Two candidates mined, but --top 1 means only "eagle3" is ever probed.
    # "mtp" must not appear in the sheet at all: a row for it would show a
    # blank collision note that reads as "checked, no collision" when it was
    # never checked.
    mined = {
        "query": "speculative decoding", "estimated": 10, "saturated": False,
        "hits": [],
        "candidates": [
            {"tag": "eagle3", "mined": 65},
            {"tag": "mtp", "mined": 109},
        ],
    }
    mined_path = tmp_path / "mined.json"
    mined_path.write_text(json.dumps(mined), encoding="utf-8")
    out_path = tmp_path / "approval.md"

    def fake_arm_members(tags, fetch=None):
        assert tags == ["eagle3"]
        return {"eagle3": {"a/1"}}

    monkeypatch.setattr(mine, "arm_members", fake_arm_members)
    monkeypatch.setattr(mine, "tag_taxonomy",
                        lambda fetch=None: {"language": set(), "pipeline_tag": set()})
    monkeypatch.setattr(mine.hfapi, "walk", lambda url, fetch=None: [])

    args = argparse.Namespace(mined=str(mined_path), top=1, out=str(out_path))
    mine.cmd_sheet(args)

    sheet = out_path.read_text(encoding="utf-8")
    assert "eagle3" in sheet
    assert "mtp" not in sheet


def test_render_sheet_dashes_the_undefined_ratio_instead_of_zero():
    # "small" has no members at all, so row/column ratios against it are 0/0,
    # not a measured zero overlap. That must render as a dash, the same as
    # the diagonal, not as "0.00" which reads as a real measurement.
    mined = {"query": "q", "estimated": 0, "saturated": False, "hits": [],
             "candidates": [{"tag": "big", "mined": 1},
                             {"tag": "small", "mined": 1}]}
    sheet = mine.render_sheet(
        mined, live={"big": 2, "small": 0}, variants={}, collisions=set(),
        members={"big": {"a/1", "a/2"}, "small": set()},
    )
    matrix_section = sheet.split("## containment")[1]
    row = [l for l in matrix_section.splitlines() if l.startswith("| `big`")][0]
    assert "0.00" not in row
    assert row == "| `big` | - | - |"


def test_render_sheet_flags_language_collisions_loudly():
    mined = {"query": "q", "estimated": 10, "saturated": False, "hits": [],
             "candidates": [{"tag": "mtp", "mined": 109}]}
    sheet = mine.render_sheet(mined, live={"mtp": 1044}, variants={},
                              collisions={"mtp"}, members={"mtp": {"x/y"}})
    # mtp is both the community "multi-token prediction" tag and the ISO-639-3
    # code for Wichi Lhamtes Nocten; 14 multilingual models sit in that arm.
    assert "language" in sheet.lower()


def test_arm_members_marks_an_unwalkable_arm_instead_of_raising(monkeypatch):
    # `text-generation` and `en` rank high on any realistic mined query and
    # hold hundreds of thousands of models, so their walk hits the page cap.
    # That is a fact about the candidate, not a reason to lose the sheet.
    def walk(url, fetch=None):
        if "text-generation" in url:
            raise mine.hfapi.WalkTooLong("page cap")
        return [{"id": "a/1"}]

    monkeypatch.setattr(mine.hfapi, "walk", walk)
    got = mine.arm_members(["eagle3", "text-generation"])
    assert got["eagle3"] == {"a/1"}
    assert got["text-generation"] is None


def test_cmd_sheet_survives_an_arm_too_broad_to_walk(tmp_path, monkeypatch):
    # Finding 1: the whole approval gate used to die on a traceback here, so
    # the skill could not get past its second step on its own worked query.
    mined = {
        "query": "speculative decoding", "estimated": 1000, "saturated": True,
        "hits": [],
        "candidates": [{"tag": "eagle3", "mined": 65},
                        {"tag": "text-generation", "mined": 402}],
    }
    mined_path = tmp_path / "mined.json"
    mined_path.write_text(json.dumps(mined), encoding="utf-8")
    out_path = tmp_path / "approval.md"

    def walk(url, fetch=None):
        if "text-generation" in url:
            raise mine.hfapi.WalkTooLong("walk exceeded 200 pages")
        if "filter=eagle3" in url:
            return [{"id": "a/1"}, {"id": "a/2"}]
        return []

    monkeypatch.setattr(mine.hfapi, "walk", walk)
    monkeypatch.setattr(mine, "tag_taxonomy", lambda fetch=None: {
        "language": set(), "pipeline_tag": {"text-generation"}})

    args = argparse.Namespace(mined=str(mined_path), top=2, out=str(out_path))
    assert mine.cmd_sheet(args) == 0

    sheet = out_path.read_text(encoding="utf-8")
    # shown, marked, and kept out of every membership-derived number
    assert "text-generation" in sheet
    assert mine.TOO_BROAD in sheet
    assert "union: 2 distinct models" in sheet
    assert "rows if every arm gets its own section: 2" in sheet
    # the containment matrix is over walkable arms only
    matrix = sheet.split("## containment")[1]
    assert "text-generation" not in matrix


def test_render_sheet_flags_a_candidate_that_is_a_known_pipeline_tag():
    # Not dropped: the plan is explicit that collisions are shown to the owner
    # and ruled on, never hidden.
    mined = {"query": "q", "estimated": 1000, "saturated": True, "hits": [],
             "candidates": [{"tag": "text-generation", "mined": 402}]}
    sheet = mine.render_sheet(
        mined, live={"text-generation": 5}, variants={}, collisions=set(),
        members={"text-generation": {"a/1"}}, pipelines={"text-generation"})
    assert "pipeline tag" in sheet


def test_render_sheet_explains_the_zero_contribution_rule():
    # The owner has to be told that approving an arm is not a promise of a
    # heading, because a zero-contribution arm gets no section at all.
    mined = {"query": "q", "estimated": 10, "saturated": False, "hits": [],
             "candidates": [{"tag": "eagle3", "mined": 1}]}
    sheet = mine.render_sheet(mined, live={"eagle3": 1}, variants={},
                              collisions=set(), members={"eagle3": {"a/1"}})
    assert "no section at all" in sheet


def test_residue_names_are_the_hits_no_arm_claims():
    hits = [{"name": "a/1", "tags": "eagle3"},
            {"name": "a/2", "tags": "gguf"},
            {"name": "a/3", "tags": "gguf"},
            {"name": "a/2", "tags": "gguf"}]        # full-text can repeat a repo
    got = mine.residue_names(hits, {"a/1"})
    assert got == ["a/2", "a/3"]                    # deduplicated, order preserved


def test_residue_names_skips_a_hit_carrying_no_name_at_all():
    # Finding 3: a search hit with no name at all must not blow up the guard
    # and must not show up as a phantom entry.
    hits = [{"tags": "eagle3"}, {"name": "a/1", "tags": "gguf"}, {"tags": "gguf"}]
    got = mine.residue_names(hits, set())
    assert got == ["a/1"]


def test_hydrate_skips_a_repo_that_is_gone_or_private():
    # A missing repo answers 401, identical to a private one. Neither is an
    # error worth stopping a run over; both are simply not renderable.
    import urllib.error

    def fake(url):
        if "a/2" in url:
            raise urllib.error.HTTPError(url, 401, "Unauthorized", {}, None)
        return {"id": "a/1", "downloads": 5, "likes": 0,
                "createdAt": "2026-05-01T00:00:00.000Z"}, {}

    got, failures = mine.hydrate(["a/1", "a/2"], fetch=fake)
    assert [m["id"] for m in got] == ["a/1"]
    assert failures == []


def test_hydrate_marks_every_row_so_bake_can_tell_them_apart():
    def fake(url):
        return {"id": "a/1", "downloads": 5, "likes": 0,
                "createdAt": "2026-05-01T00:00:00.000Z"}, {}

    got, failures = mine.hydrate(["a/1"], fetch=fake)
    assert got[0]["_arms"] == ["(full-text only)"]
    assert failures == []


def test_hydrate_does_not_mistake_a_non_gone_status_for_a_missing_repo():
    # Finding 1, too-forgiving half: a rate-limit or server-error response
    # partway through the loop is not "this repo no longer exists" and must
    # not vanish from the output as if it were. It is skipped (a run of a few
    # hundred sequential lookups cannot stop for one bad id) but it must be
    # visible in the returned failures, not silently reclassified as gone.
    import urllib.error

    def fake(url):
        if "a/1" in url:
            return {"id": "a/1", "downloads": 5, "likes": 0,
                    "createdAt": "2026-05-01T00:00:00.000Z"}, {}
        raise urllib.error.HTTPError(url, 429, "Too Many Requests", {}, None)

    got, failures = mine.hydrate(["a/1", "a/2"], fetch=fake)
    assert [m["id"] for m in got] == ["a/1"]
    assert len(failures) == 1
    name, reason = failures[0]
    assert name == "a/2"
    assert "429" in reason


def test_hydrate_survives_a_connection_level_failure_without_losing_prior_work():
    # Finding 1, too-fragile half: URLError (timeout, DNS blip) is not an
    # HTTPError at all and previously was not caught here, so it propagated
    # out and aborted the whole run - losing every id already looked up,
    # since nothing is written until the loop finishes. It must instead be
    # skipped like any other failed lookup, with the ids gathered before and
    # after it intact.
    import socket
    import urllib.error

    def fake(url):
        if "a/1" in url:
            return {"id": "a/1", "downloads": 5, "likes": 0,
                    "createdAt": "2026-05-01T00:00:00.000Z"}, {}
        if "a/2" in url:
            raise urllib.error.URLError(socket.timeout("timed out"))
        return {"id": "a/3", "downloads": 1, "likes": 0,
                "createdAt": "2026-05-01T00:00:00.000Z"}, {}

    got, failures = mine.hydrate(["a/1", "a/2", "a/3"], fetch=fake)
    assert [m["id"] for m in got] == ["a/1", "a/3"]
    assert len(failures) == 1
    assert failures[0][0] == "a/2"
