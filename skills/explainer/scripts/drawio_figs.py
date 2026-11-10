"""Figures: a model view drawn at the coordinates of its layout JSON, written as draw.io, exported to SVG.

Which parts and lines a figure shows is the view in the Structurizr DSL; the layout gives every part of the view a
box (x, y, w, h), optionally routes its lines, and adds boxes. A fact box names one claim and shows its checked `short` or
`says` (a hypothesis marked 仮説); a free box and the caption carry a short label with no digit and no proper noun. A part is drawn
by its name, its DSL technology (a container's or component's, such as the file it is) on a small second line, and a line
without a label: no DSL description reaches a figure. A part's tag `s:<shape>` draws it as a store (cylinder), gate
(rhombus), worker (hexagon) or person (round box); a rectangular part's tag `i:<icon>` puts the icon assets/icons/<icon>.svg
at its left (simple-icons, CC0). A part with children in the view, or tagged `b:<tone>`, is drawn as a band behind them.
A part's default tone is its tag `t:<tone>`; a line's kind is its tag (user, data, out, plan, block, line).

Each cell's id is the element identifier, `from->to` for a line, and the box id for a box. figs.js carries every
id with its place in the SVG, and the deck lights the parts a sub-heading's claims are about.
"""
from __future__ import annotations

import base64
import html
import json
import re
import subprocess
from pathlib import Path
from xml.sax.saxutils import quoteattr

from project import Project, digest, dump, validate, write_atomic

BOX = "rounded=1;arcSize=8;whiteSpace=wrap;html=1;fontSize=14;fontColor=#1D2422;verticalAlign=middle;spacing=6;"
TONES = {
    "": "fillColor=#FFFFFF;strokeColor=#8A9893;",
    "pub": "fillColor=#E1ECFB;strokeColor=#2F6FD6;strokeWidth=2;",
    "data": "fillColor=#E3F2DC;strokeColor=#7FB069;",
    "pii": "fillColor=#FDE3D3;strokeColor=#E0915F;",
    "out": "fillColor=#ECE6F7;strokeColor=#9A83C9;",
    "gap": "fillColor=#FFFFFF;strokeColor=#C0262D;strokeWidth=2;",
    "plan": "fillColor=#FFFFFF;strokeColor=#9AA0A6;dashed=1;fontColor=#56645F;",
    "ok": "fillColor=#E3F2DC;strokeColor=#2F7D3A;strokeWidth=2;",
    "warn": "fillColor=#FBF3EC;strokeColor=#9A5B12;strokeWidth=2;",
    "na": "fillColor=#F1F1EF;strokeColor=#8F9592;dashed=1;fontColor=#56645F;",
    "fact": "fillColor=#FFFDF5;strokeColor=#8A9893;",
    "hyp": "fillColor=#FFFFFF;strokeColor=#9A5B12;dashed=1;",
}
BANDS = {"a": "#EEF3FB", "b": "#F3EFFA", "c": "#FBF3EC", "g": "#F5F6F4"}
EDGE = ("edgeStyle=orthogonalEdgeStyle;rounded=0;html=0;endArrow=block;endFill=1;fontSize=12;"
        "labelBackgroundColor=#ffffff;fontColor=#545B64;")
EDGES = {"": "strokeColor=#545B64;", "plan": "strokeColor=#9AA0A6;dashed=1;", "block": "strokeColor=#D13212;dashed=1;fontColor=#D13212;",
         "user": "strokeColor=#2F6FD6;fontColor=#2F6FD6;strokeWidth=2;", "data": "strokeColor=#0F8A7E;fontColor=#0F8A7E;strokeWidth=2;",
         "out": "strokeColor=#D0581A;fontColor=#D0581A;", "line": "strokeColor=#9AA0A6;endArrow=none;dashed=1;"}
SHAPES = {"store": "shape=cylinder3;boundedLbl=1;size=8;", "gate": "shape=rhombus;perimeter=rhombusPerimeter;",
          "worker": "shape=hexagon;perimeter=hexagonPerimeter2;size=0.1;", "person": "arcSize=50;"}
