#!/usr/bin/env python3
import contextlib
import fcntl
import json
import os
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ask
import ax
import cdp
import gemini_reader as reader
from outcomes import format_outcome

APP = "/Applications/Gemini.app"
LOCK_PATH = os.path.join(ask.LOCK_DIR, "gemini.lock")
LOCK_WAIT_S = 900
START_WAIT_S = 40
NEW_CHAT = "新しいチャット"
MODEL = "4 Neon"
LEVEL = "思考レベル"
POPOVER = "AXPopover"
POLL_S = 0.5
SETTLE_POLL_S = 1.0
ISSUE_WAIT_S = 60
CLICK_EVIDENCE_S = 20
UI_WAIT_S = 10
POPOVER_WAIT_S = 4
SELECTOR_PRESSES = 3
FETCH_EVERY_S = 3
GEMINI_FILE_WAIT_S = 20

TRUST_TEXT = ("the process macOS holds responsible for this agent, {path} (pid {pid}), does not hold "
              "the Accessibility permission, and this agent runs under {chain}, so Gemini.app was "
              "not touched")


def is_gemini_id(text):
    return isinstance(text, str) and reader.CONVERSATION_ID.fullmatch(text) is not None


class Refused(Exception):

    def __init__(self, rc, text, reason=None, **context):
        super().__init__(text)
        self.rc, self.reason, self.context = rc, reason, context


def trust_refusal():
    if ax.trusted():
        return None
    pid, path = ax.responsible_process()
    return TRUST_TEXT.format(path=path, pid=pid, chain=ax.process_chain())


def wait_for(read, seconds):
    end = time.monotonic() + seconds
    value = read()
    while not value and time.monotonic() < end:
        ask.pause(POLL_S)
        value = read()
    return value


@contextlib.contextmanager
def window_lock(clock):
    os.makedirs(ask.LOCK_DIR, exist_ok=True)
    handle = open(LOCK_PATH, "a+")
    end = min(time.monotonic() + LOCK_WAIT_S, clock.deadline)
    try:
        while True:
            try:
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() >= end:
                    raise Refused(6, "another operation holds the Gemini window", "busy") from None
                ask.pause(0.5)
        try:
            yield
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)
    finally:
        handle.close()


class Window:

    def __init__(self):
        self.app = None

    def connect(self):
        pid = ax.gemini_pid()
        if pid is None:
            subprocess.run(["open", "-g", "-a", APP], check=False, timeout=30)
            pid = wait_for(ax.gemini_pid, START_WAIT_S)
            if pid is None:
                raise Refused(8, "Gemini.app did not start", "gemini_window")
        self.app = ax.application(pid)
        if not wait_for(lambda: self.tree(), START_WAIT_S):
            raise Refused(3, "Gemini.app shows no chat window with a model selector, which a locked "
                             "screen, a sign-in screen or an app still starting would explain",
                          "gemini_signin")

    def tree(self, full=False):
        for element in ax.windows(self.app):
            tree = ax.tree(element, keep=True, skip=() if full else ("AXOutline",))
            if reader.find_id(tree, reader.SELECTOR_ID) is not None:
                return tree
        return None

    def state(self, full=False):
        tree = self.tree(full)
        if tree is None:
            raise Refused(1, "the Gemini window could not be read", "gemini_window")
        return tree, reader.state(tree)

    def press(self, node, action="AXPress"):
        return node["element"].press(action)


def in_new_chat(tree):
    return (bool(reader.find(tree, lambda n: n["role"] == "AXButton" and n["description"] == NEW_CHAT
                             and n["selected"]))
            and (tree["title"] or "").endswith(NEW_CHAT)
            and reader.transcript_rows(tree) is None)


def open_new_chat(win):
    tree, _ = win.state()
    if in_new_chat(tree):
        return tree
    button = reader.find(tree, lambda n: n["role"] == "AXButton" and n["description"] == NEW_CHAT)
    if button is None:
        raise Refused(8, "the Gemini window has no new-chat control", "gemini_chat")
    win.press(button)
    tree = wait_for(lambda: (lambda t: t if t is not None and in_new_chat(t) else None)(win.tree()),
                    UI_WAIT_S)
    if not tree:
        raise Refused(8, "the Gemini window did not show a new chat, which a temporary chat or a "
                         "running reply would explain", "gemini_chat")
    return tree


