"""Every write and check of a project. The command line and the CMS editor both come through here.

A write validates its input against the schema, runs the checks that need no model judgment, and writes nothing
when any fails; it returns the failures. Every write holds the project lock, so writers at the same time all land.
"""
from __future__ import annotations

import copy
import json
import os
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

import compose
import drawio_figs
import judge
import ledger
import workspace
from project import STATE, Project, ProjectError, config_errors, dump, validate, write_atomic


@dataclass
class State:
    model: workspace.Model
    claims: list[dict]
    pages: list[dict]
    layouts: dict[str, dict]
    errors: list[str]           # files that do not parse or match their schema
    broken: dict[str, dict[str, list[str]]]   # "claim", "page", "layout" -> id -> its failures among errors

    def errors_except(self, kind: str, ident) -> list[str]:
        """The file failures a write of this one item does not repair."""
        mine = set(self.broken[kind].get(ident, ()))
        return [e for e in self.errors if e not in mine]

    def ctx(self, project: Project, *, full: bool = False, pages=None) -> compose.Context:
        return compose.Context.build(project, self.claims, self.model, self.pages if pages is None else pages,
                                     self.layouts if full else None)


def state(project: Project, *, export: bool = False) -> State:
    model = workspace.load(project, export_dsl=export)
    broken = {"claim": {}, "page": {}, "layout": {}}
    claims, c_errs = ledger.read(project, broken["claim"])
    pages, p_errs = compose.read_pages(project, broken["page"])
    layouts, l_errs = drawio_figs.read_layouts(project, broken["layout"])
    return State(model, claims, pages, layouts, c_errs + p_errs + l_errs, broken)


def not_object(what: str, v) -> list[str]:
    """A named refusal for input that is not a JSON object, before any field is read."""
    return [] if isinstance(v, dict) else [f"{what}: input is not a JSON object"]


# ---------- claims
def claim_add(project: Project, items: dict | list[dict]) -> list[str]:
    """Add one claim or a list; a list lands whole or not at all."""
    items = items if isinstance(items, list) else [items]
    with project.lock():
        st = state(project)
        if st.errors:
            return st.errors
        claims, new, errs = list(st.claims), [], []
        given = given_ids(project)
        for n, c in enumerate(items, 1):
            if not isinstance(c, dict):
                errs.append(f"claim input {n}: not a JSON object")
                continue
            if "id" in c and not (isinstance(c["id"], str) and ledger.ID.fullmatch(c["id"])):
                errs.append(f"claim input {n}: id {c['id']!r} does not match {ledger.ID.pattern}")
                continue
            c = {"id": c.get("id") or ledger.next_id(claims, given["c"]), **{k: v for k, v in c.items() if k != "id"}}
            same = next((x for x in claims if x["id"] == c["id"]), None)
            if same is not None:
                if ledger.canonical(same) != ledger.canonical(c):
                    errs.append(f"claim {c['id']}: two claims share this id with different content; pick another id or replace it")
                continue
            claims.append(c)
            new.append(c)
        by_id = {x["id"]: x for x in claims}
        for c in new:
            errs += ledger.claim_errors(project, c, by_id, st.model)
        if not errs and new:
            ledger.write(project, claims)
            if (top := ledger.highest(claims, given["c"])) != given["c"]:
                write_atomic(project.dir / IDS, dump({**given, "c": top}))
            for c in new:
                print(c["id"])
        return errs


def claim_replace(project: Project, cid: str, c: dict) -> list[str]:
    if errs := not_object(f"claim {cid}", c):
        return errs
    with project.lock():
        st = state(project)
        if errs := st.errors_except("claim", cid):
            return errs
        c = {"id": cid, **{k: v for k, v in c.items() if k != "id"}}
        if cid in st.broken["claim"]:   # a hand-broken line of this id: the replacement takes its place
            claims = [*(x for x in st.claims if x["id"] != cid), c]
        elif any(x["id"] == cid for x in st.claims):
            claims = [c if x["id"] == cid else x for x in st.claims]
        else:
            return [f"claim {cid}: not in the ledger"]
        by_id = {x["id"]: x for x in claims}
        errs = ledger.claim_errors(project, c, by_id, st.model)
        for x in claims:
            if cid in x.get("from", ()):
                errs += ledger.claim_errors(project, x, by_id, st.model)
        if not errs:
            ctx = compose.Context.build(project, claims, st.model, st.pages)
            errs = project.hold_back(lambda: [e for p in st.pages if any(cid in ids for ids in refs(p))
                                              for e in compose.page_errors(p, ctx)])
        if not errs:
            ledger.write(project, claims)
        return errs


