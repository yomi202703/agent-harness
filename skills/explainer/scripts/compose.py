"""Pages: one JSON file per page, its rules, its per-sentence checks, and the fragment it renders to.

A page is `label` and `ask`, then sections. A section has an id, the question `q` (the H3, which ends with ？), a tab
label `short`, the figure `fig` (a view key of the model), an optional `table`, and sub-headings. A sub-heading has an
id, the heading `h`, the claim ids it rests on, and `text`: a line is a paragraph, a line starting "- " a bullet. The
lit parts of a sub-heading are its claims' `about` that the section's figure shows; of a section, the union over its
sub-headings. Section and sub-heading ids are unique across the project and never change with the wording.

Inline, text may link another page as [label](page.html); no HTML, no citation markup: evidence lives in the ledger.
"""
from __future__ import annotations

import html
import json
import re
import subprocess
import unicodedata
from dataclasses import dataclass, field

from project import Project, digest, dump, validate, write_atomic

HYP = '<span class="hyp" tabindex="0" title="出典に書かれていない推論。台帳の仮説として、どの事実から推したかを持つ">仮説</span>'
LINK = re.compile(r"\[([^\]]+)\]\(([^)\s]+)\)")
QUESTION = ("？",)


@dataclass
class Context:
    """What the page checks read besides the page itself."""
    project: Project
    claims: dict[str, dict]
    model: object
    pages: list[dict] = field(default_factory=list)      # every other page, for id uniqueness
    layouts: dict[str, dict] | None = None               # given only by the full check
    nouns: list[str] = field(default_factory=list)

    @classmethod
    def build(cls, project, claims, model, pages=(), layouts=None):
        return cls(project, {c["id"]: c for c in claims}, model, list(pages), layouts, proper_nouns(project, model))


def proper_nouns(project: Project, model) -> list[str]:
    names = {*model.names(), *(s["label"] for s in project.sources().values()), *project.config.get("proper_nouns", ())}
    return sorted({n for n in (norm(x).strip() for x in names) if len(n) >= 2}, key=len, reverse=True)


def norm(t: str) -> str:
    return unicodedata.normalize("NFKC", t)


# ---------- files
def page_path(project: Project, pid: str):
    return project.path("pages_dir") / f"{pid}.json"


def read_pages(project: Project, broken: dict | None = None) -> tuple[list[dict], list[str]]:
    """The valid pages and the failures of the others; broken, when given, gains each failing file's stem."""
    d = project.path("pages_dir")
    pages, errs = [], []
    for p in sorted(d.glob("*.json")) if d.is_dir() else []:
        try:
            doc = json.loads(p.read_text(encoding="utf-8"))
        except ValueError as exc:
            bad = [f"{p.name}: not JSON: {exc}"]
        else:
            bad = validate("page", doc, p.name)
            if not bad and doc["id"] != p.stem:
                bad = [f"{p.name}: id {doc['id']} is not the file name"]
        errs += bad
        if bad and broken is not None:
            broken[p.stem] = bad
        if not bad:
            pages.append(doc)
    order = {x["id"]: i for i, x in enumerate(project.config["parts"])}
    pages.sort(key=lambda d: (order.get(d["part"], 99), natural(d["id"])))
    return pages, errs


