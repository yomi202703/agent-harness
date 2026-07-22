import os
import re
import sys

import pytest

HERE = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(HERE, ".."))

import bake


def _row(id_, **extra):
    base = {"id": id_, "downloads": 10, "likes": 0,
            "createdAt": "2026-05-01T00:00:00.000Z"}
    base.update(extra)
    return base


def _assert_no_row_dropped(page, rows):
    """The general invariant behind Finding 1: every id fed to `render` must
    appear somewhere in the page it produces, no matter how it was classified.
    """
    for row in rows:
        assert row["id"] in page, "row %r vanished from the page" % row["id"]


RESOURCE_TAGS = {"link", "script", "img", "iframe", "source",
                  "video", "audio", "embed", "object"}


def _external_resource_fetches(page):
    """Any src/href on a tag that *loads on render* (not on click), or a CSS
    url(), that points at an external host. <a href> is exempt: a navigation
    link only fires a request if the reader clicks it.
    """
    hits = []
    for tag, attrs in re.findall(r"<(\w+)([^>]*)>", page):
        if tag.lower() in RESOURCE_TAGS:
            hits.extend(re.findall(r"(?:src|href)\s*=\s*['\"](https?://[^'\"]+)",
                                    attrs))
    hits.extend(re.findall(r"url\(\s*['\"]?(https?://[^'\")]+)", page))
    return hits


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
    assert "a/1" in html
    assert "7" in html                     # dropped count is visible
    assert "single" in html.lower()        # the one-instrument warning shows


def test_render_never_fetches_from_an_external_host():
    # Finding 6: a blocklist of two substrings would pass a stylesheet or font
    # pulled from a CDN. Assert the actual requirement instead: nothing that
    # loads on render may reference an external host. The <a href> nav link to
    # the model page is fine and must stay allowed - it only fires on click.
    html = bake.render(
        query="q",
        rows=[_row("a/1")],
        labels={}, members={"only": {"a/1"}}, resolved={},
        manifest={"arms": [{"tag": "only", "class": "tag", "total": 1,
                            "unique": 1, "watermark": "2026-05-01"}],
                  "gross": 1, "union": 1, "classes": {"tag": 1, "arxiv": 1},
                  "single_instrument": False},
        floor_stats={"kept": 1, "dropped": 0, "by_reason": {}})
    assert _external_resource_fetches(html) == []
    assert "https://huggingface.co/a/1" in html   # the nav link is still there


def test_render_escapes_floor_reason_keys():
    # Finding 7: every other third-party string in the page is escaped; the
    # floor reason keys should not be the one exception.
    html = bake.render(
        query="q", rows=[], labels={}, members={}, resolved={},
        manifest={"arms": [], "gross": 0, "union": 0,
                  "classes": {"tag": 1, "arxiv": 1}, "single_instrument": False},
        floor_stats={"kept": 0, "dropped": 1, "by_reason": {"<b>evil</b>": 1}})
    assert "<b>evil</b>" not in html
    assert "&lt;b&gt;evil&lt;/b&gt;" in html


def test_render_says_so_when_only_one_arm_class_was_used():
    html = bake.render(
        query="q", rows=[], labels={}, members={}, resolved={},
        manifest={"arms": [], "gross": 0, "union": 0,
                  "classes": {"tag": 3, "arxiv": 0}, "single_instrument": True},
        floor_stats={"kept": 0, "dropped": 0, "by_reason": {}})
    # Both branches of the notice mention "arxiv:", so that substring cannot
    # tell them apart. Assert the phrase only this branch emits, and assert the
    # other branch's phrase is absent.
    assert "Tag arms alone" in html
    assert "Paper-id arms alone" not in html