def claim_remove(project: Project, cid: str) -> list[str]:
    with project.lock():
        st = state(project)
        if errs := st.errors_except("claim", cid):
            return errs
        if not any(x["id"] == cid for x in st.claims) and cid not in st.broken["claim"]:
            return [f"claim {cid}: not in the ledger"]
        used = ledger.uses(project, cid, st.claims, st.pages, list(st.layouts.values()))
        if used:
            return [f"claim {cid}: still referred to by {', '.join(used)}"]
        ledger.write(project, [x for x in st.claims if x["id"] != cid])
        return []


def refs(page: dict):
    for s in page["sections"]:
        for t in s.get("table", ()):
            for r in t["rows"]:
                yield r["claims"]
        for h in s["subs"]:
            yield h["claims"]


# ---------- pages
IDS = Path(STATE) / "ids.json"   # engine state: the highest claim, section and sub-heading numbers ever given, so a removed id is never given again


def given_ids(project: Project) -> dict[str, int]:
    f = project.dir / IDS
    return {"c": 0, "s": 0, "h": 0, **(json.loads(f.read_text(encoding="utf-8")) if f.is_file() else {})}


def listed(v) -> list[dict]:
    """The objects of a list, ignoring anything else, which the schema check names."""
    return [x for x in v if isinstance(x, dict)] if isinstance(v, list) else []


def next_ids(pages: list[dict], floor: dict[str, int] | None = None) -> dict[str, int]:
    n = dict(floor or {"s": 0, "h": 0})
    for p in pages:
        for s in listed(p.get("sections")):
            for x in (s, *listed(s.get("subs"))):
                if isinstance(x.get("id"), str) and re.fullmatch(r"[sh]\d+", x["id"]):
                    n[x["id"][0]] = max(n[x["id"][0]], int(x["id"][1:]))
    return n


def give_ids(page: dict, others: list[dict], floor: dict[str, int] | None = None) -> dict:
    """Ids for new sections and sub-headings, unique across the project; existing ids stay."""
    page = copy.deepcopy(page)
    if not isinstance(page.get("sections"), list):
        return page   # the schema check names it
    n = next_ids([*others, page], floor)
    secs = []
    for s in page["sections"]:
        if not isinstance(s, dict):
            secs.append(s)
            continue
        if "id" not in s:
            n["s"] += 1
            s = {"id": f"s{n['s']}", **s}
        if isinstance(s.get("subs"), list):
            subs = []
            for h in s["subs"]:
                if isinstance(h, dict) and "id" not in h:
                    n["h"] += 1
                    h = {"id": f"h{n['h']}", **h}
                subs.append(h)
            s = {**s, "subs": subs}
        secs.append(s)
    page["sections"] = secs
    return page


def reserve_ids(project: Project, page: dict) -> dict:
    """The page with ids for its new sections and sub-headings, recorded as given, for a page proposed but not written."""
    with project.lock():
        floor = given_ids(project)
        others = [p for p in compose.read_pages(project)[0] if p.get("id") != page.get("id")]
        page = give_ids(page, others, floor)
        n = next_ids([*others, page], floor)
        if n != floor:
            write_atomic(project.dir / IDS, dump(n))
        return page


