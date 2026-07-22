import os
import sys

HERE = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(HERE, ".."))

import floor

TODAY = "2026-07-22"


def _m(created, downloads=0, likes=0):
    return {"id": "o/%s-%s-%s" % (created, downloads, likes),
            "createdAt": created + "T00:00:00.000Z",
            "downloads": downloads, "likes": likes}


def test_modern_model_survives_on_downloads():
    assert floor.verdict(_m("2026-03-01", downloads=100), TODAY)[0] is True
    assert floor.verdict(_m("2026-03-01", downloads=99), TODAY)[0] is False


def test_modern_model_survives_on_likes_even_with_no_downloads():
    assert floor.verdict(_m("2026-03-01", likes=3), TODAY)[0] is True
    assert floor.verdict(_m("2026-03-01", likes=2), TODAY)[0] is False


def test_brand_new_model_survives_the_grace_period_with_nothing():
    # Only 61.1% of models aged 0-14 days reach 100 downloads, against 74.8%
    # at 15-60 days. A bare threshold deletes the freshest layer, which is the
    # opposite of what the floor is for.
    assert floor.verdict(_m("2026-07-01"), TODAY)[0] is True      # 21 days old
    assert floor.verdict(_m("2026-06-01"), TODAY)[0] is False     # 51 days old


def test_pre_2026_needs_to_be_in_active_use():
    # Creation-date freshness and usage freshness disagree: this pool's top two
    # 30-day download counts belong to models created in March 2025.
    assert floor.verdict(_m("2025-03-10", downloads=619972), TODAY)[0] is True
    assert floor.verdict(_m("2025-03-10", downloads=1000), TODAY)[0] is True
    assert floor.verdict(_m("2025-03-10", downloads=999), TODAY)[0] is False
    assert floor.verdict(_m("2024-06-13", likes=10), TODAY)[0] is True
    assert floor.verdict(_m("2024-06-13", likes=9), TODAY)[0] is False


def test_pre_2026_gets_no_grace_period():
    # The grace period is about downloads not having accrued yet. A 2025 model
    # has had a year; there is nothing to wait for.
    assert floor.verdict(_m("2025-12-31"), TODAY)[0] is False


def test_reasons_distinguish_the_two_rules():
    assert floor.verdict(_m("2025-06-01"), TODAY)[1] == "date-floor"
    assert floor.verdict(_m("2026-06-01"), TODAY)[1] == "liveness"
    assert floor.verdict(_m("2026-06-01", downloads=500), TODAY)[1] == "kept"


def test_downloads_is_the_30_day_window_not_the_lifetime_total():
    # downloadsAllTime favours whatever has existed longest, which inverts the
    # freshness judgement the floor is trying to make.
    m = _m("2026-03-01", downloads=10)
    m["downloadsAllTime"] = 5_000_000
    assert floor.verdict(m, TODAY)[0] is False


def test_apply_floor_reports_the_breakdown():
    records = [_m("2026-06-20"), _m("2026-01-05", downloads=500),
               _m("2025-05-05"), _m("2026-02-02", downloads=5000)]
    kept, stats = floor.apply_floor(records, TODAY)
    assert stats["kept"] == 2 and stats["dropped"] == 2
    assert stats["by_reason"] == {"date-floor": 1, "liveness": 1}
    assert len(kept) == 2


def test_missing_fields_are_treated_as_zero_not_as_an_error():
    assert floor.verdict({"id": "a/b", "createdAt": "2026-05-01T00:00:00.000Z"},
                         TODAY)[0] is False
