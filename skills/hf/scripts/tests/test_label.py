import os
import sys

HERE = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(HERE, ".."))

import label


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
    text = label.build_prompt("speculative decoding")
    assert "speculative decoding" in text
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
    text = label.build_prompt("speculative decoding")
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
    text = label.build_prompt("speculative decoding")
    assert str(label.WHY_MIN) in text
    assert "Twelve" not in text


def test_prompt_json_example_renders_single_braces():
    text = label.build_prompt("speculative decoding")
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
