"""Crosscheck the corpus against the implementation that already exists.

Three lenses, not three copies of one. `conflict` outranks `missing` because a
conflict is running code that the sources refute, which is the most direct
evidence of the pain this whole runner exists for; `missing` is only ignorance.

An `implemented` finding with no file:line is downgraded to `missing`. A claim
that something is covered, with nothing to point at, is exactly the kind of
comfortable answer this project is built to distrust.
"""

from worker import run_worker, validate_object_list

IMPL_LENSES = ("implemented", "missing", "conflict")

TARGET_SKILLS = ("arxiv", "gh-seek", "gh-pulse", "hn-pulse", "hf", "x-seek",
                 "right-research")

RANK = {"conflict": 0, "missing": 1, "implemented": 2, "unevaluated": 3}

# Fields every finding row must carry. Nested check is separate from
# run_worker's top-level floor; a bad row becomes unevaluated, not a crash.
FINDING_FIELDS = ("lens", "mechanism_id", "where", "detail")

CROSSCHECK_SCHEMA = {
    "type": "object",
    "required": ["findings"],
    "properties": {
        "findings": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["lens", "mechanism_id", "where", "detail"],
                "properties": {
                    "lens": {"type": "string",
                             "enum": ["implemented", "missing", "conflict"]},
                    "mechanism_id": {"type": "string"},
                    "where": {"type": "string"},
                    "detail": {"type": "string"},
                },
            },
        },
    },
}

PROMPT = """You are the {lens} lens of an implementation crosscheck.

Read these skills in {repo_root}/skills/: {targets}.
Read each SKILL.md at its absolute path. Relative paths will not resolve from
your working directory, so build absolute paths yourself.

Mechanisms from the corpus:
{mechanisms}

{lens_instruction}

For every finding give the mechanism id, a file:line location, and one sentence
of detail. A finding you cannot locate in a file has no location: leave `where`
empty rather than inventing one.
"""

LENS_INSTRUCTION = {
    "implemented": "Report each mechanism that these skills already implement, "
                   "with the file:line that implements it.",
    "missing": "Report each mechanism that is absent, or implemented only in "
               "part. Name the stage that is missing.",
    "conflict": "Report each place where the existing implementation contradicts "
                "a mechanism. This is running code that the sources refute.",
}


def rank(findings):
    return sorted(findings, key=lambda f: RANK.get(f["lens"], 9))


def crosscheck(led, generation, repo_root, runner=None):
    runner = runner or run_worker
    mechanisms = [m for m in led.latest("mechanism") if m.get("status") != "superseded"]
    described = "\n".join(
        f"- {m['id']}: {m['what']} (prevents: {m.get('prevents')})" for m in mechanisms
    ) or "(none)"

    findings = []
    for lens in IMPL_LENSES:
        prompt = PROMPT.format(lens=lens, repo_root=repo_root,
                               targets=", ".join(TARGET_SKILLS),
                               mechanisms=described,
                               lens_instruction=LENS_INSTRUCTION[lens])
        result = runner(prompt, CROSSCHECK_SCHEMA, label=f"crosscheck-{lens}")
        if not result.ok:
            findings.append({"lens": "unevaluated", "mechanism_id": "",
                             "where": "", "generation": generation,
                             "detail": f"{lens} lens failed: {result.error}"})
            continue
        rows = result.payload.get("findings", [])
        # Crosscheck only produces a report, so one bad row is unevaluated and
        # good rows from the same lens are kept (unlike merge, which raises).
        if not isinstance(rows, list):
            findings.append({
                "lens": "unevaluated", "mechanism_id": "", "where": "",
                "generation": generation,
                "detail": (
                    f"{lens} lens: malformed findings list: "
                    + "; ".join(validate_object_list(rows, FINDING_FIELDS))
                ),
            })
            continue
        for index, row in enumerate(rows):
            shape_problems = validate_object_list([row], FINDING_FIELDS)
            if shape_problems:
                # Helper reports index 0 for the one-element slice; rename to
                # the real row index so the report points at the payload.
                named = [
                    p.replace("index 0", f"index {index}", 1)
                    for p in shape_problems
                ]
                findings.append({
                    "lens": "unevaluated", "mechanism_id": "", "where": "",
                    "generation": generation,
                    "detail": "malformed finding: " + "; ".join(named),
                })
                continue
            item = dict(row)
            item["generation"] = generation
            where = (item.get("where") or "").strip()
            if item["lens"] == "implemented" and not where:
                item["lens"] = "missing"
                item["detail"] = ("no location given for an implemented claim, "
                                  "downgraded to missing: " + item.get("detail", ""))
            findings.append(item)
    return rank(findings)
