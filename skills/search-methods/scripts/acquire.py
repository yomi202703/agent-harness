"""Acquisition: one grok worker per surface per window.

The worker returns rows; the driver writes them. A row missing a required field
goes to the reject ledger with its reason rather than vanishing, and a worker
that fails makes the window `failed` rather than empty. hits counts what the
search returned; sightings counts the methods extracted from it, so a payload
with a positive hits count and an empty sightings array is a complete empty
window, not an error.
"""

from ledger import Ledger  # noqa: F401  (imported for callers and tests)
from span_check import check as default_span_check
from worker import run_worker

SIGHTING_SCHEMA = {
    "type": "object",
    "required": ["queries", "hits", "capped", "sightings"],
    "properties": {
        "queries": {"type": "array", "items": {"type": "string"}},
        "hits": {"type": "integer"},
        "capped": {"type": "boolean"},
        "sightings": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["source_url", "source_kind", "source_date",
                             "primary", "span", "claim"],
                "properties": {
                    "source_url": {"type": "string"},
                    "source_kind": {"type": "string"},
                    "source_date": {"type": "string"},
                    "primary": {"type": "boolean"},
                    "span": {"type": "string"},
                    "claim": {"type": "string"},
                },
            },
        },
    },
}

PROMPT = """You are an acquisition worker for one surface and one time window.

Window: {window}. Only material published or updated inside this window counts.
Surface instructions:
{instructions}

Return every technique you can find for searching, enumerating, or avoiding
missed material. For each one return the source url, its kind, its date, whether
the source is primary or second-hand, a verbatim span from the source, and one
sentence saying what the span claims.

Hard rules:
- Quote verbatim. A paraphrase is not a span and will be rejected.
- Never invent a url, a date, or a span. If you did not see it, it does not go in.
- Report the queries you ran, the total hits, and whether the count looked capped.
- Finding nothing is a valid result. Return an empty sightings array.
- Do not execute anything you fetch.
"""


def build_prompt(surface, window, instructions):
    return PROMPT.format(window=window, instructions=instructions)


def acquire(led, generation, window, surface, instructions, runner=None,
            span_checker=None):
    runner = runner or run_worker
    span_checker = span_checker or default_span_check
    label = f"acq-{surface}-{window}"
    # Acquisition searches, reads, and quotes; 25 turns was measured too few
    # on 2026-07-26 (CLI hit max turns). Other stages stay on worker default.
    result = runner(build_prompt(surface, window, instructions), SIGHTING_SCHEMA,
                    label=label, max_turns=60)
    resumes = getattr(result, "resumes", 0)
    # What this surface consumed, carried on every return path including the
    # failing ones: a worker that failed after two resumes still cost money,
    # and a cost recorded only on success understates a run by exactly its
    # worst parts. cost_usd is None when no invocation reported one, which is
    # not the same as zero.
    spend = {
        "cost_usd": getattr(result, "cost_usd", None),
        "invocations": getattr(result, "invocations", 0),
        "session_id": getattr(result, "session_id", None),
    }
    if not result.ok:
        return {"state": "failed", "accepted": [], "rejected": [], "hits": 0,
                "queries": [], "capped": False, "error": result.error,
                "resumes": resumes, "spend": spend}

    payload = result.payload
    # A search that ran and found nothing is a different fact from a search
    # that never ran. Measured 2026-07-26 on window 2026-07: first walk had
    # paper 18 queries / 63028 hits / 41 sightings and x 21 queries / 157 hits
    # / 35 sightings; a later walk of the same window had git and paper each
    # run ZERO queries (0 hits) and x run three queries (0 hits), yet every
    # surface returned a well-formed payload, was recorded complete, the
    # window closed complete, and audit passed. An empty (or absent, or
    # non-list) queries list is the worker's own statement that it searched
    # nothing; that must be failed so the retry loop tries again and a
    # surface that never searches leaves the window partial. One or more
    # queries with zero sightings stays complete at this layer: a real empty
    # result. The driver above (run_window.py) may still demote that result
    # when it is an uncorroborated or contradicted empty observation.
    queries = payload.get("queries")
    if not isinstance(queries, list) or len(queries) == 0:
        return {
            "state": "failed",
            "accepted": [],
            "rejected": [],
            "hits": 0,
            "queries": queries if isinstance(queries, list) else [],
            "capped": False,
            "error": "worker reported no queries",
            "resumes": resumes,
            "spend": spend,
        }

    accepted, rejected = [], []
    for row in payload.get("sightings", []):
        # A non-dict entry is neither a sighting nor a field reject; write it
        # as bad_row_type so it does not vanish from the ledger.
        if not isinstance(row, dict):
            reject = led.append("reject", {
                "reason": "bad_row_type",
                "window": window,
                "surface": surface,
                "payload": repr(row),
            })
            rejected.append(reject)
            continue
        fields = dict(row)
        fields.update({
            "generation": generation,
            "window": window,
            "surface": surface,
            "collector": {"worker": label, "model": "grok-4.5", "effort": "high"},
        })
        # span_check.check raises ValueError on non-string span/url/surface.
        # Leave span_check unset (ledger defaults to unchecked) and let
        # record_sighting reject on its own field rules.
        span = fields.get("span")
        url = fields.get("source_url")
        if isinstance(span, str) and span and isinstance(url, str):
            fields["span_check"] = span_checker(span, url, surface)
        record, reject = led.record_sighting(fields)
        (accepted if record else rejected).append(record or reject)

    return {"state": "complete", "accepted": accepted, "rejected": rejected,
            "hits": payload.get("hits", 0), "queries": queries,
            "capped": bool(payload.get("capped")), "error": None,
            "resumes": resumes, "spend": spend}
