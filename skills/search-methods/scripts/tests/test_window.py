import re

import pytest

from ledger import Ledger
from window import (close_window, dry_streak, generation_closable, open_window,
                    stale_windows, window_id)


def _close(led, month, state, new_mech, new_contra=0, date_complete=True):
    open_window(led, 1, month, date_complete)
    return close_window(led, 1, month, state,
                        surfaces={"paper": {"queries": ["q"], "hits": 3, "capped": False}},
                        new_mechanisms=new_mech, new_contradictions=new_contra)


def test_window_id_is_stable(tmp_path):
    assert window_id(1, "2026-06") == "w-g1-2026-06"


def test_close_rejects_an_unknown_state(tmp_path):
    led = Ledger(tmp_path)
    open_window(led, 1, "2026-06", True)
    with pytest.raises(ValueError):
        close_window(led, 1, "2026-06", "done", surfaces={}, new_mechanisms=0,
                     new_contradictions=0)


def test_dry_streak_counts_only_trailing_empty_complete_windows(tmp_path):
    led = Ledger(tmp_path)
    _close(led, "2026-06", "complete", 4)
    _close(led, "2026-05", "complete", 0)
    _close(led, "2026-04", "complete", 0)
    assert dry_streak(led, 1) == 2


def test_a_partial_window_neither_counts_nor_resets(tmp_path):
    """A non-complete window breaks the streak; it does not join dry completes.

    Previously expected 2 (skip partial and join the completes on either side).
    That encoded the C2 defect: a month that was never fully walked is not
    evidence about what it held, so it must stop the run rather than be passed
    over. Expectation is now 1 (only the oldest complete before the partial).
    """
    led = Ledger(tmp_path)
    _close(led, "2026-06", "complete", 0)
    _close(led, "2026-05", "partial", 0)
    _close(led, "2026-04", "complete", 0)
    assert dry_streak(led, 1) == 1


def test_a_productive_window_resets_the_streak(tmp_path):
    led = Ledger(tmp_path)
    _close(led, "2026-06", "complete", 0)
    _close(led, "2026-05", "complete", 2)
    assert dry_streak(led, 1) == 0


def test_generation_will_not_close_with_an_undug_contradiction(tmp_path):
    led = Ledger(tmp_path)
    led.append("contradiction", {"generation": 1, "between": ["m-000001", "m-000002"],
                                 "cause": "undecided", "resolution": "undecided",
                                 "dug_at": None})
    _close(led, "2026-06", "complete", 0)
    _close(led, "2026-05", "complete", 0)
    _close(led, "2026-04", "complete", 0)
    ok, why = generation_closable(led, 1, k=3)
    assert ok is False
    assert "undug" in why


def test_generation_closes_when_dry_and_everything_is_dug(tmp_path):
    led = Ledger(tmp_path)
    rec = led.append("contradiction", {"generation": 1, "between": ["m-000001", "m-000002"],
                                       "cause": "undecided", "resolution": "undecided",
                                       "dug_at": None})
    led.append("contradiction", {"generation": 1, "between": ["m-000001", "m-000002"],
                                 "cause": "domain", "resolution": "split",
                                 "dug_at": 1}, record_id=rec["id"])
    _close(led, "2026-06", "complete", 0)
    _close(led, "2026-05", "complete", 0)
    _close(led, "2026-04", "complete", 0)
    ok, why = generation_closable(led, 1, k=3)
    assert ok is True, why


def test_current_month_window_counts_toward_dry_streak(tmp_path):
    """A current-month window closed with date_complete false still counts."""
    led = Ledger(tmp_path)
    _close(led, "2026-07", "complete", 0, date_complete=False)
    closed = [r for r in led.latest("window") if r["window"] == "2026-07"][0]
    assert closed["date_complete"] is False
    assert dry_streak(led, 1) == 1


def test_stale_windows_returns_past_incomplete_months(tmp_path):
    """stale only after today leaves the window's month; not while still inside."""
    led = Ledger(tmp_path)
    _close(led, "2026-06", "complete", 0, date_complete=False)
    assert stale_windows(led, 1, "2026-06-15") == []
    stale = stale_windows(led, 1, "2026-07-01")
    assert len(stale) == 1
    assert stale[0]["window"] == "2026-06"
    assert stale[0]["date_complete"] is False


