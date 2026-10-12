"""Compare a reply's markdown source with what the app renders for it.

`ask.py render-check ID` reads the last turn of an issued conversation twice:
its answer as markdown source, from the same snapshot a fetch returns, and
the answer as the viewer renders it, serialised from the page by
`js_rendered_tree` into a plain tree. Both are reduced here to the same
features, and the features are compared:

- text: every word outside code blocks, whitespace collapsed;
- code: each fenced code block's content, in order;
- lists: each list item's own text (nested lists and code left out);
- links: each link's text and target, in order.

Everything here is pure: the page is only serialised, and the comparison runs
on that tree, so it is tested on fixtures without the app. The markdown
reader covers what replies use (ATX headings, fences, lists, block quotes,
tables, inline and reference links, autolinks and bare URLs, emphasis and
code spans); anything else it reads as text, and a difference it then shows
is a finding about the reader or the app, which the report names, not a
verdict on the reply.
"""
import json
import re

TEXT_CONTEXT = 8            # words shown on each side of a text difference
VALUE_CONTEXT = 80          # characters shown of a differing value

# Elements serialised as nothing: controls, icons, and what the app hides
# from assistive technology (a duplicate rendering, such as math's).
SKIPPED = {"button", "svg", "style", "script", "template"}
BLOCKS = {"p", "div", "li", "ul", "ol", "pre", "h1", "h2", "h3", "h4", "h5",
          "h6", "blockquote", "table", "thead", "tbody", "tr", "td", "th",
          "br", "hr", "section", "figure", "figcaption", "details", "summary"}


def js_rendered_tree(turn, block, tertiary):
    """Page source: the last answered turn's answer blocks as one tree.

    A node is a string (a text node) or [tag, {href, aria-hidden}, children].
    The blocks are those last_assistant_text reads: the turn's assistant
    blocks minus the step labels. Nothing on the page is changed.

    `message_ids` are the message ids the turn's elements carry, which is
    what ties the rendering to one answer of the graph: read from the
    26.1007.30912 bundle (not yet seen live), an assistant message's content
    carries `data-chatgpt-selection-message-id` and a turn's search units
    `data-chatgpt-search-message-ids` (space separated), both the graph's
    message ids. ask.check_rendering refuses a rendering whose ids do not
    include the fetched answer's.
    """
    return r"""(() => {
      const ser = n => {
        if (n.nodeType === 3) return n.data;
        if (n.nodeType !== 1) return null;
        const attrs = {};
        for (const k of ['href', 'aria-hidden']) {
          const v = n.getAttribute(k); if (v !== null) attrs[k] = v;
        }
        return [n.nodeName.toLowerCase(), attrs,
                [...n.childNodes].map(ser).filter(c => c !== null)];
      };
      const turns = [...document.querySelectorAll(%s)]
        .filter(t => t.querySelector(%s));
      const t = turns[turns.length - 1]; if (!t) return null;
      const ids = new Set();
      for (const el of [t, ...t.querySelectorAll(
          '[data-chatgpt-selection-message-id], [data-chatgpt-search-message-ids]')]) {
        const one = el.getAttribute('data-chatgpt-selection-message-id');
        if (one) ids.add(one);
        for (const id of (el.getAttribute('data-chatgpt-search-message-ids')
                          || '').split(/\s+/))
          if (id) ids.add(id);
      }
      return JSON.stringify({
        turn_key: t.getAttribute('data-turn-key'),
        message_ids: [...ids].sort(),
        tree: ['div', {}, [...t.querySelectorAll(%s)]
          .filter(b => b.getAttribute('data-markdown-text-tone') !== %s)
          .map(ser)]});
    })()""" % (json.dumps(turn), json.dumps(block), json.dumps(block),
               json.dumps(tertiary))


# ---- the rendered side -------------------------------------------------

def _tag(node):
    return node[0] if isinstance(node, list) else None


def _skipped(node):
    return (_tag(node) in SKIPPED
            or (isinstance(node, list) and node[1].get("aria-hidden") == "true"))


def _text(node, leave=()):
    """A node's words, block boundaries as spaces, `leave` tags left out."""
    if isinstance(node, str):
        return node
    if _skipped(node) or node[0] in leave:
        return " "
    inner = "".join(_text(c, leave) for c in node[2])
    return f" {inner} " if node[0] in BLOCKS else inner


def _walk(node):
    if isinstance(node, list) and not _skipped(node):
        yield node
        for child in node[2]:
            yield from _walk(child)


def _inside(node, tags):
    """Every element under `node` (itself included) not inside one of `tags`."""
    if not isinstance(node, list) or _skipped(node):
        return
    yield node
    if node[0] in tags:
        return
    for child in node[2]:
        yield from _inside(child, tags)


