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


def test_fulltext_url_encodes_query_and_caps_limit_at_100():
    url = mine.fulltext_url("speculative decoding", limit=1000)
    assert "q=speculative+decoding" in url or "q=speculative%20decoding" in url
    assert "limit=100" in url
    assert "type=model" in url


def test_harvest_pages_until_want_and_reports_saturation():
    def fake(url):
        skip = int(url.split("skip=")[1].split("&")[0])
        hits = [_hit("o/m%d" % (skip + i), ["eagle3"]) for i in range(100)]
        return {"estimatedTotalHits": 1000, "hits": hits}, {}

    got = mine.harvest("speculative decoding", want=300, fetch=fake)
    assert len(got["hits"]) == 300
    assert got["estimated"] == 1000
    assert got["saturated"] is True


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
