"""The owner's tools for an investigate agent (docs/specs/inv-toolkit.md).

The owner types `/inv TOOL` (`$inv TOOL` in Codex) in the agent's tab; the
skill `inv` has the agent run `scripts/inv NAME tool WORDS`, which asks the
Supervisor on its socket. The Supervisor tells the asking session by its
ancestry, answers only the agent's session (`answer`), records under the
investigation's lock what the tool allows, and prints the tool's text. That
WORDS are what the owner typed is stated by the skill and the role, and not
checked: nothing here reads a conversation record or a prompt's text.

`status.json` records, under RECORD, whether reviews are automatic, the
allowances not yet used (`discussed`; `split` with its NEW; `merge` with its
OTHER; `send` with its TARGET) and whether `narrow` was typed. An
investigation started before this work records nothing of it; no gate
applies to it and the tool records nothing in it (item 4).
"""
from __future__ import annotations

import json
from pathlib import Path

import investigate as I

RECORD = "inv"
TOOLS = ("auto", "manual", "discussed", "split", "merge", "send", "narrow")
# Taken until the investigation ends; the others only in discussing and discussed.
UNTIL_ENDED = ("send", "split")
WHAT = {
    "auto": "reviews are automatic: the agent runs `discussed` by itself once nothing is left to raise",
    "manual": "reviews are no longer automatic: a review starts only on the owner's word, or on a `discussed` "
              "allowance the landing of a linked Spec gave, which the agent uses once by itself",
    "discussed": "one review of the Spec, or its adoption, is allowed",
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
    """The record of an investigation started under this work: reviews not
    automatic, no allowance, `narrow` not typed."""
    return {"auto": False, "allowances": [], "narrow": False}


def under(status: dict) -> bool:
    """Whether the investigation was started under this work."""
    return isinstance(status.get(RECORD), dict)


def automatic(status: dict) -> bool:
    return under(status) and bool(status[RECORD].get("auto"))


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


def auto_text(name: str) -> str:
    return (f"Reviews are automatic now. Run `{do(name)} discussed` by yourself when, rereading the whole Spec, you "
            "find nothing left to raise and no question to the owner is open, also after you have dealt with each "
            "review's findings. This holds until the Spec is adopted or the owner types `/inv manual`.")


MANUAL_NOW = ("Reviews are not automatic now: a review, or the adoption, starts only on the owner's `/inv discussed` "
              "or `/inv auto` in this tab; do not run `discussed` by yourself, except once on a `discussed` allowance "
              "the landing of a linked Spec gave, as the message of the landing says.")


def standing(name: str, status: dict) -> str:
    """Whether reviews are automatic now, with the `auto` text when they are;
    an investigation started before this work goes on as before (item 4)."""
    if not under(status):
        return (f"Investigation {name} was started before `/inv` and records nothing of it: you run `{do(name)} "
                "discussed` as before.")
    return auto_text(name) if automatic(status) else MANUAL_NOW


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


def tool_text(name: str, tool: str, value: str | None) -> str:
    command = do(name)
    if tool == "auto":
        return auto_text(name)
    if tool == "manual":
        return "The owner's `/inv manual` ends automatic reviews."
    if tool == "discussed":
        return (f"The owner's `/inv discussed` allows one review of the Spec, or its adoption. Run `{command} "
                "discussed` now.")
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


def answered(name: str, status: dict, text: str, refused: bool = False) -> dict:
    """Every answer, a refusal included, says whether reviews are automatic now
    and, when they are, gives the `auto` text again (item 2)."""
    if not refused and text == auto_text(name):
        return {"text": text, "refused": False, "automatic": True}
    return {"text": text.rstrip("\n") + "\n\n" + standing(name, status), "refused": refused,
            "automatic": automatic(status)}


# ---------------------------------------------------------------- the Supervisor's answer


def agent_session(status: dict) -> str | None:
    """`runtime:session` of the investigation's agent, from its ledger entry."""
    herdr = status.get("herdr") or {}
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
    """The Supervisor's answer to `inv NAME tool WORDS`: {text, refused}.
    `caller` is the asking session's key, None with `unidentified` when it could
    not be told; `accepts(agent, caller)` says whether CALLER is the agent's
    session AGENT, in whatever process holds it or one its process moved to."""
    import investigation_states as states
    name = I.component(name)
    directory = I.run_path(root, name)
    if not (directory / "status.json").is_file():
        return {"text": f"no investigation {name!r} is open here", "refused": True}
    with I.accepting_bare(directory):
        status = I.read_json(directory / "status.json")
        agent = agent_session(status)
        if caller is None or agent is None or not accepts(agent, caller):
            why = ("the asking session cannot be told" + (f" ({unidentified})" if unidentified else "")
                   if caller is None else f"the agent's session of investigation {name} is not recorded yet"
                   if agent is None else f"{caller} is not the agent's session of investigation {name}")
            return answered(name, status, f"Refused: {why}. Only the investigation's agent is answered, for the "
                                          "owner's `/inv` line in its tab.", True)
        if not under(status):
            return answered(name, status, f"Refused: investigation {name} was started before `/inv`, so `/inv` "
                                          "records nothing for it.", True)
        tool, rest = (words[0], list(words[1:])) if words else (None, [])
        if tool is None:
            return answered(name, status, listing())
        if tool not in TOOLS:
            return answered(name, status, f"Refused: `{tool}` is no tool.\n\n{listing()}", True)
        now = states.current(root, name, status)
        allowed = ("escalation", "checking", "adopting", "adopted") if tool in UNTIL_ENDED else ("escalation",
                                                                                                 "checking")
        if now not in allowed:
            when = "until the investigation ends" if tool in UNTIL_ENDED else "only in discussing and discussed"
            return answered(name, status, f"Refused: `/inv {tool}` is taken {when}, and investigation {name} is "
                                          f"{states.SHOWN.get(now, now)}.", True)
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
            return answered(name, status, f"Refused: {error}.", True)
        record = status[RECORD]
        if tool == "auto":
            record["auto"] = True
        elif tool == "manual":
            record["auto"] = False
        elif tool == "narrow":
            record["narrow"] = True
        else:
            add(status, tool, value)
        I.write_json(directory / "status.json", status)
        return answered(name, status, tool_text(name, tool, value))


# ---------------------------------------------------------------- the gates


def owner_line(tool: str, value: str | None = None) -> str:
    return f"`/inv {tool}{' ' + value if value else ''}`"


def discussed_refusal(name: str) -> str:
    return (f"`discussed` is refused in discussing: reviews of investigation {name} are not automatic and the owner "
            "has allowed no review. Tell the owner what stands; the owner types `/inv discussed` (one review, or the "
            "adoption) or `/inv auto` in this tab.")


def gate_discussed(name: str, status: dict) -> None:
    """`state discussed` and `bare` by hand, in discussing (item 5)."""
    if under(status) and not automatic(status) and not holds(status, "discussed"):
        raise Refused(discussed_refusal(name))


def use_discussed(status: dict) -> None:
    """A review or the adoption starts: a `discussed` allowance is used up,
    unless reviews are automatic."""
    if under(status) and not automatic(status):
        take(status, "discussed")


def gate(name: str, status: dict, kind: str, value: str) -> None:
    """`spin-off`, `merge` and `send` (item 5); the caller uses the allowance up."""
    if under(status) and not holds(status, kind, value):
        tool = "split" if kind == "split" else kind
        raise Refused(f"`{kind}` of {value} is refused, as the owner has not typed {owner_line(tool, value)} in the "
                      f"tab of investigation {name}'s agent or its allowance is used up")


def next_step(name: str, status: dict | None, first: str) -> str:
    """What a text that tells the agent to run `discussed` says (item 6): as
    today while reviews are automatic, or while the investigation holds a
    `discussed` allowance (or for an investigation started before this work);
    otherwise what is to be dealt with first and that the owner's
    `/inv discussed` then starts the review or the adoption. FIRST is the
    condition, as `once ...`."""
    if status is None or not under(status) or automatic(status) or holds(status, "discussed"):
        return f"Run `{do(name)} discussed` {first}."
    return (f"{first[0].upper()}{first[1:]}, tell the owner; the owner's `/inv discussed` in this tab starts the review "
            "or the adoption.")
