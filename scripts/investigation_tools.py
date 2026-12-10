"""The owner's tools for an investigate agent (docs/specs/inv-toolkit.md,
docs/specs/review-rethink.md items 2 and 3).

The owner types `/inv TOOL` (`$inv TOOL` in Codex) in the agent's tab; the
skill `inv` has the agent run `scripts/inv NAME tool WORDS`, which asks the
Supervisor on its socket. The Supervisor tells the asking session by its
ancestry, answers only the agent's session (`answer`), records under the
investigation's lock what the tool allows, and prints the tool's text. That
WORDS are what the owner typed is stated by the skill and the role, and not
checked: nothing here reads a conversation record or a prompt's text.

`/inv discussed` prints the check of the Spec (`check_text`) and changes
nothing. `/inv adopt` keeps nothing either: once the Supervisor has answered
it, `investigate.py tool` starts the adoption or tells why it is held back.

`status.json` records, under RECORD, the allowances not yet used (`split` with
its NEW; `merge` with its OTHER; `send` with its TARGET) and whether `narrow`
was typed. What an investigation started before docs/specs/review-rethink.md
recorded of `auto` and of `discussed` allowances holds nothing back and starts
nothing (its item 8). An investigation started before docs/specs/inv-toolkit.md
records nothing of it; no gate applies to it, the tool records nothing in it,
and only `discussed` and `adopt` are taken for it (item 4).
"""
from __future__ import annotations

import json
from pathlib import Path

import investigate as I

RECORD = "inv"
TOOLS = ("discussed", "adopt", "split", "merge", "send", "narrow")
# Taken until the investigation ends; the others only in discussing.
UNTIL_ENDED = ("send", "split")
# Taken for an investigation started before docs/specs/inv-toolkit.md too.
UNRECORDED = ("discussed", "adopt")
WHAT = {
    "discussed": "the agent reads its whole Spec, checks it and tells you what it found; nothing changes",
    "adopt": "the adoption of the Spec starts, unless something holds it back, which the agent is told",
    "split NEW": "one part of this investigation is split off into investigation NEW",
    "merge OTHER": "investigation OTHER is merged into this one",
    "send TARGET": "one message goes to TARGET: `main`, `lane LANE` or another investigation's name",
    "narrow": "the Spec may hold `## Narrow path`",
}
KEYS = {"split": "new", "merge": "other", "send": "target"}
RESERVED = ("main", "lane")


class Refused(I.Refused):
    pass


def fresh() -> dict:
    """The record of an investigation started under this work: no allowance,
    `narrow` not typed."""
    return {"allowances": [], "narrow": False}


def under(status: dict) -> bool:
    """Whether the investigation was started under this work."""
    return isinstance(status.get(RECORD), dict)


def narrow(status: dict) -> bool:
    return under(status) and bool(status[RECORD].get("narrow"))


def allowance(kind: str, value: str | None = None) -> dict:
    return {"kind": kind, **({KEYS[kind]: value} if kind in KEYS else {})}


def holds(status: dict, kind: str, value: str | None = None) -> bool:
    return under(status) and allowance(kind, value) in status[RECORD].get("allowances", [])


def add(status: dict, kind: str, value: str | None = None) -> None:
    """Add the allowance unless one of that kind and target is there."""
    wanted = allowance(kind, value)
    held = status[RECORD].setdefault("allowances", [])
    if wanted not in held:
        held.append(wanted)


def take(status: dict, kind: str, value: str | None = None) -> bool:
    """Use the allowance up; False when it is not there."""
    if not holds(status, kind, value):
        return False
    status[RECORD]["allowances"].remove(allowance(kind, value))
    return True


def target_of(words) -> str:
    """TARGET as one string: `main`, `lane LANE` or an investigation's name."""
    words = words.split() if isinstance(words, str) else list(words)
    if words[:1] == ["lane"] and len(words) == 2:
        return f"lane {words[1]}"
    if len(words) == 1:
        return words[0]
    raise Refused("TARGET is `main`, `lane LANE` or the name of another investigation")