def open_conversation(win, conversation):
    tree, state = win.state(full=True)
    if state["conversation"] != conversation:
        node = reader.row_node(tree, conversation)
        if node is None:
            raise Refused(1, f"conversation {conversation} is not among the loaded sidebar rows of "
                             f"Gemini.app, and conversations that left it are not read", "gemini_row")
        win.press(node)

    def opened():
        current = win.tree(full=True)
        if current is None:
            return None
        if reader.selected_conversation(current) != conversation:
            return None
        return current if reader.transcript_rows(current) is not None else None
    tree = wait_for(opened, UI_WAIT_S * 3)
    if not tree:
        raise Refused(1, f"conversation {conversation} did not open in Gemini.app", "gemini_row")
    return tree


def _popovers(tree):
    return [n for n in reader.walk(tree) if n["role"] == POPOVER]


def close_popovers(win):
    for _ in range(4):
        tree = win.tree()
        pops = [] if tree is None else _popovers(tree)
        if not pops:
            return True
        win.press(pops[-1], "AXCancel")
        ask.pause(0.4)
    tree = win.tree()
    return tree is not None and not _popovers(tree)


def _selector_popover(win):
    tree = win.tree()
    selector = None if tree is None else reader.find_id(tree, reader.SELECTOR_ID)
    if selector is None:
        return None, None
    return tree, next((c for c in selector["children"] if c["role"] == POPOVER), None)


def open_selector(win):
    for _ in range(SELECTOR_PRESSES):
        tree, pop = _selector_popover(win)
        if tree is None:
            ask.pause(POLL_S)
            continue
        if pop is not None:
            return tree, pop
        win.press(reader.find_id(tree, reader.SELECTOR_ID))
        found = wait_for(lambda: (lambda r: r if r[1] is not None else None)(_selector_popover(win)),
                         POPOVER_WAIT_S)
        if found:
            return found
    raise Refused(8, "the model selector did not open", "gemini_model")


def _option_buttons(pop):
    group = next((c for c in pop["children"] if c["role"] == "AXGroup"), pop)
    return [c for c in group["children"] if c["role"] == "AXButton"]


def _level_popover(win):
    _, pop = _selector_popover(win)
    level = None if pop is None else next(
        (b for b in _option_buttons(pop) if (b["description"] or "") == LEVEL), None)
    return None if level is None else next((c for c in level["children"] if c["role"] == POPOVER), None)


def open_options(win):
    _, pop = open_selector(win)
    models = _option_buttons(pop)
    level = next((b for b in models if (b["description"] or "") == LEVEL), None)
    if level is None:
        raise Refused(8, f"the model selector offers no {LEVEL}", "gemini_model")
    inner = _level_popover(win)
    if inner is None:
        win.press(level)
        inner = wait_for(lambda: _level_popover(win), POPOVER_WAIT_S)
        if not inner:
            raise Refused(8, f"the {LEVEL} options did not open", "gemini_model")
        _, pop = _selector_popover(win)
        models = _option_buttons(pop)
    levels = _option_buttons(inner)
    if not levels:
        raise Refused(8, f"the {LEVEL} popover holds no option", "gemini_model")
    return models, levels


def after_choice(win):
    if not wait_for(lambda: _selector_popover(win)[1] is None, 3):
        close_popovers(win)
    ask.pause(0.5)


def neon(models):
    return next((b for b in models if MODEL in (b["description"] or "")), None)


def ensure_model(win, clock):
    try:
        models, levels = open_options(win)
        if neon(models) is None:
            raise Refused(8, f"the model selector offers no {MODEL}", "gemini_model")
        if not neon(models)["selected"]:
            win.press(neon(models))
            after_choice(win)
            models, levels = open_options(win)
        if not levels[-1]["selected"]:
            win.press(levels[-1])
            after_choice(win)
            models, levels = open_options(win)
        if not neon(models)["selected"]:
            raise Refused(8, f"{MODEL} could not be read back as selected", "gemini_model")
        if not levels[-1]["selected"]:
            raise Refused(8, f"the topmost {LEVEL} option could not be read back as selected",
                          "gemini_model")
        clock.level = levels[-1]["description"].split("、")[0]
    finally:
        close_popovers(win)
    return clock.level


