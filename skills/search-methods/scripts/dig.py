"""Generation-end digging into contradictions.

Digging is batched at the generation boundary so the window walk stays
monotonic. `dug_at is None` and `cause == "undecided"` are different states: the
first means nobody looked, the second means somebody looked and could not tell.
Collapsing them would hide which contradictions were never investigated.
"""

from worker import run_worker

CAUSES = ("time", "domain", "premise", "error", "undecided")
RESOLUTIONS = ("split", "supersede", "undecided")

DIG_SCHEMA = {
    "type": "object",
    "required": ["cause", "resolution", "grounds"],
    "properties": {
        "cause": {"type": "string", "enum": list(CAUSES)},
        "resolution": {"type": "string", "enum": list(RESOLUTIONS)},
        "grounds": {"type": "string"},
    },
}

PROMPT = """Two recorded methods conflict. Find out why.

Conflict: {what_conflicts}
Sides: {between}
Evidence already held: {evidence}

Decide the cause, choosing exactly one:
- time: one side predates a change that the other reflects
- domain: the two hold on different surfaces or fields
- premise: they assume different starting conditions
- error: one of them is simply wrong
- undecided: you looked and the material does not settle it

Then decide the resolution: `split` to keep both with their contexts attached,
`supersede` when one genuinely replaces the other, `undecided` when neither.

Search for the material that would settle it before answering: the window in
which the older method was written, and the field the newer one came from.
Ground your answer in verbatim spans. An answer with no span is `undecided`.
"""


def open_contradiction(led, generation, between, what_conflicts, evidence):
    return led.append("contradiction", {
        "generation": generation,
        "between": between,
        "what_conflicts": what_conflicts,
        "evidence": evidence,
        "cause": "undecided",
        "resolution": "undecided",
        "grounds": "",
        "dug_at": None,
    })


def dig_generation(led, generation, runner=None):
    runner = runner or run_worker
    dug = []
    for con in led.latest("contradiction"):
        if con.get("generation") != generation or con.get("dug_at") is not None:
            continue
        prompt = PROMPT.format(
            what_conflicts=con.get("what_conflicts", ""),
            between=", ".join(con.get("between", [])),
            evidence=", ".join(con.get("evidence", [])) or "(none)",
        )
        result = runner(prompt, DIG_SCHEMA, label=f"dig-{con['id']}")
        if not result.ok:
            continue
        payload = result.payload
        if payload.get("cause") not in CAUSES:
            raise ValueError(f"unknown cause {payload.get('cause')!r} for {con['id']}")
        if payload.get("resolution") not in RESOLUTIONS:
            raise ValueError(
                f"unknown resolution {payload.get('resolution')!r} for {con['id']}")
        grounds = (payload.get("grounds") or "").strip()
        folded = dict(con)
        if not grounds:
            # Looked-at but unsettled: empty grounds is not a settlement.
            folded.update({
                "cause": "undecided",
                "resolution": "undecided",
                "grounds": "worker returned no grounds",
                "dug_at": generation,
            })
        else:
            folded.update({
                "cause": payload["cause"],
                "resolution": payload["resolution"],
                "grounds": payload["grounds"],
                "dug_at": generation,
            })
        dug.append(led.append(
            "contradiction", folded, record_id=con["id"], require_existing=True))
    return dug
