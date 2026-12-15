from __future__ import annotations

from pathlib import Path

import investigate as I
import investigation_states as states
import investigation_tools as tools

LEFT = "narrow/left-findings.md"


def held(root: Path, name: str) -> tuple[Path, dict]:
    name = I.component(name)
    directory = I.run_path(root, name)
    if not (directory / "status.json").exists():
        raise I.Refused(f"no investigation {name!r} is open here")
    status = I.read_json(directory / "status.json")
    if not tools.narrow_auto(status):
        why = ("its agent ran `narrow-stop`" if tools.under(status) and status[tools.RECORD].get("narrow_auto") is False
               else "its status records no `narrow_auto`, which only a start by the owner's `/main narrow` records, "
                    "and only since that record was kept")
        raise I.Refused(f"investigation {name} is not auto, as {why}: the owner types `/inv discussed` and "
                        "`/inv adopt` in its tab")
    return directory, status


CHECK_STARTED = ("A bare check of the Spec as it stands has started, by a fresh agent that has not seen your "
                 "discussion. What it finds comes to you as a message that begins with `[review] `, and you settle "
                 "each finding yourself. Do not wait for it. A change to the Spec while it runs stops it.")


def discussed(args, root: Path) -> dict:
    import investigation_bare
    name = I.component(args.name)
    directory, _ = held(root, name)
    with I.accepting(directory):
        status = I.read_json(directory / "status.json")
        if states.current(root, name, status) != "discussing":
            raise I.Refused(f"investigation {name} is not in discussing")
        investigation_bare.start(root, name, directory, status, narrow_limit=True)
    return {"text": CHECK_STARTED, "runs": I.read_json(directory / "status.json").get("bare_runs")}


def left(args, root: Path) -> dict:
    name = I.component(args.name)
    directory, _ = held(root, name)
    path = directory / LEFT
    path.parent.mkdir(exist_ok=True)
    with path.open("a", encoding="utf-8") as stream:
        stream.write(f"- finding: {' '.join(args.finding.split())}\n  why left: {' '.join(args.why.split())}\n")
    return {"written": str(path)}


def left_text(directory: Path) -> str:
    path = directory / LEFT
    found = path.read_text(encoding="utf-8").strip() if path.is_file() else ""
    if not found:
        return "You left no finding."
    return f"The findings you left and why, as `{LEFT}` holds them:\n{found}"


HELD = ("`narrow-adopt` is held and investigation {name} stays in discussing because {cause}, so run `narrow-adopt` "
        "again once that cause is gone.")


def adopt(args, root: Path) -> dict:
    import todo_v3
    name = I.component(args.name)
    directory, status = held(root, name)
    try:
        items = todo_v3.narrow_path(states.spec_bytes(root, name, status).decode("utf-8"))
    except todo_v3.V3Error:
        items = None
    if items == []:
        raise I.Refused(f"the Spec of investigation {name} holds no item under `## Narrow path`, so `narrow-adopt` "
                        "starts no adoption: write the fix as items, or run `narrow-stop` and discuss the Spec with "
                        "the owner")
    result = states.adopt(root, name)
    if result.get("held"):
        return {"text": states.cause_sentence(result["held"], HELD.replace("{name}", name)), "refused": True}
    return {"text": "Your `narrow-adopt` is `/inv adopt`, and the owner's `/main narrow` was the owner's word for "
                    "it. " + I.ADOPTION_STARTED + "\n\n" + left_text(directory)
                    + "\n\nTell the owner this in your tab now; the adoption does not wait for the owner.",
            "refused": False}


def stop(args, root: Path) -> dict:
    name = I.component(args.name)
    directory, _ = held(root, name)
    with I.accepting(directory):
        status = I.read_json(directory / "status.json")
        status[tools.RECORD]["narrow_auto"] = False
        I.write_json(directory / "status.json", status)
    return {"text": "`narrow-stop` is recorded: investigation " + name + " is as one started by `/main narrow` "
                    "before this work, so the owner's `/inv discussed` and `/inv adopt` start the check and the "
                    "adoption, and each finding waits for the owner's word. Tell the owner now why you stopped, "
                    "then discuss the Spec with the owner.", "refused": False}