def ensure_chat_mode(win, clock):
    tree, state = win.state()
    if state["mode"] is None and clock.reply:
        ask.update_attempt(clock, mode="conversation")
        return
    if state["mode"] not in (None, "ask"):
        win.press(reader.find_id(tree, reader.MODE_ASK))
        wait_for(lambda: win.state()[1]["mode"] == "ask", UI_WAIT_S)
    if win.state()[1]["mode"] != "ask":
        raise Refused(8, "Gemini's input mode could not be read back as Chat, which Task mode would "
                         "make act on the Mac", "gemini_mode")
    ask.update_attempt(clock, mode="ask")


def attached_names(tree):
    return reader.attachments(tree) or []


def current_conversation(win):
    tree = win.tree(full=True)
    return None if tree is None else reader.selected_conversation(tree)


def drop_attachments(win, back):
    tree, state = win.state(full=True)
    other = next((row for row in reader.conversation_rows(tree) if not row[2] and row[0] != back), None)
    if other is None:
        raise Refused(8, "the input holds files and no other conversation is loaded to leave to, "
                         "so they could not be dropped", "gemini_chat")
    win.press(reader.row_node(tree, other[0]))
    if not wait_for(lambda: current_conversation(win) == other[0], UI_WAIT_S):
        raise Refused(8, "the window did not leave the chat to drop the files", "gemini_chat")
    if back is None:
        open_new_chat(win)
    else:
        open_conversation(win, back)


def set_input(win, text):
    tree, _ = win.state()
    area = reader.input_area(tree)
    if area is None:
        raise Refused(8, "the Gemini window has no input", "gemini_window")
    area["element"].set_value(text)


def read_input(win):
    tree, state = win.state()
    return state["input"]


def type_prompt(win, clock, prompt):
    held = read_input(win)
    if held and getattr(clock, "saved_composer_path", None) is None:
        try:
            ask.save_composer(clock, held)
        except (OSError, ValueError) as exc:
            raise Refused(8, f"the input already held text that could not be saved, so it was left "
                             f"as it was: {exc}", "composer_save") from None
    if held:
        print(f"chatgpt-app: replaced {len(held)} characters of earlier input, saved at "
              f"{clock.saved_composer_path}", file=sys.stderr)
    clock.composer = "uncertain"
    set_input(win, prompt)
    back = wait_for(lambda: read_input(win) == prompt, UI_WAIT_S)
    if not back:
        with contextlib.suppress(Exception):
            set_input(win, "")
            if read_input(win) == "":
                clock.composer = "clean"
        raise Refused(8, "the input did not read back exactly as the prompt, so nothing was sent",
                      "composer_changed", composer=clock.composer)
    clock.left = "typed"


def clear_input(win, clock):
    with contextlib.suppress(Exception):
        set_input(win, "")
        if read_input(win) == "":
            clock.composer = "clean"


def press_send(win, clock, prompt, before):
    tree, state = win.state()
    send = reader.find_id(tree, reader.SEND_ID)
    if send is None or state["send_enabled"] is False:
        raise Refused(8, "the send button is not available with the prompt typed", "gemini_send",
                      composer="uncertain")
    if state["stopping"]:
        raise Refused(8, "a reply is being written in the window, so nothing was sent", "busy",
                      composer="uncertain")
    if state["input"] != prompt:
        raise Refused(8, "the input changed before the send, so nothing was sent", "composer_changed",
                      composer="uncertain")
    label = state["selector"] or ""
    if not label.startswith("Neon") or clock.level not in label.split("、")[0]:
        raise Refused(8, f"the model selector reads {label!r} where {MODEL} at level {clock.level} "
                         f"was chosen, so nothing was sent", "gemini_model", composer="uncertain")
    if state["mode"] not in ((None, "ask") if clock.reply else ("ask",)):
        raise Refused(8, "Gemini's input mode is no longer Chat, so nothing was sent", "gemini_mode",
                      composer="uncertain")
    ask.update_attempt(clock, click="maybe", outcome="click_unknown", composer="uncertain")
    clock.click, clock.composer = "maybe", "uncertain"
    clock.left = "maybe"
    pressed = send["element"].press()
    clock.click_called = True

    def took():
        current = win.tree()
        if current is None:
            return False
        turns = turns_of(current) or []
        return (reader.has_stop(current) or len(turns) > before
                or ((reader.input_area(current) or {"value": prompt})["value"] or "") == "")
    if wait_for(took, CLICK_EVIDENCE_S):
        clock.click = "yes"
        clock.composer = "clean"
        ask.update_attempt(clock, click="yes", composer="clean")
        clock.left = "sent"
        return pressed
    clock.left = "maybe"
    raise Refused(5, f"the send button was pressed (Accessibility result {pressed}) and the window "
                     f"showed no sign that the prompt was taken", "uncertain", click="maybe")