def test_render_says_so_when_only_paper_id_arms_were_used():
    # Finding 3, mirror direction: a run built entirely from paper-id arms must
    # not be told to add what it already has. It should be told it lacks tag
    # arms.
    html = bake.render(
        query="q", rows=[], labels={}, members={}, resolved={},
        manifest={"arms": [], "gross": 0, "union": 0,
                  "classes": {"tag": 0, "arxiv": 4}, "single_instrument": True},
        floor_stats={"kept": 0, "dropped": 0, "by_reason": {}})
    assert "paper-id" in html.lower()
    assert "filter=&lt;tag&gt;" in html
    assert "Tag arms alone" not in html   # the tag-only wording must not leak in


def test_render_never_loses_a_row_to_two_arms_absorbing_each_other():
    # Finding 1, the reviewer's minimal case: two arms with identical row sets
    # are both classified `absorbed`, so the ordinary section loop renders
    # nothing for either of them. The page must still surface both rows, and
    # the header count and the number of rows actually rendered must agree.
    rows = [_row("org/m1"), _row("org/m2")]
    members = {"arm-a": {"org/m1", "org/m2"}, "arm-b": {"org/m1", "org/m2"}}
    manifest = {"arms": [{"tag": "arm-a", "class": "tag", "total": 2,
                          "unique": 2, "watermark": "2026-05-01"},
                         {"tag": "arm-b", "class": "tag", "total": 2,
                          "unique": 0, "watermark": "2026-05-01"}],
               "gross": 2, "union": 2, "classes": {"tag": 2, "arxiv": 0},
               "single_instrument": False}
    floor_stats = {"kept": 2, "dropped": 0, "by_reason": {}}
    html = bake.render(query="q", rows=rows, labels={}, members=members,
                       resolved={}, manifest=manifest, floor_stats=floor_stats)
    assert "org/m1" in html
    assert "org/m2" in html
    assert "absorbed into others" in html
    _assert_no_row_dropped(html, rows)


def test_lost_for_counts_survivors_not_claim_filtered_display():
    # Finding 2: a residual section's displayed ids are narrowed to rows no
    # other section claims, but rows claimed elsewhere are still alive on the
    # page and must not be double-counted as floor casualties. `spec` swallows
    # `small` (residual). `other` is a plain section that also claims two of
    # spec's rows (s9, s10). manifest total (15), true survivor count (10) and
    # the claimed overlap (2) are three different numbers on purpose.
    spec_ids = ["s%d" % i for i in range(1, 11)]           # s1..s10, 10 rows
    rows = [_row(i) for i in spec_ids] + [_row("o1"), _row("o2")]
    members = {
        "spec": set(spec_ids),
        "small": {"s1", "s2", "s3", "s4"},
        "other": {"o1", "o2", "s9", "s10"},
    }
    manifest = {"arms": [
        {"tag": "spec", "class": "tag", "total": 15, "unique": 8,
         "watermark": "2026-05-01"},
        {"tag": "small", "class": "tag", "total": 4, "unique": 0,
         "watermark": "2026-05-01"},
        {"tag": "other", "class": "tag", "total": 4, "unique": 2,
         "watermark": "2026-05-01"},
    ], "gross": 23, "union": 12, "classes": {"tag": 3, "arxiv": 0},
       "single_instrument": False}
    floor_stats = {"kept": 12, "dropped": 5, "by_reason": {"liveness": 5}}
    html = bake.render(query="q", rows=rows, labels={}, members=members,
                       resolved={}, manifest=manifest, floor_stats=floor_stats)
    # true floor toll for spec: 15 enumerated - 10 survivors in `rows` = 5.
    assert "5 more were enumerated under this arm and removed by the floor" in html
    # the old, buggy arithmetic would have said 15 - 8 shown = 7.
    assert "7 more were enumerated" not in html
    _assert_no_row_dropped(html, rows)