def page_write(project: Project, page: dict, *, new: bool | None, judged: bool = False) -> list[str]:
    """Check one page against the project and write it. new=True refuses an existing id, False a missing one."""
    if errs := not_object("page", page):
        return errs
    with project.lock():
        st = state(project)
        if errs := st.errors_except("page", page.get("id")):
            return errs
        others = [p for p in st.pages if p.get("id") != page.get("id")]
        exists = len(others) != len(st.pages) or page.get("id") in st.broken["page"]
        if new is True and exists:
            return [f"page {page.get('id')}: exists; use page replace or page edit"]
        if new is False and not exists:
            return [f"page {page.get('id')}: not found"]
        floor = given_ids(project)
        page = give_ids(page, others, floor)
        ctx = compose.Context.build(project, st.claims, st.model, others)
        errs = project.hold_back(lambda: compose.page_errors(page, ctx) or (judged and judge_page(project, page, ctx)) or [])
        if not errs:
            compose.write_page(project, page)
            n = next_ids([*others, page], floor)
            if n != floor:
                write_atomic(project.dir / IDS, dump(n))
        return errs


def judge_page(project: Project, page: dict, ctx: compose.Context) -> list[str]:
    """The light model's per-sentence judgment, for the sentences whose result is not cached."""
    us = compose.units(page, ctx.claims)
    got = judge.judge_sentences(project, [(f"page {page['id']} {w}", s, cs) for w, s, cs in us], log=lambda *_: None)
    errs = []
    for w, s, cs in us:
        v = got.get(judge.sentence_key(s, cs))
        if v is not None and not v["ok"]:
            errs.append(f"page {page['id']} {w}: states a fact its claims do not ({v['reason']}): {s[:40]}")
    return errs


def find_item(pages: list[dict], item: str):
    for p in pages:
        for si, s in enumerate(p["sections"]):
            if s["id"] == item:
                return p, si, None
            for hi, h in enumerate(s["subs"]):
                if h["id"] == item:
                    return p, si, hi
    raise ProjectError(f"no section or sub-heading {item}")


def page_edit(project: Project, item: str, fields: dict, *, judged: bool = False) -> list[str]:
    """Change the fields of one section or sub-heading, addressed by its id."""
    if errs := not_object(item, fields):
        return errs
    if "id" in fields or "subs" in fields:
        return [f"{item}: an edit changes wording and fields, not the id or the sub-headings"]
    with project.lock():
        return _edit(project, item, fields, judged)


def _edit(project, item, fields, judged):
    p, si, hi = find_item(read_pages(project), item)
    p = copy.deepcopy(p)
    target = p["sections"][si] if hi is None else p["sections"][si]["subs"][hi]
    for k, v in fields.items():
        if v is None:
            target.pop(k, None)
        else:
            target[k] = v
    return page_write(project, p, new=False, judged=judged)


def page_add_sub(project: Project, after: str, sub: dict) -> list[str]:
    """Add a sub-heading after a sub-heading, or first under a section."""
    if errs := not_object(f"sub-heading after {after}", sub):
        return errs
    with project.lock():
        p, si, hi = find_item(read_pages(project), after)
        p = copy.deepcopy(p)
        p["sections"][si]["subs"].insert(0 if hi is None else hi + 1, sub)
        return page_write(project, p, new=False)


def page_add_section(project: Project, after: str, section: dict) -> list[str]:
    if errs := not_object(f"section after {after}", section):
        return errs
    with project.lock():
        p, si, hi = find_item(read_pages(project), after)
        if hi is not None:
            return [f"{after}: a section goes after a section"]
        p = copy.deepcopy(p)
        p["sections"].insert(si + 1, section)
        return page_write(project, p, new=False)


def page_remove_item(project: Project, item: str) -> list[str]:
    with project.lock():
        p, si, hi = find_item(read_pages(project), item)
        p = copy.deepcopy(p)
        if hi is None:
            del p["sections"][si]
        else:
            del p["sections"][si]["subs"][hi]
        return page_write(project, p, new=False)


def page_remove(project: Project, pid: str) -> list[str]:
    with project.lock():
        path = compose.page_path(project, pid)
        if path.resolve().parent != project.path("pages_dir") or not path.exists():
            return [f"page {pid}: not found"]
        path.unlink()
        return []


def read_pages(project: Project) -> list[dict]:
    pages, errs = compose.read_pages(project)
    if errs:
        raise ProjectError("; ".join(errs))
    return pages