def turns_of(tree):
    if tree is None or reader.transcript_rows(tree) is None:
        return None
    try:
        return reader.read_turns(tree)
    except reader.Unreadable:
        return None


def exact_user_turn(turns, index, prompt):
    return len(turns) > index and turns[index]["user"] == prompt


def publish_id(clock, conversation):
    if clock.printed_id == conversation:
        return
    clock.composer = "clean"
    clock.conversation_id = conversation
    try:
        ask.update_attempt(clock, issued_id=conversation, outcome="issued", composer="clean")
    finally:
        clock.printed_id = conversation
        clock.left = "issued"
        print(conversation, flush=True)


def record_issue(clock, conversation, prompt):
    with ask.issued_lock():
        if conversation in ask.issued_ids():
            raise Refused(9, f"conversation {conversation} was issued before, so this send landed in "
                             f"an existing conversation", "contradicted")
        clock.left = "recording"
        with open(ask.ISSUED_PATH, "a", encoding="utf-8") as handle:
            handle.write(json.dumps({
                "conversation_id": conversation, "app": "gemini",
                "issued_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
                "prompt_sha256": ask.prompt_digest(prompt),
                "port": None, "target_id": None}) + "\n")
            handle.flush()
            os.fsync(handle.fileno())
        ask.sync_directory(os.path.dirname(ask.ISSUED_PATH))
    clock.left = "checked"


def await_new_conversation(win, clock, prompt, known):
    seen = {}

    def landed():
        tree = win.tree(full=True)
        if tree is None:
            return None
        conversation = reader.selected_conversation(tree)
        if conversation is None or conversation in known:
            return None
        seen["turns"] = turns_of(tree)
        return conversation if seen["turns"] else None
    conversation = wait_for(landed, ISSUE_WAIT_S)
    if not conversation:
        raise Refused(5, "the send left no new sidebar row with a user turn, so the conversation has "
                         "no id, which Gemini History turned off or a temporary chat would explain",
                      "uncertain", click=clock.click)
    clock.conversation_id = conversation
    turns = seen["turns"]
    if len(turns) != 1 or not exact_user_turn(turns, 0, prompt):
        raise Refused(9, f"the user turn of conversation {conversation} is not exactly the prompt this "
                         f"send typed", "contradicted", known_conversation_id=conversation)
    record_issue(clock, conversation, prompt)
    publish_id(clock, conversation)
    return conversation


def await_reply_turn(win, clock, conversation, prompt, before):
    seen = {}

    def landed():
        tree = win.tree(full=True)
        if tree is None or reader.selected_conversation(tree) != conversation:
            return None
        seen["turns"] = turns_of(tree)
        return seen["turns"] is not None and len(seen["turns"]) > len(before)
    if not wait_for(landed, ISSUE_WAIT_S):
        raise Refused(5, f"the reply left no new user turn in conversation {conversation}",
                      "uncertain", click=clock.click)
    turns = seen["turns"]
    unchanged = all(turns[i] == before[i] or (before[i]["assistant"] is not None
                                              and turns[i]["user"] == before[i]["user"]
                                              and turns[i]["assistant"] == before[i]["assistant"])
                    for i in range(len(before)))
    if len(turns) != len(before) + 1 or not exact_user_turn(turns, len(before), prompt) or not unchanged:
        raise Refused(9, f"the turns of conversation {conversation} are not the earlier ones plus "
                         f"exactly the prompt this reply typed", "contradicted")
    publish_id(clock, conversation)
    return turns


def await_settled(win, conversation, want_turns=None):
    last = None
    stable = 0
    while True:
        tree = win.tree(full=True)
        why = "the window cannot be read"
        if tree is not None and reader.selected_conversation(tree) == conversation \
                and turns_of(tree) is not None:
            turns, why = reader.settled(tree)
            if why is None and (want_turns is None or len(turns) == want_turns):
                stable = stable + 1 if turns == last else 1
                last = turns
                if stable >= 2:
                    return turns
            else:
                stable, last = 0, None
        ask.pause(SETTLE_POLL_S)