def rendered_features(tree):
    code = []
    for el in _walk(tree):
        if el[0] == "pre":
            inner = next((c for c in el[2] if _tag(c) == "code"), el)
            code.append(_raw(inner).rstrip("\n"))
    lists = [_words(_text(["div", {}, el[2]], leave=("ul", "ol", "pre")))
             for el in _inside(tree, ("pre",)) if el[0] == "li"]
    links = [{"text": _words(_text(el)), "href": el[1]["href"]}
             for el in _inside(tree, ("pre",))
             if el[0] == "a" and "href" in el[1]]
    return {"text": _words(_text(tree, leave=("pre",))), "code": code,
            "lists": lists, "links": links}


def _raw(node):
    """Text content as written, for code: no block spacing added."""
    if isinstance(node, str):
        return node
    if _skipped(node):
        return ""
    if node[0] == "br":
        return "\n"
    return "".join(_raw(c) for c in node[2])


def _words(text):
    return " ".join(text.split())


# ---- the markdown side -------------------------------------------------

FENCE = re.compile(r"^( {0,3})(`{3,}|~{3,})(.*)$")
RULE = re.compile(r"^ {0,3}([-*_])( *\1){2,} *$")
ITEM = re.compile(r"^(\s*)([-*+]|\d{1,9}[.)])(\s+)(.*)$")
HEADING = re.compile(r"^ {0,3}#{1,6}(\s+|$)(.*?)(\s+#+\s*)?$")
QUOTE = re.compile(r"^ {0,3}> ?")
TABLE_RULE = re.compile(r"^\s*\|?\s*:?-{1,}:?\s*(\|\s*:?-{1,}:?\s*)*\|?\s*$")
REF_DEF = re.compile(r"^ {0,3}\[([^\]]+)\]:\s*<?(\S+?)>?(\s+.*)?$")
IMAGE = re.compile(r"!\[([^\]]*)\]\(([^)\s]*)(\s+\"[^\"]*\")?\)")
INLINE_LINK = re.compile(r"\[([^\]]*)\]\(<?([^)\s>]*)>?(\s+\"[^\"]*\")?\)")
REF_LINK = re.compile(r"\[([^\]]+)\](?:\[([^\]]*)\])?")
AUTOLINK = re.compile(r"<((?:https?|mailto):[^>\s]+)>")
BARE_URL = re.compile(r"(?<![\w(<\"'=/])(https?://[^\s<>]+)")
CODE_SPAN = re.compile(r"(`+)(.+?)\1", re.S)
EMPHASIS = re.compile(r"(\*\*\*|\*\*|\*|~~|___|__|\b_)(?=\S)(.+?)(?<=\S)\1(?!\w)")
ESCAPE = re.compile(r"\\([!\"#$%&'()*+,\-./:;<=>?@\[\\\]^_`{|}~])")


def _blocks(md):
    """(kind, payload) per line or fence: 'code' with its text, 'rule',
    'item' with (indent, marker width, text), 'refdef', or 'line'."""
    out, lines, i = [], md.split("\n"), 0
    while i < len(lines):
        line = lines[i]
        fence = FENCE.match(QUOTE.sub("", line))
        if fence and not (fence.group(2)[0] == "`" and "`" in fence.group(3)):
            indent, mark = len(fence.group(1)), fence.group(2)
            body, i = [], i + 1
            while i < len(lines):
                close = FENCE.match(QUOTE.sub("", lines[i]))
                if (close and close.group(2)[0] == mark[0]
                        and len(close.group(2)) >= len(mark)
                        and not close.group(3).strip()):
                    break
                text = QUOTE.sub("", lines[i])
                body.append(text[min(indent, len(text) - len(text.lstrip(" "))):])
                i += 1
            out.append(("code", "\n".join(body)))
            i += 1
            continue
        if RULE.match(line):
            out.append(("rule", None))
        elif REF_DEF.match(line):
            out.append(("refdef", None))
        else:
            item = ITEM.match(QUOTE.sub("", line))
            if item:
                out.append(("item", (len(item.group(1)),
                                     len(item.group(1) + item.group(2)
                                         + item.group(3)), item.group(4))))
            else:
                out.append(("line", line))
        i += 1
    return out


def _refs(md):
    refs = {}
    for line in md.split("\n"):
        m = REF_DEF.match(line)
        if m:
            refs.setdefault(m.group(1).strip().lower(), m.group(2))
    return refs


