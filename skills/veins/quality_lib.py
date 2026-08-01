# skills/veins/quality_lib.py
from __future__ import annotations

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
