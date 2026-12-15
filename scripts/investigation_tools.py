from __future__ import annotations

import json
from pathlib import Path

import investigate as I

RECORD = "inv"
TOOLS = ("discussed", "adopt", "split", "merge", "narrow", "fullauto")
UNTIL_ENDED = ("split",)
UNRECORDED = ("discussed", "adopt")
WHAT = {
    "discussed": "a bare check of the Spec starts, by an agent that has not seen the discussion; its findings "
                 "come back as a `[review] ` message",
    "adopt": "the adoption of the Spec starts, unless something holds it back, which the agent is told",
    "split NEW": "a fix to be made by the narrow path is split off into investigation NEW",
    "merge OTHER": "investigation OTHER is merged into this one",
    "narrow": "the Spec may hold `## Narrow path`",
    "fullauto": "the Spec may hold `## Fullauto`, and its items are shown; fullauto starts once you have filled "
                "them in (docs/specs/score-loop.md)",
}
KEYS = {"split": "new", "merge": "other"}


class Refused(I.Refused):
    pass


def fresh(narrow: bool = False, fullauto: dict | None = None, narrow_auto: bool = False) -> dict:
    return {"allowances": [], "narrow": narrow, **({"narrow_auto": True} if narrow_auto else {}),
            **({"fullauto": fullauto} if fullauto else {})}


def under(status: dict) -> bool:
    return isinstance(status.get(RECORD), dict)


def narrow(status: dict) -> bool:
    return under(status) and bool(status[RECORD].get("narrow"))


def narrow_auto(status: dict) -> bool:
    return under(status) and status[RECORD].get("narrow_auto") is True


def fullauto(status: dict) -> dict | None:
    held = status[RECORD].get("fullauto") if under(status) else None
    return held if isinstance(held, dict) else None


def allowance(kind: str, value: str | None = None) -> dict:
    return {"kind": kind, **({KEYS[kind]: value} if kind in KEYS else {})}


def holds(status: dict, kind: str, value: str | None = None) -> bool:
    return under(status) and allowance(kind, value) in status[RECORD].get("allowances", [])


def add(status: dict, kind: str, value: str | None = None) -> None:
    wanted = allowance(kind, value)
    held = status[RECORD].setdefault("allowances", [])
    if wanted not in held:
        held.append(wanted)


def take(status: dict, kind: str, value: str | None = None) -> bool:
    if not holds(status, kind, value):
        return False
    status[RECORD]["allowances"].remove(allowance(kind, value))
    return True


def do(name: str) -> str:
    import investigation_states
    return investigation_states.do(name)


def listing() -> str:
    width = max(len(tool) for tool in WHAT)
    return "The tools the owner types as `/inv TOOL` (`$inv TOOL` in Codex):\n" + "".join(
        f"- {tool.ljust(width)}  {what}\n" for tool, what in WHAT.items())


def narrow_text(name: str) -> str:
    return "The owner's `/inv narrow` lets the Spec hold `## Narrow path`, " + narrow_form(name)


def narrow_form(name: str) -> str:
    import todo_v3
    return ("between `## Preconditions` and "
            "`## Constraints`. Its items are fixes that reach main at the Spec's adoption, by one PR the Supervisor "
            "merges, before the lane opens (docs/specs/narrow-path.md). What may reach main through an item is a small "
            "fix that can be made apart from the part of the work that needs a lane, made by a script and checked by "
            "the Supervisor with no agent taking part; the rest stays in Scope for the lane. "
            f"{todo_v3.NARROW_PATH_HOLDS}. An item's script lies in this investigation's "
            f"directory, _dev/explore/{name}/, and its path is given relative to the top of the main checkout.")


def fullauto_text(name: str, status: dict) -> str:
    import fullauto as F
    held = fullauto(status) or {}
    folder = held.get("folder") or name
    return ("The owner's `/inv fullauto` lets the Spec hold `## Fullauto`: a loop toward the best value of one "
            "measured metric that the rounds of this investigation and the investigations after it run with no "
            "person (docs/specs/score-loop.md). " + F.form_text(name, folder) + "\n\n"
            "Put the section into the Spec with the owner and have the owner fill each item, the owner's words "
            "recorded as given; the adoption is refused while an item is unfilled. The reward and hold-out commands "
            "are settled here, in this investigation, before fullauto starts. Before the adoption, measure that "
            "each step a round takes runs with no person, and write what was measured in `## Preconditions`: the "
            f"reward command runs on main and prints a value (`python3 {F.__file__} --root MAIN reward --spec "
            "SPEC`); every login and key the loop's commands need is in place, the owner putting in what needs a "
            "person; and each kind of act in `## Fullauto` runs once within its limit. The reward's and the "
            "hold-out's paths are in the lane contract's `forbidden_paths` once the lane opens, and the loop's "
            f"record lies under docs/fullauto/{folder}/.")


CHECK_STARTED = ("The owner's `/inv discussed` started a bare check of the Spec as it stands, by a fresh agent that has "
                 "not seen your discussion. What it finds comes to you as a message that begins with `[review] `: show "
                 "it to the owner, and change the Spec only on the owner's word. Do not wait for it. A change to the "
                 "Spec while it runs stops it.")


