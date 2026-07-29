import pytest

from dig import CAUSES, dig_generation, open_contradiction
from ledger import Ledger
from worker import WorkerResult


def test_causes_are_the_four_named_types_plus_undecided():
    assert set(CAUSES) == {"time", "domain", "premise", "error", "undecided"}


def test_open_contradiction_starts_undug(tmp_path):
    led = Ledger(tmp_path)
    rec = open_contradiction(led, 1, ["m-000001", "m-000002"], "cap differs",
                             ["s-000001"])
    assert rec["dug_at"] is None
    assert rec["cause"] == "undecided"
    assert rec["resolution"] == "undecided"


def test_digging_records_a_cause_and_marks_it_dug(tmp_path):
    led = Ledger(tmp_path)
    open_contradiction(led, 1, ["m-000001", "m-000002"], "cap differs", ["s-000001"])
    runner = lambda prompt, schema, label, **kw: WorkerResult(
        True, {"cause": "time", "resolution": "supersede",
               "grounds": "the 2026-03 change postdates the older span"}, None, label)
    dug = dig_generation(led, 1, runner=runner)
    assert len(dug) == 1
    folded = led.latest("contradiction")[0]
    assert folded["cause"] == "time"
    assert folded["resolution"] == "supersede"
    assert folded["dug_at"] == 1
    assert folded["grounds"]


def test_a_dig_that_cannot_decide_stays_undecided_but_is_marked_dug(tmp_path):
    led = Ledger(tmp_path)
    open_contradiction(led, 1, ["m-000001", "m-000002"], "cap differs", ["s-000001"])
    runner = lambda prompt, schema, label, **kw: WorkerResult(
        True, {"cause": "undecided", "resolution": "undecided",
               "grounds": "no source dates either claim"}, None, label)
    dig_generation(led, 1, runner=runner)
    folded = led.latest("contradiction")[0]
    assert folded["cause"] == "undecided"
    assert folded["dug_at"] == 1, "dug and still undecided is a distinct state"


def test_a_failed_dig_leaves_it_undug(tmp_path):
    led = Ledger(tmp_path)
    open_contradiction(led, 1, ["m-000001", "m-000002"], "cap differs", ["s-000001"])
    runner = lambda prompt, schema, label, **kw: WorkerResult(False, None, "boom", label)
    dig_generation(led, 1, runner=runner)
    folded = led.latest("contradiction")[0]
    assert folded["dug_at"] is None, "a failed dig must not count as dug"


def test_an_unknown_cause_is_rejected(tmp_path):
    led = Ledger(tmp_path)
    open_contradiction(led, 1, ["m-000001", "m-000002"], "cap differs", ["s-000001"])
    runner = lambda prompt, schema, label, **kw: WorkerResult(
        True, {"cause": "vibes", "resolution": "split", "grounds": "g"}, None, label)
    with pytest.raises(ValueError):
        dig_generation(led, 1, runner=runner)


def test_d1_empty_grounds_leaves_undecided_but_marks_dug(tmp_path):
    # D1: worker returns a cause and resolution but empty grounds.
    led = Ledger(tmp_path)
    open_contradiction(led, 1, ["m-000001", "m-000002"], "cap differs", ["s-000001"])
    runner = lambda prompt, schema, label, **kw: WorkerResult(
        True, {"cause": "time", "resolution": "supersede", "grounds": ""}, None, label)
    dig_generation(led, 1, runner=runner)
    folded = led.latest("contradiction")[0]
    assert folded["cause"] == "undecided"
    assert folded["resolution"] == "undecided"
    assert folded["dug_at"] == 1
    assert folded["grounds"] == "worker returned no grounds"


def test_d2_whitespace_only_grounds_leaves_undecided_but_marks_dug(tmp_path):
    # D2: whitespace-only grounds is the same as empty grounds.
    led = Ledger(tmp_path)
    open_contradiction(led, 1, ["m-000001", "m-000002"], "cap differs", ["s-000001"])
    runner = lambda prompt, schema, label, **kw: WorkerResult(
        True, {"cause": "domain", "resolution": "split", "grounds": "   \t  "},
        None, label)
    dig_generation(led, 1, runner=runner)
    folded = led.latest("contradiction")[0]
    assert folded["cause"] == "undecided"
    assert folded["resolution"] == "undecided"
    assert folded["dug_at"] == 1
    assert folded["grounds"] == "worker returned no grounds"


def test_d3_real_grounds_still_settles_normally(tmp_path):
    # D3: non-empty grounds still records the worker's cause and resolution.
    led = Ledger(tmp_path)
    open_contradiction(led, 1, ["m-000001", "m-000002"], "cap differs", ["s-000001"])
    runner = lambda prompt, schema, label, **kw: WorkerResult(
        True, {"cause": "time", "resolution": "supersede",
               "grounds": "the 2026-03 change postdates the older span"}, None, label)
    dig_generation(led, 1, runner=runner)
    folded = led.latest("contradiction")[0]
    assert folded["cause"] == "time"
    assert folded["resolution"] == "supersede"
    assert folded["dug_at"] == 1
    assert folded["grounds"] == "the 2026-03 change postdates the older span"