def test_an_arm_wiped_out_entirely_by_the_floor_still_gets_a_line():
    # Finding 4: an arm with zero survivors never enters the section loop
    # (nothing in `members` names it), so it never gets a heading or a
    # casualty line unless `render` accounts for it separately.
    rows = [_row("a/1")]
    members = {"survives": {"a/1"}}
    manifest = {"arms": [
        {"tag": "survives", "class": "tag", "total": 1, "unique": 1,
         "watermark": "2026-05-01"},
        {"tag": "wiped", "class": "tag", "total": 9, "unique": 0,
         "watermark": "2026-05-01"},
    ], "gross": 10, "union": 10, "classes": {"tag": 2, "arxiv": 0},
       "single_instrument": False}
    floor_stats = {"kept": 1, "dropped": 9, "by_reason": {"liveness": 9}}
    html = bake.render(query="q", rows=rows, labels={}, members=members,
                       resolved={}, manifest=manifest, floor_stats=floor_stats)
    assert "wiped: 9 enumerated, all removed by the floor" in html


def test_an_absorbed_arm_reports_its_own_floor_casualties():
    # Finding: `absorbed` skipped the loop before the lost line was emitted, and
    # the wiped-out loop below only covers arms with no survivors at all, so an
    # arm that partly survived the floor and contributes nothing unique had its
    # casualties counted nowhere - while the page's notice says casualties are
    # counted per section. The plan's ordinary case is `draft-model`: 315
    # enumerated, zero unique.
    rows = [_row("a/1"), _row("a/2")]
    members = {"big": {"a/1", "a/2"}, "draft-model": {"a/1"}}
    manifest = {"arms": [
        {"tag": "big", "class": "tag", "total": 2, "unique": 2,
         "watermark": "2026-05-01"},
        {"tag": "draft-model", "class": "tag", "total": 315, "unique": 0,
         "watermark": "2026-05-01"},
    ], "gross": 317, "union": 2, "classes": {"tag": 2, "arxiv": 0},
       "single_instrument": False}
    html_out = bake.render(query="q", rows=rows, labels={}, members=members,
                           resolved={}, manifest=manifest,
                           floor_stats={"kept": 2, "dropped": 314,
                                        "by_reason": {"liveness": 314}})
    assert bake.classify_arms(members)["draft-model"] == "absorbed"
    assert "draft-model: 315 enumerated" in html_out
    assert "the floor removed 314 of them" in html_out
    _assert_no_row_dropped(html_out, rows)


def test_an_arm_that_only_classifies_as_absorbed_after_the_floor_is_named():
    # Finding: the owner approved against containment over the full live arms,
    # and the page classifies over what survived the floor. An arm with nonzero
    # `unique` in the manifest that lands `absorbed` here is exactly the case
    # where the picture approved against was not the one applied.
    rows = [_row("a/1")]
    members = {"kept": {"a/1"}, "flipped": {"a/1"}}
    manifest = {"arms": [
        {"tag": "kept", "class": "tag", "total": 1, "unique": 1,
         "watermark": "2026-05-01"},
        {"tag": "flipped", "class": "tag", "total": 40, "unique": 12,
         "watermark": "2026-05-01"},
    ], "gross": 41, "union": 13, "classes": {"tag": 2, "arxiv": 0},
       "single_instrument": False}
    html_out = bake.render(query="q", rows=rows, labels={}, members=members,
                           resolved={}, manifest=manifest,
                           floor_stats={"kept": 1, "dropped": 12,
                                        "by_reason": {"liveness": 12}})
    assert "contributed rows of their own before the floor" in html_out
    assert "<code>flipped</code>" in html_out


