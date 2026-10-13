"""Every send is a new conversation, proved by ask.py itself (d-ah-20261010-155932).

These run the real ask.py -- main(), claim(), run_prompt(), the checks and the
issued record -- against a stand-in app: a small model of the window, which
answers the same JavaScript ask.py sends over CDP, and of the server behind the
app's request service, which answers the conversation graph and stream status
reads the way the app's own Request.safeGet does (d-ah-20261011-022923).
Nothing here replaces a check function, so a refusal that passes here is the
check refusing.
"""
import io
import json
import os
import re
import shutil
import subprocess
import sys
from types import SimpleNamespace

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import ask  # noqa: E402
import cdp  # noqa: E402

REAL_POPEN = subprocess.Popen
WORKER = 9336
FINISHED = "finished_successfully"
REAL_QUIT_IF_FREE = ask.quit_if_free
UNSET = object()
# 26.1007.30912 keys a conversation the server has not saved yet by a local
# id the app made itself (`local-chatgpt:<uuid>`), on its sidebar row too.
LOCAL = "local-chatgpt:"
INVENTED = "0f1e2d3c-4b5a-4968-8776-655443322110"
# What JavaScript's String.prototype.trim removes: the app builds the user
# message from `prompt.trim()` (26.1007.30912 bundle, `zsi`), and a send of a
# prompt with leading or trailing whitespace was stored without it
# (2026-10-13), so the stand-in server stores what the app would.
JS_TRIM = (" \t\n\v\f\r\u00a0\u1680\u2000\u2001\u2002\u2003\u2004\u2005"
           "\u2006\u2007\u2008\u2009\u200a\u2028\u2029\u202f\u205f\u3000\ufeff")


class PageSteps:
    """One node process running page_steps.js: each send step's JavaScript,
    exactly as ask.py generated it but for the snapshot reader, which reads
    the stand-in's snapshot, runs against a model of the page's DOM. So what
    a step proves, when, and what it does to the composer is the step's own
    code, not the stand-in's reading of it (finding 7:5)."""

    SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                          "page_steps.js")

    def __init__(self):
        self.proc = None

    def run(self, js, pre, posts=None, pause_on=()):
        if self.proc is None:
            node = shutil.which("node")
            assert node, "node runs the send steps' JavaScript; it is not on PATH"
            # Started with the real Popen: the app fixture forbids subprocesses.
            self.proc = REAL_POPEN([node, self.SCRIPT], stdin=subprocess.PIPE,
                                   stdout=subprocess.PIPE, text=True)
        source = js.replace(ask._js_snapshot(), "__snap")
        assert "__snap" in source, "the step reads no snapshot"
        self.proc.stdin.write(json.dumps({"js": source, "pre": pre,
                                          "posts": posts or {},
                                          "pause_on": list(pause_on)}) + "\n")
        self.proc.stdin.flush()
        done = json.loads(self.proc.stdout.readline())
        assert "error" not in done, done.get("error")
        return done


STEPS = PageSteps()


def _message(mid, role, text, end_turn=None, channel=None, status=FINISHED,
             recipient="all", at=1000.0):
    return {"id": mid, "author": {"role": role}, "create_time": at,
            "update_time": at, "content": {"content_type": "text",
                                           "parts": [text]},
            "status": status, "end_turn": end_turn, "weight": 1.0,
            "metadata": {"turn_exchange_id": mid.split("-")[0]},
            "recipient": recipient, "channel": channel}


class Account:
    """The server side: conversations by id, and the id the next send gets.

    A conversation is a list of turns ({key, user, assistant}); its graph is
    built from them as the full route returns it: a null root, then per turn
    the user message, a commentary message, a tool call and the final answer,
    each the parent of the next. A turn may carry `status` (its answer's),
    and `branch`, a prompt the owner edited away: a sibling of that turn's
    prompt, with its own answer, which current_node does not lead through.

    on_request(account, route, conv, n) runs before the n-th request (from 1)
    for conv is answered, so a test can change the conversation between the
    reads of one fetch; edit(graph) reshapes every graph returned.
    """

    def __init__(self, ids=None):
        self.conversations = {}
        self.updated = {}
        self.streams = {}
        self.ids = list(ids or [])
        self.made = 0
        self.on_request = None
        self.edit = None
        self.requests = []
        self.read_failures = {}      # request number -> request-service envelope

    def next_id(self):
        self.made += 1
        return self.ids.pop(0) if self.ids else f"c-{self.made:04d}"

    def touch(self, conv):
        self.updated[conv] = self.updated.get(conv, 1000.0) + 1.5

    def graph(self, conv):
        mapping = {"root": {"id": "root", "message": None, "parent": None,
                            "children": []}}

        def add(mid, parent, msg):
            mapping[mid] = {"id": mid, "message": msg, "parent": parent,
                            "children": []}
            mapping[parent]["children"].append(mid)

        parent = "root"
        for turn in self.conversations[conv]:
            k = turn["key"]
            add(f"{k}-u", parent, _message(f"{k}-u", "user", turn["user"]))
            if "branch" in turn:
                add(f"{k}-bu", parent, _message(f"{k}-bu", "user", turn["branch"]))
                add(f"{k}-ba", f"{k}-bu", _message(
                    f"{k}-ba", "assistant", "answer to the edited-away prompt",
                    end_turn=True, channel="final"))
            add(f"{k}-c", f"{k}-u", _message(f"{k}-c", "assistant", "looking",
                                             channel="commentary"))
            add(f"{k}-t", f"{k}-c", _message(f"{k}-t", "tool", "tool output",
                                             end_turn=False))
            add(f"{k}-a", f"{k}-t", _message(
                f"{k}-a", "assistant", turn["assistant"], end_turn=True,
                channel="final", status=turn.get("status", FINISHED),
                at=1000.0 + int(k[1:])))
            parent = f"{k}-a"
        graph = {"conversation_id": conv, "title": "t", "create_time": 999.0,
                 "update_time": self.updated.get(conv, 1000.0),
                 "current_node": parent, "mapping": mapping}
        if self.edit:
            self.edit(graph)
        return graph

    def request(self, route, conv):
        self.requests.append((route, conv))
        n = sum(1 for _r, c in self.requests if c == conv)
        if self.on_request:
            self.on_request(self, route, conv, n)
        if n in self.read_failures:
            return self.read_failures[n]
        if conv.startswith(LOCAL):
            # Measured on 26.1007.30912 with an invented uuid: the graph
            # route answers 400 for the local form, 404 for an unknown id.
            return {"error": "the app request failed: Error (HTTP 400)"}
        if conv not in self.conversations:
            return {"error": "the app request failed: Error (HTTP 404)"}
        if route == ask.GRAPH_ROUTE:
            return {"body": self.graph(conv)}
        if route == ask.STREAM_ROUTE:
            return {"body": {"status": self.streams.get(conv, "COMPLETE")}}
        raise AssertionError(f"the stand-in server does not know {route}")


