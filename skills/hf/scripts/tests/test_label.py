import argparse
import inspect
import json
import os
import sys

import pytest

HERE = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(HERE, ".."))

import label


def _write(tmp_path, name, payload):
    path = tmp_path / name
    path.write_text(json.dumps(payload), encoding="utf-8")
    return str(path)


def _recs(n):
    return [{"id": "o/m%d" % i} for i in range(n)]


def test_check_passes_when_every_record_has_exactly_one_label():
    recs = _recs(3)
    labels = [{"id": "o/m%d" % i, "label": "derived", "why": "an eagle3 draft head"}
              for i in range(3)]
    assert label.check(recs, labels)["covered"] == 3


def test_check_rejects_a_missing_label():
    # The silent drop is the failure this exists to catch: an agent handed 400
    # rows can return 380 and nothing downstream would notice.
    try:
        label.check(_recs(3), [{"id": "o/m0", "label": "derived", "why": "xxxxxxxxxxxx"}])
    except label.CoverageError as exc:
        assert "o/m1" in str(exc)
    else:
        raise AssertionError("expected CoverageError")


def test_check_rejects_a_duplicate_label():
    labels = [{"id": "o/m0", "label": "derived", "why": "xxxxxxxxxxxx"},
              {"id": "o/m0", "label": "requant", "why": "xxxxxxxxxxxx"}]
    try:
        label.check(_recs(1), labels)
    except label.CoverageError as exc:
        assert "o/m0" in str(exc)
    else:
        raise AssertionError("expected CoverageError")


def test_check_rejects_an_unknown_label_value():
    labels = [{"id": "o/m0", "label": "interesting", "why": "xxxxxxxxxxxx"}]
    try:
        label.check(_recs(1), labels)
    except label.CoverageError as exc:
        assert "interesting" in str(exc)
    else:
        raise AssertionError("expected CoverageError")


def test_check_rejects_a_label_for_a_record_that_was_never_sent():
    labels = [{"id": "o/m0", "label": "derived", "why": "xxxxxxxxxxxx"},
              {"id": "ghost/x", "label": "derived", "why": "xxxxxxxxxxxx"}]
    try:
        label.check(_recs(1), labels)
    except label.CoverageError as exc:
        assert "ghost/x" in str(exc)
    else:
        raise AssertionError("expected CoverageError")


def test_check_rejects_a_shrug_for_a_reason():
    labels = [{"id": "o/m0", "label": "derived", "why": "yes"}]
    try:
        label.check(_recs(1), labels)
    except label.CoverageError as exc:
        assert "o/m0" in str(exc)
    else:
        raise AssertionError("expected CoverageError")


def test_check_rejects_a_duplicated_id_in_the_records_input():
    # Two records sharing an id let one label satisfy both, which is exactly
    # the silent-drop shape this module exists to catch, just smuggled in
    # through the records list instead of the labels list.
    recs = [{"id": "o/m0"}, {"id": "o/m0"}]
    labels = [{"id": "o/m0", "label": "derived", "why": "an eagle3 draft head"}]
    try:
        label.check(recs, labels)
    except label.CoverageError as exc:
        assert "o/m0" in str(exc)
    else:
        raise AssertionError("expected CoverageError")


def test_check_rejects_a_non_dict_label_entry():
    # A malformed model response can hand back a bare string instead of an
    # object; that must be a reported problem, not an AttributeError crash.
    labels = ["o/m0"]
    try:
        label.check(_recs(1), labels)
    except label.CoverageError as exc:
        assert "o/m0" in str(exc)
    else:
        raise AssertionError("expected CoverageError")


def test_prompt_forbids_dropping_rows():
    text = label.build_prompt()
    assert "every" in text.lower()
    for value in label.LABELS:
        assert value in text


def test_every_enforced_label_is_defined_in_the_prompt():
    # The five values are written twice: once as the tuple `check` enforces and
    # once as prose in the prompt, with nothing binding them. Adding a sixth to
    # LABELS without documenting it would leave the model guessing, and dropping
    # one from the prose would make a rejection unexplainable. Assert the
    # definition list, not a bare substring, so "unclear" cannot be satisfied by
    # the word appearing somewhere in a sentence.
    text = label.build_prompt()
    section = text.split("## Labels")[1].split("\n## ")[0]
    defined = [line.split("`")[1] for line in section.splitlines()
               if line.startswith("- `")]
    assert defined == list(label.LABELS)


