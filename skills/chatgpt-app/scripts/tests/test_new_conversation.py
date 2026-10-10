"""Every send is a new conversation, proved by ask.py itself (d-ah-20261010-155932).

These run the real ask.py -- main(), claim(), run_prompt(), the checks and the
issued record -- against a stand-in page: a small model of the app's window
that answers the same JavaScript ask.py sends over CDP. Nothing here replaces
a check function, so a refusal that passes here is the check refusing.
"""
import json
import os
import sys
from types import SimpleNamespace

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import ask  # noqa: E402
import cdp  # noqa: E402

WORKER = 9336


class Account:
    """The server side: conversations by id, and the id the next send gets."""

    def __init__(self, ids=None):
        self.conversations = {}
        self.ids = list(ids or [])
        self.made = 0

    def next_id(self):
        self.made += 1
        return self.ids.pop(0) if self.ids else f"c-{self.made:04d}"


class StandInPage:
    """One chat window, answering ask.py's JavaScript the way the app does.

    It knows each query ask.py makes by a fragment of its text, and fails the
    test on any other, so a new query cannot slip past it unanswered.
    """

    def __init__(self, account, conv=None, temporary=False):
        self.account = account
        self.conv = None
        self.turns = []
        self.href = cdp.MAIN_URL
        self.temporary = temporary
        self.composer = ""
        self.typed = []
        self.navigations = []
        self.marker = False
        self.failed = False
        self.on_model_read = None
        self.after_send = None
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
        self.temporary = False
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
        self.composer = text

    def key(self, *args):
        pass

    def evaluate(self, js):
        if "last_turn:" in js:
            return json.dumps(self.state())
        if 'aria-current="page"' in js:
            return ask.CONVERSATION_PREFIX + self.conv if self.conv else None
        if js == "location.href":
            return self.href
        if "__chatgptAppPreviousDocument = true" in js:
            self.marker = True
            return None
        if "__chatgptAppPreviousDocument === true" in js:
            return self.marker
        if "user: ((t.querySelector" in js:
            return json.dumps([{"user": t["user"], "assistant": t["assistant"]}
                               for t in self.turns])
        if "const turns = [...document.querySelectorAll" in js:
            answered = [t for t in self.turns if t["assistant"]]
            return answered[-1]["assistant"] if answered else ""
        if "document.body.innerText" in js:
            return self.failed
        if "getSelection" in js:
            return True
        if ".innerText.length" in js:
            return len(self.composer)
        if "b.disabled" in js:
            return self.send()
        if "PointerEvent" in js:
            return True
        if "menuitemradio" in js:
            if self.on_model_read:
                self.on_model_read(self)
            return "最新"
        raise AssertionError(f"the stand-in page does not know {js[:90]!r}")

    # --- what the app does -----------------------------------------------
    def state(self):
        last = self.turns[-1] if self.turns else None
        return {
            "last_turn": last["key"] if last else None,
            "last_answered": bool(last and last["assistant"]),
            "composer": True, "login": False, "temporary": self.temporary,
            "picker": "極高", "effort": "max",
            "user_turns": sum(1 for t in self.turns if t["user"]),
            "assistant_turns": sum(1 for t in self.turns if t["assistant"]),
            "generating": False, "streaming": 0, "policy": False,
        }

    def add_turn(self, user, assistant="ok"):
        turn = {"key": f"k{len(self.turns) + 1}", "user": user,
                "assistant": assistant}
        self.turns.append(turn)
        if self.conv:
            self.account.conversations[self.conv] = [dict(t) for t in self.turns]

    def send(self):
        if not self.composer:
            return False
        text, self.composer = self.composer, ""
        self.typed.append(text)
        if not self.conv:
            self.conv = self.account.next_id()
            self.href = cdp.CONVERSATION_URL + self.conv
        self.add_turn(text, f"reply to: {text}")
        if self.after_send:
            self.after_send(self)
        return True


@pytest.fixture
def app(monkeypatch, tmp_path):
    """One managed worker instance holding one stand-in window, and no other app."""
    def unmocked(*args, **kwargs):
        pytest.fail("unmocked network or subprocess call")

    monkeypatch.setattr(cdp.urllib.request, "urlopen", unmocked)
    monkeypatch.setattr(cdp.socket, "create_connection", unmocked)
    monkeypatch.setattr(ask.subprocess, "run", unmocked)
    monkeypatch.setattr(ask.subprocess, "Popen", unmocked)
    monkeypatch.setattr(ask, "LOCK_DIR", str(tmp_path / "locks"))
    monkeypatch.setattr(ask, "CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.setattr(ask, "ISSUED_PATH", str(tmp_path / "state" / "issued.jsonl"))
    monkeypatch.setattr(ask, "start_reaper", lambda: None)
    monkeypatch.setattr(ask, "quit_if_free", lambda port: False)
    monkeypatch.setattr(ask, "grow", lambda *a, **k: (None, "at the cap"))
    monkeypatch.setattr(ask, "open_window", lambda port=None, wait_s=25: (
        None, "no window appeared"))
    monkeypatch.setattr(ask.time, "sleep", lambda _s: None)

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


# --- refused before the send: the page is not an empty new chat --------------

def test_a_page_with_a_conversation_open_is_refused_before_typing(app, capsys):
    app.account.conversations["c-owner"] = []
    app.page = StandInPage(app.account, conv="c-owner")
    assert ask.main([PROMPT]) == 8
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "conversation c-owner open" in captured.err
    assert app.page.typed == [] and app.issued() == []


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


@pytest.mark.parametrize("extra", [
    lambda page: page.add_turn("a second prompt"),
    lambda page: page.turns.insert(0, {"key": "k0", "user": "an earlier turn",
                                       "assistant": "an earlier reply"}),
])
def test_extra_turns_after_the_send_are_refused(app, capsys, extra):
    app.page.after_send = extra
    assert ask.main([PROMPT]) == 9
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "not exactly the one" in captured.err
    assert app.issued() == []


def test_a_conversation_holding_another_prompt_is_refused(app, capsys):
    def swapped(page):
        page.turns[-1]["user"] = "something nobody here typed"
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


# --- fetch: the conversation as it stands, by issued id only -----------------

def test_fetch_returns_the_conversation_under_its_issued_id(app, capsys):
    assert ask.main([PROMPT]) == 0
    conv = capsys.readouterr().out.strip()
    # The owner later types into the shown conversation; the fetch returns it
    # as it stands (d-ah-20261010-160723).
    app.account.conversations[conv].append(
        {"key": "k2", "user": "owner follow-up", "assistant": "owner reply"})
    assert ask.main(["fetch", conv]) == 0
    got = json.loads(capsys.readouterr().out)
    assert got["conversation_id"] == conv and got["settled"] is True
    assert got["turns"] == [
        {"user": PROMPT, "assistant": f"reply to: {PROMPT}"},
        {"user": "owner follow-up", "assistant": "owner reply"}]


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
