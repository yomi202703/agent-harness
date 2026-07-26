"""Merge: decide whether each new sighting is an existing mechanism or a new one.

The burden of proof sits on `same`. A worker proposing `same` only takes effect
if the panel is unanimous; one dissent, including a member that failed to
return, keeps the two apart. Over-splitting is the intended failure direction.

A merge worker failure raises, because a merge stage that returns an empty
result would let the caller close the window as complete with nothing merged.

merge_sightings chunks its batch. A pilot run on 2026-07-26 handed 121
sightings in one worker call and measured 76 missing decisions; the default
chunk_size is therefore small. Each chunk sees mechanisms already known at
that moment, including ones opened by earlier chunks in the same call.
"""

from panel import LENSES, convene, merge_allowed
from worker import run_worker, validate_object_list

# Fields every merge decision element must carry. Nested check is separate from
# run_worker's top-level floor; a missing field here raises rather than KeyError.
DECISION_FIELDS = ("sighting_id", "verdict", "what", "prevents", "applies_to")

MERGE_SCHEMA = {
    "type": "object",
    "required": ["decisions"],
    "properties": {
        "decisions": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["sighting_id", "verdict", "what", "prevents",
                             "applies_to"],
                "properties": {
                    "sighting_id": {"type": "string"},
                    "verdict": {"type": "string", "enum": ["same", "new"]},
                    "mechanism_id": {"type": ["string", "null"]},
                    "what": {"type": "string"},
                    "prevents": {"type": "string"},
                    "applies_to": {"type": "object"},
                },
            },
        },
    },
}

PROMPT = """You are the merge worker. For each new sighting below, decide whether
it is the same method as one already in the ledger or a new one.

Existing mechanisms:
{existing}

New sightings:
{incoming}

Rules:
- Methods group by what they do, not by wording. A number, a capability, a
  limitation and a safety concern stay separate even when they share vocabulary.
- The burden of proof is on `same`. If you are unsure, answer `new`.
- `prevents` must say which kind of missed material this method prevents. A
  method you cannot write a `prevents` line for is not a method.
"""


def _describe(records, fields):
    return "\n".join(
        "- " + " | ".join(f"{f}={rec.get(f)!r}" for f in fields) for rec in records
    ) or "(none)"


def _process_chunk(led, generation, window, chunk, runner, panel_runner, by_id):
    """Run one merge worker call for a chunk and apply its decisions.

    Guards (missing, duplicate, unknown) apply only to this chunk's sighting
    ids. Mechanisms already in by_id, including those opened by earlier chunks,
    are listed in the prompt so a later sighting can attach to them.
    """
    existing = list(by_id.values())
    prompt = PROMPT.format(
        existing=_describe(existing, ("id", "what", "prevents", "applies_to")),
        incoming=_describe(chunk, ("id", "claim", "span", "surface")),
    )
    result = runner(prompt, MERGE_SCHEMA, label=f"merge-{window}")
    if not result.ok:
        raise RuntimeError(f"merge worker failed: {result.error}")

    decisions = result.payload.get("decisions", [])
    # Shape before identity: a malformed element must not reach key access.
    # Merge raises on any problem (unlike crosscheck) because it writes to the
    # ledger and must not act on a batch it does not understand.
    shape_problems = validate_object_list(decisions, DECISION_FIELDS)
    if shape_problems:
        raise RuntimeError(
            "malformed decision: " + "; ".join(shape_problems)
        )
    expected = {s["id"] for s in chunk}
    seen = set()
    for decision in decisions:
        sighting_id = decision["sighting_id"]
        if sighting_id in seen:
            raise RuntimeError(f"duplicate decision for sighting: {sighting_id}")
        if sighting_id not in expected:
            raise RuntimeError(f"unknown sighting id: {sighting_id}")
        seen.add(sighting_id)
    missing = expected - seen
    if missing:
        raise RuntimeError(
            f"missing decisions for sightings: {', '.join(sorted(missing))}"
        )

    new_mechanisms, attached = [], []

    for decision in decisions:
        sighting_id = decision["sighting_id"]
        target = by_id.get(decision.get("mechanism_id") or "")
        if decision["verdict"] == "same" and target is not None:
            subject = (
                f"Are these the same method?\n\n"
                f"Existing: {target['what']} (prevents: {target['prevents']})\n"
                f"Incoming: {decision['what']} (prevents: {decision['prevents']})"
            )
            verdicts = panel_runner(subject, LENSES)
            allowed, why = merge_allowed(verdicts)
            if allowed:
                folded = dict(target)
                folded["sightings"] = sorted(set(target["sightings"] + [sighting_id]))
                folded["verdicts"] = target.get("verdicts", []) + verdicts
                led.append("mechanism", folded, record_id=target["id"],
                           require_existing=True)
                by_id[target["id"]] = folded
                attached.append(sighting_id)
                continue
            decision = dict(decision)
            decision["split_reason"] = why

        record = led.append("mechanism", {
            "what": decision["what"],
            "prevents": decision["prevents"],
            "applies_to": decision["applies_to"],
            "sightings": [sighting_id],
            "status": "candidate",
            "verdicts": [],
            "split_reason": decision.get("split_reason"),
            "generation": generation,
            "window": window,
        })
        by_id[record["id"]] = record
        new_mechanisms.append(record)

    return new_mechanisms, attached


def merge_sightings(led, generation, window, sightings, runner=None,
                    panel_runner=None, chunk_size=20):
    # chunk_size default is small: a 121-sighting single call lost 76 decisions
    # on 2026-07-26; chunking is the fix, not relaxing the completeness guard.
    if not isinstance(chunk_size, int) or isinstance(chunk_size, bool) or chunk_size < 1:
        raise ValueError(f"chunk_size must be a positive int, got {chunk_size!r}")

    runner = runner or run_worker
    panel_runner = panel_runner or convene
    by_id = {mech["id"]: mech for mech in led.latest("mechanism")}

    new_mechanisms, attached = [], []
    for start in range(0, len(sightings), chunk_size):
        chunk = sightings[start:start + chunk_size]
        chunk_new, chunk_attached = _process_chunk(
            led, generation, window, chunk, runner, panel_runner, by_id)
        new_mechanisms.extend(chunk_new)
        attached.extend(chunk_attached)

    return {"new_mechanisms": new_mechanisms, "attached": attached,
            "new_contradictions": []}
