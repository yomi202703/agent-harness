import os
import sys

HERE = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(HERE, ".."))

import bake


def test_classify_marks_a_swallowing_arm_as_residual():
    # speculative-decoding contains 0.99 of draft-model and 0.82 of dflash. It
    # is the category, not a method, and 170 of its 1123 rows are its own.
    members = {
        "spec": set("abcdefghij"),
        "small": set("abcd"),
        "other": set("wxyz"),
    }
    got = bake.classify_arms(members)
    assert got["spec"] == "residual"
    assert got["other"] == "section"


def test_classify_marks_a_zero_contribution_arm_as_absorbed():
    # draft-model is 315 models and contributes zero unique. A peer section for
    # it is 315 rows of pure restatement.
    members = {"big": {"a", "b", "c"}, "sub": {"a", "b"}, "far": {"z"}}
    got = bake.classify_arms(members)
    assert got["sub"] == "absorbed"


def test_two_identical_arms_are_both_absorbed():
    # Neither contributes anything the other does not, so neither earns a
    # section. `absorbed` has to win over `residual` here or the page shows the
    # same rows twice under two headings.
    members = {"a": {"1", "2"}, "b": {"1", "2"}}
    assert bake.classify_arms(members) == {"a": "absorbed", "b": "absorbed"}


def test_classify_with_a_single_arm_gives_a_plain_section():
    assert bake.classify_arms({"only": {"a", "b"}}) == {"only": "section"}


def test_fold_families_groups_by_parent_and_separates_unresolved():
    rows = [{"id": "a/1"}, {"id": "a/2"}, {"id": "a/3"}]
    resolved = {
        "a/1": {"relation": "finetune", "parents": ["Qwen/Q"], "resolved": True},
        "a/2": {"relation": "quantized", "parents": ["Qwen/Q"], "resolved": True},
        "a/3": {"relation": None, "parents": [], "resolved": False},
    }
    fam = bake.fold_families(rows, resolved)
    assert sorted(fam["Qwen/Q"]["ids"]) == ["a/1", "a/2"]
    assert fam["Qwen/Q"]["requant"] == 1
    # an unresolved parent is its own bucket, never merged into a resolved one
    assert fam["(unresolved)"]["ids"] == ["a/3"]


def test_fold_families_puts_a_multi_parent_row_under_every_parent():
    rows = [{"id": "m/1"}]
    resolved = {"m/1": {"relation": "merge", "parents": ["x/p", "y/q"],
                        "resolved": True}}
    fam = bake.fold_families(rows, resolved)
    assert fam["x/p"]["ids"] == ["m/1"]
    assert fam["y/q"]["ids"] == ["m/1"]


def test_render_is_self_contained_and_names_the_dropped_counts(tmp_path):
    html = bake.render(
        query="speculative decoding",
        rows=[{"id": "a/1", "downloads": 500, "likes": 4,
               "createdAt": "2026-05-01T00:00:00.000Z", "tags": ["eagle3"],
               "_arms": ["eagle3"]}],
        labels={"a/1": {"label": "derived", "why": "eagle3 draft head"}},
        members={"eagle3": {"a/1"}},
        resolved={"a/1": {"relation": "finetune", "parents": ["Qwen/Q"],
                          "resolved": True}},
        manifest={"arms": [{"tag": "eagle3", "class": "tag", "total": 1,
                            "unique": 1, "watermark": "2026-05-01"}],
                  "gross": 1, "union": 1, "classes": {"tag": 1, "arxiv": 0},
                  "single_instrument": True},
        floor_stats={"kept": 1, "dropped": 7,
                     "by_reason": {"liveness": 5, "date-floor": 2}},
    )
    assert "<html" in html.lower()
    assert "http://" not in html and "https://cdn" not in html
    assert "a/1" in html
    assert "7" in html                     # dropped count is visible
    assert "single" in html.lower()        # the one-instrument warning shows


def test_render_says_so_when_only_one_arm_class_was_used():
    html = bake.render(
        query="q", rows=[], labels={}, members={}, resolved={},
        manifest={"arms": [], "gross": 0, "union": 0,
                  "classes": {"tag": 3, "arxiv": 0}, "single_instrument": True},
        floor_stats={"kept": 0, "dropped": 0, "by_reason": {}})
    assert "arxiv:" in html