def attach_files(win, files):
    for path in files:
        subprocess.run(["open", "-g", "-a", APP, path], check=True, timeout=30)
    wanted = sorted(os.path.basename(path) for path in files)
    if not wait_for(lambda: sorted(attached_names(win.state()[0])) == wanted, GEMINI_FILE_WAIT_S):
        raise Refused(8, f"the input shows the files {attached_names(win.state()[0])} where "
                         f"{wanted} were attached, so nothing was sent", "file")


def record_start(clock, prompt, conversation=None):
    ask.begin_attempt(clock, prompt, conversation)
    ask.update_attempt(clock, app="gemini")


def settle_input(win, clock, back):
    if clock.click != "no":
        return
    with contextlib.suppress(Exception):
        if clock.composer != "clean" and read_input(win) != "":
            clear_input(win, clock)
        if attached_names(win.state()[0]):
            drop_attachments(win, back)


def run_send(clock, prompt, files, reply_id):
    clock.reply = bool(reply_id)
    clock.level = None
    refusal = trust_refusal()
    if refusal:
        raise Refused(8, refusal, "gemini_trust")
    clock.enter("claim")
    record_start(clock, prompt, reply_id)
    with window_lock(clock):
        win = Window()
        win.connect()
        if reply_id:
            tree = open_conversation(win, reply_id)
            before = reader.read_turns(tree)
            proof = ask.issued_record(reply_id)
            if before and ask.prompt_digest(before[0]["user"]) != proof.get("prompt_sha256"):
                raise Refused(9, f"the first user turn of conversation {reply_id} is not the prompt "
                                 f"that was issued for it", "contradicted")
            if reader.has_stop(tree) or not before or before[-1]["assistant"] is None:
                raise Refused(6, f"conversation {reply_id} has a reply that is not settled", "busy")
            known = set()
        else:
            _, state = win.state(full=True)
            known = set(state["rows"])
            open_new_chat(win)
            before = []
        try:
            clock.enter("setup")
            ensure_chat_mode(win, clock)
            ensure_model(win, clock)
            held = attached_names(win.state()[0])
            if held:
                print(f"chatgpt-app: dropping {len(held)} files already pending on the input",
                      file=sys.stderr)
                text = read_input(win)
                if text:
                    ask.save_composer(clock, text)
                drop_attachments(win, reply_id)
            if files:
                attach_files(win, files)
            clock.enter("input")
            type_prompt(win, clock, prompt)
            clock.enter("send")
            press_send(win, clock, prompt, len(before))
        except Refused:
            settle_input(win, clock, reply_id)
            raise
        clock.enter("issue")
        if reply_id:
            await_reply_turn(win, clock, reply_id, prompt, before)
            conversation, want = reply_id, len(before) + 1
        else:
            conversation = await_new_conversation(win, clock, prompt, known)
            want = 1
        clock.enter("settle")
        await_settled(win, conversation, want)
        clock.left = "settled"
        return 0


def send_main(clock, args, files, prompt_file, reply_id):
    prompt, why = ask.read_prompt_file(prompt_file) if prompt_file is not None else (None, "no prompt")
    if why:
        raise Refused(2, why, "prompt_source")
    prompt = ask.trim_prompt(prompt)
    if not prompt:
        raise Refused(2, "prompt is empty after trimming; nothing was sent", "prompt_source")
    refusal = ask.prompt_form.form_refusal(prompt)
    if refusal:
        raise Refused(2, f"{refusal}; nothing was sent", "prompt_form")
    refusal = next(filter(None, map(ask.file_refusal, files)), None)
    if refusal:
        raise Refused(2, f"{refusal}; nothing was sent", "file")
    return run_send(clock, prompt, files, reply_id)


def turn_record(turn):
    return {"user": turn["user"], "assistant": turn["assistant"] or "", "user_id": None,
            "assistant_id": None, "turn_exchange_id": None, "update_time": None,
            "user_files": [], "assistant_files": []}


