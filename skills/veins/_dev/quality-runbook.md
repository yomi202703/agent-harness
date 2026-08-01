# Quality tier - operator runbook (full roster pass)

Model-facing steps for a full roster quality pass after quality_prep / apply /
daily_pick are in tree. Does not change `channels.status`. Rubric:
`_dev/quality-rubric.md`. SKILL section: Quality tier (v1) + daily pick.

## Preconditions

- Work from the skill root (or use absolute paths to scripts).
- `~/.claude/veins-lib/veins.db` has roster channels; representative / latest
  video fields populated where possible (heartbeat `fetch_channel_meta` helps).
- Campaign transcript trees under `~/.claude/veins-lib/campaign/` are optional
  but improve resolve rates for channels already auditioned in a campaign.

## Full roster pass

```
cd skills/veins

# 1. Prep (LLM-zero). --limit 0 = all roster. Writes batches/, prompts, stubs.
python3 quality_prep.py --out-dir ~/.claude/veins-lib/quality/run-YYYYMMDD --limit 0

# 2. Judge batches externally (grok recommended; parallel 2-4).
#    For each batches/batch-NN.json + batch-NN.prompt.md:
#    read transcript_path files, apply rubric, write:
#      ~/.claude/veins-lib/quality/run-YYYYMMDD/verdicts/batch-NN.json
#    Shape: JSON array of {channel_id, origin, origin_why, mechanism_density,
#    evidence_video_id, has_transcript}. No status, no tier.

# 3. Merge verdict files into one array (example):
python3 -c "
import json, glob, pathlib
root = pathlib.Path.home() / '.claude/veins-lib/quality/run-YYYYMMDD/verdicts'
items = []
for p in sorted(root.glob('batch-*.json')):
    items.extend(json.loads(p.read_text()))
out = root.parent / 'merged.json'
out.write_text(json.dumps(items, ensure_ascii=False, indent=2))
print(out, len(items))
"

# Or apply each file separately:
# for f in ~/.claude/veins-lib/quality/run-YYYYMMDD/verdicts/batch-*.json; do
#   python3 quality_apply.py "$f" --judge-model grok-4.5
# done

# 4. Apply once (single writer into channel_quality)
python3 quality_apply.py ~/.claude/veins-lib/quality/run-YYYYMMDD/merged.json --judge-model grok-4.5

# 5. Daily pick (core tier → shortlist)
python3 daily_pick.py --n 3

# 6. Read surface
open ~/.claude/veins-lib/daily/$(date +%F).md
# or: cat ~/.claude/veins-lib/daily/$(date +%F).md
```

Replace `YYYYMMDD` with the run date (e.g. `20260802`). Keep one out-dir per run.

## Compact path (same as SKILL)

```
cd skills/veins
python3 quality_prep.py --out-dir ~/.claude/veins-lib/quality/run-YYYYMMDD
# judge batches → verdicts/*.json
# merge + quality_apply.py
python3 daily_pick.py --n 3
```

## Manual smoke (tiny apply, not CI)

Use a one-off verdict JSON against a known roster `channel_id` to exercise apply
+ pick without a full judge:

```
cd skills/veins
python3 -c "
import json
json.dump([{
  'channel_id': 'UC_REPLACE_WITH_ROSTER_ID',
  'origin': 'primary',
  'origin_why': 'smoke',
  'mechanism_density': 'high',
  'evidence_video_id': 'dQw4w9WgXcQ',
  'has_transcript': True,
}], open('/tmp/q.json', 'w'))
"
python3 quality_apply.py /tmp/q.json --judge-model smoke
python3 daily_pick.py --n 3
```

## Acceptance checks (spec §12)

```
sqlite3 ~/.claude/veins-lib/veins.db "select tier,count(*) from channel_quality group by 1"
# reject count unchanged (quality must not write status):
sqlite3 ~/.claude/veins-lib/veins.db "select count(*) from channels where status='rejected'"
```

After apply, tier counts should be non-zero for a full pass. Reject count must
match the pre-pass baseline (record it before step 4 if you need a strict check).

## Notes

- Quality never emits reject; permanent reject stays on the audition path only.
- No-transcript channels are stubbed by prep (watch), not sent to the judge.
- Daily pick only draws from `channel_quality.tier = core`; empty core → empty
  or short daily file. Re-run pick after more core verdicts land.
- Runtime artifacts under `~/.claude/veins-lib/quality/` and `daily/` are not
  committed.
