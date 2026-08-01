# skills/veins/quality_lib.py
from __future__ import annotations

import json
from pathlib import Path

ORIGIN_VALUES = frozenset({"primary", "derivative", "curation", "unclear"})
DENSITY_VALUES = frozenset({"high", "mid", "low"})
TIER_VALUES = frozenset({"core", "watch", "noise"})
DAILY_N_DEFAULT = 3


def map_tier(
    origin: str | None,
    mechanism_density: str | None,
    *,
    has_transcript: bool,
) -> str:
    if not has_transcript:
        return "watch"
    o = (origin or "").strip().lower()
    d = (mechanism_density or "").strip().lower()
    if o not in ORIGIN_VALUES:
        return "watch"
    if o in ("derivative", "curation"):
        return "noise"
    if o == "unclear":
        return "watch"
    # primary
    if d == "high":
        return "core"
    return "watch"


def rank_daily_candidates(
    rows: list[dict],
    *,
    n: int,
    watermark: set[str],
    ingested: set[str],
) -> list[dict]:
    """Filter and rank daily-pick candidates; return first n rows.

    Rules (spec §6.5):
    1. Drop if video_id in ingested or watermark (or missing)
    2. Prefer source == "latest" before "representative"
    3. latest_upload_date desc (empty / None last)
    4. channel_id asc
    """
    candidates = [
        r
        for r in rows
        if r.get("video_id")
        and r["video_id"] not in ingested
        and r["video_id"] not in watermark
    ]
    # Stable multi-pass: least significant key first.
    candidates.sort(key=lambda r: r.get("channel_id") or "")
    # reverse=True: larger ISO dates first; "" is smallest so empties last.
    candidates.sort(
        key=lambda r: r.get("latest_upload_date") or "",
        reverse=True,
    )
    candidates.sort(key=lambda r: 0 if r.get("source") == "latest" else 1)
    return candidates[: max(0, int(n))]


def format_pick_why(p: dict) -> str:
    """Japanese pick_why v1 (no LLM)."""
    source = p.get("source") or "representative"
    date = p.get("latest_upload_date") or "日付不明"
    return f"core · 未ingest · {source} · {date}"


def render_daily_md(date: str, picks: list[dict], *, core_pool_size: int) -> str:
    lines = [
        f"# veins daily pick {date}",
        f"{len(picks)} 本 / core pool size {core_pool_size}",
        "",
    ]
    for i, p in enumerate(picks, 1):
        title = p.get("title") or p["video_id"]
        ch = p.get("name") or p["channel_id"]
        lines.append(f"{i}. {title}")
        lines.append(f"   {ch} · {p.get('pick_why') or ''}")
        lines.append(f"   video: {p['video_id']}")
        lines.append("")
    lines.append("運用: 見るだけでも可。deep は対話 /veins の select gate。")
    return "\n".join(lines) + "\n"


def load_watermark(path) -> dict:
    """Load watermark.json as {video_id: shown_at}. Missing file → {}."""
    p = Path(path)
    if not p.is_file():
        return {}
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {}
    if not isinstance(data, dict):
        return {}
    return {str(k): v for k, v in data.items()}


def save_watermark(path, data) -> None:
    """Write watermark.json {video_id: shown_at}."""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