def test_a_row_drawn_under_several_sections_is_marked_as_a_repeat():
    # The plan requires it: 58% of the worked union belongs to two or more arms,
    # so unmarked repeats read as distinct models and inflate the page.
    shared = _row("shared/one")
    rows = [shared, _row("a/only"), _row("b/only")]
    members = {"arm-a": {"shared/one", "a/only"},
               "arm-b": {"shared/one", "b/only"}}
    manifest = {"arms": [
        {"tag": "arm-a", "class": "tag", "total": 2, "unique": 2,
         "watermark": "2026-05-01"},
        {"tag": "arm-b", "class": "tag", "total": 2, "unique": 1,
         "watermark": "2026-05-01"},
    ], "gross": 4, "union": 3, "classes": {"tag": 2, "arxiv": 0},
       "single_instrument": False}
    html_out = bake.render(query="q", rows=rows, labels={}, members=members,
                           resolved={}, manifest=manifest,
                           floor_stats={"kept": 3, "dropped": 0, "by_reason": {}})
    # drawn twice, marked both times; the rows that appear once are not marked
    assert html_out.count("shared/one</a> <span class='tag'>(also in 1 other "
                          "section)</span>") == 2
    assert "a/only</a> <span class='tag'>(also in" not in html_out


def test_the_residue_section_says_it_is_governed_by_different_rules():
    # Finding: residue rows pass neither the floor nor the label check, so an
    # empty label column there is not a labelling bug and a dead row surviving
    # there is not the floor leaking.
    html_out = bake.render(
        query="q", rows=[], labels={}, members={}, resolved={},
        manifest={"arms": [], "gross": 0, "union": 0,
                  "classes": {"tag": 1, "arxiv": 1}, "single_instrument": False},
        floor_stats={"kept": 0, "dropped": 0, "by_reason": {}},
        residue=[{"id": "ggml-org/one", "downloads": 1, "likes": 0,
                  "createdAt": "2026-04-01T00:00:00.000Z",
                  "_arms": ["(full-text only)"]}])
    assert "liveness floor" in html_out
    assert "labelling" in html_out
    # the worked example's figures must not be hardcoded into every report
    assert "187" not in html_out
    assert "1 name read while mining" in html_out


def test_render_folds_repackaged_rows_into_a_collapsible_block():
    # Finding 5: neither existing render test ever produces a quantized row,
    # so the fold-into-<details> path the docstring calls a headline behaviour
    # was never exercised. Assert both directions: folded rows are inside the
    # collapsible block, and unfolded rows are not.
    rows = [_row("parent/base"), _row("quant/one")]
    members = {"only": {"parent/base", "quant/one"}}
    resolved = {
        "parent/base": {"relation": "finetune", "parents": ["Qwen/Q"],
                        "resolved": True},
        "quant/one": {"relation": "quantized", "parents": ["Qwen/Q"],
                     "resolved": True},
    }
    manifest = {"arms": [{"tag": "only", "class": "tag", "total": 2,
                          "unique": 2, "watermark": "2026-05-01"}],
               "gross": 2, "union": 2, "classes": {"tag": 1, "arxiv": 1},
               "single_instrument": False}
    floor_stats = {"kept": 2, "dropped": 0, "by_reason": {}}
    html = bake.render(query="q", rows=rows, labels={}, members=members,
                       resolved=resolved, manifest=manifest,
                       floor_stats=floor_stats)
    details_start = html.index("<details")
    details_end = html.index("</details>") + len("</details>")
    details_block = html[details_start:details_end]
    before_details = html[:details_start]
    assert "quant/one" in details_block
    assert "parent/base" not in details_block
    assert "parent/base" in before_details
    assert "quant/one" not in before_details


def test_render_shows_the_full_text_residue_as_its_own_section():
    # The top relevance hit for the worked query carried no arm tag at all.
    # It was already fetched; dropping it is free loss, not economy.
    html_out = bake.render(
        query="speculative decoding", rows=[], labels={}, members={}, resolved={},
        manifest={"arms": [], "gross": 0, "union": 0,
                  "classes": {"tag": 1, "arxiv": 1}, "single_instrument": False},
        floor_stats={"kept": 0, "dropped": 0, "by_reason": {}},
        residue=[{"id": "ggml-org/Qwen2.5-Coder-1.5B-32B-speculative-GGUF",
                  "downloads": 900, "likes": 2,
                  "createdAt": "2026-04-01T00:00:00.000Z",
                  "_arms": ["(full-text only)"]}],
    )
    assert "ggml-org/Qwen2.5-Coder-1.5B-32B-speculative-GGUF" in html_out
    assert "full-text" in html_out