def test_split_batches_covers_every_record_exactly_once():
    recs = _recs(250)
    batches = label.split_batches(recs, 100)
    assert [len(b) for b in batches] == [100, 100, 50]
    seen = [r["id"] for b in batches for r in b]
    assert len(seen) == len(set(seen)) == 250


def test_split_batches_rejects_a_zero_batch_size():
    # A typo'd --batch reaches this straight from argparse; a bare ValueError
    # from range() would leave whoever hit it guessing why.
    try:
        label.split_batches(_recs(3), 0)
    except ValueError as exc:
        assert "positive" in str(exc)
    else:
        raise AssertionError("expected ValueError")


def test_split_batches_rejects_a_negative_batch_size():
    try:
        label.split_batches(_recs(3), -5)
    except ValueError as exc:
        assert "positive" in str(exc)
    else:
        raise AssertionError("expected ValueError")


def test_prompt_states_the_enforced_why_minimum():
    text = label.build_prompt()
    assert str(label.WHY_MIN) in text
    assert "Twelve" not in text


def test_prompt_json_example_renders_single_braces():
    text = label.build_prompt()
    assert '[{"id": "owner/name"' in text
    assert "{{" not in text and "}}" not in text


def test_why_is_accepted_exactly_at_the_minimum_and_rejected_one_short():
    # The rejection case was only exercised with a three-character reason, so
    # WHY_MIN could have been any value from four upwards without failing.
    at = "x" * label.WHY_MIN
    short = "x" * (label.WHY_MIN - 1)
    assert label.check([{"id": "o/m0"}],
                       [{"id": "o/m0", "label": "derived", "why": at}])["covered"] == 1
    try:
        label.check([{"id": "o/m0"}],
                    [{"id": "o/m0", "label": "derived", "why": short}])
    except label.CoverageError as exc:
        assert "o/m0" in str(exc)
    else:
        raise AssertionError("a reason one character short must be rejected")


def test_the_prompt_takes_no_query_because_a_label_is_not_about_the_search():
    # the cache is only sound while a label answers what an artifact is, never
    # whether it fits a want; a want in the prompt gets acted on. Assert the
    # property itself: an earlier version of this test checked for stray braces
    # and one phrase, and a prompt with the want spliced back in passed both.
    assert not inspect.signature(label.build_prompt).parameters
    assert "{query}" not in label.PROMPT
    text = label.build_prompt().lower()
    for phrase in ("looking for", "the owner wants", "the want", "the search is"):
        assert phrase not in text, "the want is back in the prompt: %r" % phrase


def _rec(id_, stamp="2026-05-01T00:00:00.000Z", **extra):
    base = {"id": id_, "lastModified": stamp, "downloads": 5, "likes": 0,
            "createdAt": "2026-04-01T00:00:00.000Z", "tags": ["omni"],
            "config": {"model_type": "x", "chat_template_jinja": "J" * 5000}}
    base.update(extra)
    return base


def test_split_writes_a_projection_not_the_record(tmp_path):
    label.cmd_split(argparse.Namespace(
        records=_write(tmp_path, "kept.json", [_rec("a/1")]),
        batch=100, out=str(tmp_path / "b"), cache=None))
    batch = json.load(open(tmp_path / "b" / "batch-000.json"))
    # a hundred chat templates per batch is what made the first live run
    # unable to hand a batch to any executor at all
    assert "J" * 100 not in json.dumps(batch)
    assert batch[0]["id"] == "a/1" and batch[0]["model_type"] == "x"


def test_a_row_whose_artifact_has_not_moved_is_never_labelled_twice(tmp_path):
    cache = tmp_path / "c.jsonl"
    cache.write_text(json.dumps({"id": "a/1", "lastModified": "2026-05-01T00:00:00",
                                 "label": "requant", "why": "gguf conversion of x/y"}) + "\n")
    fresh, reused = label.partition([_rec("a/1"), _rec("b/2")],
                                    label.load_cache(str(cache)))
    assert [r["id"] for r in fresh] == ["b/2"]
    assert reused == [{"id": "a/1", "label": "requant", "why": "gguf conversion of x/y"}]