ICONS = Path(__file__).parent / "assets" / "icons"
ICON_COLORS = {"python": "#3776AB", "git": "#F05032", "claude": "#D97757", "github": "#181717"}
REL_KIND = (("Blocked", "block"), ("Planned", "plan"), ("plan", "plan"), ("user", "user"), ("data", "data"),
            ("out", "out"), ("line", "line"))


def tag(tags: list[str], prefix: str) -> str:
    return next((t[len(prefix):] for t in tags if t.startswith(prefix)), "")


# ---------- files and checks
def layout_path(project: Project, fid: str) -> Path:
    return project.path("layouts_dir") / f"{fid}.json"


def read_layouts(project: Project, broken: dict | None = None) -> tuple[dict[str, dict], list[str]]:
    """The valid layouts by id and the failures of the others; broken, when given, gains each failing file's stem."""
    d = project.path("layouts_dir")
    out, errs = {}, []
    for p in sorted(d.glob("*.json")) if d.is_dir() else []:
        try:
            lay = json.loads(p.read_text(encoding="utf-8"))
        except ValueError as exc:
            bad = [f"{p.name}: not JSON: {exc}"]
        else:
            bad = validate("layout", lay, p.name)
            if not bad and lay["id"] != p.stem:
                bad = [f"{p.name}: id {lay['id']} is not the file name"]
        errs += bad
        if bad and broken is not None:
            broken[p.stem] = bad
        if not bad:
            out[lay["id"]] = lay
    return out, errs


def look(e: dict) -> tuple[str, str]:
    """A part's label (its name, and its technology on a small second line) and the shape and icon style its tags give."""
    label = f"<b>{html.escape(e['name'])}</b>"
    if e.get("technology"):
        label += f'<br><font style="font-size:11px" color="#56645F">{html.escape(e["technology"])}</font>'
    shape = tag(e["tags"], "s:")
    style = SHAPES.get(shape, "")
    icon = tag(e["tags"], "i:")
    if icon and not shape and (ICONS / f"{icon}.svg").is_file():
        svg = (ICONS / f"{icon}.svg").read_text(encoding="utf-8")
        svg = svg.replace("<svg ", f'<svg fill="{ICON_COLORS.get(icon, "#1D2422")}" ', 1)
        style += (f"shape=label;image=data:image/svg+xml,{base64.b64encode(svg.encode()).decode()};imageWidth=22;"
                  "imageHeight=22;imageAlign=left;imageVerticalAlign=middle;spacingLeft=36;align=left;")
    return label, style


def layout_errors(project: Project, lay: dict, model, claims: dict[str, dict], nouns: list[str]) -> list[str]:
    at = f"layout {lay.get('id', '?')}"
    errs = validate("layout", lay, at)
    if errs:
        return errs
    v = model.views.get(lay["id"])
    if v is None:
        return [f"{at}: view {lay['id']} is not in the model"]
    errs += [f"{at}: part {k} is not in the model" for k in lay["parts"] if k not in model.elements]
    errs += [f"{at}: part {k} is not in view {lay['id']}" for k in lay["parts"] if k in model.elements and k not in v["elements"]]
    errs += [f"{at}: view part {k} has no place" for k in sorted(v["elements"]) if k not in lay["parts"]]
    errs += [f"{at}: line {k} is not a line of view {lay['id']}" for k in lay.get("lines", {}) if k not in v["relations"]]
    errs += free_text_errors(f"{at}: caption", lay["label"], nouns, "write a caption without it")
    seen = set(lay["parts"])
    for b in lay.get("boxes", ()):
        if b["id"] in seen:
            errs.append(f"{at}: box id {b['id']} is used twice")
        seen.add(b["id"])
        if "claim" in b and b["claim"] not in claims:
            errs.append(f"{at}: box {b['id']} names claim {b['claim']}, which is not in the ledger")
        if "label" in b:
            errs += free_text_errors(f"{at}: free box {b['id']}", b["label"], nouns)
    return errs