class StandInPage:
    """One chat window, answering ask.py's JavaScript the way the app does.

    It knows each query ask.py makes by a fragment of its text, and fails the
    test on any other, so a new query cannot slip past it unanswered.

    The DOM is virtualised as the app's is: of a conversation's turns only
    its last DOM_TURNS are rendered. Reads through the app's request service
    go to the account, whatever the window shows.
    """

    DOM_TURNS = 4

    def __init__(self, account, conv=None, temporary=False):
        self.account = account
        self.conv = None
        self.turns = []        # every turn of the open conversation
        self.hidden = []       # stored turns of a route whose turns never rendered
        self.highlighted = True
        self.href = cdp.MAIN_URL
        self.temporary = temporary
        self.composer = ""
        self.typed = []
        self.navigations = []
        self.marker = False
        self.failed = False
        self.streaming = False
        self.drop_clicks = 0
        self.on_drop = None
        self.on_model_read = None
        self.after_send = None
        self.evidence_fails = UNSET  # what the sidebar/route query returns instead
        self.state_fails = None      # page -> what the state query returns instead
        # The send's document token (d-ah-20261011-112436): the record the
        # check sets on this document's window. A new document holds none.
        self.guard = None
        self.inserted = []           # (conversation, text) that reached a composer
        self.cdp_input = []          # Input.insertText and Enter sent over CDP
        self.before_check = None     # page -> runs before the new-chat check
        self.after_check = None      # page -> runs once the new-chat check is answered
        self.after_focus = None      # page -> runs as the composer is focused,
                                     # before any text goes in: its focus handler
        self.after_select = None     # page -> the same handler, run by a step's
                                     # selection focusing the unfocused composer
        self.active_el = None        # the composer element that has focus
        self.other_editor = None     # another editor's text on the page
        self.selection_to = None     # where a handler moves the selection:
                                     # "other", "caret" or "none" (finding 9:2)
        self.after_insert = None     # page -> runs once text reached the composer
        self.after_paste = None      # page -> runs inside each paste's handler
        self.before_send = None      # page -> runs before the send is triggered
        self.before_key = None       # page -> runs as a key is pressed
        self.after_key = None        # page -> runs once a key was handled
        self.unseen_insert = False   # an insertion that fires no beforeinput
        self.enter_sends = False     # Enter in this document's composer sends
        self.button_after = 0        # looks for the send button before it renders
        self.refuse_insert = False   # the composer does not take inserted text
        self.insert_cap = None       # the composer keeps only this many characters
        self.native = 0              # insertion work units (page_steps.js)
        self.attached = []           # lengths of pastes turned into attachments
        self.pastes = []             # text/plain payload of each paste
        self.refuse_delete = False   # nor a deletion
        self.unreadable = set()      # send steps whose answer never comes back
        self.raises = set()          # send steps whose evaluation times out
        self.composer_el = 0         # which composer element the page holds
        self.prediction = None       # the app's message prediction, shown as
                                     # a widget in an empty composer
        # 26.1007.30912: a send first opens an unsaved conversation, its
        # sidebar row keyed by the app's local id, and its turns render a
        # little later; the row takes the server's id once the server sends
        # it (the app's p4t migration).
        self.local_first = False     # a send opens an unsaved conversation
        self.unsaved = None          # the local id the current row carries
        self.render_delay = 0        # state reads, from a send on, before
                                     # its turn renders
        self.render_wait = 0
        self.save_wait = 0           # row reads before the server id lands
        if conv:
            # The route is open but its turns have not rendered yet.
            self.conv = conv
            self.href = cdp.CONVERSATION_URL + conv

    # --- the CDP surface ask.py uses -------------------------------------
    def cmd(self, method, params=None):
        if method != "Page.navigate":
            return {}
        url = (params or {})["url"]
        self.navigations.append(url)
        self.marker = False
        self.failed = False
        self.composer = ""
        self.composer_el += 1
        self.active_el = None
        self.guard = None        # a new document holds no listener
        self.temporary = False
        self.streaming = False
        self.hidden, self.highlighted = [], True
        if url == cdp.MAIN_URL:
            self.conv, self.turns, self.href = None, [], url
            return {}
        conv = url[len(cdp.CONVERSATION_URL):]
        if conv in self.account.conversations:
            self.conv, self.href = conv, url
            self.turns = [dict(t) for t in self.account.conversations[conv]]
        else:
            self.conv, self.turns, self.failed = None, [], True
        return {}

    def insert_text(self, text):
        self.cdp_input.append(("insertText", self.conv))
        if self.guard and not self.unseen_insert:
            if self.snapshot() != self.guard["armed"]:
                self.guard["refused"] = "beforeinput"
                self.guard["events"].append("refused:beforeinput")
                return
            self.guard["events"].append("beforeinput")
        self.composer += text
        self.inserted.append((self.conv, text))
        if self.after_insert:
            self.after_insert(self)

    def key(self, key, *args):
        if self.before_key:
            self.before_key(self)
        if key != "Enter":
            return
        self.cdp_input.append(("Enter", self.conv))
        if self.guard:
            if self.snapshot() != self.guard["armed"]:
                self.guard["refused"] = "keydown"
                self.guard["events"].append("refused:keydown")
                return
            self.guard["events"].append("keydown")
        if self.enter_sends:
            self.send()
        if self.after_key:
            self.after_key(self)

    def snapshot(self):
        """What the guard's one evaluation reads: route, sidebar row, state."""
        raw = (self.state_fails(self) if self.state_fails is not None
               else json.dumps(self.state()))
        if raw is None or isinstance(raw, dict):
            return raw       # the evaluation itself failed
        try:
            read = json.loads(raw)
        except ValueError:
            read = None
        state = ({k: read[k] for k in ask.NEW_CHAT_STATE if k in read}
                 if isinstance(read, dict) else read)
        return {"href": self.href, "row": self.row(), "state": state}

    def guarded(self, js, marker):
        g = self.guard
        if not g or json.dumps(g["token"]) not in js:
            return json.dumps({marker: True, "ok": False, "why": "gone"})
        if g["refused"]:
            return json.dumps({marker: True, "ok": False,
                               "why": "refused " + g["refused"]})
        if self.snapshot() != g["armed"]:
            return json.dumps({marker: True, "ok": False, "why": "changed"})
        if marker == "send_guard_typed":
            done = len(self.composer)
        elif marker == "send_guard_click":
            if self.drop_clicks:
                self.drop_clicks -= 1
                if self.on_drop:
                    self.on_drop(self)
                done = False
            else:
                done = self.send()
                self.guard = None
        else:
            done = True
            if marker == "send_guard_focus":
                self.composer = ""     # the selection covers the composer
        answer = json.dumps({marker: True, "ok": True, "done": done,
                             "events": list(g["events"])})
        if marker == "send_guard_focus" and self.after_focus:
            self.after_focus(self)
        return answer

    def empty_new_chat(self, snap):
        """The arming evaluation's rule, as its JavaScript applies it."""
        st = snap.get("state")
        return (snap["href"] == cdp.MAIN_URL and snap["row"] is None
                and isinstance(st, dict)
                and all(k in st and type(st[k]) is type(v) and st[k] == v
                        for k, v in ask.NEW_CHAT_STATE.items()))

    def for_steps(self):
        """What the step's own JavaScript reads of this page (page_steps.js)."""
        g = self.guard
        return {
            "snapshot": json.dumps(self.snapshot(), sort_keys=True),
            "guard": g and {"token": g["token"],
                            "armed": json.dumps(g["armed"], sort_keys=True)},
            "composer": {"id": self.composer_el, "text": self.composer,
                         "widget": self.prediction},
            "active": self.active_el,
            "other": self.other_editor,
            "selection": self.selection_to,
            "button": not self.button_after,
            "refuse_insert": self.refuse_insert,
            "insert_cap": self.insert_cap,
            "refuse_delete": self.refuse_delete,
        }

    def send_step(self, js, marker):
        """One send step: its own JavaScript, run by node against this page
        (PageSteps), as one JavaScript task runs it. The composer's focus
        handler runs when the step focuses the composer: after_focus when by
        `e.focus()`, after_select when by a selection into the unfocused
        composer (finding 8:1); either runs before anything after that action
        in the task. The step stops there, the handler runs on the page as
        the step left it, and the step is replayed with the page it made."""
        g = self.guard
        pre = self.for_steps()
        hooks = {"focus": self.after_focus, "select": self.after_select,
                 "paste": self.after_paste}
        posts = {}

        def took(done):
            if done["composer"] is not None:
                self.composer = done["composer"]
            self.other_editor = done["other"]
            self.active_el = done["active"]
            if not done["record"] and self.guard is g:
                self.guard = None
        while True:
            done = STEPS.run(js, pre, posts, [k for k, h in hooks.items() if h])
            if done["paused"] is None:
                break
            n = done["paused"]
            took(done)
            hooks[done["events"][n]](self)
            posts[str(n)] = self.for_steps()
            self.selection_to = None    # a move, made once, by that handler
        took(done)
        self.native += done["native"]
        self.attached += done["attached"]
        self.pastes += done["pastes"]
        for edit in done["inserted"]:
            self.inserted.append((self.conv if edit["into"] == "composer"
                                  else edit["into"], edit["text"]))
        answer = done["answer"]
        got = json.loads(answer) if answer else {}
        if (marker == "send_guard_send" and self.button_after
                and not done["clicked"] and got.get("ok") is not None):
            self.button_after -= 1      # one look before the button renders
        if done["clicked"]:
            if self.drop_clicks:
                self.drop_clicks -= 1
                if self.on_drop:
                    self.on_drop(self)
            else:
                self.send()
        return answer

    def evaluate(self, js):
        if "send_registered: true" in js:
            return json.dumps(dict(self.snapshot(), send_registered=True))
        if "send_guard: true" in js:
            if self.before_check:
                self.before_check(self)
            if self.evidence_fails is not UNSET:
                return self.evidence_fails
            snap = self.snapshot()
            if not isinstance(snap, dict) or "href" not in snap:
                return snap      # the evaluation failed, so nothing was set
            token = re.search(r'const TOKEN = "(\w+)"', js).group(1)
            armed = self.empty_new_chat(snap)
            if armed or "armed: empty" not in js:
                self.guard = {"token": token, "armed": snap, "events": [],
                              "refused": None}
            answer = json.dumps(dict(snap, send_guard=True, token=token,
                                     armed=armed))
            if self.after_check:
                self.after_check(self)
            return answer
        step = re.search(r"\{(send_guard_(?:insert|send|abandon)): true\}", js)
        if step:
            marker = step.group(1)
            if marker == "send_guard_send" and self.before_send:
                self.before_send(self)
            answer = self.send_step(js, marker)
            if (marker == "send_guard_insert" and self.after_insert
                    and json.loads(answer).get("ok")):
                # Whatever arrives after the insertion's task lands after it,
                # and the step's answer stands.
                self.after_insert(self)
            if marker in self.raises:
                raise TimeoutError("timed out")
            return None if marker in self.unreadable else answer
        guarded = re.search(r"\{(send_guard_\w+): true, ok", js)
        if guarded:
            if guarded.group(1) == "send_guard_click" and self.before_send:
                self.before_send(self)
            if (guarded.group(1) == "send_guard_click" and self.button_after
                    and self.guard and not self.guard["refused"]):
                self.button_after -= 1
                return json.dumps({"send_guard_click": True, "ok": True,
                                   "done": False, "events": []})
            return self.guarded(js, guarded.group(1))
        if "send_guard_record: true" in js:
            if "send_guard_record" in self.unreadable:
                return None
            g, self.guard = self.guard, None
            if not g or json.dumps(g["token"]) not in js:
                self.guard = g
                return None
            return json.dumps({"send_guard_record": True,
                               "refused": g["refused"]})
        if "if (g && g.token ===" in js:
            if self.guard and json.dumps(self.guard["token"]) in js:
                self.guard = None
            return None
        if "Request.safeGet" in js:
            args = json.loads(re.search(r"const ARGS = (\{.*?\});", js).group(1))
            assert args["module"] == ask.REQUEST_MODULE
            return json.dumps(self.account.request(args["route"],
                                                   args["conversation_id"]))
        # The round-4 check's separate route/sidebar query, kept so these
        # tests can be run against that ask.py to show them red there.
        if "new_chat_check: true" in js:
            if self.evidence_fails is not UNSET:
                return self.evidence_fails
            answer = json.dumps({"new_chat_check": True, "href": self.href,
                                 "row": self.row()})
            if self.after_check:
                self.after_check(self)
            return answer
        if "last_turn:" in js:
            if self.state_fails is not None:
                return self.state_fails(self)
            return json.dumps(self.state())
        if 'aria-current="page"' in js:
            if self.unsaved:
                if self.save_wait:
                    self.save_wait -= 1
                else:
                    self.unsaved = None
            return self.row()
        if js == "location.href":
            return self.href
        if "__chatgptAppPreviousDocument = true" in js:
            self.marker = True
            return None
        if "__chatgptAppPreviousDocument === true" in js:
            return self.marker
        if "const turns = [...document.querySelectorAll" in js:
            answered = [t for t in self.rendered() if t["assistant"]]
            return answered[-1]["assistant"] if answered else ""
        if "document.body.innerText" in js:
            return self.failed
        if "getSelection" in js:
            return True
        if ".innerText.length" in js:
            return len(self.composer)
        if "b.disabled" in js:
            if self.drop_clicks:
                self.drop_clicks -= 1
                if self.on_drop:
                    self.on_drop(self)
                return False
            return self.send()
        if "{focus(){}}).focus()" in js:
            return None
        if "PointerEvent" in js:
            return True
        if "menuitemradio" in js:
            if self.on_model_read:
                self.on_model_read(self)
            return "最新"
        raise AssertionError(f"the stand-in page does not know {js[:90]!r}")

    # --- what the app does -----------------------------------------------
    def row(self):
        """The key on the sidebar's current row, as the app writes it:
        `chatgpt:conversation:` and the conversation's id, the local one
        while the server has not saved it."""
        if not (self.conv and self.highlighted):
            return None
        return ask.CONVERSATION_PREFIX + (self.unsaved or self.conv)

    def rendered(self):
        if self.render_wait:
            self.render_wait -= 1
            return []
        return self.turns[-self.DOM_TURNS:]

    def state(self):
        shown = self.rendered()
        last = shown[-1] if shown else None
        return {
            "last_turn": last["key"] if last else None,
            "last_answered": bool(last and last["assistant"]),
            "composer": True, "login": False, "temporary": self.temporary,
            "picker": "極高", "effort": "max",
            "user_turns": sum(1 for t in shown if t["user"]),
            "assistant_turns": sum(1 for t in shown if t["assistant"]),
            "generating": self.streaming, "streaming": int(self.streaming),
            "policy": False,
        }

    def add_turn(self, user, assistant="ok"):
        n = len(self.hidden) + len(self.turns) + 1
        self.turns.append({"key": f"k{n}", "user": user, "assistant": assistant})
        if self.conv:
            self.account.conversations[self.conv] = (
                [dict(t) for t in self.hidden + self.turns])
            self.account.touch(self.conv)

    def route_to(self, conv):
        """The window moves to `conv`'s route; its turns have not rendered."""
        self.conv, self.href = conv, cdp.CONVERSATION_URL + conv
        self.highlighted = False
        self.turns = []
        self.hidden = [dict(t) for t in self.account.conversations[conv]]

    def replace_document(self, conv, draft=""):
        """A new document replaces this one: `conv`'s page, its turns
        rendered, its composer autofocused and holding the owner's unsent
        draft, sent by Enter. It holds no send record."""
        self.guard = None
        self.conv, self.href = conv, cdp.CONVERSATION_URL + conv
        self.highlighted = True
        self.hidden = []
        self.turns = [dict(t) for t in self.account.conversations[conv]]
        self.composer = draft
        self.composer_el += 1
        self.active_el = self.composer_el
        self.enter_sends = True
        self.button_after = 0

    def send(self):
        if not self.composer:
            return False
        text, self.composer = self.composer, ""
        self.typed.append(text)
        self.render_wait = self.render_delay
        if not self.conv:
            self.conv = self.account.next_id()
            if self.local_first:
                self.unsaved = LOCAL + INVENTED
            else:
                self.href = cdp.CONVERSATION_URL + self.conv
        self.highlighted = True
        stored = text.strip(JS_TRIM)
        self.add_turn(stored, f"reply to: {stored}")
        if self.after_send:
            self.after_send(self)
        return True