def test_residue_rows_are_isolated_from_the_main_page_population():
    # Finding 2: residue rows are deliberately not part of the arm population.
    # They must not be swept into the catch-all as well as their own section,
    # and must not inflate the header's "on this page" figure, which is meant
    # to describe only the arm-classified rows in `rows`.
    rows = [_row("org/kept")]
    residue = [{"id": "org/residue", "downloads": 1, "likes": 0,
               "createdAt": "2026-05-01T00:00:00.000Z",
               "_arms": ["(full-text only)"]}]
    # "a" and "b" claim the same single row and swallow each other completely,
    # so both are `absorbed` and the row falls to the catch-all section - the
    # one place a leaking residue row would show up doubly.
    members = {"a": {"org/kept"}, "b": {"org/kept"}}
    manifest = {"arms": [{"tag": "a", "class": "tag", "total": 1, "unique": 0,
                          "watermark": "2026-05-01"},
                         {"tag": "b", "class": "tag", "total": 1, "unique": 0,
                          "watermark": "2026-05-01"}],
               "gross": 1, "union": 1, "classes": {"tag": 1, "arxiv": 0},
               "single_instrument": False}
    floor_stats = {"kept": 1, "dropped": 0, "by_reason": {}}
    html_out = bake.render(query="q", rows=rows, labels={}, members=members,
                          resolved={}, manifest=manifest, floor_stats=floor_stats,
                          residue=residue)

    # each row's cell renders the id twice (href and link text); the row
    # itself must still appear exactly once, not once per section.
    assert html_out.count("<a href='https://huggingface.co/org/residue'>") == 1
    assert "on this page 1" in html_out    # residue must not inflate this

    catchall_start = html_out.index("Rows belonging only to arms that were absorbed")
    residue_start = html_out.index("full-text only")
    catchall_section = html_out[catchall_start:residue_start]
    assert "org/kept" in catchall_section
    assert "org/residue" not in catchall_section


def test_render_omits_the_residue_section_when_there_is_none():
    html_out = bake.render(
        query="q", rows=[], labels={}, members={}, resolved={},
        manifest={"arms": [], "gross": 0, "union": 0,
                  "classes": {"tag": 1, "arxiv": 1}, "single_instrument": False},
        floor_stats={"kept": 0, "dropped": 0, "by_reason": {}})
    assert "full-text only" not in html_out


def test_render_names_the_missing_class_when_only_paper_id_arms_were_used():
    # The mirror of the tag-only case. A run built entirely from paper-id arms
    # was previously told to add the arm class it already had.
    html_out = bake.render(
        query="q", rows=[], labels={}, members={}, resolved={},
        manifest={"arms": [], "gross": 0, "union": 0,
                  "classes": {"tag": 0, "arxiv": 3}, "single_instrument": True},
        floor_stats={"kept": 0, "dropped": 0, "by_reason": {}})
    assert "Paper-id arms alone" in html_out
    assert "Tag arms alone" not in html_out


def test_swallow_classification_is_pinned_on_both_sides_of_its_threshold():
    # The constant is cited against measured ratios of 0.99 and 0.82 but was
    # only exercised at 1.0 and 0.0, so any value between would have passed.
    big = {"z%d" % i for i in range(10)} | {"e1", "e2", "e3"}
    just_over = {"z%d" % i for i in range(8)} | {"out1", "out2"}
    just_under = {"z%d" % i for i in range(7)} | {"o1", "o2", "o3"}
    assert bake.classify_arms({"big": big, "sub": just_over})["big"] == "residual"
    assert bake.classify_arms({"big": big, "sub": just_under})["big"] == "section"


def test_the_sheet_and_the_renderer_agree_on_the_swallow_threshold():
    # mine quotes its own copy to the owner as a statement of what bake will do.
    # Nothing imports the other, so only this binds them.
    import mine
    assert mine.SWALLOW == bake.SWALLOW