# ---------------------------------------------------------------- the texts


def do(name: str) -> str:
    import investigation_states
    return investigation_states.do(name)


def check_text(name: str, spec: str) -> str:
    """What the owner's `/inv discussed` prints to the agent: the check of the
    Spec, the part "Investigation review" of the review's text and its
    checklist cut, with a first and a last sentence added
    (docs/specs/review-rethink.md item 2), with the question Current
    (docs/specs/impl-gap.md). SPEC is the Spec's path."""
    return (f"Before anything else, read the whole of your own Spec, {spec}, from its first line to its last, in as "
            "many reads as that takes, not a search of it; the other Specs of the same system are the adopted Specs "
            f"under docs/specs/ and the Specs of the investigations `{do(name)} links` names, of this repository or "
            "another. List, search and read them.\n\n"
            "Use the web to find what current official documentation and other outside sources say about the "
            "tools, services and practices the Spec relies on.\n\n"
            "A finding answers a question under Questions with yes. Nothing else is a finding: a gap, an ambiguity or "
            "a disagreement within the current Spec is not one.\n\n"
            "Questions\n\n"
            "- Conflict: Does the work, built as written, break something of substance that the work of an adopted "
            "Spec does, which the current Spec does not set out to change?\n"
            "- Current: Does what the Spec says or takes as given about the implementation differ from the "
            "implementation as it stands now?\n"
            "- Outside: Does current official documentation or another outside source show a concern about, or an "
            "improvement to, what the Spec relies on or sets out?\n\n"
            "Tell the owner what you found, also when you found nothing, and stop.")


def listing() -> str:
    width = max(len(tool) for tool in WHAT)
    return "The tools the owner types as `/inv TOOL` (`$inv TOOL` in Codex):\n" + "".join(
        f"- {tool.ljust(width)}  {what}\n" for tool, what in WHAT.items())


def narrow_text(name: str) -> str:
    import todo_v3
    return (f"The owner's `/inv narrow` lets the Spec hold `## Narrow path`, between `## Preconditions` and "
            "`## Constraints`. Its items are fixes that reach main at the Spec's adoption, by one PR the Supervisor "
            "merges, before the lane opens (docs/specs/narrow-path.md). What may reach main through an item is a small "
            "fix that can be made apart from the part of the work that needs a lane, made by a script and checked by "
            "the Supervisor with no agent taking part; the rest stays in Scope for the lane. "
            f"{todo_v3.NARROW_PATH_HOLDS}. An item's script lies in this investigation's "
            f"directory, _dev/explore/{name}/, and its path is given relative to the top of the main checkout.")