def free_text_errors(what: str, text: str, nouns: list[str], fix: str = "make it a fact box naming a claim") -> list[str]:
    """A figure text no claim backs may hold no digit and no proper noun (Spec item 11)."""
    from compose import norm
    if re.search(r"\d", text):
        return [f"{what} has a digit; {fix}: {text}"]
    n = next((n for n in nouns if n in norm(text)), None)
    return [f"{what} names {n}; {fix}: {text}"] if n else []


# ---------- drawing
class Fig:
    def __init__(self, fid: str, label: str):
        self.id, self.label, self.cells, self.geo = fid, label, [], {}

    def cell(self, cid: str, attrs: dict, geo: str):
        a = " ".join(f"{k}={quoteattr(v)}" for k, v in attrs.items())
        self.cells.append(f"<mxCell id={quoteattr(cid)} {a} parent=\"1\">{geo}</mxCell>")
        m = re.search(r'x="([-\d.]+)" y="([-\d.]+)" width="([\d.]+)" height="([\d.]+)"', geo)
        self.geo[cid] = tuple(float(x) for x in m.groups()) if m else None

    def rect(self, cid, value, style, x, y, w, h):
        self.cell(cid, {"value": value, "style": style, "vertex": "1"},
                  f'<mxGeometry x="{x}" y="{y}" width="{w}" height="{h}" as="geometry"/>')

    def band(self, cid, title, x, y, w, h, tone="a", style=""):
        st = (f"rounded=0;html=1;whiteSpace=wrap;fillColor={BANDS.get(tone, BANDS['a'])};strokeColor=none;verticalAlign=top;"
              "align=left;spacingLeft=10;spacingTop=4;fontSize=14;fontStyle=1;fontColor=#1D2422;" + style)
        self.rect(cid, html.escape(title), st, x, y, w, h)

    def box(self, cid, title, x, y, w, h, tone="", style=""):
        self.rect(cid, f"<b>{html.escape(title)}</b>", BOX + TONES.get(tone, TONES[""]) + style, x, y, w, h)

    def edge(self, cid, s, t, kind="", via=(), style=""):
        pts = "".join(f'<mxPoint x="{x}" y="{y}"/>' for x, y in via)
        arr = f'<Array as="points">{pts}</Array>' if pts else ""
        self.cell(cid, {"value": "", "style": EDGE + EDGES.get(kind, EDGES[""]) + style, "edge": "1", "source": s, "target": t},
                  f'<mxGeometry relative="1" as="geometry">{arr}</mxGeometry>')

    def xml(self) -> str:
        return (f'<mxfile><diagram id={quoteattr(self.id)} name={quoteattr(self.id)}><mxGraphModel><root>'
                f'<mxCell id="0"/><mxCell id="1" parent="0"/>{"".join(self.cells)}</root></mxGraphModel></diagram></mxfile>')

    def regions(self, svg: Path) -> list[dict]:
        """Each id and where it is drawn in the exported SVG: a box [x, y, w, h] for a cell, the path for a line."""
        s = svg.read_text(encoding="utf-8")
        at = {html.unescape(m.group(1)): m.end() for m in re.finditer(r'<g data-cell-id="([^"]*)"', s)}
        dx = dy = None
        for cid, g in self.geo.items():   # the export shifts every cell by one offset; read it off a drawn rect
            if g and cid in at:
                rest = s[at[cid]:]
                m = re.match(r'>\s*<g[^>]*>\s*<rect x="([-\d.]+)" y="([-\d.]+)" width="([\d.]+)"', rest)
                if m and abs(float(m.group(3)) - g[2]) < 1:
                    dx, dy = float(m.group(1)) - g[0], float(m.group(2)) - g[1]
                    break
        out = []
        for cid, g in self.geo.items():
            if g is not None:
                if dx is None:
                    raise SystemExit(f"{self.id}: no drawn rect to place the cells by")
                out.append({"id": cid, "r": [round(g[0] + dx, 1), round(g[1] + dy, 1), g[2], g[3]]})
                continue
            pos = at.get(cid)
            m = pos and re.search(r'<path d="([^"]+)"', s[pos:pos + 4000])
            if m:
                out.append({"id": cid, "d": m.group(1)})
        return out


