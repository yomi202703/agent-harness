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
    led = Ledger(tmp_path)
    _close(led, "2026-06", "complete", 0)
    _close(led, "2026-05", "partial", 0)
    _close(led, "2026-04", "complete", 0)
    assert dry_streak(led, 1) == 2, "a partial window carries no information"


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