def tool_text(name: str, tool: str, value: str | None, status: dict | None = None) -> str:
    command = do(name)
    if tool == "discussed":
        return check_text(name, spec_shown(name, status or {}))
    if tool == "adopt":
        return "The owner's `/inv adopt` starts the adoption of the Spec."
    if tool == "split":
        return (f"The owner's `/inv split {value}` allows one `spin-off` into investigation {value}. Write your "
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
    if tool == "send" and value:
        whom = ("the main session of this investigation" if value == "main"
                else f"the workers of lane {value.split()[1]}" if value.startswith("lane ")
                else f"the agent of investigation {value}")
        return (f"The owner's `/inv send {value}` allows one message to {whom}. Write the message from what the owner "
                f"said and send it with `{command} send --to {value} --text TEXT`; it arrives prefixed "
                f"`[investigation {name}] `.")
    return narrow_text(name)


def spec_shown(name: str, status: dict) -> str:
    """The path of the investigation's Spec as it stands, as the agent reads it:
    its draft, or for one started before drafts, the Spec in its worktree."""
    if status.get("draft"):
        return status["draft"]
    worktree = status.get("worktree")
    return f"{worktree}/docs/specs/{name}.md" if worktree else f"docs/specs/{name}.md"


def answered(text: str, refused: bool = False, **fields) -> dict:
    return {"text": text, "refused": refused, **fields}


# ---------------------------------------------------------------- the Supervisor's answer


def agent_session(status: dict) -> str | None:
    """`runtime:session` of the investigation's agent, from its ledger entry;
    for an agent the host runs, from its `start.json` (docs/specs/leave-herdr.md
    item 8)."""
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
        session = entry.get("agent_session") or {}
        runtime = session.get("agent") or entry.get("kind")
        if isinstance(session.get("value"), str) and session["value"] and runtime:
            return f"{runtime}:{session['value']}"
    return None


def valid_target(root: Path, name: str, target: str) -> None:
    import investigation_links
    import records
    if target == "main":
        return
    if target.startswith("lane "):
        lane = target.split()[1]
        if not any(each.get("lane") == lane and not each.get("closed_at") for each in records.lanes(root)):
            raise Refused(f"lane {lane} is not an open lane of this repository")
        return
    I.component(target)
    if target in RESERVED:
        raise Refused(f"`{target}` names the main session or a lane, not an investigation")
    if target == name:
        raise Refused("an investigation sends no message to itself")
    if investigation_links.live(root, target) is None:
        raise Refused(f"investigation {target!r} does not exist here or has ended")


def answer(root: Path, name: str, words: list[str], caller: str | None, accepts,
           unidentified: str | None = None) -> dict:
    """The Supervisor's answer to `inv NAME tool WORDS`: {text, refused}, and
    `adopt` for the owner's `/inv adopt`, which `investigate.py tool` then
    carries out. `caller` is the asking session's key, None with `unidentified`
    when it could not be told; `accepts(agent, caller)` says whether CALLER is
    the agent's session AGENT, in whatever process holds it or one its process
    moved to."""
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
            return answered(f"Refused: {why}. Only the investigation's agent is answered, for the owner's `/inv` line "
                            "in its tab.", True)
        tool, rest = (words[0], list(words[1:])) if words else (None, [])
        if not under(status) and tool not in UNRECORDED:
            return answered(f"Refused: investigation {name} was started before `/inv`, so `/inv` records nothing for "
                            f"it and takes only {' and '.join(f'`/inv {each}`' for each in UNRECORDED)}.", True)
        if tool is None:
            return answered(listing())
        if tool not in TOOLS:
            return answered(f"Refused: `{tool}` is no tool.\n\n{listing()}", True)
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
                value = target_of(rest) if tool == "send" else I.component(rest[0])
                if tool == "send":
                    valid_target(root, name, value)
                elif tool == "merge" and value == name:
                    raise Refused("an investigation is not merged into itself")
                elif tool == "split":
                    I.herdr_name(value)
            elif rest:
                raise Refused(f"`/inv {tool}` takes no words after it")
        except I.Refused as error:
            return answered(f"Refused: {error}.", True)
        if tool in UNRECORDED:
            # Neither changes anything here (docs/specs/review-rethink.md items 2 and 3).
            return answered(tool_text(name, tool, value, status), **({"adopt": True} if tool == "adopt" else {}))
        if tool == "narrow":
            status[RECORD]["narrow"] = True
        else:
            add(status, tool, value)
        I.write_json(directory / "status.json", status)
        return answered(tool_text(name, tool, value, status))


# ---------------------------------------------------------------- the gates


def owner_line(tool: str, value: str | None = None) -> str:
    return f"`/inv {tool}{' ' + value if value else ''}`"


def gate(name: str, status: dict, kind: str, value: str) -> None:
    """`spin-off`, `merge` and `send` (item 5); the caller uses the allowance up."""
    if under(status) and not holds(status, kind, value):
        tool = "split" if kind == "split" else kind
        raise Refused(f"`{kind}` of {value} is refused, as the owner has not typed {owner_line(tool, value)} in the "
                      f"tab of investigation {name}'s agent or its allowance is used up")