# ---------- layouts
def layout_write(project: Project, lay: dict, *, new: bool | None) -> list[str]:
    if errs := not_object("layout", lay):
        return errs
    with project.lock():
        st = state(project)
        fid = lay.get("id")
        if errs := st.errors_except("layout", fid):
            return errs
        exists = fid in st.layouts or fid in st.broken["layout"]
        if new is True and exists:
            return [f"layout {fid}: exists; use layout replace"]
        if new is False and not exists:
            return [f"layout {fid}: not found"]
        nouns = compose.proper_nouns(project, st.model)
        errs = drawio_figs.layout_errors(project, lay, st.model, {c["id"]: c for c in st.claims}, nouns)
        if not errs:
            write_atomic(drawio_figs.layout_path(project, fid), compose.dump(lay))
        return errs


def layout_remove(project: Project, fid: str) -> list[str]:
    with project.lock():
        path = drawio_figs.layout_path(project, fid)
        if path.resolve().parent != project.path("layouts_dir") or not path.exists():
            return [f"layout {fid}: not found"]
        users = [f"page {p['id']} {s['id']}" for p in read_pages(project) for s in p["sections"] if s["fig"] == fid]
        if users:
            return [f"layout {fid}: still drawn by {', '.join(users)}"]
        path.unlink()
        return []


# ---------- configuration
def mechanical_errors(project: Project) -> list[str]:
    """Every failure of the project, under its current configuration, that needs no model judgment.

    A figure with no layout yet is not one: layouts come after pages (Spec item 12), and check refuses it."""
    errs = config_errors(project.config)
    if errs:
        return errs
    st = state(project)
    errs = [*st.model.errors, *st.errors, *ledger.ledger_errors(project, st.claims, st.model)]
    ctx = st.ctx(project)
    for p in st.pages:
        errs += compose.page_errors(p, ctx)
    errs += [e for lay in st.layouts.values() for e in drawio_figs.layout_errors(project, lay, st.model, ctx.claims, ctx.nouns)]
    return errs


def save_config_checked(project: Project, cfg: dict) -> list[str]:
    """Write the configuration only when the project under it fails no check; a refusal leaves no file written.

    A model added here has no workspace JSON until it is exported, so it is exported for the trial and the export
    is undone on refusal; the trial keeps no mechanical result in the sentence cache."""
    errs = config_errors(cfg)
    if errs:
        return errs
    old = project.config
    known = set(project.models())
    saved: dict[Path, bytes | None] = {}
    project.config, project._text, project.dry = cfg, {}, True
    try:
        for dsl in project.models():
            if dsl not in known:
                js = dsl.with_suffix(".json")
                saved[js] = js.read_bytes() if js.exists() else None
                workspace.export(dsl)
        errs = mechanical_errors(project)
    except ProjectError as exc:
        errs = [str(exc)]
    finally:
        project.config, project._text, project.dry = old, {}, False
    if errs:
        for js, was in saved.items():
            if was is None:
                js.unlink(missing_ok=True)
            elif js.read_bytes() != was:
                write_atomic(js, was.decode("utf-8"))
                os.utime(js, (0, 0))   # older than its DSL again, so the next read exports it afresh
        return errs
    return project.save_config(cfg)


def config_set(project: Project, key: str, value) -> list[str]:
    with project.lock():
        cfg = copy.deepcopy(project.config)
        if value is None:
            cfg.pop(key, None)
        else:
            cfg[key] = value
        return save_config_checked(project, cfg)


def source_write(project: Project, key: str, src: dict, *, new: bool) -> list[str]:
    with project.lock():
        cfg = copy.deepcopy(project.config)
        have = key in cfg.get("sources", {})
        if new and have:
            return [f"source {key}: exists; use source replace"]
        if not new and not have:
            return [f"source {key}: not registered"]
        errs = validate("config", {**cfg, "sources": {key: src}}, f"source {key}")
        if errs:
            return errs
        cfg.setdefault("sources", {})[key] = src
        return save_config_checked(project, cfg)


def source_remove(project: Project, key: str) -> list[str]:
    with project.lock():
        claims, _ = ledger.read(project)
        users = [c["id"] for c in claims if any(loc["source"] == key for loc in c.get("evidence", ()))]
        if users:
            return [f"source {key}: cited by claims {', '.join(users)}"]
        cfg = copy.deepcopy(project.config)
        if key not in cfg.get("sources", {}):
            return [f"source {key}: not registered"]
        del cfg["sources"][key]
        return save_config_checked(project, cfg)


