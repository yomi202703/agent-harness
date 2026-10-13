"""The reply's markdown source against the app's rendering, on fixtures.

The rendered side is the plain tree render_check.js_rendered_tree serialises
from the page; these trees are written the way a markdown renderer lays a
reply out (paragraphs, lists, a code block under a header with a copy
button, links). The page serialiser itself runs under node against fake
nodes. Nothing here reaches the app.
"""
import json
import os
import shutil
import subprocess
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import ask  # noqa: E402
import render_check as rc  # noqa: E402

REPLY = """## Plan

Here is **bold**, *em* and `inline code`, with a [link](https://x.example/a "t").

1. first step
2. second step with <https://y.example>
   - nested *item*
3. third

> quoted text

```python
def f():
    return 1
```

See https://z.example/p. and [ref][r].

| col | val |
| --- | --- |
| a | 1 |

[r]: https://r.example
"""


def el(tag, *children, **attrs):
    return [tag, {k.replace("_", "-"): v for k, v in attrs.items()},
            list(children)]


RENDERED = el("div", el("div",
    el("h2", "Plan"),
    el("p", "Here is ", el("strong", "bold"), ", ", el("em", "em"), " and ",
       el("code", "inline code"), ", with a ",
       el("a", "link", href="https://x.example/a"), "."),
    el("ol",
       el("li", el("p", "first step")),
       el("li", el("p", "second step with ",
                   el("a", "https://y.example", href="https://y.example")),
          el("ul", el("li", "nested ", el("em", "item")))),
       el("li", el("p", "third"))),
    el("blockquote", el("p", "quoted text")),
    el("div",
       el("div", el("span", "python", aria_hidden="true"),
          el("button", "コピーする")),
       el("pre", el("code", "def f():\n    return 1\n"))),
    el("p", "See ", el("a", "https://z.example/p", href="https://z.example/p"),
       ". and ", el("a", "ref", href="https://r.example"), "."),
    el("table", el("thead", el("tr", el("th", "col"), el("th", "val"))),
       el("tbody", el("tr", el("td", "a"), el("td", "1"))))))


def test_a_faithful_rendering_matches():
    out = rc.check(REPLY, RENDERED)
    assert out["differences"] == []
    assert out["match"] is True
    assert out["counts"]["code"] == {"markdown": 1, "rendered": 1}
    assert out["counts"]["lists"] == {"markdown": 4, "rendered": 4}
    assert out["counts"]["links"] == {"markdown": 4, "rendered": 4}


def test_markdown_features_read_what_the_reply_holds():
    md = rc.markdown_features(REPLY)
    assert md["code"] == ["def f():\n    return 1"]
    assert md["lists"] == ["first step", "second step with https://y.example",
                           "nested item", "third"]
    assert md["links"] == [
        {"text": "link", "href": "https://x.example/a"},
        {"text": "https://y.example", "href": "https://y.example"},
        {"text": "https://z.example/p", "href": "https://z.example/p"},
        {"text": "ref", "href": "https://r.example"}]
    assert md["text"].startswith("Plan Here is bold, em and inline code, with")
    assert "**" not in md["text"] and "|" not in md["text"]


def _rendered_with(path, value):
    tree = json.loads(json.dumps(RENDERED))
    node = tree
    for i in path[:-1]:
        node = node[2][i]
    node[2][path[-1]] = value
    return tree


def test_a_changed_code_block_is_a_difference():
    tree = _rendered_with([0, 4, 1, 0], el("code", "def f():\n    return 2\n"))
    out = rc.check(REPLY, tree)
    assert not out["match"]
    assert [d["feature"] for d in out["differences"]] == ["code"]
    assert out["differences"][0]["index"] == 0


def test_a_dropped_list_item_is_a_difference():
    tree = json.loads(json.dumps(RENDERED))
    del tree[2][0][2][2][2][2]                 # the third item
    out = rc.check(REPLY, tree)
    features = {d["feature"]: d for d in out["differences"]}
    assert "lists" in features and "text" in features
    assert features["lists"]["markdown_count"] == 4
    assert features["lists"]["rendered_count"] == 3


def test_a_link_to_another_target_is_a_difference():
    tree = _rendered_with([0, 5, 1],
                          el("a", "https://z.example/p", href="https://evil.example"))
    out = rc.check(REPLY, tree)
    (diff,) = out["differences"]
    assert diff["feature"] == "links" and diff["index"] == 2
    assert "evil.example" in diff["rendered"]


def test_changed_words_are_shown_with_their_context():
    tree = _rendered_with([0, 3], el("blockquote", el("p", "quoted words")))
    (diff,) = rc.check(REPLY, tree)["differences"]
    assert diff["feature"] == "text"
    assert "quoted text" in diff["markdown"] and "quoted words" in diff["rendered"]


def test_hidden_and_control_text_is_not_rendered_text():
    tree = el("div", el("p", "a ", el("span", "x", aria_hidden="true"),
                        el("button", "copy"), "b"))
    assert rc.rendered_features(tree)["text"] == "a b"


def test_a_fence_inside_a_list_item_and_tildes():
    md = "- run:\n\n  ~~~\n  ls -l\n  ~~~\n"
    feats = rc.markdown_features(md)
    assert feats["code"] == ["ls -l"]
    assert feats["lists"] == ["run:"]


