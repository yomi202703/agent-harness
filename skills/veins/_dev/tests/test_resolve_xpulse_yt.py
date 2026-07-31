# skills/veins/_dev/tests/test_resolve_xpulse_yt.py
# Offline unit tests for resolve_xpulse_yt (no network).
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import db
from resolve_xpulse_yt import (
    enqueue_candidates,
    load_handles,
    parse_search_channels,
    prefer_exact,
)


def test_load_handles(tmp_path):
    p = tmp_path / "h.txt"
    p.write_text("# c\nfoo\n\nBar\n", encoding="utf-8")
    assert load_handles(str(p)) == ["foo", "Bar"]


def test_load_handles_strips_at_and_skips_blank_comment(tmp_path):
    p = tmp_path / "h.txt"
    p.write_text("@alice\n# skip\n\n  bob  \n@\n", encoding="utf-8")
    assert load_handles(str(p)) == ["alice", "bob"]


def test_prefer_exact_handle():
    rows = [
        {"channel_id": "UCother", "name": "Other", "handle": "/@nope"},
        {"channel_id": "UCexact", "name": "Exact", "handle": "/@steipete"},
    ]
    picked = prefer_exact(rows, "steipete")
    assert [r["channel_id"] for r in picked] == ["UCexact"]


def test_prefer_exact_case_insensitive():
    rows = [
        {"channel_id": "UCa", "name": "A", "handle": "/@Karpathy"},
    ]
    picked = prefer_exact(rows, "karpathy")
    assert [r["channel_id"] for r in picked] == ["UCa"]


def test_prefer_exact_no_match_returns_all():
    rows = [
        {"channel_id": "UCa", "name": "A", "handle": "/@x"},
        {"channel_id": "UCb", "name": "B", "handle": "/@y"},
    ]
    picked = prefer_exact(rows, "missing")
    assert [r["channel_id"] for r in picked] == ["UCa", "UCb"]


def test_prefer_exact_empty():
    assert prefer_exact([], "steipete") == []


def test_parse_search_channels_dedupes_and_normalizes():
    raw = [
        {
            "channel_id": " UCa ",
            "name": "A",
            "handle": "/@a",
            "representative_video_id": "vid1",
        },
        {
            "channel_id": "UCa",
            "name": "A again",
            "handle": "/@a2",
            "representative_video_id": "vid2",
        },
        {"channel_id": "", "name": "drop"},
        {"name": "no id"},
        {
            "channel_id": "UCb",
            "name": "B",
            "source_handle": "bob",
        },
    ]
    rows = parse_search_channels(raw)
    assert [r["channel_id"] for r in rows] == ["UCa", "UCb"]
    assert rows[0]["name"] == "A"
    assert rows[0]["handle"] == "/@a"
    assert rows[0]["representative_video_id"] == "vid1"
    assert rows[1]["source_handle"] == "bob"
    assert "representative_video_id" not in rows[1]


def test_parse_search_channels_never_invents_ids():
    assert parse_search_channels([]) == []
    assert parse_search_channels([{"name": "x"}, None, "bad"]) == []  # type: ignore[list-item]


def test_enqueue_candidates_only_unknown(tmp_path):
    db_path = tmp_path / "t.db"
    conn = db.connect(str(db_path))
    db.init_db(conn)

    db.upsert_channel(
        conn, "UCroster", status="roster", name="Roster",
        discovered_via_seed="seed:old",
    )
    db.upsert_channel(
        conn, "UCrejected", status="rejected", name="Rej", why="no",
    )
    db.upsert_channel(
        conn, "UCexistcand", status="candidate", name="Already",
        discovered_via_seed="search:q",
    )
    conn.commit()

    rows = [
        {
            "channel_id": "UCnew",
            "name": "New",
            "handle": "/@new",
            "representative_video_id": "v1",
            "source_handle": "newhandle",
        },
        {
            "channel_id": "UCroster",
            "name": "ShouldNotTouch",
            "source_handle": "x",
        },
        {
            "channel_id": "UCrejected",
            "name": "ShouldNotTouch",
            "source_handle": "y",
        },
        {
            "channel_id": "UCexistcand",
            "name": "ShouldNotTouch",
            "source_handle": "z",
        },
        {
            "channel_id": "UCnew2",
            "name": "New2",
            "source_handle": "h2",
        },
    ]
    n = enqueue_candidates(conn, rows, source_tag="fallback")
    conn.commit()
    assert n == 2

    assert db.get_status(conn, "UCnew") == "candidate"
    assert db.get_status(conn, "UCnew2") == "candidate"
    assert db.get_status(conn, "UCroster") == "roster"
    assert db.get_status(conn, "UCrejected") == "rejected"
    assert db.get_status(conn, "UCexistcand") == "candidate"

    new_row = db.get_channel(conn, "UCnew")
    assert new_row["discovered_via_seed"] == "xpulse:newhandle"
    assert new_row["name"] == "New"
    assert new_row["handle"] == "/@new"
    assert new_row["representative_video_id"] == "v1"

    # existing candidate seed must not be clobbered (get_status was not None)
    exist = db.get_channel(conn, "UCexistcand")
    assert exist["discovered_via_seed"] == "search:q"
    assert exist["name"] == "Already"

    roster = db.get_channel(conn, "UCroster")
    assert roster["name"] == "Roster"
    assert roster["discovered_via_seed"] == "seed:old"

    conn.close()


def test_enqueue_candidates_source_tag_fallback(tmp_path):
    db_path = tmp_path / "t.db"
    conn = db.connect(str(db_path))
    db.init_db(conn)
    n = enqueue_candidates(
        conn,
        [{"channel_id": "UCx", "name": "X"}],
        source_tag="orphan",
    )
    conn.commit()
    assert n == 1
    assert db.get_channel(conn, "UCx")["discovered_via_seed"] == "xpulse:orphan"
    conn.close()
