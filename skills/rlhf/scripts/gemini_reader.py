import re

INPUT_LABEL = "Gemini に相談"
STOP_LABEL = "回答を停止"
COPY_ID = "copy-button"
COPY_LABEL = "回答をコピー"
SEND_ID = "send_button"
SELECTOR_ID = "tab_stop_model_selector"
MODE_ASK = "chat-input-mode-ask"
MODE_ASSIGN = "chat-input-mode-assign"
ROW_PREFIX = "sidebar.conversation."
CONVERSATION_ID = re.compile(r"c_[0-9a-f]{16}")
SCRUBBER = "chat.turnNavigationScrubber"
SCRUBBER_TURNS = re.compile(r"(\d+) ターン")
REPLY_ROLES = ("AXStaticText", "AXGroup")


class Unreadable(Exception):
    pass


def walk(node):
    yield node
    for child in node["children"]:
        yield from walk(child)


def find(node, predicate):
    return next((n for n in walk(node) if predicate(n)), None)


def find_id(node, identifier):
    return find(node, lambda n: n["identifier"] == identifier)


def conversation_rows(tree):
    return [(n["identifier"][len(ROW_PREFIX):], n["description"], bool(n["selected"]))
            for n in walk(tree)
            if n["role"] == "AXButton" and (n["identifier"] or "").startswith(ROW_PREFIX)
            and CONVERSATION_ID.fullmatch(n["identifier"][len(ROW_PREFIX):])]


def selected_conversation(tree):
    chosen = [row[0] for row in conversation_rows(tree) if row[2]]
    return chosen[0] if len(chosen) == 1 else None


def row_node(tree, conversation):
    return find_id(tree, ROW_PREFIX + conversation)


def input_area(tree):
    return find(tree, lambda n: n["role"] == "AXTextArea" and n["description"] == INPUT_LABEL)


def attachments(tree):
    area = input_area(tree)
    if area is None:
        return None
    own = find(tree, lambda n: any(c is area for c in n["children"]))
    holder = None if own is None else find(tree, lambda n: any(c is own for c in n["children"]))
    if holder is None:
        return None
    names = []
    for child in holder["children"]:
        if child["role"] == "AXScrollArea" and child is not own:
            names += [n["value"] for n in walk(child)
                      if n["role"] == "AXStaticText" and n["value"]]
    return names


def has_stop(tree):
    return find(tree, lambda n: n["role"] == "AXButton" and n["description"] == STOP_LABEL) is not None


def mode(tree):
    ask, assign = find_id(tree, MODE_ASK), find_id(tree, MODE_ASSIGN)
    if ask is None or assign is None:
        return None
    if ask["selected"] and not assign["selected"]:
        return "ask"
    if assign["selected"] and not ask["selected"]:
        return "assign"
    return "unknown"


def scrubber_turns(tree):
    node = find_id(tree, SCRUBBER)
    found = SCRUBBER_TURNS.search(node["description"] or "") if node else None
    return int(found.group(1)) if found else None


def transcript_rows(tree):
    holder = find(tree, lambda n: any(c["role"] == "AXColumn" and c["identifier"] == "content"
                                      for c in n["children"]))
    if holder is None:
        return None
    return [c for c in holder["children"] if c["role"] == "AXRow"]


def _is_reply_copy(node):
    return node["identifier"] == COPY_ID and node["description"] == COPY_LABEL


def _has_copy(node):
    return find(node, _is_reply_copy) is not None


def _action_bar(node):
    best = None
    for n in walk(node):
        if n["role"] == "AXGroup" and any(_is_reply_copy(c) for c in n["children"]):
            best = n
    return best


def _parent_of(root, target):
    return next((n for n in walk(root) if any(c is target for c in n["children"])), None)


def reply_text(row):
    bar = _action_bar(row)
    parent = None if bar is None else _parent_of(row, bar)
    if parent is None:
        raise Unreadable("a reply row has no action bar")
    candidates = [c for c in parent["children"]
                  if c is not bar and c["role"] in REPLY_ROLES and c["description"] is not None
                  and not _has_copy(c)]
    if len(candidates) != 1:
        raise Unreadable(f"a reply row holds {len(candidates)} candidate reply elements, "
                         f"where the measured form holds one")
    return candidates[0]["description"]


def read_turns(tree):
    rows = transcript_rows(tree)
    if rows is None:
        raise Unreadable("the window has no transcript list")
    turns = []
    for row in rows:
        heading = find(row, lambda n: n["role"] == "AXHeading")
        if heading is not None:
            if heading["description"] is None:
                raise Unreadable("a user turn's heading has no text")
            turns.append({"user": heading["description"], "assistant": None})
        elif _has_copy(row):
            if not turns:
                raise Unreadable("a reply comes before any user turn")
            if turns[-1]["assistant"] is not None:
                raise Unreadable("two replies follow one user turn")
            turns[-1]["assistant"] = reply_text(row)
    count = scrubber_turns(tree)
    if count is not None and count != len(turns):
        raise Unreadable(f"the turn scrubber says {count} turns and {len(turns)} were read, "
                         f"so the transcript list is not whole")
    return turns


def state(tree):
    area = input_area(tree)
    selector = find_id(tree, SELECTOR_ID)
    send = find_id(tree, SEND_ID)
    return {"title": tree["title"],
            "input": None if area is None else (area["value"] or ""),
            "send_button": send is not None,
            "send_enabled": None if send is None else bool(send["enabled"]),
            "stopping": has_stop(tree),
            "attachments": attachments(tree),
            "mode": mode(tree),
            "selector": None if selector is None else selector["description"],
            "conversation": selected_conversation(tree),
            "rows": [row[0] for row in conversation_rows(tree)]}


def settled(tree):
    turns = read_turns(tree)
    if has_stop(tree):
        return turns, "the stop control is shown, so the reply is still being written"
    if not turns:
        return turns, "the conversation shows no turn"
    if turns[-1]["assistant"] is None:
        return turns, "the last turn has no reply yet"
    return turns, None