def test_a_moved_lastModified_sends_the_row_back_to_an_executor(tmp_path):
    cache = tmp_path / "c.jsonl"
    cache.write_text(json.dumps({"id": "a/1", "lastModified": "2026-05-01T00:00:00",
                                 "label": "requant", "why": "gguf conversion of x/y"}) + "\n")
    fresh, reused = label.partition([_rec("a/1", stamp="2026-07-01T00:00:00.000Z")],
                                    label.load_cache(str(cache)))
    assert [r["id"] for r in fresh] == ["a/1"] and reused == []


def test_a_corrupt_cache_line_costs_relabelling_never_the_run(tmp_path):
    cache = tmp_path / "c.jsonl"
    cache.write_text("{not json\n\n" + json.dumps(
        {"id": "a/1", "lastModified": "2026-05-01T00:00:00",
         "label": "origin", "why": "reference checkpoint"}) + "\n")
    assert set(label.load_cache(str(cache))) == {"a/1"}


def test_learn_refuses_to_cache_a_labelling_that_did_not_cover_the_input(tmp_path):
    records = [_rec("a/1"), _rec("b/2")]
    args = argparse.Namespace(
        records=_write(tmp_path, "kept.json", records),
        labels=_write(tmp_path, "labels.json",
                      [{"id": "a/1", "label": "origin", "why": "reference checkpoint"}]),
        cache=str(tmp_path / "c.jsonl"))
    with pytest.raises(label.CoverageError):
        label.cmd_learn(args)
    assert not os.path.exists(tmp_path / "c.jsonl")


def test_learn_then_split_closes_the_loop(tmp_path):
    records = [_rec("a/1"), _rec("b/2")]
    kept = _write(tmp_path, "kept.json", records)
    labels = _write(tmp_path, "labels.json",
                    [{"id": "a/1", "label": "origin", "why": "reference checkpoint"},
                     {"id": "b/2", "label": "requant", "why": "gguf conversion of a/1"}])
    cache = str(tmp_path / "c.jsonl")
    label.cmd_learn(argparse.Namespace(records=kept, labels=labels, cache=cache))
    label.cmd_split(argparse.Namespace(records=kept, batch=100,
                                       out=str(tmp_path / "b2"), cache=cache))
    # nothing left to send: a second run over the same pool costs no labelling
    assert not os.path.exists(tmp_path / "b2" / "batch-000.json")
    reused = json.load(open(tmp_path / "b2" / "cached.json"))
    assert {e["id"] for e in reused} == {"a/1", "b/2"}


def test_a_cache_line_missing_what_partition_reads_is_skipped_not_admitted(tmp_path):
    # load_cache used to validate id and label only, so a line without `why`
    # was admitted and partition raised KeyError one call later, which is the
    # run-ending failure the loader's own docstring promises against
    cache = tmp_path / "c.jsonl"
    cache.write_text("\n".join(json.dumps(e) for e in [
        {"id": "no-why/1", "lastModified": "2026-05-01T00:00:00", "label": "origin"},
        {"id": "short-why/2", "lastModified": "2026-05-01T00:00:00",
         "label": "origin", "why": "ok"},
        {"id": "no-stamp/3", "label": "origin", "why": "reference checkpoint"},
        {"id": "good/4", "lastModified": "2026-05-01T00:00:00",
         "label": "origin", "why": "reference checkpoint"},
    ]) + "\n")
    loaded = label.load_cache(str(cache))
    assert set(loaded) == {"good/4"}
    records = [_rec(i) for i in ("no-why/1", "short-why/2", "no-stamp/3", "good/4")]
    fresh, reused = label.partition(records, loaded)
    assert [r["id"] for r in fresh] == ["no-why/1", "short-why/2", "no-stamp/3"]
    assert [r["id"] for r in reused] == ["good/4"]
