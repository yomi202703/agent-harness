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

    The DOM is virtualised as the app's is: of a conversation's turns only a
    window of at most DOM_TURNS is rendered, and scrolling renders the turns
    it moves toward and drops the ones it leaves. A conversation opens at
    OPEN_AT: its last turns ("bottom", as the app does), its first ("top"),
    or mid-way ("middle"). on_scroll, when set, runs after every scroll, so a
    test can move turns or render an answer while ask.py reads.
    """

    DOM_TURNS = 4
    SCROLL_TURNS = 2
    OPEN_AT = "bottom"

    def __init__(self, account, conv=None, temporary=False):
        self.account = account
        self.conv = None
        self.turns = []        # every turn of the open conversation
        self.start = 0         # the first rendered turn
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
        self.on_scroll = None
        self.scrolls = 0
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
        self.to_end()
        if self.OPEN_AT == "top":
            self.start = 0
        elif self.OPEN_AT == "middle":
            self.start //= 2
        return {}

    def insert_text(self, text):
        self.composer = text

    def key(self, *args):
        pass

    def evaluate(self, js):
        if "last_turn:" in js:
            return json.dumps(self.state())
        if 'aria-current="page"' in js:
            return (ask.CONVERSATION_PREFIX + self.conv
                    if self.conv and self.highlighted else None)
        if js == "location.href":
            return self.href
        if "__chatgptAppPreviousDocument = true" in js:
            self.marker = True
            return None
        if "__chatgptAppPreviousDocument === true" in js:
            return self.marker
        if "s.scrollTop = Math.max" in js:
            self.start = max(0, self.start - self.SCROLL_TURNS)
            return self.scrolled()
        if "s.scrollTop = Math.min" in js:
            self.start = min(self.start + self.SCROLL_TURNS,
                             max(0, len(self.turns) - self.DOM_TURNS))
            return self.scrolled()
        if "user: ((t.querySelector" in js:
            return json.dumps({
                "top": self.start == 0,
                "bottom": self.start + self.DOM_TURNS >= len(self.turns),
                "turns": [
                {"key": t["key"], "user": t["user"],
                 "assistant": t["assistant"]} for t in self.rendered()]})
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
    def rendered(self):
        return self.turns[self.start:self.start + self.DOM_TURNS]

    def to_end(self):
        self.start = max(0, len(self.turns) - self.DOM_TURNS)

    def scrolled(self):
        self.scrolls += 1
        if self.on_scroll:
            self.on_scroll(self)
        return True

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
        self.to_end()
        if self.conv:
            self.account.conversations[self.conv] = (
                [dict(t) for t in self.hidden + self.turns])

    def route_to(self, conv):
        """The window moves to `conv`'s route; its turns have not rendered."""
        self.conv, self.href = conv, cdp.CONVERSATION_URL + conv
        self.highlighted = False
        self.turns, self.start = [], 0
        self.hidden = [dict(t) for t in self.account.conversations[conv]]

    def send(self):
        if not self.composer:
            return False
        text, self.composer = self.composer, ""
        self.typed.append(text)
        if not self.conv:
            self.conv = self.account.next_id()
            self.href = cdp.CONVERSATION_URL + self.conv
        self.highlighted = True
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
    # The first click is dropped and the window moves to the owner's
    # conversation, whose turns have not rendered yet. The retry is checked
    # like the first insertion and refused; nothing is typed there.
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


def test_a_reply_still_streaming_at_the_timeout_issues_nothing(app, capsys,
                                                              monkeypatch, tmp_path):
    def streaming(page):
        page.streaming = True
    app.page.after_send = streaming
    meta = tmp_path / "meta.json"
    monkeypatch.setattr(ask.sys, "argv", ["ask.py", "--timeout", "0", "--meta",
                                          str(meta), PROMPT])
    assert ask.run() == 5
    captured = capsys.readouterr()
    assert captured.out == "", "no id is printed before the reply settles"
    assert app.issued() == [] and not meta.exists()
    assert "c-0001 exists on the account unissued" in captured.err
    assert captured.err.splitlines()[-1] == f"NEXT: {ask.NEXT_MOVE[5]}"
    # Unissued means unfetchable.
    assert ask.main(["fetch", "c-0001"]) == 10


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


def _long_conversation(app, count=6):
    app.issue("c-long")
    turns = [{"key": f"k{n}", "user": f"question {n}", "assistant": f"answer {n}"}
             for n in range(1, count + 1)]
    app.account.conversations["c-long"] = turns
    return [{"user": t["user"], "assistant": t["assistant"]} for t in turns]