def draw(lay: dict, model, claims: dict[str, dict]) -> Fig:
    f = Fig(lay["id"], lay["label"])
    view = model.views[lay["id"]]
    parts = lay["parts"]
    groups = [k for k in parts if model.children(k, lay["id"]) or tag(model.elements[k]["tags"], "b:")]
    for k in sorted(groups, key=lambda k: -parts[k]["w"] * parts[k]["h"]):
        e, g = model.elements[k], parts[k]
        f.band(k, e["name"], g["x"], g["y"], g["w"], g["h"], g.get("tone") or tag(e["tags"], "b:") or "a", g.get("style", ""))
    for k, g in parts.items():
        if k in groups:
            continue
        e = model.elements[k]
        label, style = look(e)
        f.rect(k, label, BOX + TONES.get(g.get("tone") or tag(e["tags"], "t:"), TONES[""]) + style + g.get("style", ""),
               g["x"], g["y"], g["w"], g["h"])
    for b in lay.get("boxes", ()):
        if "claim" in b:
            c = claims[b["claim"]]
            hyp = c["kind"] == "hypothesis"
            f.box(b["id"], ("仮説：" if hyp else "") + c.get("short", c["says"]), b["x"], b["y"], b["w"], b["h"],
                  b.get("tone") or ("hyp" if hyp else "fact"))
        else:
            f.box(b["id"], b["label"], b["x"], b["y"], b["w"], b["h"], b.get("tone", ""))
    for key in sorted(view["relations"]):
        r, opt = model.relations[key], lay.get("lines", {}).get(key, {})
        src, dst = key.split("->")
        if src not in parts or dst not in parts:
            continue
        kind = opt.get("kind") or next((k for t, k in REL_KIND if t in r["tags"]), "")
        f.edge(key, src, dst, kind, [tuple(p) for p in opt.get("via", ())], opt.get("style", ""))
    return f


def build(project: Project, layouts: dict[str, dict], model, claims: dict[str, dict], *, log=print) -> None:
    """Every layout as build/fig/<id>.svg and build/figs.js; a figure whose draw.io source is unchanged is kept."""
    out = project.inside(project.path("out_dir") / "fig")
    out.mkdir(parents=True, exist_ok=True)
    reg = ["// written by explainer.py build; do not edit", "window.EXPL = window.EXPL || {}; EXPL.figs = EXPL.figs || {};"]
    for fid, lay in layouts.items():
        f = draw(lay, model, claims)
        xml = f.xml()
        src, svg, meta = out / f"{fid}.drawio", out / f"{fid}.svg", out / f"{fid}.parts.json"
        if not (svg.exists() and meta.exists() and src.exists() and src.read_text(encoding="utf-8") == xml):
            src.write_text(xml, encoding="utf-8")
            r = subprocess.run(["drawio", "-x", "-f", "svg", "-b", "10", "-o", str(svg), str(src)], capture_output=True, text=True)
            if r.returncode or not svg.exists():
                raise SystemExit(f"{fid}: drawio export failed: {(r.stderr or r.stdout).strip()[-300:]}")
            write_atomic(meta, dump(f.regions(svg)))
            log(f"drew {fid}")
        spec = {"img": f"fig/{fid}.svg", "label": lay["label"], "parts": json.loads(meta.read_text(encoding="utf-8")),
                "v": digest(xml)[:8]}
        reg.append(f"EXPL.figs[{json.dumps(fid)}] = {json.dumps(spec, ensure_ascii=False)};")
    write_atomic(project.path("out_dir") / "figs.js", "\n".join(reg) + "\n")