def _inline(text, refs, links=None):
    """Inline markdown to the words it renders; links found go to `links`,
    in the order they appear."""
    spans = []                        # (text, link or None) per placeholder

    def hold(value, found=None):
        spans.append((value, found))
        return f"\x00{len(spans) - 1}\x00"

    def link(label, target):
        label = _inline(label, refs)
        return hold(label, {"text": _words(label), "href": target})

    def ref(m):
        key = (m.group(2) or m.group(1)).strip().lower()
        return link(m.group(1), refs[key]) if key in refs else m.group(0)

    def bare(m):
        url = m.group(1).rstrip(".,:;!?*_~'\"")
        extra = url.count(")") - url.count("(")
        if extra > 0:
            url = url[:-extra]
        return hold(url, {"text": url, "href": url}) + m.group(1)[len(url):]

    text = CODE_SPAN.sub(lambda m: hold(m.group(2).strip() or m.group(2)), text)
    text = IMAGE.sub(lambda m: hold(m.group(1)), text)
    text = INLINE_LINK.sub(lambda m: link(m.group(1), m.group(2)), text)
    text = REF_LINK.sub(ref, text)
    text = AUTOLINK.sub(lambda m: hold(m.group(1), {"text": m.group(1),
                                                    "href": m.group(1)}), text)
    text = BARE_URL.sub(bare, text)
    for _ in range(3):
        text = EMPHASIS.sub(lambda m: m.group(2), text)
    text = ESCAPE.sub(lambda m: m.group(1), text)
    if links is not None:
        links.extend(spans[int(n)][1] for n in re.findall(r"\x00(\d+)\x00", text)
                     if spans[int(n)][1])
    return re.sub(r"\x00(\d+)\x00", lambda m: spans[int(m.group(1))][0], text)


def markdown_features(md):
    refs = _refs(md)
    words, code, lists, links = [], [], [], []
    item = None                       # (indent, width, [texts]) being read

    def close():
        nonlocal item
        if item is not None:
            lists.append(_words(" ".join(item[2])))
            item = None

    for kind, payload in _blocks(md):
        if kind == "code":
            code.append(payload)
            continue
        if kind in ("rule", "refdef"):
            close()
            continue
        if kind == "item":
            close()
            indent, width, rest = payload
            heading = HEADING.match(rest)
            rest = heading.group(2) if heading else rest
            text = _inline(rest, refs, links)
            item = (indent, width, [text])
            words.append(text)
            continue
        line = QUOTE.sub("", payload)
        while QUOTE.match(line):
            line = QUOTE.sub("", line)
        if not line.strip():
            close()
            continue
        if TABLE_RULE.match(line) and "-" in line and "|" in line:
            continue
        heading = HEADING.match(line)
        if heading:
            close()
            line = heading.group(2)
        elif item is not None and (len(line) - len(line.lstrip()) >= item[1]
                                   or line.lstrip() == line):
            # A continuation of the item: indented under it, or lazy.
            pass
        else:
            close()
        if "|" in line and line.strip().startswith("|"):
            line = " ".join(c.strip() for c in line.strip().strip("|").split("|"))
        text = _inline(line, refs, links)
        words.append(text)
        if item is not None:
            item[2].append(text)
    close()
    return {"text": _words(" ".join(words)), "code": code, "lists": lists,
            "links": links}


# ---- the comparison ----------------------------------------------------

def _clip(value):
    value = value if isinstance(value, str) else json.dumps(value,
                                                            ensure_ascii=False)
    return value if len(value) <= VALUE_CONTEXT else value[:VALUE_CONTEXT] + "…"


def _first_text_difference(a, b):
    left, right = a.split(), b.split()
    n = 0
    while n < min(len(left), len(right)) and left[n] == right[n]:
        n += 1
    lo = max(0, n - TEXT_CONTEXT)
    return {"feature": "text", "word": n,
            "markdown": " ".join(left[lo:n + TEXT_CONTEXT]),
            "rendered": " ".join(right[lo:n + TEXT_CONTEXT])}


def _first_item_difference(feature, a, b):
    for n, (x, y) in enumerate(zip(a, b)):
        if x != y:
            return {"feature": feature, "index": n, "markdown": _clip(x),
                    "rendered": _clip(y)}
    return {"feature": feature, "index": min(len(a), len(b)),
            "markdown_count": len(a), "rendered_count": len(b)}


def compare(markdown, rendered):
    """{"match", "counts", "differences"} for two feature sets."""
    differences = []
    if markdown["text"] != rendered["text"]:
        differences.append(_first_text_difference(markdown["text"],
                                                  rendered["text"]))
    for feature in ("code", "lists", "links"):
        if markdown[feature] != rendered[feature]:
            differences.append(_first_item_difference(
                feature, markdown[feature], rendered[feature]))
    counts = {f: {"markdown": len(markdown[f]), "rendered": len(rendered[f])}
              for f in ("code", "lists", "links")}
    counts["words"] = {"markdown": len(markdown["text"].split()),
                       "rendered": len(rendered["text"].split())}
    return {"match": not differences, "counts": counts,
            "differences": differences}


def check(md, tree):
    return compare(markdown_features(md), rendered_features(tree))