def test_fetch_returns_every_turn_of_a_virtualised_conversation(app, capsys):
    # Six stored turns; the page renders only the last four until scrolled.
    whole = _long_conversation(app)
    assert ask.main(["fetch", "c-long"]) == 0
    got = json.loads(capsys.readouterr().out)
    assert got["turns"] == whole


def test_a_reply_that_finishes_during_the_fetch_is_not_called_settled(app, capsys,
                                                                     monkeypatch):
    # The last turn is read while still streaming; it settles before the
    # fetch ends. What was read is not the settled reply.
    _long_conversation(app)
    real = StandInPage.cmd

    def opened_streaming(page, method, params=None):
        out = real(page, method, params)
        if method == "Page.navigate" and page.conv:
            page.streaming = True
        return out

    monkeypatch.setattr(StandInPage, "cmd", opened_streaming)
    real_eval = StandInPage.evaluate

    def settle_on_scroll(page, js):
        if "s.scrollTop = Math.max" in js:
            page.streaming = False
        return real_eval(page, js)

    monkeypatch.setattr(StandInPage, "evaluate", settle_on_scroll)
    assert ask.main(["fetch", "c-long"]) == 5
    assert json.loads(capsys.readouterr().out)["settled"] is False


@pytest.mark.parametrize("open_at", ["bottom", "top", "middle"])
def test_fetch_returns_every_turn_wherever_the_page_opens(app, capsys,
                                                          monkeypatch, open_at):
    # Eight stored turns, four rendered: the page may open on the last
    # four, the first four or the middle ones; each end is reached and proven.
    whole = _long_conversation(app, 8)
    monkeypatch.setattr(StandInPage, "OPEN_AT", open_at)
    assert ask.main(["fetch", "c-long"]) == 0
    got = json.loads(capsys.readouterr().out)
    assert got["turns"] == whole and got["settled"] is True


def _swap(first, second):
    def swap(page):
        keys = [t["key"] for t in page.turns]
        i, j = keys.index(first), keys.index(second)
        page.turns[i], page.turns[j] = page.turns[j], page.turns[i]
    return swap


@pytest.mark.parametrize("count, swapped, at_scroll", [
    (4, ("k2", "k3"), 1), (4, ("k2", "k3"), 2), (4, ("k2", "k3"), 3),
    (8, ("k2", "k3"), 5), (8, ("k6", "k7"), 4),
])
def test_turns_that_move_during_the_fetch_return_nothing(app, capsys,
                                                         count, swapped,
                                                         at_scroll):
    # 1,2,3,4 becomes 1,3,2,4 after the fetch has read those turns: neither
    # order is proven to be the conversation's, so nothing is returned.
    _long_conversation(app, count)
    swap = _swap(*swapped)
    app.page.on_scroll = lambda page: page.scrolls == at_scroll and swap(page)
    assert ask.main(["fetch", "c-long"]) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "could not prove every turn" in captured.err


def _late_answer(app, count, key):
    whole = _long_conversation(app, count)
    for turn in app.account.conversations["c-long"]:
        if turn["key"] == key:
            turn["assistant"] = ""
    return whole


def _render(key, text, at_scroll):
    def render(page):
        if page.scrolls == at_scroll:
            for turn in page.turns:
                if turn["key"] == key:
                    turn["assistant"] = text
    return render


@pytest.mark.parametrize("count, key, at_scroll", [
    (4, "k4", 1), (8, "k6", 2), (8, "k2", 3),
])
def test_an_answer_that_renders_during_the_fetch_is_returned_as_rendered(
        app, capsys, count, key, at_scroll):
    whole = _late_answer(app, count, key)
    n = int(key[1:])
    app.page.on_scroll = _render(key, f"answer {n}", at_scroll)
    assert ask.main(["fetch", "c-long"]) == 0
    got = json.loads(capsys.readouterr().out)
    assert got["turns"] == whole and got["settled"] is True


@pytest.mark.parametrize("count, key", [(4, "k4"), (8, "k3")])
def test_a_settled_turn_with_no_answer_returns_nothing(app, capsys, count, key):
    _late_answer(app, count, key)
    assert ask.main(["fetch", "c-long"]) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "has no answer text" in captured.err


@pytest.mark.parametrize("scroll, why", [
    (0, "scrolling never reaches the start"),
    (StandInPage.DOM_TURNS + 1, "scrolling jumps past the held turns"),
])
def test_a_fetch_that_cannot_prove_it_is_whole_returns_nothing(app, capsys,
                                                               monkeypatch,
                                                               scroll, why):
    _long_conversation(app, 12)
    monkeypatch.setattr(StandInPage, "SCROLL_TURNS", scroll)
    assert ask.main(["fetch", "c-long"]) != 0, why
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "could not prove every turn" in captured.err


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
