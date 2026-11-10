"""Import a deck of parts/<p>/<page>.yaml into a project, writing only through the checked writes.

Reads the old deck's pages, its source registry (build_sources.py SOURCES, read in a child process), its model DSL
files and model views modules (model/*views*.py VIEWS), and its hand-drawn draw.io figures. Writes explainer.json
(when absent), claims, pages and layouts through the same schema and checks as the subcommands, never overwriting a
file. Everything that does not pass is written, with its reason and the proposed JSON, to
import-report-<time>.json in the project for the writer to resolve through the subcommands.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

import compose
import ops
import workspace
from project import CONFIG, Project, ProjectError, config_errors, dump, write_atomic

CITE = re.compile(r"\[([^\]]+)\]\(src:([^)\s]+)\)")
HYP = re.compile(r"\[仮説\]\(hyp\)")
NOSRC = re.compile(r"\[[^\]]*\]\(nosrc\)")
REFS = re.compile(r"[（(]\s*(?:\[[^\]]+\]\((?:src:[^)\s]+|nosrc)\)\s*[、・,]?\s*)+[）)]")


def clean(t: str) -> str:
    t = REFS.sub("", t)
    t = CITE.sub("", t)
    t = NOSRC.sub("", t)
    t = HYP.sub("", t)
    return re.sub(r"[ \t]{2,}", " ", t).strip()


def old_sources(src: Path) -> dict[str, list]:
    code = ("import json, runpy, sys; sys.path.insert(0, '.'); ns = runpy.run_path('build_sources.py');"
            "print(json.dumps({k: list(v) for k, v in ns['SOURCES'].items()}, ensure_ascii=False, default=str))")
    r = subprocess.run([sys.executable, "-B", "-c", code], cwd=src, capture_output=True, text=True,
                       env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
    if r.returncode:
        raise ProjectError(f"{src / 'build_sources.py'}: cannot read SOURCES: {r.stderr.strip()[-300:]}")
    return json.loads(r.stdout.strip().splitlines()[-1])


def repo_root(src: Path) -> Path:
    r = subprocess.run(["git", "-C", str(src), "rev-parse", "--show-toplevel"], capture_output=True, text=True)
    return Path(r.stdout.strip()) if r.returncode == 0 else src


def locate(root: Path, key: str, spec: list) -> tuple[dict | None, dict | None, str | None]:
    """(source, locator, why not) for one old registry entry (label, title, kind, arg, mark)."""
    label, title, kind, arg = spec[0], spec[1], spec[2], spec[3]
    base = {"label": label, "title": title}

    def lines_of(path):
        p = root / path
        return p.read_text(encoding="utf-8", errors="replace").splitlines() if p.is_file() else None

    if kind == "file":
        ls = lines_of(arg)
        if not ls:
            return None, None, f"{arg} is not readable"
        return {**base, "kind": "file", "path": arg}, {"source": key, "lines": [1, len(ls)]}, None
    if kind == "lines":
        path, rx = arg
        ls = lines_of(path)
        hit = [i + 1 for i, x in enumerate(ls or ()) if re.search(rx, x)]
        if not hit:
            return None, None, f"{path}: no line matches {rx}"
        return ({**base, "kind": "file", "path": path},
                {"source": key, "lines": [max(1, min(hit) - 1), min(len(ls), max(hit) + 1)]}, None)
    if kind == "jsonl":
        path, rid = arg
        ls = lines_of(path) or []
        hit = [i + 1 for i, x in enumerate(ls) if re.search(rf'"(?:id|no|番号)":\s*"?{re.escape(str(rid))}"?[,}}]', x)]
        if not hit:
            return None, None, f"{path}: no row {rid}"
        return {**base, "kind": "file", "path": path}, {"source": key, "lines": [hit[-1], hit[-1]]}, None
    if kind == "pdf":
        path, page = arg
        return {**base, "kind": "pdf", "path": path}, {"source": key, "page": int(page)}, None
    if kind == "sent":
        script, commit, page = arg
        return ({**base, "kind": "sent", "script": script, "commit": commit},
                {"source": key, "page": int(page)}, None)
    if kind == "xlsx":
        path, rx = arg
        try:
            import openpyxl
            from openpyxl.utils import get_column_letter
            wb = openpyxl.load_workbook(root / path, read_only=True, data_only=True)
        except Exception as exc:  # noqa: BLE001 - any unreadable workbook is reported the same way
            return None, None, f"{path}: {exc}"
        for ws in wb:
            rows = [n for n, row in enumerate(ws.iter_rows(values_only=True), 1)
                    if any(c is not None and re.search(rx, str(c)) for c in row)]
            if rows:
                width = get_column_letter(max(1, ws.max_column or 1))
                return ({**base, "kind": "xlsx", "path": path},
                        {"source": key, "sheet": ws.title, "range": f"A{min(rows)}:{width}{max(rows)}"}, None)
        return None, None, f"{path}: no cell matches {rx}"
    return None, None, f"a {kind} source has no place in an original"


def old_title(src: Path) -> str:
    bp = src / "build_pages.py"
    m = re.search(r'<h1><a href="\{first\}">(.*?)</a></h1>', bp.read_text(encoding="utf-8")) if bp.exists() else None
    return m.group(1) if m else src.name


def table_rows(text: str) -> tuple[list[dict], str | None]:
    out = []
    for kind, v in old_blocks(text):
        if kind != "table":
            return out, "the section table holds something other than | rows"
        out.append(v)
    return out, None


def old_blocks(text: str):
    out = []
    for line in (text or "").splitlines() + [""]:
        t = line.strip()
        if t.startswith("|"):
            cells = [c.strip() for c in t.strip("|").split("|")]
            if all(re.fullmatch(r":?-{3,}:?", c) for c in cells):
                continue
            if out and out[-1][0] == "table" and out[-1][2]:
                out[-1][1]["rows"].append(cells)
            else:
                out.append(["table", {"head": cells, "rows": []}, True])
        elif t:
            out.append(["p", t, False])
        elif out:
            out[-1][2] = False
    return [(k, v) for k, v, _ in out]


def row_says(head: list[str], cells: list[str]) -> str:
    return "、".join(f"{clean(h)}は{c}" for h, c in zip(head, cells) if c)


class Import:
    def __init__(self, src: Path, dest: Path):
        self.src, self.dest, self.report = src, dest, []
        self.root = repo_root(src)
        self.written = {"claims": 0, "pages": 0, "layouts": 0, "sources": 0}
        self.kept_config = (dest / CONFIG).exists()   # an existing explainer.json or ledger is never rewritten
        self.kept_ledger = False

    def note(self, kind: str, at: str, why, proposed=None):
        self.report.append({"kind": kind, "at": at, "why": why if isinstance(why, list) else [why],
                            **({"proposed": proposed} if proposed is not None else {})})

    # ---------- configuration and model
    def config(self, specs: dict[str, list], parts: list[dict]) -> Project | None:
        self.dest.mkdir(parents=True, exist_ok=True)
        models = []
        for dsl in sorted((self.src / "model").glob("*.dsl")):
            target = self.dest / "model" / dsl.name
            if self.dest != self.src and not target.exists():
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(dsl, target)
                if dsl.with_suffix(".json").exists() and not target.with_suffix(".json").exists():
                    shutil.copy2(dsl.with_suffix(".json"), target.with_suffix(".json"))
            models.append(f"model/{dsl.name}")
        if not (self.dest / CONFIG).exists():
            cfg = {"title": old_title(self.src), "source_root": os.path.relpath(self.root, self.dest),
                   "evidence": {"set": "business"}, "models": models, "parts": parts, "sources": {}}
            errs = config_errors(cfg)
            if errs:   # e.g. a deck with no model/: report it, so the writer adds the model and imports again
                self.note("config", CONFIG, errs + ([] if models else ["the deck has no model/*.dsl: write the model first"]), cfg)
                return None
            write_atomic(self.dest / CONFIG, dump(cfg))
        return Project(self.dest)

    def sources(self, project: Project, specs: dict[str, list]) -> dict[str, dict]:
        """Register every old source that has a place; return key -> locator."""
        locs = {}
        for key, spec in specs.items():
            s, loc, why = locate(project.root, key, spec)
            if why:
                self.note("source", key, f"not registered: {why}", {"old": spec[:4]})
                continue
            if key not in project.sources():
                if self.kept_config:
                    self.note("source", key, f"{CONFIG} exists; not overwritten: register it through explainer.py source add", s)
                    continue
                errs = ops.source_write(project, key, s, new=True)
                if errs:
                    self.note("source", key, errs, s)
                    continue
                self.written["sources"] += 1
            locs[key] = loc
        return locs

    # ---------- claims and pages
    def claim(self, project, model, says, keys, about, at) -> str | None:
        if not keys:
            return None
        about = [a for a in about if a in model.elements]
        c = {"kind": "fact", "about": about, "says": says,
             "evidence": [self.locs[k] for k in dict.fromkeys(keys) if k in self.locs]}
        missing = [k for k in keys if k not in self.locs]
        why = []
        if not about:
            why.append("no about: the hl ids are not model part identifiers; add a concept part or name one")
        if missing:
            why.append(f"sources without a place or registration: {', '.join(missing)}")
        if why or not c["evidence"]:
            self.note("claim", at, why or ["no evidence"], c)
            return None
        same = next((x for x in self.claims if x["says"] == says and x["evidence"] == c["evidence"]), None)
        if same:
            return same["id"]
        if self.kept_ledger:
            self.note("claim", at, f"{project.ledger.name} exists; not overwritten: add it through explainer.py claim add", c)
            return None
        errs = ops.claim_add(project, c)
        if errs:
            self.note("claim", at, errs, c)
            return None
        from ledger import read
        self.claims = read(project)[0]
        self.written["claims"] += 1
        return self.claims[-1]["id"]

    def page(self, project: Project, model, pid: str, part: str, y: dict, place: int):
        if compose.page_path(project, pid).exists():
            self.note("page", pid, "a page file exists; not overwritten")
            return
        out = {"id": pid, "part": part, "order": place, "label": y.get("label", ""), "ask": y.get("ask", ""), "sections": []}
        if y.get("lead"):
            self.note("page", pid, f"the lead is not imported: {y['lead'][:40]}")
        for i, s in enumerate(y.get("sections", ()), 1):
            at = f"{pid} section {i}"
            fig = s.get("fig", "")
            sec = {"q": s.get("q", ""), "short": s.get("short", ""), "fig": fig, "subs": []}
            if s.get("original"):
                sec["original"] = True
            if s.get("open"):
                self.note("open-question", at, "open questions are not imported; list them through page edit", s["open"])
            if s.get("sheets"):
                self.note("sheets", at, "workbook sheets are not imported; enable features.sheets and edit the section", s["sheets"])
            tables, why = table_rows(s.get("table", ""))
            if why:
                self.note("table", at, why)
            for ti, t in enumerate(tables, 1):
                rows = []
                for ri, r in enumerate(t["rows"], 1):
                    mark = re.fullmatch(r"(ok|ng|plan|na):(.*)", r[-1]) if r else None
                    cells = [clean(c) for c in r[:-1]] + ([clean(mark.group(2)) if mark else clean(r[-1])] if r else [])
                    keys = [k for c in r for _, k in CITE.findall(c)]
                    says = row_says(t["head"], cells)
                    cid = self.claim(project, model, says, keys, s.get("hl", []), f"{at} table {ti} row {ri}")
                    if cid is None:
                        self.note("table-row", f"{at} table {ti} row {ri}", "left with no written claim", {"cells": cells})
                        continue
                    row = {"cells": cells, "claims": [cid]}
                    if mark:
                        row["mark"] = mark.group(1)
                    rows.append(row)
                if rows:
                    sec.setdefault("table", []).append({"head": [clean(h) for h in t["head"]], "rows": rows})
            for j, a in enumerate(s.get("answers", ()), 1):
                sat = f"{at} answer {j}"
                text = a.get("text", "")
                ids = []
                for kind, v in old_blocks(text):
                    if kind == "table":   # each cited row of a table in the text is a claim too
                        for ri, r in enumerate(v["rows"], 1):
                            keys = [k for c in r for _, k in CITE.findall(c)]
                            cells = [clean(c) for c in r]
                            cid = self.claim(project, model, row_says(v["head"], cells), keys, a.get("hl", []),
                                             f"{sat} table row {ri}")
                            if cid:
                                ids.append(cid)
                            else:
                                self.note("table-row", f"{sat} table row {ri}", "left with no written claim", {"cells": cells})
                        continue
                    line, *hyps = HYP.split(v)   # what follows [仮説](hyp) is a reading, never a fact claim
                    for h in hyps:
                        self.note("hypothesis", sat, "a hypothesis lacking from: add it with the fact claims it was inferred from",
                                  {"says": clean(h)})
                    if not clean(line.removeprefix("- ")):
                        continue
                    if NOSRC.search(line):
                        self.note("claim", sat, "a fact lacking evidence", {"says": clean(line)})
                    keys = [k for _, k in CITE.findall(line)]
                    cid = self.claim(project, model, clean(line.removeprefix("- ")), keys, a.get("hl", []), sat)
                    if cid:
                        ids.append(cid)
                sub = {"h": clean(a.get("h", "")), "claims": list(dict.fromkeys(ids)),
                       "text": "\n".join(clean(x) for x in text.splitlines())}
                if a.get("shots"):
                    shots = [{"source": k, "page": self.locs[k]["page"]} for k in a["shots"] if "page" in self.locs.get(k, {})]
                    if shots:
                        sub["shots"] = shots
                if not ids:
                    self.note("sub-heading", sat, "left with no written claim", sub)
                sec["subs"].append(sub)
            out["sections"].append(sec)
        errs = ops.page_write(project, out, new=True)
        if errs:
            self.note("page", pid, errs, ops.reserve_ids(project, out))
        else:
            self.written["pages"] += 1

    # ---------- figures
    def layouts(self, project: Project, model):
        for mod in sorted((self.src / "model").glob("*views*.py")):
            code = (f"import json, runpy; ns = runpy.run_path({str(mod)!r});"
                    "print(json.dumps(ns.get('VIEWS', {}), ensure_ascii=False, default=list))")
            r = subprocess.run([sys.executable, "-B", "-c", code], cwd=mod.parent, capture_output=True, text=True,
                           env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
            if r.returncode:
                self.note("layout", mod.name, f"cannot read VIEWS: {r.stderr.strip()[-200:]}")
                continue
            for fid, v in json.loads(r.stdout.strip().splitlines()[-1]).items():
                lay, boxes = {"id": fid, "label": v.get("title", fid), "parts": {}, "lines": {}}, []
                for key, g in v.get("at", {}).items():
                    if key.startswith("frame:"):
                        boxes.append({"id": f"b{len(boxes) + 1}", "x": g[1], "y": g[2], "w": g[3], "h": g[4], "label": key[6:]})
                    elif "#" in key:
                        self.note("layout", f"{fid} {key}", "a part drawn twice is not imported")
                    elif len(g) >= 4 and not isinstance(g[2], str):
                        lay["parts"][key] = {"x": g[0], "y": g[1], "w": g[2], "h": g[3]}
                    else:
                        lay["parts"][key] = {"x": g[0], "y": g[1], "w": 48, "h": 48}
                for key, text in {**v.get("note", {}), **v.get("label", {})}.items():
                    self.note("layout", f"{fid} {key}", f"figure-only words are not imported: {text}")
                for key, _words, kind, via, style, _opts in (tuple(e) for e in v.get("edges", ())):
                    line = {k: val for k, val in (("via", via), ("style", style), ("kind", kind)) if val}
                    if line:
                        lay["lines"][key] = line
                if boxes:
                    lay["boxes"] = boxes
                if not lay["lines"]:
                    lay.pop("lines")
                if (project.path("layouts_dir") / f"{fid}.json").exists():
                    self.note("layout", fid, "a layout file exists; not overwritten")
                    continue
                errs = ops.layout_write(project, lay, new=True)
                if errs:
                    self.note("layout", fid, errs, lay)
                else:
                    self.written["layouts"] += 1

    def hand_drawn(self, model, nouns: list[str]):
        for f in sorted(self.src.glob("parts/*/dio/*.drawio")):
            text = f.read_text(encoding="utf-8")
            for cid, attrs in re.findall(r'<mxCell id="([^"]*)"([^>]*)>', text):
                if 'vertex="1"' not in attrs or cid in model.elements:
                    continue
                m = re.search(r'value="([^"]*)"', attrs)
                value = re.sub(r"<[^>]+>", " ", html_unescape(m.group(1))) if m else ""
                found = [n for n in nouns if n in compose.norm(value)]
                if re.search(r"\d", value) or found:
                    self.note("free-box", f"{f.parent.parent.name}/{f.stem} {cid}",
                              "a free box with a digit or a proper noun; turn it into a fact box naming a claim",
                              {"text": " ".join(value.split())})


    def finish(self) -> tuple[list[str], list[str]]:
        path = self.dest / f"import-report-{time.strftime('%Y%m%d-%H%M%S')}.json"
        write_atomic(path, dump({"from": str(self.src), "written": self.written, "unresolved": self.report}))
        w = self.written
        return [], [f"wrote {w['sources']} sources, {w['claims']} claims, {w['pages']} pages, {w['layouts']} layouts; "
                    f"{len(self.report)} items to resolve in {path.name}"]


def html_unescape(t: str) -> str:
    import html
    return html.unescape(html.unescape(t))


def run(src: Path, dest: Path) -> tuple[list[str], list[str]]:
    import yaml
    yamls = sorted(src.glob("parts/*/*.yaml"))
    if not yamls:
        raise ProjectError(f"{src}: no parts/<p>/<page>.yaml")
    imp = Import(src, dest)
    parts, order = [], []
    for pdir in sorted({y.parent for y in yamls}):
        part, listed = pdir.name, []
        pj = pdir / "pages.json"
        spec = json.loads(pj.read_text(encoding="utf-8")) if pj.exists() else {}
        parts.append({"id": part, "name": spec.get("t", part), "tab": spec.get("t", part)})
        for pg in spec.get("pages", ()):
            pid = pg["frag"].rsplit(".", 1)[0]
            listed.append(pid)
            if not (pdir / f"{pid}.yaml").exists():
                imp.note("page", pid, "no YAML for this page; run the old compose.py import first")
        listed += sorted(y.stem for y in pdir.glob("*.yaml") if y.stem not in listed)
        order += [(part, pid, pdir / f"{pid}.yaml") for pid in listed if (pdir / f"{pid}.yaml").exists()]
    specs = old_sources(src)
    project = imp.config(specs, parts)
    if project is None:
        for part, pid, y in order:
            imp.note("page", pid, f"not imported: {CONFIG} could not be written")
        return imp.finish()
    imp.kept_ledger = project.ledger.exists()
    model = workspace.load(project, export_dsl=dest != src)   # importing into the deck itself must not rewrite its model JSON
    imp.locs = imp.sources(project, specs)
    from ledger import read
    imp.claims = read(project)[0]
    for place, (part, pid, y) in enumerate(order, 1):   # the deck's order: pages.json first, then the other YAML
        imp.page(project, model, pid, part, yaml.safe_load(y.read_text(encoding="utf-8")), place)
    imp.layouts(project, model)
    imp.hand_drawn(model, compose.proper_nouns(project, model))
    return imp.finish()