def test_no_url_inside_code_is_a_link():
    feats = rc.markdown_features("use `https://a.example` here\n\n```\nhttps://b.example\n```\n")
    assert feats["links"] == []


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
def test_the_page_serialiser_reads_the_last_answered_turn_without_step_labels():
    src = rc.js_rendered_tree(ask.TURN, ask.ASSISTANT_BLOCK, ask.PROGRESS_TONE)
    harness = r"""
const T = (data) => ({nodeType: 3, data});
const E = (name, attrs, kids) => ({nodeType: 1, nodeName: name.toUpperCase(),
  attrs, childNodes: kids,
  getAttribute(k) { return k in this.attrs ? this.attrs[k] : null; },
  querySelector(s) { return this.querySelectorAll(s)[0] || null; },
  querySelectorAll(s) {
    const out = [];
    const walk = n => { for (const c of n.childNodes || []) {
      if (c.nodeType === 1) { if (match(c, s)) out.push(c); walk(c); } } };
    walk(this); return out; }});
const match = (n, s) => s === '[data-turn-key]' ? 'data-turn-key' in n.attrs
  : s.includes('data-chatgpt-')
    ? ('data-chatgpt-selection-message-id' in n.attrs
       || 'data-chatgpt-search-message-ids' in n.attrs)
  : 'data-markdown-text-style' in n.attrs;
const block = (tone, kids) => E('div', Object.assign(
  {'data-markdown-text-style': 'assistant-message'},
  tone ? {'data-markdown-text-tone': tone} : {}), kids);
const old = E('div', {'data-turn-key': 't1'}, [block(null, [T('old')])]);
const last = E('div', {'data-turn-key': 't2'}, [
  E('div', {'data-chatgpt-search-message-ids': 'u2  a2'}, []),
  block('tertiary', [T('検証を仕上げた')]),
  E('div', {'data-chatgpt-selection-message-id': 'a2'}, [
    block(null, [E('p', {}, [T('hi '), E('a', {href: 'https://h.example'}, [T('l')]),
                             {nodeType: 8}])])])]);
const pending = E('div', {'data-turn-key': 't3'}, []);
global.document = E('body', {}, [old, last, pending]);
process.stdout.write(eval(SRC));
""".replace("SRC", json.dumps(src))
    out = subprocess.run(["node", "-e", harness], capture_output=True,
                         text=True, check=True).stdout
    got = json.loads(out)
    assert got["turn_key"] == "t2"
    assert got["message_ids"] == ["a2", "u2"]
    assert got["tree"] == ["div", {}, [
        ["div", {}, [["p", {}, ["hi ", ["a", {"href": "https://h.example"},
                                        ["l"]]]]]]]]


# ---- the command, with fakes --------------------------------------------

@pytest.fixture
def world(monkeypatch, tmp_path):
    monkeypatch.setattr(ask, "ISSUED_PATH", str(tmp_path / "issued.jsonl"))
    monkeypatch.setattr(ask, "quit_if_free", lambda port: False)
    with open(ask.ISSUED_PATH, "w") as handle:
        handle.write(json.dumps({"conversation_id": "c-1"}) + "\n")
    turn = {"user": "q", "assistant": REPLY, "user_id": "u1",
            "assistant_id": "a1", "turn_exchange_id": "x1", "update_time": 1}
    fetches = []

    def fetch(conv, *a, **k):
        fetches.append(conv)
        t = dict(turn)
        if len(fetches) > 1:
            t.update(world_state["second"])
        return {"conversation_id": conv, "turns": [t], "settled": True}, \
            None, 9336, "W1"

    world_state = {"second": {}, "tree": RENDERED, "readers": [],
                   "message_ids": ["a1", "u1"]}

    def read(conv, reader=None):
        world_state["readers"].append(reader)
        return {"turn_key": "x1", "tree": world_state["tree"],
                "message_ids": world_state["message_ids"]}, {}, None

    monkeypatch.setattr(ask, "fetch_conversation", fetch)
    monkeypatch.setattr(ask, "read_conversation", read)
    world_state["fetches"] = fetches
    return world_state


def test_render_check_prints_a_match(world, capsys):
    assert ask.main(["render-check", "c-1"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["match"] and out["conversation_id"] == "c-1"
    assert out["assistant_id"] == "a1"
    assert world["fetches"] == ["c-1", "c-1"]
    assert world["readers"] == [ask.rendered_answer]


def test_render_check_reports_a_difference_and_exits_1(world, capsys):
    world["tree"] = el("div", el("p", "something else"))
    assert ask.main(["render-check", "c-1"]) == 1
    out = json.loads(capsys.readouterr().out)
    assert not out["match"] and out["differences"]


@pytest.mark.parametrize("second", [
    {"assistant_id": "a2"},
    # Same answer id, other source or update_time: review round 2, finding 4.
    {"assistant": "another source"},
    {"update_time": 2},
    {"turn_exchange_id": "x2"},
], ids=["other-id", "same-id-other-source", "same-id-later-update",
        "other-exchange"])
def test_render_check_refuses_an_answer_that_changed_meanwhile(world, capsys,
                                                               second):
    world["second"] = second
    assert ask.main(["render-check", "c-1"]) == 1
    captured = capsys.readouterr()
    assert captured.out == "" and "changed during the check" in captured.err


@pytest.mark.parametrize("ids", [["a0", "u0"], [], None],
                         ids=["another-turn", "no-ids", "field-missing"])
def test_render_check_refuses_a_rendering_not_shown_to_be_the_answers(
        world, capsys, ids):
    # Review round 2, finding 4: the viewer's last rendered turn must carry
    # the fetched answer's message id, or nothing is compared.
    world["message_ids"] = ids
    assert ask.main(["render-check", "c-1"]) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "does not carry the fetched answer's message id" in captured.err


def test_render_check_takes_only_an_issued_id(world, capsys):
    assert ask.main(["render-check", "not-ours"]) == 10
    assert world["fetches"] == []