def read_settled(win, conversation, wait):
    proof = ask.issued_record(conversation)
    open_conversation(win, conversation)
    end = time.monotonic() + wait
    why = "the window cannot be read"
    turns = None
    while True:
        tree = win.tree(full=True)
        if tree is not None and reader.selected_conversation(tree) == conversation \
                and reader.transcript_rows(tree) is not None:
            try:
                turns, why = reader.settled(tree)
            except reader.Unreadable as exc:
                turns, why = None, str(exc)
            if why is None:
                break
        if time.monotonic() >= end:
            raise Refused(11, f"conversation {conversation} was not returned: {why}", "unsettled",
                          issued_id=conversation)
        ask.pause(FETCH_EVERY_S)
    if turns and ask.prompt_digest(turns[0]["user"]) != proof.get("prompt_sha256"):
        raise Refused(9, f"the first user turn of conversation {conversation} is not the prompt that "
                         f"was issued for it", "contradicted", issued_id=conversation)
    return turns


def read_main(conversation, wait=300):
    refusal = trust_refusal()
    if refusal:
        raise Refused(1, refusal, "gemini_trust")
    with window_lock(ask.SendClock(wait)):
        win = Window()
        win.connect()
        return read_settled(win, conversation, wait)


def show_main(conversation):
    refusal = trust_refusal()
    if refusal:
        raise Refused(1, refusal, "gemini_trust")
    with window_lock(ask.SendClock(120)):
        win = Window()
        win.connect()
        open_conversation(win, conversation)
        subprocess.run(["open", "-a", APP], check=False, timeout=30)
    return {"shown": "conversation", "conversation_id": conversation, "app": "gemini"}


def shown(value):
    return "not read" if value is None else value


def look():
    lines = []
    refusal = trust_refusal()
    if refusal:
        return [refusal]
    pid = ax.gemini_pid()
    if pid is None:
        return ["Gemini.app is not running"]
    win = Window()
    win.app = ax.application(pid)
    tree = win.tree(full=True)
    if tree is None:
        return ["the Gemini window could not be read"]
    state = reader.state(tree)
    area = reader.input_area(tree)
    lines.append(f"window: {state['title']}")
    lines.append(f"conversation: {shown(state['conversation'])}")
    lines.append(f"input mode: {shown(state['mode'])}")
    lines.append(f"model selector: {shown(state['selector'])}")
    count = None if area is None else len(area["value"] or "")
    lines.append(f"input: {'not there' if count is None else f'{count} characters'}")
    lines.append(f"files: {len(attached_names(tree))}")
    lines.append(f"send button: {'enabled' if state['send_enabled'] else 'not there' if not state['send_button'] else 'disabled'}")
    lines.append(f"reply stop control: {'shown' if state['stopping'] else 'not shown'}")
    if reader.transcript_rows(tree) is not None:
        with contextlib.suppress(reader.Unreadable):
            lines.append(f"turns: {len(reader.read_turns(tree))}")
    return lines


def report(exc):
    ask.report_error(str(exc), file=sys.stderr)
    context = dict(exc.context)
    ask.set_outcome(reason=exc.reason, **context)
    return exc.rc


def finish(rc, clock):
    try:
        with ask.send_output(clock):
            outcome = getattr(ask.main, "outcome", {})
            failed = (ask.EXIT_MEANING.get(rc, f"command exited {rc}")
                      if rc and not outcome.get("error_reported") else None)
            step = format_outcome(rc, **ask.outcome_context(rc)) if rc else None
            if failed:
                print(f"ERROR: {failed}" + (f", so {step}" if step else ""), file=sys.stderr)
            elif step:
                print(f"NEXT: {step}", file=sys.stderr)
    except cdp.SendDeadline:
        return ask.TIMED_OUT_EXIT.get(clock.left, 5) if clock else 5
    return rc


def parse(args):
    options = {"timeout": ask.DEFAULT_TIMEOUT, "prompt_file": None, "files": [], "rest": []}
    args = list(args)
    while args:
        flag = args.pop(0)
        if not flag.startswith("--"):
            options["rest"].append(flag)
        elif flag == "--timeout":
            options["timeout"] = int(args.pop(0))
        elif flag == "--prompt-file":
            if options["prompt_file"] is not None or not args:
                raise Refused(2, "--prompt-file takes one PATH ('-' for stdin), given once",
                              "prompt_source")
            options["prompt_file"] = args.pop(0)
        elif flag == "--file":
            if not args:
                raise Refused(2, "--file takes PATH", "file")
            options["files"].append(args.pop(0))
        elif flag == "--all":
            continue
        else:
            raise Refused(2, f"{flag} does not apply to a Gemini operation, so give only --timeout, "
                             f"--file and --prompt-file", "gemini_option")
    return options