# ---------- check, judge, build
def check(project: Project) -> tuple[list[str], list[str]]:
    """Every failure of the project and the warnings; build refuses on any failure."""
    errs = config_errors(project.config)
    if errs:
        return errs, []
    st = state(project, export=True)
    errs = [*st.model.errors, *st.errors]
    errs += ledger.ledger_errors(project, st.claims, st.model)
    errs += judge.claim_errors(project, st.claims)
    ctx = st.ctx(project, full=True)
    warns = []
    for p in st.pages:
        page_errs = compose.page_errors(p, ctx)
        errs += page_errs or compose.judged_errors(project, p, ctx)
        warns += compose.shared_figs(p)
    nouns = ctx.nouns
    for lay in st.layouts.values():
        errs += drawio_figs.layout_errors(project, lay, st.model, ctx.claims, nouns)
    errs += compose.qa_coverage(project, st.pages, st.claims)
    return errs, warns


def run_judge(project: Project, *, log=print) -> list[str]:
    """Judge what changed: claims first, then the sentences of every page whose mechanical checks pass."""
    st = state(project, export=True)
    if st.errors:
        return st.errors
    bad = ledger.ledger_errors(project, st.claims, st.model)
    if bad:
        return bad
    n, failed = judge.judge_claims(project, st.claims, log=log)
    ctx = st.ctx(project)
    units = []
    for p in st.pages:
        if compose.page_errors(p, ctx):
            log(f"page {p['id']}: not judged until its mechanical checks pass (explainer.py check)")
            continue
        units += [(f"page {p['id']} {w}", s, cs) for w, s, cs in compose.units(p, ctx.claims)]
    try:
        got = judge.judge_sentences(project, units, log=log)
    except ProjectError as exc:
        return [*failed, str(exc)]
    log(f"{n} claims judged; {len(units)} sentences, {sum(1 for v in got.values() if v is not None)} with a judgment")
    return failed


def run_hooks(project: Project) -> list[str]:
    errs = []
    for cmd in project.config.get("hooks", {}).get("before_build", ()):
        r = subprocess.run(cmd, cwd=project.dir, capture_output=True, text=True)
        if r.returncode:
            errs.append(f"hook {' '.join(cmd)}: exit {r.returncode}: {(r.stderr or r.stdout).strip()[-300:]}")
    return errs


def build(project: Project, *, log=print, pages_only: bool = False) -> tuple[list[str], list[str]]:
    """Check, then write the deck; nothing is written, not even by a hook, when the first check fails.

    The before_build hooks run after that check and the check runs again, because a hook rewrites inputs the
    check reads (features.sheets)."""
    import build_docs
    import build_pages
    import build_sources
    errs, warns = check(project)
    if errs:
        return errs, warns
    if not compose.read_pages(project, {})[0]:
        return ["no pages to build yet"], warns
    errs = run_hooks(project)
    if errs:
        return errs, warns
    errs, warns = check(project)
    if errs:
        return errs, warns
    if not pages_only:
        for x in project.config.get("extra_pages", ()):
            if x.get("command"):
                r = subprocess.run(x["command"], cwd=project.dir, capture_output=True, text=True)
                if r.returncode:
                    errs.append(f"extra page {x['label']}: exit {r.returncode}: {(r.stderr or r.stdout).strip()[-300:]}")
        if errs:
            return errs, warns
    st = state(project)
    ctx = st.ctx(project, full=True)
    if not pages_only:
        drawio_figs.build(project, st.layouts, st.model, ctx.claims, log=log)
    keys = list(dict.fromkeys(k for p in st.pages for k in compose.page_sources(p, ctx)))
    build_sources.build(project, st.claims, keys, build_pages.shots(st.pages))   # a page edit can cite a new source
    if not pages_only and project.config.get("features", {}).get("docs_index"):
        build_docs.build(project, log=log)
    build_pages.build(project, st.pages, ctx, log=log)
    return errs, warns