# --- J1 / V1-V4: complete counts must be real ints -----------------------

def test_v1_close_refuses_complete_with_none_new_mechanisms(tmp_path):
    led = Ledger(tmp_path)
    open_window(led, 1, "2026-06", True)
    with pytest.raises(ValueError, match="new_mechanisms"):
        close_window(led, 1, "2026-06", "complete", surfaces={},
                     new_mechanisms=None, new_contradictions=0)


def test_v2_close_refuses_complete_with_bool_new_mechanisms(tmp_path):
    led = Ledger(tmp_path)
    open_window(led, 1, "2026-06", True)
    with pytest.raises(ValueError, match="new_mechanisms"):
        close_window(led, 1, "2026-06", "complete", surfaces={},
                     new_mechanisms=True, new_contradictions=0)


def test_v3_partial_may_carry_none_counts(tmp_path):
    led = Ledger(tmp_path)
    open_window(led, 1, "2026-06", True)
    rec = close_window(led, 1, "2026-06", "partial", surfaces={},
                       new_mechanisms=None, new_contradictions=None)
    assert rec["state"] == "partial"
    assert rec["new_mechanisms"] is None
    assert rec["new_contradictions"] is None


def test_v4_dry_streak_raises_on_stored_complete_non_int_count(tmp_path):
    led = Ledger(tmp_path)
    # Bypass close_window validation by writing a bad complete revision.
    open_window(led, 1, "2026-06", True)
    led.append("window", {
        "generation": 1,
        "window": "2026-06",
        "state": "complete",
        "date_complete": True,
        "surfaces": {},
        "new_mechanisms": None,
        "new_contradictions": 0,
        "note": "",
    }, record_id=window_id(1, "2026-06"), require_existing=True)
    with pytest.raises(ValueError, match=r"w-g1-2026-06"):
        dry_streak(led, 1)


# --- J2 / V5: k must be a positive int -----------------------------------

def test_v5_generation_closable_rejects_bad_k(tmp_path):
    led = Ledger(tmp_path)
    for bad in (0, -1, True):
        with pytest.raises(ValueError, match="k"):
            generation_closable(led, 1, k=bad)


# --- J3 / V6-V7: dug_at is None or int >= 1 ------------------------------

def test_v6_dug_at_zero_raises(tmp_path):
    led = Ledger(tmp_path)
    _close(led, "2026-06", "complete", 0)
    rec = led.append("contradiction", {
        "generation": 1, "between": ["m-000001", "m-000002"],
        "cause": "undecided", "resolution": "undecided", "dug_at": 0,
    })
    with pytest.raises(ValueError, match=re.escape(rec["id"])):
        generation_closable(led, 1, k=1)


def test_v7_dug_at_one_is_dug(tmp_path):
    led = Ledger(tmp_path)
    _close(led, "2026-06", "complete", 0)
    led.append("contradiction", {
        "generation": 1, "between": ["m-000001", "m-000002"],
        "cause": "domain", "resolution": "split", "dug_at": 1,
    })
    ok, why = generation_closable(led, 1, k=1)
    assert ok is True, why


# --- J4 / V8-V9: generation type checks ----------------------------------

def test_v8_generation_string_one_rejected_by_all_readers(tmp_path):
    led = Ledger(tmp_path)
    for fn in (
        lambda: dry_streak(led, "1"),
        lambda: generation_closable(led, "1", k=1),
        lambda: stale_windows(led, "1", "2026-07-01"),
    ):
        with pytest.raises(ValueError, match="generation"):
            fn()


def test_v9_stored_string_generation_makes_dry_streak_raise(tmp_path):
    led = Ledger(tmp_path)
    open_window(led, 1, "2026-06", True)
    close_window(led, 1, "2026-06", "complete", surfaces={},
                 new_mechanisms=0, new_contradictions=0)
    # Poison a second window with a string generation so equality would skip it.
    led.append("window", {
        "generation": "1",
        "window": "2026-05",
        "state": "complete",
        "date_complete": True,
        "surfaces": {},
        "new_mechanisms": 0,
        "new_contradictions": 0,
        "note": "",
    }, record_id="w-g1-2026-05-poison")
    with pytest.raises(ValueError, match="w-g1-2026-05-poison"):
        dry_streak(led, 1)