@pytest.fixture
def app(monkeypatch, tmp_path):
    """One managed worker instance holding one stand-in window, and no other app."""
    def unmocked(*args, **kwargs):
        pytest.fail("unmocked network or subprocess call")

    monkeypatch.setattr(cdp.urllib.request, "urlopen", unmocked)
    monkeypatch.setattr(cdp, "_http_open", unmocked)
    monkeypatch.setattr(cdp.socket, "create_connection", unmocked)
    monkeypatch.setattr(ask.subprocess, "run", unmocked)
    monkeypatch.setattr(ask.subprocess, "Popen", unmocked)
    monkeypatch.setattr(ask, "LOCK_DIR", str(tmp_path / "locks"))
    monkeypatch.setattr(ask, "CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.setattr(ask, "ISSUED_PATH", str(tmp_path / "state" / "issued.jsonl"))
    monkeypatch.setattr(ask, "HOMES_DIR", str(tmp_path / "state" / "homes"))
    monkeypatch.setattr(ask, "start_reaper", lambda: None)
    monkeypatch.setattr(ask, "quit_if_free", lambda port: False)
    monkeypatch.setattr(ask, "grow", lambda *a, **k: (None, "at the cap"))
    monkeypatch.setattr(ask, "open_window", lambda port=None, wait_s=25: (
        None, "no window appeared"))
    monkeypatch.setattr(ask.time, "sleep", lambda _s: None)
    # The worker was started on its own home (start_managed); on_home itself
    # is pinned in test_draft_isolation.py.
    monkeypatch.setattr(ask, "on_home", lambda port: port in ask.MANAGED_PORTS)

    account = Account()
    world = SimpleNamespace(account=account, page=StandInPage(account),
                            touched=[])

    def port_alive(port=None):
        world.touched.append(port)
        return port == WORKER

    monkeypatch.setattr(ask, "port_alive", port_alive)
    monkeypatch.setattr(ask, "chat_targets", lambda port: (
        [{"id": "W1", "url": world.page.href}] if port == WORKER else []))
    monkeypatch.setattr(ask, "connect", lambda target: world.page)

    def issued():
        try:
            with open(ask.ISSUED_PATH, encoding="utf-8") as handle:
                return [json.loads(line)["conversation_id"] for line in handle]
        except FileNotFoundError:
            return []

    world.issued = issued

    def issue(*ids):
        os.makedirs(os.path.dirname(ask.ISSUED_PATH), exist_ok=True)
        with open(ask.ISSUED_PATH, "a", encoding="utf-8") as handle:
            for conv in ids:
                handle.write(json.dumps({"conversation_id": conv}) + "\n")

    world.issue = issue
    return world


PROMPT = "Name one prime number.\n\nAnswer in one word."


# --- the send: an empty new chat in, one issued id out -----------------------

def test_a_send_prints_only_the_issued_id(app, capsys, tmp_path):
    meta = tmp_path / "meta.json"
    assert ask.main(["--meta", str(meta), PROMPT]) == 0
    out = capsys.readouterr().out
    assert out == "c-0001\n", "stdout is the id and nothing else"
    assert app.issued() == ["c-0001"]
    assert app.page.typed == [PROMPT]
    assert json.loads(meta.read_text())["conversation_id"] == "c-0001"


def test_two_sends_get_two_conversations(app, capsys):
    assert ask.main([PROMPT]) == 0
    assert ask.main(["Another question"]) == 0
    assert capsys.readouterr().out.split() == ["c-0001", "c-0002"]
    assert app.issued() == ["c-0001", "c-0002"]
    # The second send found the window holding the first conversation and
    # reset it to an empty chat rather than typing into it.
    assert app.page.navigations == [cdp.MAIN_URL]


# --- a prompt above the OS argv limit (t-ah-20261013-161047) -----------------
# The R2 outside check's material was 1778257 bytes, above the 1048576-byte
# argv of macOS, so it cannot be an argument. --prompt-file reads it from a
# file or stdin and it goes through the same insertion and checks, whole.

ARGV_MAX = 1048576


def _large_prompt():
    line = "+    return compare(left, right)  # 差分 line %06d\n"
    count = ARGV_MAX // len((line % 0).encode()) + 100
    # No trailing newline: the app stores a prompt trimmed (JS_TRIM).
    return ("Review this diff.\n"
            + "".join(line % n for n in range(count))).rstrip("\n")


def test_a_prompt_above_the_argv_limit_is_sent_whole_from_a_file(
        app, capsys, tmp_path):
    prompt = _large_prompt()
    assert len(prompt.encode()) > ARGV_MAX
    path = tmp_path / "prompt.txt"
    path.write_bytes(prompt.encode())
    assert ask.main(["--prompt-file", str(path)]) == 0
    assert capsys.readouterr().out == "c-0001\n"
    assert app.page.inserted == [(None, prompt)], "inserted once, whole"
    assert app.page.typed == [prompt] and app.issued() == ["c-0001"]
    assert app.account.conversations["c-0001"][0]["user"] == prompt


def test_a_prompt_above_the_argv_limit_is_sent_whole_from_stdin(
        app, capsys, monkeypatch):
    prompt = _large_prompt()
    monkeypatch.setattr(sys, "stdin", SimpleNamespace(
        buffer=io.BytesIO(prompt.encode())))
    assert ask.main(["--prompt-file", "-"]) == 0
    assert capsys.readouterr().out == "c-0001\n"
    assert app.page.typed == [prompt] and app.issued() == ["c-0001"]


def test_a_composer_that_keeps_part_of_a_large_prompt_sends_nothing(
        app, capsys, tmp_path):
    # A composer that cut the text to a length limit holds a prefix of the
    # prompt: refused before the click, never sent cut.
    prompt = _large_prompt()
    app.page.insert_cap = len(prompt) - 1000
    path = tmp_path / "prompt.txt"
    path.write_bytes(prompt.encode())
    rc = ask.main(["--prompt-file", str(path)])
    captured = capsys.readouterr()
    assert rc == 8 and captured.out == ""
    assert "did not take the prompt exactly" in captured.err
    assert prompt not in captured.err and "差分" not in captured.err
    assert app.page.typed == [] and app.issued() == []


def test_a_prompt_too_large_for_one_cdp_message_is_refused_not_cut(
        app, capsys, monkeypatch, tmp_path):
    # Each step carries the whole prompt in one Runtime.evaluate message; the
    # escapes make it larger than the prompt: about 1 MiB here becomes about
    # 2.4 MB, seven bytes a character. Over the limit, nothing is
    # claimed or typed. The real limit is 100 MiB; a small one stands in.
    monkeypatch.setattr(ask, "CDP_MESSAGE_MAX", 2 * ARGV_MAX)
    prompt = "差" * (ARGV_MAX // 3 + 1000)     # just over 1 MiB as UTF-8
    path = tmp_path / "prompt.txt"
    path.write_bytes(prompt.encode())
    rc = ask.main(["--prompt-file", str(path)])
    captured = capsys.readouterr()
    assert rc == 2 and captured.out == ""
    assert f"the prompt is {len(prompt.encode())} bytes" in captured.err
    assert "never cut" in captured.err and "差" not in captured.err
    assert ask.main.next_move and "nothing was sent" in ask.main.next_move
    assert app.touched == [] and app.page.inserted == []
    # The same prompt fits the real limit.
    monkeypatch.setattr(ask, "CDP_MESSAGE_MAX", 100 * 1024 * 1024)
    assert ask.prompt_refusal(prompt) is None


def test_the_argv_prompt_still_sends_as_before(app, capsys):
    assert ask.main(["--timeout", "60", PROMPT]) == 0
    assert capsys.readouterr().out == "c-0001\n"
    assert app.page.typed == [PROMPT]


# --- refused before the send: the page is not an empty new chat --------------

def test_a_page_with_a_conversation_open_is_refused_before_typing(app, capsys):
    app.account.conversations["c-owner"] = []
    app.page = StandInPage(app.account, conv="c-owner")
    assert ask.main([PROMPT]) == 8
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "conversation c-owner open" in captured.err
    assert app.page.typed == [] and app.issued() == []


def test_a_route_to_a_conversation_is_refused_before_its_turns_render(app, capsys):
    # The URL carries the id; the sidebar has not highlighted it and no turn
    # has rendered, so only the route says this is an existing conversation.
    app.account.conversations["c-owner"] = [
        {"key": "k1", "user": "the owner's question", "assistant": "x"}]
    app.page.route_to("c-owner")
    assert ask.main([PROMPT]) == 8
    captured = capsys.readouterr()
    assert captured.out == "" and "c-owner" in captured.err
    assert app.page.typed == [] and app.issued() == []


def test_a_dropped_click_is_retried_into_the_same_empty_chat(app, capsys):
    app.page.drop_clicks = 1
    assert ask.main([PROMPT]) == 0
    assert capsys.readouterr().out == "c-0001\n"
    assert app.page.typed == [PROMPT] and app.issued() == ["c-0001"]


def test_a_retry_is_checked_again_and_never_types_into_a_conversation(app, capsys):
    # The first click does not register, and then the window moves to the
    # owner's conversation, whose turns have not rendered yet. The retry is
    # checked like the first insertion and refused; nothing is typed there.
    stored = [{"key": "k1", "user": "the owner's question", "assistant": "x"}]
    app.account.conversations["c-owner"] = [dict(t) for t in stored]
    app.page.drop_clicks = 1
    app.page.on_drop = lambda page: page.route_to("c-owner")
    rc = ask.main([PROMPT])
    captured = capsys.readouterr()
    assert rc == 9 and captured.out == ""
    assert "after the first click did not register" in captured.err
    assert app.page.typed == [] and app.issued() == []
    assert app.account.conversations["c-owner"] == stored
    assert app.page.inserted == [(None, PROMPT)], "typed once, into the new chat"


# --- 26.1007.30912: a send opens an unsaved conversation first --------------
# The owner's second send on 2026-10-11 clicked once, saw no turn two seconds
# later, and its retry found the sidebar's current row keyed
# chatgpt:conversation:local-chatgpt:<uuid>: the click had sent.

def _local_first(app, render_delay, save_wait):
    app.page.local_first = True
    app.page.render_delay = render_delay
    app.page.save_wait = save_wait


def test_a_send_whose_turns_render_late_is_seen_by_its_new_row(app, capsys):
    _local_first(app, render_delay=6, save_wait=2)
    assert ask.main([PROMPT]) == 0
    assert capsys.readouterr().out == "c-0001\n"
    assert app.page.typed == [PROMPT] and app.issued() == ["c-0001"]
    assert app.page.inserted == [(None, PROMPT)], "typed once, sent once"


def test_a_send_whose_row_is_saved_before_its_turns_render_registers(app,
                                                                     capsys):
    # The row carries the server's id already, the route has not moved and
    # no turn has rendered: the row alone says the click sent.
    app.page.render_delay = 6
    app.page.after_send = lambda page: setattr(page, "href", cdp.MAIN_URL)
    assert ask.main([PROMPT]) == 0
    assert capsys.readouterr().out == "c-0001\n"
    assert app.page.typed == [PROMPT] and app.issued() == ["c-0001"]


def test_a_local_id_is_never_issued(app, capsys):
    # The server never sends its id within the wait: the row keeps the local
    # id, which the graph route does not take, so nothing is issued.
    _local_first(app, render_delay=0, save_wait=10 ** 6)
    rc = ask.main([PROMPT])
    captured = capsys.readouterr()
    assert rc == 9 and captured.out == ""
    assert "no saved id" in captured.err
    assert app.issued() == [] and app.page.typed == [PROMPT]
    assert not any(c.startswith(LOCAL) for _r, c in app.account.requests)


def test_a_page_holding_an_unsaved_conversation_is_refused_as_one(app, capsys):
    app.page.conv, app.page.unsaved = "c-elsewhere", LOCAL + INVENTED
    assert ask.main([PROMPT]) == 8
    captured = capsys.readouterr()
    assert captured.out == "" and app.page.typed == []
    assert "an unsaved conversation open" in captured.err
    assert INVENTED not in captured.err


# --- the check and each step of the send are one evaluation ------------------
# Rounds 5 and 6 (findings 5:1, 6:1, 6:2), d-ah-20261011-112436: the focus,
# the text and the click each run in an evaluation that proves, in the same
# JavaScript task, the document the check armed and the empty new chat; no
# CDP Input event follows a check made in another round trip.

def _owner(app):
    stored = [{"key": "k1", "user": "the owner's question", "assistant": "x"}]
    app.account.conversations["c-owner"] = [dict(t) for t in stored]
    return stored


def _once(action):
    done = []

    def hook(page):
        if not done:
            done.append(1)
            action(page)
    return hook


DRAFT = "the owner's unsent draft"


def _refused_with_nothing_sent(app, capsys, stored, why, composer=UNSET,
                               other=UNSET):
    # What happened on the page is asserted before what the run says.
    rc = ask.main([PROMPT])
    captured = capsys.readouterr()
    if other is not UNSET:
        assert app.page.other_editor == other, "the other editor is kept"
    if composer is not UNSET:
        assert app.page.composer == composer, "the composer is left as it was"
    assert not [conv for conv, _text in app.page.inserted if conv], \
        "nothing reached an existing conversation's composer"
    assert app.page.typed == [] and app.issued() == []
    assert app.account.conversations["c-owner"] == stored
    assert app.page.cdp_input == []
    assert app.page.guard is None, "nothing is left on the page"
    assert rc == 8 and captured.out == "", captured.err
    assert "nothing was sent" in captured.err and why in captured.err
    return captured


def test_a_navigation_right_after_the_new_chat_check_types_nothing(app, capsys):
    # The round-5 reproduction: the window moves to the owner's
    # conversation, its turns not yet rendered, right after the check.
    stored = _owner(app)
    app.page.after_check = _once(lambda page: page.route_to("c-owner"))
    _refused_with_nothing_sent(app, capsys, stored, "no longer the empty new chat")
    assert app.page.inserted == []


def test_a_navigation_between_the_typing_and_the_click_sends_nothing(app, capsys):
    stored = _owner(app)
    app.page.after_insert = _once(lambda page: page.route_to("c-owner"))
    _refused_with_nothing_sent(app, capsys, stored, "before the prompt was sent")


@pytest.mark.parametrize("point", ["before_check", "after_check", "after_focus",
                                   "after_insert", "before_send"])
def test_a_document_replaced_at_any_point_is_never_typed_into_or_sent_from(
        app, capsys, point):
    # Findings 6:1 and 6:2: a new document replaces the new chat -- the
    # owner's conversation, its composer autofocused holding their unsent
    # draft -- before the check, after it, after the focus, between the text
    # and the click, or just before the click. It holds no send record, so
    # no step acts on it: nothing is typed there, and the draft is not sent.
    stored = _owner(app)
    setattr(app.page, point,
            _once(lambda page: page.replace_document("c-owner", DRAFT)))
    _refused_with_nothing_sent(app, capsys, stored, "", composer=DRAFT)


def test_a_document_replaced_while_the_send_button_renders_sends_no_draft(
        app, capsys):
    # Finding 6:2: the send button has not rendered at the first look. The
    # round-5 send pressed Enter over CDP then, and a document that replaced
    # the new chat just before it sent the owner's draft. A send presses no
    # key: it looks again, in a checked step, and clicks.
    stored = _owner(app)
    app.page.button_after = 1
    app.page.before_key = _once(
        lambda page: page.replace_document("c-owner", DRAFT))
    assert ask.main([PROMPT]) == 0
    assert capsys.readouterr().out == "c-0001\n"
    assert app.page.typed == [PROMPT] and app.issued() == ["c-0001"]
    assert app.account.conversations["c-owner"] == stored
    assert app.page.cdp_input == []


def test_a_send_issues_no_cdp_input_event(app, capsys):
    app.page.button_after = 2
    assert ask.main([PROMPT]) == 0
    assert capsys.readouterr().out == "c-0001\n"
    assert app.page.cdp_input == []
    assert app.page.inserted == [(None, PROMPT)]


@pytest.mark.parametrize("how", ["unreadable", "raises"])
def test_a_lost_answer_from_the_insertion_sends_nothing_and_leaves_nothing(
        app, capsys, how):
    # Findings 6:2 and 7:4: the insertion happened, but its answer never came
    # back, or the evaluation timed out. That is a refusal; no step can have
    # sent, and the step after it takes the prompt back out (it proves the
    # page and finds exactly the prompt) and removes the record.
    getattr(app.page, how).add("send_guard_insert")
    rc = ask.main([PROMPT])
    captured = capsys.readouterr()
    assert app.page.inserted == [(None, PROMPT)]
    assert app.page.typed == [] and app.issued() == []
    assert app.page.composer == "" and app.page.guard is None
    assert rc == 8 and captured.out == "", captured.err
    assert "answer to the send step was lost" in captured.err
    assert "nothing was sent" in captured.err


def test_a_lost_insertion_answer_takes_back_only_the_prompt(app, capsys):
    # What the step after a lost answer finds in the composer is emptied
    # only if it is exactly the prompt: here the owner's draft arrived.
    stored = _owner(app)
    app.page.unreadable.add("send_guard_insert")
    app.page.after_insert = _once(lambda page: setattr(page, "composer", DRAFT))
    _refused_with_nothing_sent(app, capsys, stored, "was lost", composer=DRAFT)


@pytest.mark.parametrize("how", ["unreadable", "raises"])
@pytest.mark.parametrize("clicked", [True, False], ids=["clicked", "no-click"])
def test_a_lost_answer_from_the_send_step_may_have_sent(app, capsys, how,
                                                        clicked):
    # Finding 7:4: the send step's answer is lost or its evaluation times
    # out. When its click did happen the prompt was sent; when it did not
    # (no button yet at that look), nothing was. The run cannot tell the two
    # apart, so it never says "nothing sent", never sends again, issues no
    # id, and leaves no record either way.
    getattr(app.page, how).add("send_guard_send")
    if not clicked:
        app.page.button_after = 1
    rc = ask.main([PROMPT])
    captured = capsys.readouterr()
    assert rc == 9 and captured.out == "", captured.err
    assert "may have sent" in captured.err
    assert "nothing was sent" not in captured.err
    assert app.page.typed == ([PROMPT] if clicked else []) and app.issued() == []
    assert app.page.inserted == [(None, PROMPT)], "typed once, never again"
    assert app.page.guard is None
    if not clicked:
        assert app.page.composer == "", "the run's own prompt is taken back out"


def test_no_send_button_sends_nothing_and_leaves_nothing(app, capsys):
    app.page.button_after = ask.SEND_TRIES
    rc = ask.main([PROMPT])
    captured = capsys.readouterr()
    assert rc == 8 and "no enabled send button" in captured.err
    assert app.page.typed == [] and app.page.composer == ""
    assert app.page.guard is None


def test_a_composer_that_does_not_take_the_prompt_sends_nothing(app, capsys):
    app.page.refuse_insert = True
    rc = ask.main([PROMPT])
    captured = capsys.readouterr()
    assert rc == 8 and "did not take the prompt" in captured.err
    assert app.page.typed == [] and app.page.guard is None


# --- round 7: what the send writes into and sends (d-ah-20261011-121027) ----
# Findings 7:1 and 7:3: the insertion proves the page again after the focus,
# whose handler may navigate at once, and finds the composer empty; the click
# happens only when the composer holds exactly the prompt; and a refusal never
# replaces, empties or deletes text it did not prove to be its prompt.

def _owner_draft_on_focus(page):
    # The composer's focus handler moves the window at once: the route goes
    # to the owner's conversation and the same composer shows their draft.
    page.route_to("c-owner")
    page.composer = DRAFT


@pytest.mark.parametrize("on_focus", [
    lambda page: page.replace_document("c-owner", DRAFT),
    _owner_draft_on_focus,
    lambda page: setattr(page, "composer", DRAFT),
], ids=["document-replaced", "route-moved", "draft-restored"])
def test_a_navigation_run_by_the_focus_handler_overwrites_no_draft(
        app, capsys, on_focus):
    stored = _owner(app)
    app.page.after_focus = _once(on_focus)
    _refused_with_nothing_sent(app, capsys, stored, "before the prompt was typed",
                               composer=DRAFT)
    assert app.page.inserted == [], "nothing was typed anywhere"


@pytest.mark.parametrize("on_focus, why", [
    (lambda page: page.replace_document("c-owner"), "record is gone"),
    (lambda page: page.route_to("c-owner"), "no longer the empty new chat"),
    (lambda page: setattr(page, "composer_el", page.composer_el + 1),
     "not the one the send checked"),
], ids=["document-replaced", "route-moved", "composer-replaced"])
def test_a_navigation_run_by_the_focus_handler_into_an_empty_composer_types_nothing(
        app, capsys, on_focus, why):
    # The same, with no draft to give it away: only the proof made again
    # after the focus sees that the page moved or its composer is another.
    stored = _owner(app)
    app.page.after_focus = _once(on_focus)
    _refused_with_nothing_sent(app, capsys, stored, why, composer="")
    assert app.page.inserted == [], "nothing was typed anywhere"


def test_a_composer_already_holding_text_is_not_typed_into(app, capsys):
    stored = _owner(app)
    app.page.composer = DRAFT
    captured = _refused_with_nothing_sent(app, capsys, stored,
                                          "already holds text", composer=DRAFT)
    assert app.page.inserted == []
    assert "left as it is" in captured.err
    assert "new-chat draft" in captured.err, "the refusal names the draft"


# --- 26.1007.30912: the empty composer's own markup (chatgpt-update-2) ------
# An empty composer is one <p> holding ProseMirror's trailing break, and the
# app can show its message prediction in it as a widget decoration with text
# (`.ProseMirror-widget`, data-cumberbatch). The widget is no part of the
# document: the composer is empty, and the prompt goes in.
PREDICTION = "a message the app predicts"


def test_an_empty_composer_showing_a_prediction_takes_the_prompt(app, capsys):
    app.page.prediction = PREDICTION
    assert ask.main([PROMPT]) == 0
    assert app.page.typed == [PROMPT]
    assert app.page.inserted == [(None, PROMPT)]


def test_a_draft_is_refused_with_a_prediction_set(app, capsys):
    # Reading the widget as nothing hides no draft: the draft is document.
    stored = _owner(app)
    app.page.prediction = PREDICTION
    app.page.composer = DRAFT
    _refused_with_nothing_sent(app, capsys, stored, "already holds text",
                               composer=DRAFT)
    assert app.page.inserted == []


def test_a_cleanup_reads_the_prediction_back_as_an_empty_composer(app, capsys):
    # No button by the last look: the prompt is deleted, the composer is
    # empty again and the prediction shows; that is "cleared".
    app.page.prediction = PREDICTION
    app.page.button_after = ask.SEND_TRIES
    assert ask.main([PROMPT]) == 8
    err = capsys.readouterr().err
    assert "no enabled send button" in err
    assert "did not come out empty" not in err
    assert app.page.composer == "" and app.page.typed == []


def test_a_prediction_shown_only_after_the_deletion_reads_as_cleared(app, capsys):
    # The cleanup's own read on its own: no prediction while the composer is
    # empty before the insertion, so the insertion goes in as it did at the
    # base; the app has one to show by the time the deletion leaves the
    # composer empty again, and shows it there. The base read the widget's
    # text after the deletion and reported "not cleared".
    app.page.button_after = ask.SEND_TRIES
    app.page.after_insert = _once(
        lambda page: setattr(page, "prediction", PREDICTION))
    assert ask.main([PROMPT]) == 8
    err = capsys.readouterr().err
    assert app.page.inserted == [(None, PROMPT)], "the insertion went in"
    assert "no enabled send button" in err
    assert "did not come out empty" not in err
    assert app.page.composer == "" and app.page.typed == []


@pytest.mark.parametrize("button_after", [0, 1, ask.SEND_TRIES],
                         ids=["button-ready", "button-renders", "no-button"])
def test_a_draft_that_replaces_the_prompt_is_neither_sent_nor_deleted(
        app, capsys, button_after):
    # Finding 7:3: between the insertion and the click the composer comes to
    # hold the owner's draft instead of the prompt, the page otherwise
    # unchanged. The round-6 send clicked on any text and sent the draft, or,
    # with no button, emptied the composer and deleted it.
    stored = _owner(app)
    app.page.button_after = button_after
    app.page.after_insert = _once(lambda page: setattr(page, "composer", DRAFT))
    captured = _refused_with_nothing_sent(app, capsys, stored,
                                          "other than the prompt", composer=DRAFT)
    assert "left as it is" in captured.err


def test_a_composer_that_takes_part_of_the_prompt_is_not_sent(app, capsys):
    stored = _owner(app)
    app.page.after_insert = _once(
        lambda page: setattr(page, "composer", PROMPT[:10]))
    _refused_with_nothing_sent(app, capsys, stored, "other than the prompt",
                               composer=PROMPT[:10])


# --- round 8: a selection runs the focus handler too (d-ah-20261011-121027) --
# Finding 8:1: selecting into the composer when it has no focus focuses it
# (MDN, Selection and input focus), so the selection a step makes before it
# inserts or deletes runs the page's focus handler as e.focus() does. Each
# step proves the page again after that selection, and for a deletion finds
# exactly its prompt, before it writes or deletes anything.

def _blur(page):
    # A handler, or the owner, moves focus off the composer.
    page.active_el = None


ON_SELECT = [
    lambda page: page.replace_document("c-owner", DRAFT),
    _owner_draft_on_focus,
    lambda page: setattr(page, "composer", DRAFT),
]
ON_SELECT_IDS = ["document-replaced", "route-moved", "draft-restored"]


@pytest.mark.parametrize("on_select", ON_SELECT, ids=ON_SELECT_IDS)
def test_a_focus_handler_run_by_the_insertions_selection_overwrites_no_draft(
        app, capsys, on_select):
    # The focus handler moves focus away; the step's selection then focuses
    # the composer again, and that handler shows the owner's draft. The
    # round-7 step inserted over it.
    stored = _owner(app)
    app.page.after_focus = _once(_blur)
    app.page.after_select = _once(on_select)
    _refused_with_nothing_sent(app, capsys, stored, "before the prompt was typed",
                               composer=DRAFT)
    assert app.page.inserted == [], "nothing was typed anywhere"


@pytest.mark.parametrize("on_select", ON_SELECT, ids=ON_SELECT_IDS)
def test_a_focus_handler_run_by_the_no_button_cleanup_deletes_no_draft(
        app, capsys, on_select):
    # No send button by the last look: the step selects the composer, which
    # lost focus after the insertion, to empty it. The selection's focus
    # handler shows the owner's draft; the round-7 step deleted it.
    stored = _owner(app)
    app.page.button_after = ask.SEND_TRIES
    app.page.after_insert = _once(_blur)
    app.page.after_select = _once(on_select)
    _refused_with_nothing_sent(app, capsys, stored, "before the prompt was sent",
                               composer=DRAFT)


@pytest.mark.parametrize("on_select", ON_SELECT, ids=ON_SELECT_IDS)
def test_a_focus_handler_run_by_the_abandon_step_deletes_no_draft(
        app, capsys, on_select):
    # The insertion's answer is lost, so the step after it takes the prompt
    # back out, selecting the unfocused composer first; that selection's
    # focus handler shows the owner's draft.
    stored = _owner(app)
    app.page.unreadable.add("send_guard_insert")
    app.page.after_insert = _once(_blur)
    app.page.after_select = _once(on_select)
    _refused_with_nothing_sent(app, capsys, stored, "was lost", composer=DRAFT)


@pytest.mark.parametrize("on_select", ON_SELECT, ids=ON_SELECT_IDS)
def test_a_focus_handler_run_by_the_abandon_after_a_lost_send_deletes_no_draft(
        app, capsys, on_select):
    # The send step's answer is lost before any click (no button yet): exit
    # 9, may have sent. The abandon step's selection runs the focus handler,
    # which shows the owner's draft; it is left as it is.
    stored = _owner(app)
    app.page.unreadable.add("send_guard_send")
    app.page.button_after = 1
    app.page.after_insert = _once(_blur)
    app.page.after_select = _once(on_select)
    rc = ask.main([PROMPT])
    captured = capsys.readouterr()
    assert app.page.composer == DRAFT, "the composer is left as it was"
    assert app.page.typed == [] and app.issued() == []
    assert app.account.conversations["c-owner"] == stored
    assert app.page.guard is None
    assert rc == 9 and captured.out == "", captured.err
    assert "may have sent" in captured.err


@pytest.mark.parametrize("step", ["insert", "no-button", "abandon"])
def test_a_route_moved_by_a_selections_handler_is_proved_not_just_read(
        app, capsys, step):
    # The handler moves the route and leaves the composer's text as it was:
    # empty before the insertion, exactly the prompt before a cleanup. Only
    # the proof after the selection sees it, and nothing is then typed into
    # or deleted from the composer of the conversation the window moved to.
    stored = _owner(app)
    if step == "insert":
        app.page.after_focus = _once(_blur)
    else:
        app.page.after_insert = _once(_blur)
    if step == "no-button":
        app.page.button_after = ask.SEND_TRIES
    if step == "abandon":
        app.page.unreadable.add("send_guard_insert")
    app.page.after_select = _once(lambda page: page.route_to("c-owner"))
    _refused_with_nothing_sent(
        app, capsys, stored,
        "was lost" if step == "abandon" else "no longer the empty new chat",
        composer="" if step == "insert" else PROMPT)
    assert app.page.inserted == ([] if step == "insert" else [(None, PROMPT)])


def test_a_selection_into_the_focused_composer_runs_no_handler(app, capsys):
    # The ordinary send: the composer has focus from e.focus(), so the
    # insertion's selection runs no handler, and the no-button cleanup's
    # selection none either.
    app.page.button_after = ask.SEND_TRIES
    app.page.after_select = lambda page: pytest.fail("a handler ran")
    assert ask.main([PROMPT]) == 8
    assert app.page.composer == "" and app.page.typed == []


# --- round 9: a selection's handler can move the selection itself -----------
# Finding 9:2: a focus handler run by the step's selection moves the range to
# another editor on the page, or to a caret, and leaves the composer and the
# snapshot as they were, so every proof holds; execCommand edits wherever the
# selection is. Right before each command the step reads the live Selection:
# one range, both ends inside the proven composer, and for a deletion exactly
# its contents; otherwise it writes and deletes nothing.

def _selection_moved(to):
    def hook(page):
        page.selection_to = to
    return hook


def _selection_case(app, step, to):
    stored = _owner(app)
    app.page.other_editor = DRAFT
    if step == "insert":
        app.page.after_focus = _once(_blur)
    else:
        app.page.after_insert = _once(_blur)
    if step == "no-button":
        app.page.button_after = ask.SEND_TRIES
    if step == "abandon-insert":
        app.page.unreadable.add("send_guard_insert")
    if step == "abandon-send":
        app.page.unreadable.add("send_guard_send")
        app.page.button_after = 1
    app.page.after_select = _once(_selection_moved(to))
    return stored


@pytest.mark.parametrize("step", ["insert", "no-button", "abandon-insert"])
def test_a_selection_moved_to_another_editor_is_neither_typed_nor_deleted_into(
        app, capsys, step):
    # The round-8 insertion typed the prompt over the other editor's draft,
    # and the round-8 cleanups deleted it.
    stored = _selection_case(app, step, "other")
    why = {"insert": "selection is not on the composer",
           "no-button": "selection is not on the composer",
           "abandon-insert": "was lost"}[step]
    _refused_with_nothing_sent(app, capsys, stored, why,
                               composer="" if step == "insert" else PROMPT,
                               other=DRAFT)
    assert [t for into, t in app.page.inserted if into == "other"] == []


def test_a_selection_moved_to_another_editor_by_the_abandon_after_a_lost_send(
        app, capsys):
    stored = _selection_case(app, "abandon-send", "other")
    rc = ask.main([PROMPT])
    captured = capsys.readouterr()
    assert app.page.other_editor == DRAFT, "the other editor's draft is kept"
    assert app.page.composer == PROMPT, "unproved, the prompt is left"
    assert app.page.typed == [] and app.issued() == []
    assert app.account.conversations["c-owner"] == stored
    assert app.page.guard is None
    assert rc == 9 and "may have sent" in captured.err, captured.err


@pytest.mark.parametrize("step", ["no-button", "abandon-insert", "abandon-send"])
def test_a_selection_moved_to_a_caret_is_not_deleted_from(app, capsys, step):
    # A deletion needs the range to be exactly the composer's contents: from a
    # caret, the round-8 cleanups deleted one character of the prompt and
    # left the rest.
    _selection_case(app, step, "caret")
    rc = ask.main([PROMPT])
    capsys.readouterr()
    assert app.page.composer == PROMPT, "nothing was deleted"
    assert rc == (9 if step == "abandon-send" else 8)


def test_a_caret_inside_the_empty_composer_still_takes_the_prompt(app, capsys):
    # An insertion needs only one range inside the composer: a handler that
    # leaves a caret in the empty composer does not stop the send.
    app.page.after_focus = _once(_blur)
    app.page.after_select = _once(_selection_moved("caret"))
    assert ask.main([PROMPT]) == 0
    assert app.page.typed == [PROMPT]


@pytest.mark.parametrize("to", ["none", "split", "split-back", "two"])
@pytest.mark.parametrize("step", ["insert", "no-button"])
def test_a_selection_taken_away_writes_and_deletes_nothing(app, capsys, step,
                                                           to):
    # Taken away, stretched between the composer and the other editor either
    # way, or a second range added in the other editor.
    _selection_case(app, step, to)
    _refused_with_nothing_sent(app, capsys, _owner(app),
                               "selection is not on the composer",
                               composer="" if step == "insert" else PROMPT,
                               other=DRAFT)


@pytest.mark.parametrize("to, cleared, why", [
    (None, True, None), ("other", False, "not selected"),
    ("caret", False, "not selected")])
def test_the_abandon_step_answers_whether_it_emptied_the_composer(to, cleared,
                                                                  why):
    # The step's own JavaScript, on its own: the composer, unfocused, holds
    # the prompt; the selection's focus handler moves the selection (or not).
    page = {"snapshot": "S", "guard": {"token": "T", "armed": "S"},
            "composer": {"id": 1, "text": PROMPT}, "active": None,
            "other": DRAFT, "selection": None, "button": False}
    posts = {"0": dict(page, active=1, selection=to)}
    done = STEPS.run(ask._js_abandon("T", PROMPT), page, posts)
    assert done["events"] == ["select"]
    assert json.loads(done["answer"]) == {"send_guard_abandon": True, "ok": True,
                                          "cleared": cleared, "why": why}
    assert done["composer"] == ("" if cleared else PROMPT)
    assert done["other"] == DRAFT and not done["record"]


def test_a_deletion_the_composer_does_not_take_is_reported(app, capsys):
    # After the command the step reads the composer again: here it still
    # holds the prompt, and the refusal says so.
    stored = _owner(app)
    app.page.button_after = ask.SEND_TRIES
    app.page.refuse_delete = True
    _refused_with_nothing_sent(app, capsys, stored, "did not come out empty",
                               composer=PROMPT)


@pytest.mark.parametrize("hook", ["after_check", "after_insert"])
def test_a_refusal_leaves_no_send_record_on_the_page(app, capsys, hook):
    # Finding 6:4: the step that refuses removes the record in its own
    # evaluation, so nothing is left to cancel the owner's input.
    _owner(app)
    setattr(app.page, hook, _once(lambda page: page.route_to("c-owner")))
    assert ask.main([PROMPT]) == 8
    assert app.page.guard is None


def test_a_page_that_is_no_new_chat_is_never_armed(app, capsys):
    app.account.conversations["c-owner"] = []
    app.page = StandInPage(app.account, conv="c-owner")
    assert ask.main([PROMPT]) == 8
    assert app.page.guard is None


def test_a_clean_send_leaves_no_guard_armed(app, capsys):
    assert ask.main([PROMPT]) == 0
    assert app.page.guard is None


def test_a_turn_that_appears_after_the_claim_is_refused_before_typing(app, capsys,
                                                                      tmp_path):
    # Clean when claimed; the owner types into the window while the run reads
    # the model picker. The check right before typing sees it.
    app.page.on_model_read = lambda page: page.add_turn("the owner's question")
    assert ask.main(["--meta", str(tmp_path / "m.json"), PROMPT]) == 8
    assert "carries turns" in capsys.readouterr().err
    assert app.page.typed == [] and app.issued() == []


def test_a_temporary_chat_page_is_refused_before_typing(app, capsys):
    app.page.temporary = True
    assert ask.main([PROMPT]) == 8
    assert "temporary chat" in capsys.readouterr().err
    assert app.page.typed == [] and app.issued() == []


# --- refused after the send: the conversation is not a new one-prompt chat ---

def test_a_reused_id_is_refused_after_the_send(app, capsys):
    app.issue("c-old")
    app.account.ids = ["c-old"]
    assert ask.main([PROMPT]) == 9
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "c-old was issued before" in captured.err
    assert app.page.typed == [PROMPT]
    assert app.issued() == ["c-old"], "nothing was issued a second time"


def test_a_second_prompt_after_the_sends_own_is_the_owners(app, capsys):
    # Until 2026-10-13 this was refused ("holds 2 prompts"); a prompt after
    # the send's own, first one is the owner's turn (send_turn).
    app.page.after_send = lambda page: page.add_turn("a second prompt")
    assert ask.main([PROMPT]) == 0
    assert capsys.readouterr().out == "c-0001\n"
    assert app.issued() == ["c-0001"]


def test_an_earlier_turn_the_page_does_not_render_is_refused(app, capsys):
    # Finding 3:2: the page renders one turn, the prompt this send typed,
    # but the conversation's graph holds an earlier turn above it. The
    # graph is the evidence, so the send is refused.
    def hidden_earlier_turn(page):
        page.account.conversations[page.conv].insert(0, {
            "key": "k0", "user": "an earlier prompt",
            "assistant": "an earlier reply"})
        page.account.touch(page.conv)
    app.page.after_send = hidden_earlier_turn
    assert ask.main([PROMPT]) == 9
    captured = capsys.readouterr()
    assert app.page.state()["user_turns"] == 1, "the page shows one turn"
    assert captured.out == ""
    assert "holds 2 prompts on its selected branch" in captured.err
    assert app.issued() == []


def test_a_conversation_holding_another_prompt_is_refused(app, capsys):
    def swapped(page):
        page.account.conversations[page.conv][-1]["user"] = (
            "something nobody here typed")
    app.page.after_send = swapped
    assert ask.main([PROMPT]) == 9
    assert "not the prompt this send typed" in capsys.readouterr().err
    assert app.issued() == []


def test_a_conversation_with_no_id_issues_nothing(app, capsys):
    def unsaved(page):
        page.conv = None
        page.href = cdp.MAIN_URL
    app.page.after_send = unsaved
    assert ask.main([PROMPT]) == 9
    captured = capsys.readouterr()
    assert captured.out == "" and "no saved id" in captured.err
    assert app.issued() == []


def test_an_answer_the_server_has_not_finished_issues_nothing(app, capsys):
    # The page shows the reply settled, but the graph's final answer is
    # still in progress on every read: no finished answer, no id.
    def unfinished(page):
        page.account.conversations[page.conv][-1]["status"] = "in_progress"
    app.page.after_send = unfinished
    assert ask.main([PROMPT]) == 9
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "in_progress, not finished_successfully" in captured.err
    assert app.issued() == []


def test_a_stream_the_server_finishes_after_the_page_settles_is_issued(app, capsys):
    # The page settles before the server reports COMPLETE; the check asks
    # again until it does, and only then issues the id.
    def streaming_server(page):
        page.account.streams[page.conv] = "IS_STREAMING"

        def complete_later(account, route, conv, n):
            if n == 7:
                account.streams[conv] = "COMPLETE"
        page.account.on_request = complete_later
    app.page.after_send = streaming_server
    assert ask.main([PROMPT]) == 0
    assert capsys.readouterr().out == "c-0001\n"
    assert app.issued() == ["c-0001"]


def test_a_stream_that_never_completes_issues_nothing(app, capsys):
    def streaming_server(page):
        page.account.streams[page.conv] = "IS_STREAMING"
    app.page.after_send = streaming_server
    assert ask.main([PROMPT]) == 9
    captured = capsys.readouterr()
    assert captured.out == "" and "'IS_STREAMING', not COMPLETE" in captured.err
    assert app.issued() == []


def test_a_reply_still_streaming_at_the_timeout_issues_nothing(app, capsys,
                                                              monkeypatch, tmp_path):
    # --timeout bounds the whole send: the reply's wait is what is left of
    # it, ending early enough for the reads that report the reply.
    clock = [1000.0]
    monkeypatch.setattr(ask.time, "monotonic", lambda: clock[0])

    def streaming(page):
        page.streaming = True
        real = page.state

        def slow():
            clock[0] += 1        # each read costs less than the 3 s report reserve
            return real()
        page.state = slow
    app.page.after_send = streaming
    meta = tmp_path / "meta.json"
    monkeypatch.setattr(ask.sys, "argv", ["ask.py", "--timeout", "60", "--meta",
                                          str(meta), PROMPT])
    assert ask.run() == 5
    captured = capsys.readouterr()
    assert captured.out == "", "no id is printed before the reply settles"
    assert app.issued() == [] and not meta.exists()
    assert "TIMEOUT after 60s; the reply had not settled" in captured.err
    assert "c-0001 exists on the account unissued" in captured.err
    assert "chatgpt-app: stage reply" in captured.err
    assert captured.err.splitlines()[-1] == f"NEXT: {ask.NEXT_MOVE[5]}"
    # Unissued means unfetchable.
    assert ask.main(["fetch", "c-0001"]) == 10


# --- fetch: one finished snapshot, by issued id only -------------------------

def _turn(key, user, assistant, update_time):
    return {"user": user, "assistant": assistant, "user_id": f"{key}-u",
            "assistant_id": f"{key}-a", "turn_exchange_id": key,
            "update_time": update_time}


def test_fetch_returns_the_conversation_under_its_issued_id(app, capsys):
    assert ask.main([PROMPT]) == 0
    conv = capsys.readouterr().out.strip()
    # The owner later types into the shown conversation; the fetch returns it
    # (d-ah-20261010-160723).
    app.account.conversations[conv].append(
        {"key": "k2", "user": "owner follow-up", "assistant": "owner reply"})
    app.account.touch(conv)
    assert ask.main(["fetch", conv]) == 0
    got = json.loads(capsys.readouterr().out)
    assert got == {"conversation_id": conv, "settled": True, "turns": [
        _turn("k1", PROMPT, f"reply to: {PROMPT}", 1001.0),
        _turn("k2", "owner follow-up", "owner reply", 1002.0)]}
    # Read through the request service: the conversation was never opened.
    assert cdp.CONVERSATION_URL + conv not in app.page.navigations


def _long_conversation(app, count=6):
    app.issue("c-long")
    turns = [{"key": f"k{n}", "user": f"question {n}", "assistant": f"answer {n}"}
             for n in range(1, count + 1)]
    app.account.conversations["c-long"] = turns
    return [_turn(t["key"], t["user"], t["assistant"], 1000.0 + n)
            for n, t in enumerate(turns, 1)]


def test_fetch_reads_two_equal_brackets_around_the_graph(app, capsys):
    # Twelve turns, of which a page would render four: all twelve come from
    # the graph, read between two brackets that agree.
    whole = _long_conversation(app, 12)
    assert ask.main(["fetch", "c-long"]) == 0
    got = json.loads(capsys.readouterr().out)
    assert got["turns"] == whole and got["settled"] is True
    assert app.account.requests == [
        (ask.GRAPH_ROUTE, "c-long"), (ask.STREAM_ROUTE, "c-long"),
        (ask.GRAPH_ROUTE, "c-long"),
        (ask.GRAPH_ROUTE, "c-long"), (ask.STREAM_ROUTE, "c-long")]


def _rate_limit(retry_after=0):
    return {"error": "the app request failed: Error (HTTP 429)",
            "status": 429, "retry_after": retry_after}


@pytest.mark.parametrize("at", [1, 2, 3, 4, 5])
def test_rate_limited_send_read_retries_and_issues_once(app, capsys, at):
    app.account.read_failures[at] = _rate_limit()
    assert ask.main([PROMPT]) == 0
    assert capsys.readouterr().out == "c-0001\n"
    assert app.issued() == ["c-0001"] and app.account.made == 1
    assert app.page.typed == [PROMPT]
    assert len(app.account.requests) == 6


def test_rate_limit_until_send_deadline_is_timeout_and_never_resends(
        app, monkeypatch, capsys):
    app.account.read_failures = dict.fromkeys(range(1, 100), _rate_limit(300))
    now = [0.0]
    monkeypatch.setattr(ask.time, "monotonic", lambda: now[0])
    monkeypatch.setattr(ask.time, "sleep", lambda seconds: now.__setitem__(
        0, now[0] + seconds))
    assert ask.main(["--timeout", "120", PROMPT]) == 5
    captured = capsys.readouterr()
    assert captured.out == "" and app.issued() == []
    assert "check stage" in captured.err and "the prompt was sent" in captured.err
    assert app.account.made == 1 and app.page.typed == [PROMPT]
    assert len(app.account.requests) == 1


def test_mismatch_after_rate_limit_is_still_exit_9(app, capsys):
    app.account.read_failures[1] = _rate_limit()
    app.page.after_send = lambda page: page.account.conversations[
        page.conv][0].update(user="changed")
    assert ask.main([PROMPT]) == 9
    captured = capsys.readouterr()
    assert captured.out == "" and app.issued() == []
    assert "its first is not the prompt this send typed" in captured.err
    assert app.account.made == 1


@pytest.mark.parametrize("at", [1, 2, 3, 4, 5])
def test_fetch_retries_rate_limit_without_sending(app, capsys, at):
    whole = _long_conversation(app)
    app.account.read_failures[at] = _rate_limit(12)
    assert ask.main(["fetch", "c-long"]) == 0
    assert json.loads(capsys.readouterr().out)["turns"] == whole
    assert app.account.made == 0 and app.page.typed == []


def test_fetch_read_retry_uses_its_timeout(app, monkeypatch, capsys):
    _long_conversation(app)
    app.account.read_failures = dict.fromkeys(range(1, 100), _rate_limit(300))
    now = [0.0]
    monkeypatch.setattr(ask.time, "monotonic", lambda: now[0])
    monkeypatch.setattr(ask.time, "sleep", lambda seconds: now.__setitem__(
        0, now[0] + seconds))
    assert ask.main(["--timeout", "10", "fetch", "c-long"]) == 1
    captured = capsys.readouterr()
    assert captured.out == "" and "timeout" in captured.err.lower()
    assert now[0] == 10 and len(app.account.requests) == 1
    assert app.account.made == 0


def _fails_closed(app, capsys, command=("fetch",)):
    assert ask.main(list(command) + ["c-long"]) == 1
    captured = capsys.readouterr()
    assert captured.out == "", "nothing on stdout when the snapshot is not proven"
    return captured.err


@pytest.mark.parametrize("at", [2, 3, 4])
def test_an_update_time_that_moves_between_the_brackets_returns_nothing(
        app, capsys, at):
    _long_conversation(app)

    def edited(account, route, conv, n):
        if n == at:
            account.touch(conv)
    app.account.on_request = edited
    assert "changed while it was read" in _fails_closed(app, capsys)


def test_a_current_node_that_moves_between_the_brackets_returns_nothing(app, capsys):
    # A regenerated answer under the same update_time: only current_node moves.
    _long_conversation(app)

    def regenerated(account, route, conv, n):
        if n == 4:
            account.conversations[conv][-1]["key"] = "k99"
    app.account.on_request = regenerated
    assert "changed while it was read" in _fails_closed(app, capsys)


@pytest.mark.parametrize("start, flip_at, flip_to", [
    ("IS_STREAMING", None, None),       # streaming throughout
    ("FAILURE", None, None),
    ("IS_STREAMING", 3, "COMPLETE"),    # finished after the first bracket
    ("COMPLETE", 5, "IS_STREAMING"),    # a new stream by the second bracket
], ids=["streaming", "failure", "complete-after", "streaming-after"])
def test_a_stream_that_is_not_complete_at_both_brackets_returns_nothing(
        app, capsys, start, flip_at, flip_to):
    _long_conversation(app)
    app.account.streams["c-long"] = start

    def flipped(account, route, conv, n):
        if n == flip_at:
            account.streams[conv] = flip_to
    app.account.on_request = flipped
    assert "not COMPLETE" in _fails_closed(app, capsys)


def test_an_unfinished_answer_on_the_branch_returns_nothing(app, capsys):
    _long_conversation(app)
    app.account.conversations["c-long"][2]["status"] = "in_progress"
    assert "k3-a on the selected path is in_progress" in _fails_closed(app, capsys)


def test_a_prompt_edited_away_is_not_returned(app, capsys):
    # The owner edited turn 3's prompt: the old prompt and its answer stay in
    # the graph as a sibling, and current_node does not lead through them.
    whole = _long_conversation(app)
    app.account.conversations["c-long"][2]["branch"] = "the edited-away prompt"
    assert ask.main(["fetch", "c-long"]) == 0
    out = capsys.readouterr().out
    assert json.loads(out)["turns"] == whole
    assert "edited-away" not in out


def _drop(*path):
    def edit(graph):
        node = graph
        for key in path[:-1]:
            node = node[key] if not callable(key) else key(graph)
        del node[path[-1]]
    return edit


def _last_answer(graph):
    return graph["mapping"][graph["current_node"]]["message"]


@pytest.mark.parametrize("edit", [
    _drop("update_time"),
    _drop("current_node"),
    _drop("mapping"),
    _drop("conversation_id"),
    lambda g: g["mapping"]["k2-u"].pop("children"),
    lambda g: g["mapping"]["k2-u"].pop("parent"),
    lambda g: g["mapping"]["k2-c"].pop("message"),
    lambda g: _last_answer(g).pop("status"),
    lambda g: _last_answer(g).pop("end_turn"),
    lambda g: _last_answer(g).pop("channel"),
    lambda g: _last_answer(g).pop("author"),
    lambda g: g["mapping"]["k1-u"]["message"]["content"].pop("parts"),
    lambda g: _last_answer(g)["content"].update(content_type="multimodal_text"),
    lambda g: g.update(update_time="1000"),
    lambda g: g["mapping"].pop("k3-t"),
    lambda g: g["mapping"]["k3-c"]["children"].clear(),
], ids=["update_time", "current_node", "mapping", "conversation_id",
        "children", "parent", "message", "status", "end_turn", "channel",
        "author", "parts", "content_type", "update_time-type", "node",
        "child-link"])
def test_a_missing_or_reshaped_field_returns_nothing(app, capsys, edit):
    _long_conversation(app)
    app.account.edit = edit
    _fails_closed(app, capsys)


def test_a_stream_status_without_its_field_returns_nothing(app, capsys,
                                                           monkeypatch):
    _long_conversation(app)
    real = Account.request

    def no_status(account, route, conv):
        got = real(account, route, conv)
        if route == ask.STREAM_ROUTE:
            got = {"body": {"state": "COMPLETE"}}
        return got
    monkeypatch.setattr(Account, "request", no_status)
    assert "no status string" in _fails_closed(app, capsys)


def test_a_turn_without_a_final_answer_returns_nothing(app, capsys):
    _long_conversation(app)

    def no_final(graph):
        _last_answer(graph)["end_turn"] = False
    app.account.edit = no_final
    assert "has no final answer" in _fails_closed(app, capsys)


def test_a_request_service_that_is_not_there_returns_nothing(app, capsys,
                                                             monkeypatch):
    # No DOM fallback: the request service's error is the fetch's.
    _long_conversation(app)
    monkeypatch.setattr(Account, "request", lambda *a: {
        "error": "the app request module was found 0 times, not once"})
    assert "found 0 times" in _fails_closed(app, capsys)


def test_read_all_is_the_same_snapshot(app, capsys, tmp_path):
    _long_conversation(app, 6)
    meta = tmp_path / "meta.json"
    assert ask.main(["read", "--all", "--meta", str(meta), "c-long"]) == 0
    text = capsys.readouterr().out
    assert text.startswith("===== turn 1: user =====\nquestion 1\n\n"
                           "===== turn 1: assistant =====\nanswer 1\n\n")
    assert text.rstrip().endswith("===== turn 6: assistant =====\nanswer 6")
    assert json.loads(meta.read_text())["user_turns"] == 6
    assert app.page.navigations == [], "the snapshot is not the viewer's DOM"


def test_read_all_returns_nothing_when_the_snapshot_is_not_proven(app, capsys):
    _long_conversation(app)
    app.account.streams["c-long"] = "IS_STREAMING"
    assert "not COMPLETE" in _fails_closed(app, capsys, ("read", "--all"))


@pytest.mark.parametrize("command", [["fetch"], ["show"]])
def test_fetch_and_show_refuse_a_meta_path_they_never_write(app, capsys,
                                                            tmp_path, command):
    app.issue("c-0001")
    meta = tmp_path / "meta.json"
    assert ask.main(command + ["--meta", str(meta), "c-0001"]) == 2
    assert not meta.exists() and app.page.navigations == []


@pytest.mark.parametrize("command", [["fetch"], ["read"], ["read", "--all"],
                                     ["show"]])
def test_an_unissued_id_is_refused_before_anything_is_touched(app, capsys, command):
    app.account.conversations["c-foreign"] = [
        {"key": "k1", "user": "the owner's private question", "assistant": "x"}]
    app.touched.clear()
    assert ask.main(command + ["c-foreign"]) == 10
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "c-foreign was not issued by this script" in captured.err
    assert app.page.navigations == [] and app.touched == []


@pytest.mark.parametrize("extra", [["--window", "W1"], ["--all"]])
def test_fetch_takes_no_selector_but_the_id(app, capsys, extra):
    app.issue("c-0001")
    assert ask.main(["fetch"] + extra + ["c-0001"]) == 2
    assert app.page.navigations == []


# --- no route types into an existing conversation ----------------------------

@pytest.mark.parametrize("argv", [
    ["--continue", "--window", "W1", PROMPT],
    ["--continue", PROMPT],
    ["--temporary", PROMPT],
])
def test_continue_and_temporary_are_gone(app, capsys, argv):
    assert ask.main(argv) == 2
    assert "is removed" in capsys.readouterr().err
    assert app.page.typed == [] and app.issued() == []


def test_a_named_window_holding_a_conversation_is_not_typed_into(app, capsys,
                                                                 monkeypatch):
    # The owner's own window (not a managed worker) holding a conversation:
    # naming it is refused, never reset and never typed into.
    monkeypatch.setattr(ask, "port_alive", lambda port=None: port == ask.PORT)
    monkeypatch.setattr(ask, "chat_targets", lambda port: (
        [{"id": "OWN1", "url": app.page.href}] if port == ask.PORT else []))
    monkeypatch.setattr(ask, "find_window", lambda w: (ask.PORT, {"id": "OWN1"}))
    app.page.add_turn("the owner's thread")
    assert ask.main(["--window", "OWN1", PROMPT]) == 1
    assert "never typed into" in capsys.readouterr().err
    assert app.page.typed == [] and app.page.navigations == []


# --- round 4: the whole tree, a positive empty chat, the exact prompt --------

def _detach(key):
    """The node `key` becomes a second root: its parent is null."""
    def edit(graph):
        mapping = graph["mapping"]
        mapping[mapping[key]["parent"]]["children"].remove(key)
        mapping[key]["parent"] = None
    return edit


def _set(key, field, value):
    def edit(graph):
        graph["mapping"][key][field] = value
    return edit


def _rekey(old, new):
    """The node stored under `old` moves to mapping key `new`, and every link
    names `new`: only the node's own id still says `old`."""
    def edit(graph):
        mapping = graph["mapping"]
        node = mapping[new] = mapping.pop(old)
        siblings = mapping[node["parent"]]["children"]
        siblings[siblings.index(old)] = new
        for child in node["children"]:
            mapping[child]["parent"] = new
    return edit


def _reparent(key, parent):
    """The node `key` names `parent`, and its old parent no longer lists it."""
    def edit(graph):
        mapping = graph["mapping"]
        mapping[mapping[key]["parent"]]["children"].remove(key)
        mapping[key]["parent"] = parent
    return edit


def _loop(graph):
    # Two nodes that are each other's parent, off the root.
    graph["mapping"]["x1"] = {"id": "x1", "message": None, "parent": "x2",
                              "children": ["x2"]}
    graph["mapping"]["x2"] = {"id": "x2", "message": None, "parent": "x1",
                              "children": ["x1"]}


def _meta(key, **fields):
    def edit(graph):
        graph["mapping"][key]["message"]["metadata"] = fields
    return edit


@pytest.mark.parametrize("edit, why", [
    # Finding 4:1: the last prompt's parent is null, so the path from
    # current_node stops at it and five earlier turns are left out.
    (_detach("k6-u"), "2 roots"),
    # The same, with the old parent still listing it.
    (_set("k6-u", "parent", None), "does not name it as parent"),
    (_set("root", "message", _message("root", "system", "")), "carries a message"),
    (lambda g: g["mapping"]["k3-a"]["children"].append("k9-x"),
     "does not name it as parent"),
    (_reparent("k4-c", "k9-missing"), "parent the mapping does not hold"),
    (_loop, "loop"),
    (lambda g: g.update(current_node="k5-a"), "not a leaf"),
    (lambda g: g.update(current_node="k9-missing"), "not in the mapping"),
    # Finding 4:4: a mapping key that is not its node's or message's id.
    (_rekey("k2-c", "k2-other"), "missing or reshaped"),
    (lambda g: g["mapping"]["k2-c"]["message"].update(id="k2-other"),
     "message whose id is not k2-c"),
], ids=["second-root", "null-parent-still-listed", "root-message",
        "child-without-parent", "missing-parent", "loop", "inner-current",
        "unknown-current", "key-not-node-id", "key-not-message-id"])
def test_a_graph_that_is_not_one_whole_tree_returns_nothing(app, capsys, edit, why):
    _long_conversation(app)
    app.account.edit = edit
    assert why in _fails_closed(app, capsys)


def test_read_all_refuses_a_last_prompt_with_a_null_parent(app, capsys):
    _long_conversation(app)
    app.account.edit = _detach("k6-u")
    assert "2 roots" in _fails_closed(app, capsys, ("read", "--all"))


def test_a_sent_prompt_detached_from_earlier_turns_is_refused(app, capsys):
    # Finding 4:1 at the send: the conversation holds an earlier turn, and
    # the prompt this send typed has a null parent, so the path from
    # current_node holds one prompt. The graph is two trees: refused.
    def detached_after_earlier_turn(page):
        page.account.conversations[page.conv].insert(0, {
            "key": "k0", "user": "an earlier prompt",
            "assistant": "an earlier reply"})
        page.account.touch(page.conv)
        page.account.edit = _detach("k1-u")
    app.page.after_send = detached_after_earlier_turn
    assert ask.main([PROMPT]) == 9
    captured = capsys.readouterr()
    assert captured.out == "" and "2 roots" in captured.err
    assert app.issued() == []


@pytest.mark.parametrize("edit, why", [
    (_meta("k3-u"), "prompt k3-u has no turn_exchange_id"),
    (_meta("k3-u", turn_exchange_id=""), "prompt k3-u has no turn_exchange_id"),
    (_meta("k3-a"), "answer k3-a does not carry its prompt's turn_exchange_id"),
    (_meta("k3-a", turn_exchange_id="k4"),
     "answer k3-a does not carry its prompt's turn_exchange_id"),
    (_meta("k4-u", turn_exchange_id="k3"), "repeats an earlier turn's"),
], ids=["prompt-missing", "prompt-empty", "answer-missing", "answer-other",
        "prompt-repeated"])
def test_a_turn_without_one_exchange_id_returns_nothing(app, capsys, edit, why):
    _long_conversation(app)
    app.account.edit = edit
    assert why in _fails_closed(app, capsys)


def _owner_conversation_unkeyed(page):
    """The owner opened a conversation in this window by clicking its row:
    the URL kept the new-chat route and the sidebar row carries no key, so
    only the rendered turns say it is not an empty chat."""
    page.account.conversations["c-owner"] = [
        {"key": "k1", "user": "the owner's question", "assistant": "x"}]
    page.conv, page.href, page.highlighted = "c-owner", cdp.MAIN_URL, False
    page.turns = [dict(t) for t in page.account.conversations["c-owner"]]


def _state_without(field):
    def fails(page):
        st = page.state()
        del st[field]
        return json.dumps(st)
    return fails


def _state_with(field, value):
    def fails(page):
        st = page.state()
        st[field] = value
        return json.dumps(st)
    return fails


def test_an_existing_conversation_with_no_visible_id_is_refused_by_its_turns(
        app, capsys, monkeypatch):
    # The control for the next test: with the state read, the turns refuse.
    _owner_conversation_unkeyed(app.page)
    monkeypatch.setattr(ask, "_claim_from", _clean_claim(app))
    assert ask.main([PROMPT]) == 8
    assert "carries turns" in capsys.readouterr().err
    assert app.page.typed == [] and app.issued() == []


@pytest.mark.parametrize("fails", [
    lambda page: {"error": "TypeError: reading 'getAttribute'"},
    lambda page: None,
    lambda page: "not json",
    lambda page: json.dumps([]),
], ids=["exception", "no-value", "not-json", "not-object"])
def test_a_failed_page_state_query_refuses_before_typing(app, capsys, monkeypatch,
                                                         fails):
    # Finding 4:2: the state query fails right before typing, on a window
    # holding the owner's conversation that neither URL nor sidebar names.
    # The claim and the run's own reads see the page as it is; only the
    # new-chat check's read fails, and it refuses: absence is not evidence.
    _owner_conversation_unkeyed(app.page)
    real = ask.arm_new_chat_guard

    def failing_check(ws):
        ws.state_fails = fails
        try:
            return real(ws)
        finally:
            ws.state_fails = None
    monkeypatch.setattr(ask, "arm_new_chat_guard", failing_check)
    monkeypatch.setattr(ask, "_claim_from", _clean_claim(app))
    assert ask.main([PROMPT]) == 8
    captured = capsys.readouterr()
    assert captured.out == "" and "nothing was sent" in captured.err
    assert app.page.typed == [] and app.issued() == []


@pytest.mark.parametrize("fails", [
    _state_without("user_turns"),
    _state_without("assistant_turns"),
    _state_without("last_turn"),
    _state_without("temporary"),
    _state_without("composer"),
    _state_without("generating"),
    _state_with("user_turns", False),
    _state_with("user_turns", None),
    _state_with("temporary", None),
    _state_with("generating", 0),
], ids=["no-user_turns", "no-assistant_turns", "no-last_turn", "no-temporary",
        "no-composer", "no-generating", "user_turns-false", "user_turns-null",
        "temporary-null", "generating-zero"])
def test_a_page_state_missing_a_field_refuses_before_typing(app, capsys,
                                                            monkeypatch, fails):
    # An empty new chat whose state comes back without one field, or with it
    # of another type: the field is not seen, so the page is not proven empty.
    real = ask.arm_new_chat_guard

    def failing_check(ws):
        ws.state_fails = fails
        try:
            return real(ws)
        finally:
            ws.state_fails = None
    monkeypatch.setattr(ask, "arm_new_chat_guard", failing_check)
    assert ask.main([PROMPT]) == 8
    captured = capsys.readouterr()
    assert captured.out == "" and "nothing was sent" in captured.err
    assert app.page.typed == [] and app.issued() == []


def _clean_claim(app):
    # The claim's own cleanliness test is not under test here: it hands over
    # the window as it stands, so the new-chat check is the only guard.
    def claim_from(port, windows, window):
        lock = ask.WindowLock(port, "W1")
        assert lock.acquire()
        target = {"id": "W1", "url": app.page.href, "port": port}
        return app.page, target, lock
    return claim_from


@pytest.mark.parametrize("evidence", [
    {"error": "TypeError"}, None, "{}",
    json.dumps({"send_guard": True, "row": None}),
    json.dumps({"send_guard": True, "href": cdp.MAIN_URL}),
    json.dumps({"send_guard": True, "href": cdp.MAIN_URL, "row": 7}),
], ids=["exception", "no-value", "empty", "no-href", "no-row", "row-number"])
def test_a_failed_sidebar_or_route_query_refuses_before_typing(app, capsys,
                                                               evidence):
    app.page.evidence_fails = evidence
    assert ask.main([PROMPT]) == 8
    assert "sidebar and route could not be read" in capsys.readouterr().err
    assert app.page.typed == [] and app.issued() == []


def test_a_route_other_than_the_new_chat_page_is_refused(app, capsys):
    app.page.href = cdp.MAIN_URL + "?initialRoute=%2Fsomewhere"
    assert ask.main([PROMPT]) == 8
    assert "is not an empty new chat" in capsys.readouterr().err
    assert app.page.typed == []


INDENTED = "Steps:\n    1. first\n    2. second\n"


@pytest.mark.parametrize("stored", [
    "Steps:\n1. first\n2. second\n",          # finding 4:3: indentation removed
    "Steps:\n    1. first\n    2.  second",   # an internal space added
    "Steps:\n    1. first\n    2. second\n\n",
    "Steps: 1. first 2. second",
], ids=["dedented", "internal-space", "extra-newline", "collapsed"])
def test_a_stored_prompt_that_differs_in_whitespace_is_refused(app, capsys,
                                                               stored):
    def stored_as(page):
        page.account.conversations[page.conv][-1]["user"] = stored
    app.page.after_send = stored_as
    assert ask.main([INDENTED]) == 9
    captured = capsys.readouterr()
    assert captured.out == "" and "not the prompt this send typed" in captured.err
    assert app.issued() == []


def test_a_stored_prompt_identical_to_the_typed_one_is_issued(app, capsys):
    prompt = INDENTED + "end."
    assert ask.main([prompt]) == 0
    assert capsys.readouterr().out == "c-0001\n"
    assert app.page.typed == [prompt] and app.issued() == ["c-0001"]


@pytest.mark.parametrize("prompt", [
    INDENTED,                                  # a file's trailing newline
    "  indented first line\nend.",             # leading spaces
    "\ufeffa byte-order mark first",
    JS_TRIM + "Begin\n  keep internal indentation\nend." + JS_TRIM,
], ids=["trailing-newline", "leading-spaces", "bom", "all-js-whitespace"])
@pytest.mark.parametrize("route", ["argv", "file"])
def test_a_prompt_the_app_trims_is_trimmed_before_typing_and_issued(
        app, capsys, tmp_path, prompt, route):
    expected = prompt.strip(JS_TRIM)
    argv = [prompt]
    if route == "file":
        path = tmp_path / "prompt.txt"
        path.write_bytes(prompt.encode())
        argv = ["--prompt-file", str(path)]
    rc = ask.main(argv)
    captured = capsys.readouterr()
    assert rc == 0 and captured.out == "c-0001\n"
    assert "trimmed" in captured.err and prompt not in captured.err
    assert app.page.typed == [expected] and app.issued() == ["c-0001"]
    assert app.account.conversations["c-0001"][0]["user"] == expected


@pytest.mark.parametrize("prompt", ["", " \n\t", "\ufeff\u3000"])
@pytest.mark.parametrize("route", ["argv", "file"])
def test_empty_after_trim_refuses_before_claiming(
        app, monkeypatch, capsys, tmp_path, prompt, route):
    monkeypatch.setattr(ask, "claim", lambda *a, **k: pytest.fail("claimed"))
    argv = [prompt]
    if route == "file":
        path = tmp_path / "prompt.txt"
        path.write_bytes(prompt.encode())
        argv = ["--prompt-file", str(path)]
    assert ask.main(argv) == 2
    assert capsys.readouterr().out == ""
    assert app.page.typed == [] and app.account.made == 0


# --- round 4: the fetch's cleanup reaps its own instance's crash helpers ------

class ProcessTable:
    """`ps`, `lsof`, `kill` and each pid's start time to the microsecond over
    a table of processes, for stop_instance. Once the instance is down,
    every read of a start time is the signal step's."""

    def __init__(self, cache, t0, port=9336):
        profile = os.path.join(cache, f"instance-{port}")
        other = "instance-9336" if port == ask.VIEWER_PORT else "instance-9340"
        helper = ("/Applications/ChatGPT.app/Contents/Frameworks/Codex Framework"
                  ".framework/Helpers/browser_crashpad_handler --monitor-self "
                  "--database={}/Crashpad --handshake-fd=5")
        self.rows = {
            500: ((t0, 100), "/Applications/ChatGPT.app/Contents/MacOS/ChatGPT "
                             f"--user-data-dir={profile} --remote-debugging-port={port} "
                             "--headless=new"),
            501: ((t0, 200_000), helper.format(profile)),
            502: ((t0 + 1, 300), helper.format(profile)),
            # An orphan of an earlier instance on the same profile.
            400: ((t0 - 3600, 0), helper.format(profile)),
            # The viewer's helper (a worker's, when this is the viewer) and
            # another instance's.
            600: ((t0 + 5, 0), helper.format(os.path.join(cache, other))),
            700: ((t0 + 5, 0), helper.format(os.path.join(cache, "instance-9337"))),
            # A prefix of the profile path is not the profile, nor is a
            # database that only begins with this one's.
            800: ((t0 + 5, 0), helper.format(profile + "0")),
            900: ((t0 + 5, 0), helper.format(profile).replace(
                "/Crashpad ", "/Crashpad-old ")),
            # Not a crash helper, though it names this database.
            950: ((t0 + 5, 0), f"/usr/bin/someone-else --database={profile}/Crashpad"),
        }
        self.killed = []
        self.read = set()

    @staticmethod
    def lstart(start):
        return ask.time.strftime("%a %b %d %H:%M:%S %Y",
                                 ask.time.localtime(start[0]))

    def start_time(self, pid):
        """ask._start_time."""
        self.read.add(pid)
        row = self.rows.get(pid)
        return row[0] if row else None

    def kill(self, pid, sig):
        assert sig == ask.signal.SIGTERM
        if pid not in self.rows:
            raise ProcessLookupError(pid)
        self.killed.append(pid)
        del self.rows[pid]

    def use(self, monkeypatch):
        monkeypatch.setattr(ask.subprocess, "run", self.run)
        monkeypatch.setattr(ask, "_start_time", self.start_time)
        monkeypatch.setattr(ask.os, "kill", self.kill)

    def run(self, argv, **kwargs):
        if argv[0] == "lsof":
            out = "500\n" if 500 in self.rows else ""
        elif argv[:2] == ["ps", "-p"]:
            out = self.rows.get(int(argv[2]), ("", ""))[1] + "\n"
        elif argv[:2] == ["ps", "-axo"]:
            out = "".join(f"{pid:>6} {self.lstart(start)} {cmd}\n"
                          for pid, (start, cmd) in self.rows.items())
        elif argv[:2] == ["kill", "-TERM"]:
            self.killed.append(int(argv[2]))
            self.rows.pop(int(argv[2]), None)
            out = ""
        else:
            pytest.fail(f"unexpected subprocess {argv}")
        return SimpleNamespace(stdout=out, returncode=0)


T0 = 1_790_000_000


def _table(monkeypatch, tmp_path):
    monkeypatch.setattr(ask, "CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.setattr(ask.time, "sleep", lambda _s: None)
    table = ProcessTable(ask.CACHE_DIR, T0)
    table.use(monkeypatch)
    monkeypatch.setattr(ask, "port_alive", lambda port=None: 500 in table.rows)
    return table


def test_the_fetch_cleanup_stops_its_instance_and_only_its_crash_helpers(
        app, capsys, monkeypatch):
    _long_conversation(app, 2)
    table = ProcessTable(ask.CACHE_DIR, T0)
    table.use(monkeypatch)
    monkeypatch.setattr(ask, "quit_if_free", REAL_QUIT_IF_FREE)
    monkeypatch.setattr(ask, "port_alive",
                        lambda port=None: port == WORKER and 500 in table.rows)
    assert ask.main(["fetch", "c-long"]) == 0
    assert len(json.loads(capsys.readouterr().out)["turns"]) == 2
    assert table.killed == [500, 501, 502]
    assert set(table.rows) == {400, 600, 700, 800, 900, 950}


OWNER_HELPER = ("/Applications/ChatGPT.app/Contents/Frameworks/Codex Framework"
                ".framework/Helpers/browser_crashpad_handler --monitor-self "
                "--database=~/Library/Application Support/Codex/"
                "Crashpad --handshake-fd=5")


def _down_table(monkeypatch, tmp_path, port):
    """The table for `port`'s instance, with the owner's app's own pair
    beside it, started after the instance; `port` alone is alive."""
    monkeypatch.setattr(ask, "CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.setattr(ask.time, "sleep", lambda _s: None)
    table = ProcessTable(ask.CACHE_DIR, T0, port=port)
    table.rows[300] = ((T0 + 2, 0), OWNER_HELPER)
    table.rows[301] = ((T0 + 2, 0), OWNER_HELPER.replace(
        "--monitor-self ", "--no-periodic-tasks ").replace("fd=5", "fd=4"))
    table.use(monkeypatch)
    monkeypatch.setattr(ask, "port_alive",
                        lambda p=None: p == port and 500 in table.rows)
    return table


def test_down_stops_the_instance_and_only_its_crash_helpers(
        monkeypatch, tmp_path, capsys):
    table = _down_table(monkeypatch, tmp_path, WORKER)
    assert ask.main(["down", "--port", str(WORKER)]) == 0
    assert json.loads(capsys.readouterr().out) == {"stopped": [WORKER]}
    assert table.killed == [500, 501, 502]
    assert set(table.rows) == {300, 301, 400, 600, 700, 800, 900, 950}


def test_a_bare_down_stops_each_instance_and_only_its_crash_helpers(
        monkeypatch, tmp_path, capsys):
    table = _down_table(monkeypatch, tmp_path, WORKER)
    assert ask.main(["down"]) == 0
    assert json.loads(capsys.readouterr().out) == {"stopped": [WORKER]}
    assert table.killed == [500, 501, 502]
    assert set(table.rows) == {300, 301, 400, 600, 700, 800, 900, 950}


def test_down_on_the_viewer_stops_only_the_viewers_crash_helpers(
        monkeypatch, tmp_path, capsys):
    table = _down_table(monkeypatch, tmp_path, ask.VIEWER_PORT)
    assert ask.main(["down", "--port", str(ask.VIEWER_PORT)]) == 0
    assert json.loads(capsys.readouterr().out) == {"stopped": [ask.VIEWER_PORT]}
    # 600 is a worker's helper here, 300/301 the owner's app's pair.
    assert table.killed == [500, 501, 502]
    assert set(table.rows) == {300, 301, 400, 600, 700, 800, 900, 950}


def test_down_refuses_the_owners_app_and_signals_nothing(
        monkeypatch, tmp_path, capsys):
    table = _down_table(monkeypatch, tmp_path, WORKER)
    table.rows[500] = (table.rows[500][0],
                       "/Applications/ChatGPT.app/Contents/MacOS/ChatGPT")
    assert ask.main(["down", "--port", str(WORKER)]) == 1
    assert "not started by this script" in capsys.readouterr().err
    assert table.killed == []


def _reused(table, pid, start=None, command=None):
    row = table.rows[pid]
    table.rows[pid] = (start or row[0], command or row[1])


def test_a_helper_whose_pid_was_reused_is_not_stopped(monkeypatch, tmp_path):
    table = _table(monkeypatch, tmp_path)
    real_run = table.run

    def run(argv, **kwargs):
        got = real_run(argv, **kwargs)
        if argv[:3] == ["kill", "-TERM", "500"]:
            _reused(table, 502, start=table.rows[501][0],
                    command="/usr/bin/someone-else")
        return got
    monkeypatch.setattr(ask.subprocess, "run", run)
    ask.stop_instance(WORKER)
    assert table.killed == [500, 501]
    assert 502 in table.rows


SAME_SECOND = (T0 + 1, 300_001)     # helper 502 started at (T0 + 1, 300)
OTHER_PROGRAM = "/usr/bin/someone-else --database=elsewhere"
WINDOWS = ["after-the-listing", "after-the-quit", "before-the-first-read",
           "first-read-to-command", "command-to-second-read"]


def _reuse_502_at(monkeypatch, table, window, start, command):
    """Give pid 502 to another process (`start`, `command`) once, at `window`
    of stop_instance: right after its one `ps` listing, while the instance
    still runs; once the instance was told to quit; or inside the signal
    step, before its first start read, between that read and the command
    read, or between the command read and the second start read."""
    real_run, real_read = table.run, table.start_time
    done, step_reads = [], []

    def reuse():
        if not done:
            done.append(window)
            table.rows[502] = (start, command)

    def run(argv, **kwargs):
        if (argv[:3] == ["ps", "-p", "502"] and 500 not in table.rows
                and window == "command-to-second-read"):
            got = real_run(argv, **kwargs)
            reuse()
            return got
        got = real_run(argv, **kwargs)
        if argv[:2] == ["ps", "-axo"] and window == "after-the-listing":
            reuse()
        if argv[:3] == ["kill", "-TERM", "500"] and window == "after-the-quit":
            reuse()
        return got

    def start_time(pid):
        step = pid == 502 and 500 not in table.rows
        if step and window == "before-the-first-read":
            reuse()
        got = real_read(pid)
        if step:
            step_reads.append(got)
            if window == "first-read-to-command" and len(step_reads) == 1:
                reuse()
        return got
    monkeypatch.setattr(ask.subprocess, "run", run)
    monkeypatch.setattr(ask, "_start_time", start_time)
    return done


@pytest.mark.parametrize("window", WINDOWS)
@pytest.mark.parametrize("start, command", [
    (SAME_SECOND, OTHER_PROGRAM),
    ((T0 + 60, 0), OTHER_PROGRAM),
    (SAME_SECOND, "helper-of-9337"),
    (SAME_SECOND, "other-program-naming-this-database"),
], ids=["other-program-same-second", "other-program-later",
        "another-profiles-helper", "other-program-naming-this-database"])
def test_a_listed_pid_given_to_another_process_is_not_stopped(
        monkeypatch, tmp_path, window, start, command):
    # Finding 9:1: helper 502 exits once, at any one point after `ps` lists
    # it, and its pid goes to a process that is not a crash helper of this
    # instance's profile, within the same second too. What a pid is is read
    # when it is signalled: its start, its command, its start again, and
    # only a crash helper of this profile, read between two equal starts, is
    # stopped. The round-8 listing gave 502 its identity from reads made
    # after the reuse when that reuse fell after the first `ps`.
    table = _table(monkeypatch, tmp_path)
    if command == "helper-of-9337":
        command = table.rows[600][1].replace("instance-9340", "instance-9337")
    if command == "other-program-naming-this-database":
        command = table.rows[950][1]
    done = _reuse_502_at(monkeypatch, table, window, start, command)
    ask.stop_instance(WORKER)
    assert done == [window], "the reuse happened"
    assert table.killed == [500, 501]
    assert table.rows[502] == (start, command)


def test_a_listed_pid_that_execs_another_program_is_not_stopped(monkeypatch,
                                                                tmp_path):
    # A helper that execs keeps its pid and its start time; only the command,
    # read by the signal step between its two start reads, tells.
    table = _table(monkeypatch, tmp_path)
    start = table.rows[502][0]
    done = _reuse_502_at(monkeypatch, table, "first-read-to-command", start,
                         OTHER_PROGRAM)
    ask.stop_instance(WORKER)
    assert done and table.killed == [500, 501]
    assert table.rows[502] == (start, OTHER_PROGRAM)


@pytest.mark.parametrize("window, stopped", [
    ("after-the-listing", True), ("after-the-quit", True),
    ("before-the-first-read", True), ("first-read-to-command", False),
    ("command-to-second-read", False)])
def test_a_listed_pid_given_to_another_helper_of_this_profile(
        monkeypatch, tmp_path, window, stopped):
    # The pid goes to another crash helper of this same profile, started
    # after the instance (with other arguments). Before the signal step
    # starts, that process is a helper of this instance's profile and is
    # stopped as one; inside the step, the two start reads differ and
    # nothing is signalled.
    table = _table(monkeypatch, tmp_path)
    command = table.rows[502][1].replace("--monitor-self", "--no-periodic-tasks")
    done = _reuse_502_at(monkeypatch, table, window, SAME_SECOND, command)
    ask.stop_instance(WORKER)
    assert done == [window]
    assert table.killed == ([500, 501, 502] if stopped else [500, 501])


def test_an_orphan_started_within_the_instances_second_but_before_it_is_spared(
        monkeypatch, tmp_path):
    # `ps` shows whole seconds, so an orphan of an earlier instance on this
    # profile started in the instance's own second, microseconds before it,
    # is listed; the signal step reads it to the microsecond and spares it.
    table = _table(monkeypatch, tmp_path)
    table.rows[503] = ((T0, 50), table.rows[501][1])
    ask.stop_instance(WORKER)
    assert table.killed == [500, 501, 502]
    assert 503 in table.rows


def test_the_listing_only_proposes_pids(monkeypatch, tmp_path):
    table = _table(monkeypatch, tmp_path)
    assert ask.instance_helpers(WORKER, 500) == [501, 502]
    assert table.read == set(), "no start is read at listing time"


def test_the_signal_step_reads_and_signals_a_real_process(monkeypatch,
                                                          tmp_path):
    # _start_time, _command and _signal_if_helper over the real proc_pidinfo,
    # ps and kill, on a child whose command is a crash helper of instance
    # 9336's profile under tmp_path.
    import subprocess
    monkeypatch.setattr(ask, "CACHE_DIR", str(tmp_path))
    program = tmp_path / "browser_crashpad_handler"
    program.write_text("import time\ntime.sleep(30)\n")
    database = f"--database={tmp_path}/instance-9336/Crashpad"
    child = subprocess.Popen([sys.executable, str(program), database])
    try:
        for _ in range(100):
            command = ask._command(child.pid)
            if command and command.endswith(database):
                break
            ask.time.sleep(0.05)
        assert command.split(" --", 1)[0].endswith("browser_crashpad_handler")
        start = ask._start_time(child.pid)
        assert isinstance(start, tuple) and 0 <= start[1] < 1_000_000
        shown = subprocess.run(["ps", "-p", str(child.pid), "-o", "lstart="],
                               capture_output=True, text=True).stdout.strip()
        assert start[0] == int(ask.time.mktime(
            ask.time.strptime(shown, "%a %b %d %H:%M:%S %Y")))
        later = (start[0], start[1] + 1)
        assert not ask._signal_if_helper(child.pid, WORKER, later)
        assert child.poll() is None, "started before the instance: spared"
        assert not ask._signal_if_helper(child.pid, 9337, start)
        assert child.poll() is None, "another profile's: spared"
        assert ask._signal_if_helper(child.pid, WORKER, start)
        assert child.wait(timeout=5) == -ask.signal.SIGTERM
        assert ask._start_time(child.pid) is None
        assert not ask._signal_if_helper(child.pid, WORKER, start), "gone"
    finally:
        if child.poll() is None:
            child.kill()
            child.wait()
    sleeper = subprocess.Popen(["sleep", "30"])
    try:
        start = ask._start_time(sleeper.pid)
        assert ask._command(sleeper.pid) == "sleep 30"
        assert not ask._signal_if_helper(sleeper.pid, WORKER, start)
        assert sleeper.poll() is None, "not a crash helper: spared"
    finally:
        sleeper.kill()
        sleeper.wait()


def test_stop_instance_never_touches_the_viewer(monkeypatch):
    monkeypatch.setattr(ask.subprocess, "run",
                        lambda *a, **k: pytest.fail("touched the viewer"))
    ask.stop_instance(ask.VIEWER_PORT)


# --- the owner's own turns, and the app's hidden answers (2026-10-13) -------
#
# Measured 2026-10-13 (investigation of a real refusal): the owner's own app
# shows the same account's conversations live, and a prompt typed there 44 s
# after the send's reply finished was added to the just-sent conversation
# while the check was still waiting for a finished snapshot. No message field
# told it from the send's prompt; only branch order did. The same
# conversation later held, in one exchange, a second final-looking answer
# marked metadata.is_visually_hidden_from_conversation.

def _owner_turn(key="k2", user="owner follow-up", assistant="owner reply",
                **extra):
    def add(page):
        page.account.conversations[page.conv].append(
            dict({"key": key, "user": user, "assistant": assistant}, **extra))
        page.account.touch(page.conv)
    return add


def _diagnosis(err):
    lines = [line for line in err.splitlines() if "snapshot" in line
             and line.startswith("chatgpt-app: the check's snapshot")]
    assert len(lines) == 1, err
    return lines[0]


def test_an_owner_turn_added_before_the_check_passes_is_not_counted(app, capsys):
    # The server is still streaming the send's reply when the owner's app
    # adds a turn; the snapshot passes once both are finished, and the
    # send's turn, the first on the branch, is the typed prompt.
    def owner_types_while_the_check_waits(page):
        page.account.streams[page.conv] = "IS_STREAMING"

        def later(account, route, conv, n):
            if n == 6:
                _owner_turn()(page)
            if n == 11:
                account.streams[conv] = "COMPLETE"
        page.account.on_request = later
    app.page.after_send = owner_types_while_the_check_waits
    assert ask.main([PROMPT]) == 0
    captured = capsys.readouterr()
    assert captured.out == "c-0001\n"
    assert app.issued() == ["c-0001"]
    line = _diagnosis(captured.err)
    assert "passed on try 3" in line and "stream IS_STREAMING x2" in line
    assert "c-0001" not in line and "k1" not in line and PROMPT not in captured.err


def test_an_owner_turn_already_there_when_the_check_reads_is_not_counted(app,
                                                                        capsys):
    app.page.after_send = _owner_turn()
    assert ask.main([PROMPT]) == 0
    assert capsys.readouterr().out == "c-0001\n"
    assert app.issued() == ["c-0001"]
    # The fetch still returns every turn, the owner's included.
    assert ask.main(["fetch", "c-0001"]) == 0
    got = json.loads(capsys.readouterr().out)
    assert [t["user"] for t in got["turns"]] == [PROMPT, "owner follow-up"]


def _owner_answer(edit):
    def apply(graph):
        if "k2-a" in graph["mapping"]:
            edit(graph["mapping"]["k2-a"]["message"])
    return apply


@pytest.mark.parametrize("edit", [
    lambda m: m.update(status="in_progress"),      # its answer unfinished
    lambda m: m.update(end_turn=False),            # no final answer at all
    lambda m: m["content"].update(content_type="multimodal_text"),
], ids=["unfinished", "no-answer", "not-text"])
def test_a_later_owner_turn_is_not_validated_for_issuing(app, capsys, edit):
    app.account.edit = _owner_answer(edit)
    app.page.after_send = _owner_turn()
    assert ask.main([PROMPT]) == 0
    assert capsys.readouterr().out == "c-0001\n"
    assert app.issued() == ["c-0001"]


def test_an_owner_turn_streaming_past_the_checks_budget_delays_it(app, capsys):
    # The owner's turn keeps the stream open for longer than the 30 tries a
    # send's own reply is given; the check waits for it and then issues.
    def owner_streams(page):
        _owner_turn()(page)
        page.account.streams[page.conv] = "IS_STREAMING"

        def later(account, route, conv, n):
            if n == 5 * 45:
                account.streams[conv] = "COMPLETE"
        page.account.on_request = later
    app.page.after_send = owner_streams
    assert ask.main([PROMPT]) == 0
    captured = capsys.readouterr()
    assert captured.out == "c-0001\n" and app.issued() == ["c-0001"]
    line = _diagnosis(captured.err)
    assert "passed on try 46" in line and "stream IS_STREAMING x45" in line


def test_an_owner_turn_that_never_settles_is_still_bounded(app, capsys):
    def owner_streams(page):
        _owner_turn()(page)
        page.account.streams[page.conv] = "IS_STREAMING"
    app.page.after_send = owner_streams
    assert ask.main([PROMPT]) == 9
    captured = capsys.readouterr()
    assert captured.out == "" and app.issued() == []
    assert "'IS_STREAMING', not COMPLETE" in captured.err
    assert "did not pass" in _diagnosis(captured.err)


def test_the_sends_own_unfinished_turn_is_still_waited_for_only_30_tries(
        app, capsys):
    # Without a later prompt the open stream may be the send's own reply:
    # the budget stays the send's 30 tries.
    def streaming(page):
        page.account.streams[page.conv] = "IS_STREAMING"
    app.page.after_send = streaming
    assert ask.main([PROMPT]) == 9
    captured = capsys.readouterr()
    reads = [r for r in app.account.requests if r[0] == ask.STREAM_ROUTE]
    assert len(reads) == 2 * 30
    line = _diagnosis(captured.err)
    assert "did not pass after 30 tries" in line
    assert "stream IS_STREAMING x30" in line


def test_the_sends_own_turn_is_still_validated_with_an_owner_turn_after_it(
        app, capsys):
    def unfinished(page):
        page.account.conversations[page.conv][-1]["status"] = "in_progress"
        _owner_turn()(page)
    app.page.after_send = unfinished
    assert ask.main([PROMPT]) == 9
    captured = capsys.readouterr()
    assert "in_progress, not finished_successfully" in captured.err
    assert app.issued() == []


def test_a_later_prompt_in_the_sends_own_exchange_is_refused(app, capsys):
    def same_exchange(graph):
        if "k2-u" in graph["mapping"]:
            graph["mapping"]["k2-u"]["message"]["metadata"][
                "turn_exchange_id"] = "k1"
    app.account.edit = same_exchange
    app.page.after_send = _owner_turn()
    assert ask.main([PROMPT]) == 9
    captured = capsys.readouterr()
    assert "turn_exchange_id" in captured.err
    assert app.issued() == []


def _hidden_answer(text="a hidden answer"):
    """The app's second final-looking message in the last exchange."""
    def edit(graph):
        last = graph["current_node"]
        msg = dict(graph["mapping"][last]["message"])
        msg.update(id="h-x", content={"content_type": "text", "parts": [text]},
                   author={"role": "assistant",
                           "metadata": {"real_author": "x"}},
                   metadata=dict(msg["metadata"],
                                 is_visually_hidden_from_conversation=True))
        graph["mapping"]["h-x"] = {"id": "h-x", "message": msg, "parent": last,
                                   "children": []}
        graph["mapping"][last]["children"].append("h-x")
        graph["current_node"] = "h-x"
    return edit


def test_a_hidden_second_answer_is_not_the_final_answer(app, capsys):
    whole = _long_conversation(app, 3)
    app.account.edit = _hidden_answer()
    assert ask.main(["fetch", "c-long"]) == 0
    out = capsys.readouterr().out
    assert json.loads(out)["turns"] == whole
    assert "a hidden answer" not in out


def test_a_send_whose_turn_holds_a_hidden_answer_is_issued(app, capsys):
    app.account.edit = _hidden_answer()
    assert ask.main([PROMPT]) == 0
    assert capsys.readouterr().out == "c-0001\n"
    assert app.issued() == ["c-0001"]


def test_a_hidden_answer_alone_is_no_final_answer(app, capsys):
    _long_conversation(app, 2)

    def only_hidden(graph):
        _hidden_answer()(graph)
        graph["mapping"]["k2-a"]["message"]["end_turn"] = False
    app.account.edit = only_hidden
    assert "turn 2 has no final answer" in _fails_closed(app, capsys)
