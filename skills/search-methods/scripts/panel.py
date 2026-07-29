"""The panel: independent grok processes, one per lens.

The asymmetry lives here rather than in a prompt. Merging two mechanisms into
one needs every member to agree; keeping them apart needs one dissent. A member
that failed to return counts as a dissent, because the alternative is letting a
timeout silently buy unanimity.
"""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from worker import run_worker

LENSES = ("attest", "refute", "primacy", "scope")

PANEL_SIZES = {"mechanism": 4, "contradiction": 6, "recheck": 3}

VERDICT_SCHEMA = {
    "type": "object",
    "required": ["same", "grounds"],
    "properties": {
        "same": {"type": "boolean"},
        "grounds": {"type": "string"},
        "span": {"type": "string"},
    },
}

LENS_FILE = Path(__file__).resolve().parent.parent / "reference" / "lenses.md"


def panel_size(kind):
    return PANEL_SIZES[kind]


def lens_instructions(lens):
    text = LENS_FILE.read_text(encoding="utf-8")
    marker = f"## {lens}\n"
    if marker not in text:
        raise ValueError(f"lens {lens} is not defined in {LENS_FILE}")
    body = text.split(marker, 1)[1]
    return body.split("\n## ", 1)[0].strip()


def build_prompt(subject, lens):
    return (
        f"You are the {lens} member of a panel. Other members exist and you cannot "
        f"see them.\n\n{lens_instructions(lens)}\n\n"
        f"Subject:\n{subject}\n\n"
        "Return `same` as your verdict and `grounds` as the verbatim evidence you "
        "rest it on. Grounds that do not quote a source are not grounds."
    )


def convene(subject, lenses=LENSES, runner=None, max_workers=6):
    runner = runner or run_worker

    def one(lens):
        result = runner(build_prompt(subject, lens), VERDICT_SCHEMA,
                        label=f"panel-{lens}")
        if not result.ok:
            return {"lens": lens, "ok": False, "same": False,
                    "grounds": f"member failed: {result.error}"}
        payload = result.payload
        # Keep same as returned. Coercing with bool would turn the string
        # "false" into True; merge_allowed demands a real bool.
        return {"lens": lens, "ok": True, "same": payload.get("same"),
                "grounds": payload.get("grounds", "")}

    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        return list(pool.map(one, lenses))


def merge_allowed(verdicts):
    # Empty is not unanimity: a panel that produced nothing must not fold.
    if not verdicts:
        return False, "panel returned no verdicts"
    dissent = []
    for v in verdicts:
        lens = v["lens"]
        if not v.get("ok"):
            dissent.append(lens)
            continue
        same = v.get("same")
        # only a real bool True is agreement; string "false" etc. are dissent
        if type(same) is not bool:
            dissent.append(f"{lens} (same={same!r})")
            continue
        if not same:
            dissent.append(lens)
    if dissent:
        return False, f"dissent from: {', '.join(dissent)}"
    return True, "unanimous"