def tool_text(name: str, tool: str, value: str | None, status: dict | None = None) -> str:
    command = do(name)
    if tool == "discussed":
        return CHECK_STARTED
    if tool == "adopt":
        return "The owner's `/inv adopt` starts the adoption of the Spec."
    if tool == "split":
        return (f"The owner's `/inv split {value}` splits a fix to be made by the narrow path off into investigation "
                f"{value}. {value}'s Spec carries the part as items of `## Narrow path`, which land on main at "
                f"{value}'s adoption before {value}'s lane opens. The owner's `/inv split {value}` allows one "
                f"`spin-off` into investigation {value}. Write your "
                f"understanding of the part split off to a file in _dev/explore/{name}/: the owner's words on it and "
                "the facts they lean on, naming no other row or topic and no proposal of your own. Then run "
                f"`{command} spin-off --new {value} --understanding FILE --words TEXT --summary SUMMARY`, TEXT being "
                "the owner's words and SUMMARY the idea row's text for the part (or `--idea-row ID` for an idea row "
                "that holds it already).")
    if tool == "merge":
        return (f"The owner's `/inv merge {value}` allows one merge of investigation {value} into yours. Run "
                f"`{command} merge --with {value}`. The Supervisor carries the merge out and reports it to you as a "
                f"message; then, with the owner, bring into your Spec what of the copied draft in "
                f"_dev/explore/{name}/merged/{value}/ belongs there.")
    if tool == "fullauto":
        return fullauto_text(name, status or {})
    return narrow_text(name)


def answered(text: str, refused: bool = False, **fields) -> dict:
    return {"text": text, "refused": refused, **fields}




def agent_session(status: dict) -> str | None:
    herdr = status.get("herdr") or {}
    if herdr.get("host_agent"):
        try:
            start = json.loads((Path(herdr["host_directory"]) / "start.json").read_text(encoding="utf-8"))
            return f"{start['vendor']}:{start['session_id']}" if start.get("session_id") else None
        except (KeyError, TypeError, OSError, ValueError):
            return None
    try:
        ledger = json.loads(Path(herdr["ledger"]).read_text(encoding="utf-8"))
    except (KeyError, TypeError, OSError, ValueError):
        return None
    for entry in ledger.get("created", []):
        if entry.get("attempt_id") != herdr.get("attempt_id"):
            continue
        session = I.herdr_modules()[1].entry_session(entry) or {}
        runtime = session.get("agent") or entry.get("kind")
        if isinstance(session.get("value"), str) and session["value"] and runtime:
            return f"{runtime}:{session['value']}"
    return None


def answer(root: Path, name: str, words: list[str], caller: str | None, accepts,
           unidentified: str | None, in_background) -> dict:
    import investigation_states as states
    name = I.component(name)
    directory = I.run_path(root, name)
    if not (directory / "status.json").is_file():
        return answered(f"no investigation {name!r} is open here", True)
    with I.accepting(directory):
        status = I.read_json(directory / "status.json")
        agent = agent_session(status)
        if caller is None or agent is None or not accepts(agent, caller):
            why = ("the asking session cannot be told" + (f" ({unidentified})" if unidentified else "")
                   if caller is None else f"the agent's session of investigation {name} is not recorded yet"
                   if agent is None else f"{caller} is not the agent's session of investigation {name}")
            if caller is not None and agent is not None and in_background(caller):
                why = ("this conversation was moved to a background session the Supervisor could not link to the "
                       f"agent's, so {why}")
            return answered(f"Refused: {why}, so the owner types `/inv` in the investigation agent's tab.", True)
        tool, rest = (words[0], list(words[1:])) if words else (None, [])
        if not under(status) and tool not in UNRECORDED:
            return answered(f"Refused: investigation {name} was started before `/inv`, so `/inv` records nothing for "
                            f"it and takes only {' and '.join(f'`/inv {each}`' for each in UNRECORDED)}.", True)
        if tool is None:
            return answered(listing())
        if tool not in TOOLS:
            return answered(f"Refused: `{tool}` is no tool, so use one of these.\n"
                            + "\n".join(f"- {each}" for each in WHAT), True)
        now = states.current(root, name, status)
        allowed = ("discussing", "adopting", "adopted") if tool in UNTIL_ENDED else ("discussing",)
        if now not in allowed:
            when = "until the investigation ends" if tool in UNTIL_ENDED else "only in discussing"
            return answered(f"Refused: `/inv {tool}` is taken {when}, and investigation {name} is {now}.", True)
        value = None
        try:
            if tool in KEYS:
                if not rest:
                    raise Refused(f"`/inv {tool}` needs {'NEW' if tool == 'split' else KEYS[tool].upper()}: the "
                                  f"owner types `/inv {tool} {'NEW' if tool == 'split' else KEYS[tool].upper()}`")
                value = I.component(rest[0])
                if tool == "merge" and value == name:
                    raise Refused("an investigation is not merged into itself")
                elif tool == "split":
                    I.herdr_name(value)
            elif rest:
                raise Refused(f"`/inv {tool}` takes no words after it")
        except I.Refused as error:
            return answered(f"Refused: {error}.", True)
        if tool == "discussed":
            import investigation_bare
            try:
                investigation_bare.start(root, name, directory, status)
            except (I.Refused, OSError) as error:
                return answered(f"Refused: {error}.", True)
            return answered(tool_text(name, tool, value))
        if tool == "adopt":
            return answered(tool_text(name, tool, value), adopt=True)
        if tool == "narrow":
            status[RECORD]["narrow"] = True
        elif tool == "fullauto":
            status[RECORD].setdefault("fullauto", {"folder": name, "round": 1})
        else:
            add(status, tool, value)
        I.write_json(directory / "status.json", status)
        return answered(tool_text(name, tool, value, status))




def owner_line(tool: str, value: str | None = None) -> str:
    return f"`/inv {tool}{' ' + value if value else ''}`"


def gate(name: str, status: dict, kind: str, value: str) -> None:
    if under(status) and not holds(status, kind, value):
        raise Refused(f"`{kind}` of {value} is refused, as the owner has not typed {owner_line(kind, value)} in the "
                      f"tab of investigation {name}'s agent or its allowance is used up")
