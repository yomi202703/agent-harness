# skills/veins/_dev/tests/test_quality_lib.py
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import quality_lib as ql

def test_map_tier_primary_high_is_core():
    assert ql.map_tier("primary", "high", has_transcript=True) == "core"

def test_map_tier_primary_mid_or_low_is_watch():
    assert ql.map_tier("primary", "mid", has_transcript=True) == "watch"
    assert ql.map_tier("primary", "low", has_transcript=True) == "watch"

def test_map_tier_unclear_is_watch():
    assert ql.map_tier("unclear", "high", has_transcript=True) == "watch"

def test_map_tier_derivative_or_curation_is_noise():
    assert ql.map_tier("derivative", "high", has_transcript=True) == "noise"
    assert ql.map_tier("curation", "low", has_transcript=True) == "noise"

def test_map_tier_no_transcript_is_watch():
    assert ql.map_tier("primary", "high", has_transcript=False) == "watch"

def test_map_tier_unknown_origin_is_watch():
    assert ql.map_tier("bogus", "high", has_transcript=True) == "watch"