# --- J5 / V10-V13: stale_windows strictness ------------------------------

def test_v10_stale_windows_raises_without_date_complete(tmp_path):
    led = Ledger(tmp_path)
    led.append("window", {
        "generation": 1,
        "window": "2026-06",
        "state": "complete",
        "surfaces": {},
        "new_mechanisms": 0,
        "new_contradictions": 0,
        "note": "",
    }, record_id="w-g1-2026-06-nodc")
    with pytest.raises(ValueError, match="w-g1-2026-06-nodc"):
        stale_windows(led, 1, "2026-07-01")


def test_v11_stale_windows_ignores_open_even_when_month_passed(tmp_path):
    led = Ledger(tmp_path)
    open_window(led, 1, "2026-06", False)
    assert stale_windows(led, 1, "2026-07-01") == []


def test_v12_stale_windows_raises_on_malformed_window_month(tmp_path):
    led = Ledger(tmp_path)
    for bad in ("2026-7", "not-a-month"):
        wid = f"w-bad-{bad}"
        led.append("window", {
            "generation": 1,
            "window": bad,
            "state": "complete",
            "date_complete": False,
            "surfaces": {},
            "new_mechanisms": 0,
            "new_contradictions": 0,
            "note": "",
        }, record_id=wid)
        with pytest.raises(ValueError, match=re.escape(wid)):
            stale_windows(led, 1, "2026-08-01")
        # Clear for next case: supersede with a non-matching generation so the
        # next append is isolated. Simpler: use a fresh ledger.
        led = Ledger(tmp_path / bad.replace("/", "_"))


def test_v13_stale_windows_raises_when_today_malformed(tmp_path):
    led = Ledger(tmp_path)
    _close(led, "2026-06", "complete", 0, date_complete=False)
    with pytest.raises(ValueError, match="today"):
        stale_windows(led, 1, "not-a-day")
    with pytest.raises(ValueError, match="today"):
        stale_windows(led, 1, "2026-7-01")


# --- V14-V16: trailing streak and closable happy / near-miss paths -------

def test_v14_productive_window_in_the_middle_does_not_break_later_dry_streak(
        tmp_path):
    """Streak is trailing only: productive then three empty -> streak 3."""
    led = Ledger(tmp_path)
    # Walk closes oldest first in these helpers' open order; dry_streak walks
    # reverse of close order from the ledger read order.
    _close(led, "2026-03", "complete", 5)   # productive early
    _close(led, "2026-04", "complete", 0)
    _close(led, "2026-05", "complete", 0)
    _close(led, "2026-06", "complete", 0)
    assert dry_streak(led, 1) == 3


def test_v15_generation_closable_false_names_streak_when_below_k(tmp_path):
    led = Ledger(tmp_path)
    _close(led, "2026-06", "complete", 0)
    _close(led, "2026-05", "complete", 0)
    ok, why = generation_closable(led, 1, k=3)
    assert ok is False
    assert "dry streak" in why
    assert "2" in why
    assert "3" in why


def test_v16_generation_closable_happy_path(tmp_path):
    led = Ledger(tmp_path)
    _close(led, "2026-06", "complete", 0)
    _close(led, "2026-05", "complete", 0)
    _close(led, "2026-04", "complete", 0)
    led.append("contradiction", {
        "generation": 1, "between": ["m-000001", "m-000002"],
        "cause": "domain", "resolution": "split", "dug_at": 1,
    })
    ok, why = generation_closable(led, 1, k=3)
    assert ok is True, why


# --- K1 / W1-W2: streak only considers real YYYY-MM months ---------------