def _MANIFEST(total, arms=None):
    """Smallest manifest render() will accept, for the ordering tests below."""
    if arms is None:
        arms = [{"tag": "arm", "class": "tag", "total": total, "unique": total,
                 "watermark": "2026-05-01"}]
    return {"arms": arms, "gross": total, "union": total,
            "classes": {"tag": 1, "arxiv": 1}, "single_instrument": False}


def test_by_usage_puts_the_most_downloaded_first_and_breaks_ties_on_id():
    rows = [{"id": "z/quiet", "downloads": 5}, {"id": "a/loud", "downloads": 900},
            {"id": "b/tie", "downloads": 5}, {"id": "c/none"}]
    assert [r["id"] for r in bake.by_usage(rows)] == [
        "a/loud", "b/tie", "z/quiet", "c/none"]


def test_rows_in_a_family_are_drawn_most_downloaded_first():
    # alphabetical order buried the checkpoint everyone runs behind its siblings
    rows = [{"id": "aaa/mirror", "downloads": 3, "likes": 0,
             "createdAt": "2026-05-01"},
            {"id": "zzz/reference", "downloads": 900000, "likes": 300,
             "createdAt": "2026-04-01"}]
    labels = {"aaa/mirror": {"label": "requant", "why": "mirror"},
              "zzz/reference": {"label": "origin", "why": "reference"}}
    resolved = {"aaa/mirror": {"relation": "finetune", "parents": ["fam/P"],
                               "resolved": True},
                "zzz/reference": {"relation": "finetune", "parents": ["fam/P"],
                                  "resolved": True}}
    page = bake.render("q", rows, labels, {"arm": {"aaa/mirror", "zzz/reference"}},
                       resolved, _MANIFEST(2), {"kept": 2, "dropped": 0, "by_reason": {}})
    assert page.index("zzz/reference") < page.index("aaa/mirror")


def test_requantisations_are_also_ordered_by_downloads():
    rows = [{"id": "aaa/q", "downloads": 1, "likes": 0, "createdAt": "2026-05-01"},
            {"id": "zzz/q", "downloads": 50000, "likes": 2, "createdAt": "2026-05-01"}]
    labels = {"aaa/q": {"label": "requant", "why": "gguf"},
              "zzz/q": {"label": "requant", "why": "gguf"}}
    resolved = {r["id"]: {"relation": "quantized", "parents": ["fam/P"],
                          "resolved": True} for r in rows}
    page = bake.render("q", rows, labels, {"arm": {"aaa/q", "zzz/q"}}, resolved,
                       _MANIFEST(2), {"kept": 2, "dropped": 0, "by_reason": {}})
    assert page.index("zzz/q") < page.index("aaa/q")


def test_residue_rows_are_ordered_by_downloads_too():
    residue = [{"id": "aaa/res", "downloads": 2, "likes": 0, "createdAt": "2026-05-01"},
               {"id": "zzz/res", "downloads": 7000, "likes": 9, "createdAt": "2026-05-01"}]
    page = bake.render("q", [], {}, {}, {}, _MANIFEST(0, arms=[]),
                       {"kept": 0, "dropped": 0, "by_reason": {}}, residue=residue)
    assert page.index("zzz/res") < page.index("aaa/res")


def _both_formats(**kw):
    common = dict(query="q", labels={}, members={}, resolved={},
                  manifest=_MANIFEST(0, arms=[]),
                  floor_stats={"kept": 0, "dropped": 0, "by_reason": {}}, rows=[])
    common.update(kw)
    return (bake.render(fmt="html", **common), bake.render(fmt="md", **common))


def test_format_for_picks_by_extension_and_refuses_anything_else():
    assert bake.format_for("report.html") == "html"
    assert bake.format_for("/tmp/report.MD") == "md"
    # silently baking a page for someone who asked for markdown wastes the run
    with pytest.raises(SystemExit):
        bake.format_for("report.txt")