def main(argv=None):
    started = time.monotonic()
    ask.main.outcome = {}
    ask.main.clock = None
    ask.main.fetch_reads = None
    args = list(sys.argv[1:] if argv is None else argv)
    try:
        options = parse(args)
    except Refused as exc:
        return report(exc)
    rest = options["rest"]
    command = rest[0] if rest else "send"
    reply_id = rest[1] if command == "reply" and len(rest) == 2 else None
    if command == "reply" and not reply_id:
        return report(Refused(2, "usage: gemini.py reply ID --prompt-file PATH|-", "reply_word"))
    if command in ("fetch", "read", "show"):
        ask.set_outcome(phase="fetch" if command != "show" else "show")
        if len(rest) < 2 or not is_gemini_id(rest[-1]) or command != "read" and len(rest) != 2:
            return report(Refused(2, f"usage: gemini.py {command} ID", "reply_word"))
        conversation = rest[-1]
        ask.set_outcome(issued_id=conversation)
        if conversation not in ask.issued_ids():
            return report(Refused(10, f"conversation {conversation} was not issued by this script; "
                                      f"fetch, read and show take only an id a send printed on "
                                      f"stdout", "reply_word"))
        try:
            with ask.SendClock(min(options["timeout"], 300), started).bounded():
                if command == "show":
                    print(json.dumps(show_main(conversation), ensure_ascii=False))
                    return 0
                turns = read_main(conversation, min(options["timeout"], 300))
                records = [turn_record(t) for t in turns]
                if command == "fetch":
                    print(json.dumps({"conversation_id": conversation, "app": "gemini",
                                      "turns": records, "settled": True}, ensure_ascii=False))
                else:
                    print(ask.transcript(records))
                return 0
        except Refused as exc:
            return finish(report(exc), None)
        except (cdp.SendDeadline, TimeoutError):
            ask.set_outcome(reason="unsettled")
            return finish(11, None)
        except reader.Unreadable as exc:
            return finish(report(Refused(1, f"the conversation could not be read: {exc}",
                                         "gemini_unreadable")), None)
    if rest and command not in ("send", "reply"):
        return report(Refused(2, f"gemini.py has no command {command}", "reply_word"))
    clock = ask.SendClock(options["timeout"], started)
    inherited = os.environ.get("CHATGPT_APP_INVOCATION_DEADLINE")
    if inherited is not None:
        clock.deadline = min(clock.deadline, float(inherited))
    clock.files = [os.path.abspath(p) for p in options["files"]]
    clock.stage = "input"
    clock.click, clock.composer = "no", "clean"
    ask.main.clock = clock
    end = clock.deadline
    clock.deadline -= min(ask.FINISH_S, options["timeout"] / 10)
    rc = 5
    try:
        with ask.send_output(clock):
            try:
                with clock.bounded():
                    if reply_id and reply_id not in ask.issued_ids():
                        raise Refused(10, f"conversation {reply_id} was not issued by this script",
                                      "reply_word")
                    rc = send_main(clock, rest, clock.files, options["prompt_file"], reply_id)
            except Refused as exc:
                rc = report(exc)
                for key in ("composer", "click"):
                    if key in exc.context:
                        setattr(clock, key, exc.context[key])
            except (cdp.SendDeadline, TimeoutError):
                if clock.printed_id and clock.left == "issued":
                    rc = 11 if clock.reported_timeout else ask.timed_out(clock, "issued")
                elif time.monotonic() < clock.deadline:
                    raise
                else:
                    rc = ask.timed_out(clock, clock.left)
            except reader.Unreadable as exc:
                rc = report(Refused(1, f"the window could not be read: {exc}", "gemini_unreadable"))
                if clock.printed_id:
                    rc = 11
            finally:
                clock.done()
        clock.rc = rc
        return finish(rc, clock)
    finally:
        ask.finalize_attempt(clock, end)


if __name__ == "__main__":
    sys.exit(main())