def test_w1_dry_streak_raises_for_single_digit_month(tmp_path):
    led = Ledger(tmp_path)
    led.append("window", {
        "generation": 1,
        "window": "2026-7",
        "state": "complete",
        "date_complete": True,
        "surfaces": {},
        "new_mechanisms": 0,
        "new_contradictions": 0,
        "note": "",
    }, record_id="w-g1-2026-7")
    with pytest.raises(ValueError, match=re.escape("w-g1-2026-7")):
        dry_streak(led, 1)
    with pytest.raises(ValueError, match="2026-7"):
        dry_streak(led, 1)


def test_w2_dry_streak_raises_for_non_month_window(tmp_path):
    led = Ledger(tmp_path)
    led.append("window", {
        "generation": 1,
        "window": "not-a-month",
        "state": "complete",
        "date_complete": True,
        "surfaces": {},
        "new_mechanisms": 0,
        "new_contradictions": 0,
        "note": "",
    }, record_id="w-g1-not-a-month")
    with pytest.raises(ValueError, match=re.escape("w-g1-not-a-month")):
        dry_streak(led, 1)
    with pytest.raises(ValueError, match="not-a-month"):
        dry_streak(led, 1)


# --- K2 / W3: generation arg must be >= 1 --------------------------------

def test_w3_generation_closable_rejects_zero_and_negative(tmp_path):
    led = Ledger(tmp_path)
    for bad in (0, -1):
        with pytest.raises(ValueError, match="generation"):
            generation_closable(led, bad, k=1)


# --- K3: re-close with a lower count is intentional dry ------------------

def test_k3_reclose_with_zero_counts_as_dry_and_keeps_both_revisions(tmp_path):
    """Re-walk that finds nothing new records 0; both revisions stay on disk."""
    led = Ledger(tmp_path)
    open_window(led, 1, "2026-06", True)
    close_window(led, 1, "2026-06", "complete", surfaces={},
                 new_mechanisms=5, new_contradictions=0)
    close_window(led, 1, "2026-06", "complete", surfaces={},
                 new_mechanisms=0, new_contradictions=0)
    assert dry_streak(led, 1) == 1
    history = [r for r in led.read("window") if r["id"] == window_id(1, "2026-06")]
    counts = [r["new_mechanisms"] for r in history if r["state"] == "complete"]
    assert counts == [5, 0]


# --- S1-S4: non-complete windows break the dry streak (C2) ---------------

def test_s1_partial_between_dry_windows_breaks_the_streak(tmp_path):
    """Partial between dry completes must break the streak, not join them.

    Reproduction ledger in walk order (newest first): 2026-07 complete dry,
    2026-06 partial, 2026-05 complete dry, 2026-04 complete dry. Counting from
    the oldest end, the partial stops the run after the two older dry completes.
    Before the fix this returned 3 and generation_closable(k=3) was True.
    """
    led = Ledger(tmp_path)
    _close(led, "2026-07", "complete", 0)
    _close(led, "2026-06", "partial", 0)
    _close(led, "2026-05", "complete", 0)
    _close(led, "2026-04", "complete", 0)
    assert dry_streak(led, 1) == 2
    ok, why = generation_closable(led, 1, 3)
    assert ok is False
    assert "dry streak" in why


def test_s2_failed_window_breaks_the_streak(tmp_path):
    led = Ledger(tmp_path)
    _close(led, "2026-07", "complete", 0)
    _close(led, "2026-06", "failed", 0)
    _close(led, "2026-05", "complete", 0)
    _close(led, "2026-04", "complete", 0)
    assert dry_streak(led, 1) == 2


def test_s3_open_window_breaks_the_streak(tmp_path):
    """An open window is not fully walked; it must break the streak."""
    led = Ledger(tmp_path)
    _close(led, "2026-07", "complete", 0)
    open_window(led, 1, "2026-06", True)
    _close(led, "2026-05", "complete", 0)
    # Without the break, skipping open would join the two dry completes (2).
    assert dry_streak(led, 1) == 1


def test_s4_unbroken_run_of_dry_completes_is_unchanged(tmp_path):
    led = Ledger(tmp_path)
    _close(led, "2026-07", "complete", 0)
    _close(led, "2026-06", "complete", 0)
    _close(led, "2026-05", "complete", 0)
    assert dry_streak(led, 1) == 3