def natural(s: str):
    return [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", s)]


def write_page(project: Project, page: dict) -> None:
    write_atomic(page_path(project, page["id"]), dump(page))


# ---------- text
def blocks(text: str) -> list[tuple[str, object]]:
    """Paragraphs and bullet lists in the order written."""
    out: list[list] = []
    for line in (text or "").splitlines() + [""]:
        t = line.strip()
        if t.startswith("- "):
            if not (out and out[-1][0] == "ul" and out[-1][2]):
                out.append(["ul", [], True])
            out[-1][1].append(t[2:].strip())
        else:
            if out:
                out[-1][2] = False
            if t:
                out.append(["p", t, False])
    return [(k, v) for k, v, _ in out]


def sentences(text: str) -> list[str]:
    out = []
    for kind, v in blocks(text):
        for item in (v if kind == "ul" else [v]):
            out += [s.strip() for s in re.split(r"(?<=[。！？!?])|(?<=\.)\s+", item) if s.strip()]
    return out


def plain(t: str) -> str:
    return LINK.sub(r"\1", t)


def inline(t: str) -> str:
    out, pos = [], 0
    for m in LINK.finditer(t):
        out.append(html.escape(t[pos:m.start()], quote=False))
        out.append(f'<a href="{html.escape(m.group(2))}">{html.escape(m.group(1), quote=False)}</a>')
        pos = m.end()
    out.append(html.escape(t[pos:], quote=False))
    return "".join(out)


def units(page: dict, claims: dict[str, dict]) -> list[tuple[str, str, list[dict]]]:
    """Every checked sentence of a page with the claims it rests on: headings `h`, the sentences of `text`, and
    table cells (a head cell rests on every row's claims)."""
    out = []
    for s in page["sections"]:
        for ti, t in enumerate(s.get("table", ())):
            every = [claims[c] for r in t["rows"] for c in r["claims"] if c in claims]
            out += [(f"{s['id']} table {ti + 1} head", c, every) for c in t["head"] if c.strip()]
            for ri, r in enumerate(t["rows"], 1):
                cs = [claims[c] for c in r["claims"] if c in claims]
                out += [(f"{s['id']} table {ti + 1} row {ri}", c, cs) for c in r["cells"] if c.strip()]
        for h in s["subs"]:
            cs = [claims[c] for c in h["claims"] if c in claims]
            out.append((f"{h['id']} heading", h["h"], cs))
            out += [(f"{h['id']} text", x, cs) for x in sentences(h["text"])]
    return out


NUMBER = re.compile(r"\d+")


def mechanical(sentence: str, claims: list[dict], nouns: list[str]) -> list[str]:
    """Numbers, dates and proper nouns the sentence uses that no referenced claim's `says` has."""
    s, says = norm(plain(sentence)), norm(" ".join(c["says"] for c in claims))
    out = []
    have = set(NUMBER.findall(says))
    miss = [n for n in dict.fromkeys(NUMBER.findall(s)) if n not in have]
    if miss:
        out.append(f"number or date {', '.join(miss)} is in no referenced claim")
    rest = s
    for n in nouns:          # longest first, so a name inside a longer name is not counted twice
        if n in rest:
            rest = rest.replace(n, " ")
            if n not in says:
                out.append(f"proper noun {n} is in no referenced claim")
    return out


def sentence_errors(project: Project, page: dict, ctx: Context) -> list[str]:
    """The mechanical check per sentence, cached by a hash of the sentence, its claims and the noun list."""
    from judge import read_cache, sentence_key
    cache = read_cache(project.sentences_judged)
    nouns_key = digest(ctx.nouns)
    errs, fresh = [], {}
    for where, s, cs in units(page, ctx.claims):
        k = sentence_key(s, cs)
        got = cache.get(k, {}).get("mech")
        if got is None or got.get("nouns") != nouns_key:
            got = {"nouns": nouns_key, "errors": mechanical(s, cs, ctx.nouns)}
            fresh[k] = got
        errs += [f"page {page['id']} {where}: {e}: {s[:40]}" for e in got["errors"]]
    if fresh and not project.dry:   # a configuration trial keeps nothing
        with project.lock():
            cache = read_cache(project.sentences_judged)
            for k, v in fresh.items():
                cache.setdefault(k, {})["mech"] = v
            write_atomic(project.sentences_judged, dump(cache))
    return errs


def judged_errors(project: Project, page: dict, ctx: Context) -> list[str]:
    """Sentences the light model has not judged, or reports as stating a fact their claims do not."""
    from judge import read_cache, sentence_key
    cache = read_cache(project.sentences_judged)
    errs = []
    for where, s, cs in units(page, ctx.claims):
        j = cache.get(sentence_key(s, cs), {}).get("judge")
        if j is None:
            errs.append(f"page {page['id']} {where}: sentence not judged; run explainer.py judge: {s[:40]}")
        elif not j["ok"]:
            errs.append(f"page {page['id']} {where}: states a fact its claims do not ({j['reason']}): {s[:40]}")
    return errs


# ---------- rules
def lit(ids: list[str], ctx: Context, fig: str) -> list[str]:
    shown = ctx.model.views.get(fig, {}).get("elements", set())
    return sorted({a for c in ids if c in ctx.claims for a in ctx.claims[c]["about"] if a in shown})


def page_errors(page: dict, ctx: Context) -> list[str]:
    """Every rule of a page that needs no model judgment."""
    project = ctx.project
    errs = validate("page", page, f"page {page.get('id', '?')}")
    if errs:
        return errs
    pid = page["id"]
    feats = project.config.get("features", {})
    parts = {p["id"] for p in project.config["parts"]}
    if page["part"] not in parts:
        errs.append(f"page {pid}: part {page['part']} is not a part of explainer.json")
    if not page["ask"].endswith(QUESTION):
        errs.append(f"page {pid}: the page question ask ends with ？: {page['ask'][:30]}")
    taken = {x["id"]: p["id"] for p in ctx.pages if p["id"] != pid for s in p["sections"] for x in (s, *s["subs"])}
    mine: set[str] = set()
    secs = page["sections"]
    n_orig = next((i for i, s in enumerate(secs) if not s.get("original")), len(secs))
    if any(s.get("original") for s in secs[n_orig:]):
        errs.append(f"page {pid}: sections showing originals come first")
    if n_orig < len(secs) and not secs[n_orig].get("table"):
        errs.append(f"page {pid} {secs[n_orig]['id']}: the first section after the originals answers the page question in a table")
    qa = read_feature(project, "open_questions") if "open_questions" in feats else None
    sheets = read_feature(project, "sheets") if "sheets" in feats else None
    for s in secs:
        at = f"page {pid} {s['id']}"
        for x in (s, *s["subs"]):
            if x["id"] in taken:
                errs.append(f"{at}: id {x['id']} is also used on page {taken[x['id']]}")
            if x["id"] in mine:
                errs.append(f"{at}: id {x['id']} is used twice on this page")
            mine.add(x["id"])
        if not s["q"].endswith(QUESTION):
            errs.append(f"{at}: the section heading q is a question ending with ？: {s['q'][:30]}")
        view = ctx.model.views.get(s["fig"])
        if view is None:
            errs.append(f"{at}: figure {s['fig']} is not a view of the model")
        elif ctx.layouts is not None and s["fig"] not in ctx.layouts:
            errs.append(f"{at}: figure {s['fig']} has no layout; write one with explainer.py layout add")
        refs = [(f"{at} table {ti + 1} row {ri}", r["claims"]) for ti, t in enumerate(s.get("table", ()))
                for ri, r in enumerate(t["rows"], 1)]
        refs += [(f"page {pid} {h['id']}", h["claims"]) for h in s["subs"]]
        for where, ids in refs:
            for c in ids:
                if c not in ctx.claims:
                    errs.append(f"{where}: claim {c} is not in the ledger")
                elif view is not None and not set(ctx.claims[c]["about"]) & view["elements"]:
                    errs.append(f"{where}: claim {c} is about {ctx.claims[c]['about']}, none of which figure {s['fig']} shows")
        for t in s.get("table", ()):
            for r in t["rows"]:
                if len(r["cells"]) != len(t["head"]):
                    errs.append(f"{at}: a table row has {len(r['cells'])} cells under {len(t['head'])} heads")
        if s.get("sheets") and sheets is None:
            errs.append(f"{at}: sheets need features.sheets in explainer.json")
        for x in s.get("sheets", ()):
            if sheets is not None and x not in sheets:
                errs.append(f"{at}: sheet {x} is not in {feats['sheets']}")
        if s.get("open") and qa is None:
            errs.append(f"{at}: open questions need features.open_questions in explainer.json")
        for o in s.get("open", ()):
            if qa is not None and o["qa"] not in qa:
                errs.append(f"{at}: open question {o['qa']} is not in {feats['open_questions']}")
            if not o["q"].endswith(QUESTION):
                errs.append(f"{at}: an open question ends with ？: {o['q'][:30]}")
        for h in s["subs"]:
            hat = f"page {pid} {h['id']}"
            if h["h"].rstrip().endswith(("？", "?")):
                errs.append(f"{hat}: a sub-heading is an answer, not a question: {h['h'][:30]}")
            if h["h"].startswith("→") or "次へ" in h["h"]:
                errs.append(f"{hat}: no '→ next' sub-heading")
            if any(line.strip().startswith("|") for line in h["text"].splitlines()):
                errs.append(f"{hat}: a table goes on the section, not in the text")
            for shot in h.get("shots", ()):
                src = project.sources().get(shot["source"])
                if not feats.get("shots"):
                    errs.append(f"{hat}: shots need features.shots in explainer.json")
                elif src is None or src["kind"] not in ("pdf", "sent"):
                    errs.append(f"{hat}: shot {shot['source']} is not a registered pdf or sent-deck source")
                elif project.source_class(shot["source"]) is None:
                    errs.append(f"{hat}: shot {shot['source']} is not in an admitted evidence class")
    for where, text in texts(page):
        if re.search(r"<[a-zA-Z/!]", text):
            errs.append(f"page {pid} {where}: no raw HTML: {text[:30]}")
        for m in LINK.finditer(text):
            if not re.fullmatch(r"[\w./-]+\.html(#[\w-]*)?", m.group(2)):
                errs.append(f"page {pid} {where}: a link names a page (x.html); evidence goes in the ledger: {m.group(0)[:40]}")
        for w in project.config.get("replace_words", ()):
            if w["word"] in text:
                errs.append(f"page {pid} {where}: write {w['with']} instead of {w['word']}")
    if not errs:
        errs += sentence_errors(project, page, ctx)
    if not errs and project.config.get("outbound_command"):
        errs += outbound(project, render(page, ctx))
    return errs


def texts(page: dict):
    yield "label", page["label"]
    yield "ask", page["ask"]
    for s in page["sections"]:
        yield s["id"], s["q"]
        yield s["id"] + " short", s["short"]
        for t in s.get("table", ()):
            for c in [*t["head"], *(c for r in t["rows"] for c in r["cells"])]:
                yield s["id"] + " table", c
        for o in s.get("open", ()):
            yield s["id"] + " open", o["q"]
        for h in s["subs"]:
            yield h["id"], h["h"]
            yield h["id"], h["text"]


def shared_figs(page: dict) -> list[str]:
    """Sections of one page that share a figure, which are usually cut too fine (a warning, not a refusal)."""
    by: dict[str, list[str]] = {}
    for s in page["sections"]:
        by.setdefault(s["fig"], []).append(s["id"])
    return [f"page {page['id']}: sections {', '.join(v)} share figure {k}" for k, v in by.items() if len(v) > 1]


def read_feature(project: Project, name: str) -> dict:
    p = project.dir / project.config["features"][name]
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def outbound(project: Project, frag: str) -> list[str]:
    """The project's outbound-words command, run on the rendered fragment written to a file in the project."""
    tmp = project.dir / ".explainer" / "outbound.check.html"
    write_atomic(tmp, frag)
    r = subprocess.run([*project.config["outbound_command"], str(tmp)], cwd=project.dir, capture_output=True, text=True)
    tmp.unlink(missing_ok=True)
    return [] if r.returncode == 0 else [f"outbound words: {(r.stdout or r.stderr).strip()[:400]}"]


def qa_coverage(project: Project, pages: list[dict], claims: list[dict]) -> list[str]:
    """An open question is listed by exactly one section; an answered one by none, and it is a source some claim cites."""
    if "open_questions" not in project.config.get("features", {}):
        return []
    qa, out = read_feature(project, "open_questions"), []
    listed: dict[str, list[str]] = {}
    for p in pages:
        for s in p["sections"]:
            for o in s.get("open", ()):
                listed.setdefault(o["qa"], []).append(s["id"])
    cited = {loc["source"] for c in claims for loc in c.get("evidence", ())}
    for k, v in qa.items():
        n = listed.get(k, [])
        if v.get("open") and len(n) != 1:
            out.append(f"question {k} is open and listed by {len(n)} sections; list it on one")
        if not v.get("open") and n:
            out.append(f"question {k} is answered but listed as open on {', '.join(n)}")
        if not v.get("open") and k not in cited:
            out.append(f"question {k} is answered but no claim cites it as evidence")
    return out


# ---------- render
def is_hyp(ids: list[str], ctx: Context) -> bool:
    return any(ctx.claims.get(c, {}).get("kind") == "hypothesis" for c in ids)


def render_table(t: dict, s: dict, ctx: Context) -> list[str]:
    out = ['      <table class="cmp">', "        <tr>" + "".join(f"<th>{inline(c)}</th>" for c in t["head"]) + "</tr>"]
    for r in t["rows"]:
        cells = [f"<td>{inline(c)}</td>" for c in r["cells"]]
        if r.get("mark"):
            cells[-1] = f'<td><span class="dec {r["mark"]}">{inline(r["cells"][-1])}</span></td>'
        if is_hyp(r["claims"], ctx):
            cells[0] = cells[0].replace("<td>", "<td>" + HYP, 1)
        out.append(f'        <tr data-hl="{" ".join(lit(r["claims"], ctx, s["fig"]))}">' + "".join(cells) + "</tr>")
    out.append("      </table>")
    return out


def render_sub(h: dict, s: dict, ctx: Context) -> str:
    out = [f'    <div class="beat so" id="{h["id"]}" data-hl="{" ".join(lit(h["claims"], ctx, s["fig"]))}">'
           f'<h4><span class="xid">{h["id"]}</span>{HYP if is_hyp(h["claims"], ctx) else ""}{inline(h["h"])}</h4>']
    for kind, v in blocks(h["text"]):
        if kind == "p":
            out.append(f"      <p>{inline(v)}</p>")
        else:
            out += ["      <ul>", *(f"        <li>{inline(b)}</li>" for b in v), "      </ul>"]
    shots = h.get("shots", ())
    if shots:
        out.append('      <div class="shots">')
        for shot in shots:
            src = ctx.project.sources()[shot["source"]]
            cap = html.escape(f"{src.get('title') or src['label']} p{shot['page']}")
            out.append(f'      <figure class="shot"><img src="src/shot_{shot["source"]}_p{shot["page"]}.png" alt="{cap}">'
                       f"<figcaption>{cap}</figcaption></figure>")
        out.append("      </div>")
    out[-1] += "</div>"
    return "\n".join(out)


def render(page: dict, ctx: Context) -> str:
    out = []
    feats = ctx.project.config.get("features", {})
    qa = read_feature(ctx.project, "open_questions") if "open_questions" in feats else {}
    colours = feats.get("open_question_colours", {})
    for s in page["sections"]:
        hl = sorted({a for h in s["subs"] for a in lit(h["claims"], ctx, s["fig"])})
        out += ["", f'    <h3 class="beat" id="{s["id"]}" data-short="{html.escape(s["short"])}" data-fig="{s["fig"]}" '
                    f'data-hl="{" ".join(hl)}"><span class="xid">{s["id"]}</span>{inline(s["q"])}</h3>']
        for t in s.get("table", ()):
            out += render_table(t, s, ctx)
        out += [f'      <div class="xl-sheet" data-sheet="{html.escape(x)}"></div>' for x in s.get("sheets", ())]
        out += [render_sub(h, s, ctx) for h in s["subs"]]
        if s.get("open"):
            out.append('    <div class="open-q"><p class="open-h">まだ答えのない問い</p><ul>')
            for o in s["open"]:
                q = qa.get(o["qa"], {})
                colour = colours.get(str(q.get("state", "")))
                style = f' style="--qa: {html.escape(colour)}"' if colour else ""
                out.append(f'      <li>{inline(o["q"])} <span class="qa-st" data-qa="{html.escape(str(q.get("state", "")))}"{style}>'
                           f'{html.escape(str(q.get("label", o["qa"])))} {html.escape(str(q.get("date") or "")[5:10])}'
                           f'・{html.escape(str(q.get("state", "")))}</span></li>')
            out.append("    </ul></div>")
    return "\n".join(out) + "\n"


def page_sources(page: dict, ctx: Context) -> list[str]:
    """The sources the page's claims rest on, in order of first use (a hypothesis through its from claims)."""
    keys = []
    def add(cid, depth=0):
        c = ctx.claims.get(cid)
        if not c:
            return
        keys.extend(loc["source"] for loc in c.get("evidence", ()))
        if depth == 0:
            for f in c.get("from", ()):
                add(f, 1)
    for s in page["sections"]:
        for t in s.get("table", ()):
            for r in t["rows"]:
                for c in r["claims"]:
                    add(c)
        for h in s["subs"]:
            for c in h["claims"]:
                add(c)
    return list(dict.fromkeys(keys))
