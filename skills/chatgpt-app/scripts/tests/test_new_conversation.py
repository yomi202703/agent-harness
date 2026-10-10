"""Every send is a new conversation, proved by ask.py itself (d-ah-20261010-155932).

These run the real ask.py -- main(), claim(), run_prompt(), the checks and the
issued record -- against a stand-in app: a small model of the window, which
answers the same JavaScript ask.py sends over CDP, and of the server behind the
app's request service, which answers the conversation graph and stream status
reads the way the app's own Request.safeGet does (d-ah-20261011-022923).
Nothing here replaces a check function, so a refusal that passes here is the
check refusing.
"""
import json
import os
import re
import sys
from types import SimpleNamespace

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import ask  # noqa: E402
import cdp  # noqa: E402

WORKER = 9336
FINISHED = "finished_successfully"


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
        return {}

    def insert_text(self, text):
        self.composer = text

    def key(self, *args):
        pass

    def evaluate(self, js):
        if "Request.safeGet" in js:
            args = json.loads(re.search(r"const ARGS = (\{.*?\});", js).group(1))
            assert args["module"] == ask.REQUEST_MODULE
            return json.dumps(self.account.request(args["route"],
                                                   args["conversation_id"]))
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


def test_a_second_prompt_after_the_send_is_refused(app, capsys):
    app.page.after_send = lambda page: page.add_turn("a second prompt")
    assert ask.main([PROMPT]) == 9
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "holds 2 prompts on its selected branch" in captured.err
    assert app.issued() == []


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


# --- fetch: one finished snapshot, by issued id only -------------------------

def _turn(key, user, assistant, update_time):
    return {"user": user, "assistant": assistant, "user_id": f"{key}-u",
            "assistant_id": f"{key}-a", "update_time": update_time}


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