def test_markdown_carries_no_page_scaffolding_and_uses_a_pipe_table():
    rows = [{"id": "a/1", "downloads": 9, "likes": 1, "createdAt": "2026-05-01"}]
    _html, md = _both_formats(
        rows=rows, labels={"a/1": {"label": "origin", "why": "reference"}},
        members={"arm": {"a/1"}},
        resolved={"a/1": {"relation": None, "parents": [], "resolved": False}},
        manifest=_MANIFEST(1))
    assert "<html" not in md.lower() and "<style" not in md.lower()
    assert md.startswith("# hf: q")
    assert "| id | label | dl 30d |" in md
    assert "[a/1](https://huggingface.co/a/1)" in md


def test_neither_format_can_show_a_row_the_other_does_not():
    # the whole point of one computed block list: a reader who picks markdown
    # must not be given a smaller pool than a reader who picks the page
    rows = [{"id": "a/1", "downloads": 900, "likes": 3, "createdAt": "2026-05-01"},
            {"id": "b/2", "downloads": 4, "likes": 0, "createdAt": "2026-05-02"},
            {"id": "c/3", "downloads": 70, "likes": 1, "createdAt": "2026-05-03"}]
    labels = {r["id"]: {"label": "origin", "why": "why line"} for r in rows}
    resolved = {"a/1": {"relation": "finetune", "parents": ["p/P"], "resolved": True},
                "b/2": {"relation": "quantized", "parents": ["p/P"], "resolved": True},
                "c/3": {"relation": None, "parents": [], "resolved": False}}
    residue = [{"id": "r/9", "downloads": 1, "likes": 0, "createdAt": "2026-05-04"}]
    page, md = _both_formats(rows=rows, labels=labels,
                             members={"arm": {"a/1", "b/2", "c/3"}},
                             resolved=resolved, manifest=_MANIFEST(3), residue=residue)
    in_html = set(re.findall(r"https://huggingface\.co/([^'\)]+)", page))
    in_md = set(re.findall(r"https://huggingface\.co/([^'\)]+)", md))
    assert in_html == in_md == {"a/1", "b/2", "c/3", "r/9"}


def test_markdown_escapes_a_pipe_in_a_why_line():
    # a why line is written by an executor and can hold anything
    rows = [{"id": "a/1", "downloads": 9, "likes": 0, "createdAt": "2026-05-01"}]
    _page, md = _both_formats(
        rows=rows, labels={"a/1": {"label": "origin", "why": "a|b split"}},
        members={"arm": {"a/1"}},
        resolved={"a/1": {"relation": None, "parents": [], "resolved": False}},
        manifest=_MANIFEST(1))
    row = next(l for l in md.splitlines() if l.startswith("| [a/1]"))
    # 7 columns means 8 unescaped delimiters; the escaped one must not count
    assert len(re.findall(r"(?<!\\)\|", row)) == 8
    assert r"a\|b split" in row


def test_the_report_may_not_be_written_into_a_session_scratchpad():
    # the first live run put its report under /private/tmp, where the session
    # deletes it and the owner cannot open it
    for bad in ("/tmp/report.md", "/private/tmp/x/y/report.html",
                "/var/folders/ab/cd/T/report.md"):
        with pytest.raises(SystemExit) as e:
            bake.check_destination(bad, exists=lambda _p: False)
        assert "vault" in str(e.value)


def test_the_report_may_not_be_written_into_an_arxiv_vault():
    # report.md, recs.json and manifest.json exist in both schemas, so this
    # would silently replace a paper vault's deliverable and enumeration
    with pytest.raises(SystemExit) as e:
        bake.check_destination("/Users/x/research/topic/report.md",
                               exists=lambda p: p.endswith("predicates.json"))
    assert "arxiv vault" in str(e.value)


def test_a_vault_path_is_accepted():
    assert bake.check_destination("/Users/x/research/models/topic/report.md",
                                  exists=lambda _p: False) is None
