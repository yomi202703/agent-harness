"""The model: Structurizr DSL files exported to workspace JSON, read as parts, lines and views by DSL identifier.

Export runs the structurizr/structurizr docker image when the DSL, or a file it pulls in with !include, is newer
than its JSON. Every element the engine names is read by its `structurizr.dsl.identifier`. A part tagged `Concept`
is a subject the ledger needs that is not a thing in the system; there is no other place to declare a subject. A
view whose key starts with `board` must show every part and line of its model.
"""
from __future__ import annotations

import json
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from project import Project, ProjectError

CONCEPT = "Concept"
VIEW_KINDS = ("systemLandscapeViews", "systemContextViews", "containerViews", "componentViews", "deploymentViews",
              "dynamicViews", "customViews", "filteredViews", "imageViews")
CHILDREN = ("softwareSystems", "containers", "components", "children", "infrastructureNodes",
            "softwareSystemInstances", "containerInstances", "people", "customElements")


INCLUDE = re.compile(r"^\s*!include\s+(\S+)", re.M)


def sources(dsl: Path, seen: set[Path] | None = None) -> set[Path]:
    """The DSL file and every local file it pulls in with !include, a directory meaning every file under it."""
    seen = set() if seen is None else seen
    if dsl in seen or not dsl.is_file():
        return seen
    seen.add(dsl)
    for ref in INCLUDE.findall(dsl.read_text(encoding="utf-8", errors="replace")):
        if "://" in ref:
            continue
        p = (dsl.parent / ref.strip('"')).resolve()
        for f in sorted(p.rglob("*")) if p.is_dir() else [p]:
            sources(f, seen)
    return seen


def export(dsl: Path) -> Path:
    js = dsl.with_suffix(".json")
    if not dsl.is_file():
        raise ProjectError(f"{dsl}: model file missing")
    if not js.exists() or js.stat().st_mtime < max(f.stat().st_mtime for f in sources(dsl)):
        r = subprocess.run(["docker", "run", "--rm", "-v", f"{dsl.parent}:/w", "structurizr/structurizr", "export",
                            "-w", f"/w/{dsl.name}", "-f", "json", "-o", "/w"], capture_output=True, text=True)
        if r.returncode or not js.exists():
            raise ProjectError(f"{dsl.name}: structurizr export failed: {(r.stderr or r.stdout).strip()[-400:]}")
    return js


@dataclass
class Model:
    """Every model of the project, merged: identifiers are unique across them."""
    elements: dict[str, dict] = field(default_factory=dict)    # identifier -> {name, description, technology, tags, parent, model}
    relations: dict[str, dict] = field(default_factory=dict)   # "from->to" -> {description, tags, model}
    views: dict[str, dict] = field(default_factory=dict)       # key -> {title, elements, relations, model}
    errors: list[str] = field(default_factory=list)

    def names(self) -> list[str]:
        return [e["name"] for e in self.elements.values() if e["name"]]

    def children(self, ident: str, view: str) -> list[str]:
        shown = self.views[view]["elements"]
        return [k for k, e in self.elements.items() if e["parent"] == ident and k in shown]


def load(project: Project, *, export_dsl: bool = True) -> Model:
    m = Model()
    for dsl in project.models():
        js = export(dsl) if export_dsl else dsl.with_suffix(".json")
        if not js.exists():
            raise ProjectError(f"{dsl.name}: no workspace JSON; run explainer.py export")
        read(m, json.loads(js.read_text(encoding="utf-8")), dsl.name)
    for name in {e["model"] for e in m.elements.values()}:
        board = [k for k, v in m.views.items() if v["model"] == name and k.startswith("board")]
        if not board:
            m.errors.append(f"{name}: no board view (a view whose key starts with board, showing every part and line)")
            continue
        for key in board:
            b = m.views[key]
            miss = [k for k, e in m.elements.items() if e["model"] == name and k not in b["elements"]]
            miss += [k for k, r in m.relations.items() if r["model"] == name and k not in b["relations"]]
            if miss:
                m.errors.append(f"{name}: the model has parts or lines the board {key} does not show: {miss}")
    return m


def read(m: Model, ws: dict, name: str) -> None:
    by_id: dict[str, str] = {}
    rel_by_id: dict[str, str] = {}
    flat: list[tuple[dict, str | None]] = []

    def walk(e: dict, parent: str | None):
        ident = (e.get("properties") or {}).get("structurizr.dsl.identifier")
        if ident:
            if ident in m.elements:
                m.errors.append(f"{name}: identifier {ident} is also in {m.elements[ident]['model']}")
            m.elements[ident] = {"name": e.get("name", ""), "description": e.get("description", ""),
                                 "technology": e.get("technology", ""),
                                 "tags": [t.strip() for t in e.get("tags", "").split(",") if t.strip()],
                                 "parent": parent, "model": name}
            by_id[e["id"]] = ident
            flat.append((e, ident))
        else:
            m.errors.append(f"{name}: part {e.get('name', '')!r} has no DSL identifier; assign it one in the DSL")
        for key in CHILDREN:
            for c in e.get(key, ()):
                walk(c, ident or parent)

    model = ws.get("model", {})
    for key in ("people", "softwareSystems", "deploymentNodes", "customElements"):
        for e in model.get(key, ()):
            walk(e, None)
    for e, ident in flat:
        for r in e.get("relationships", ()):
            if r.get("linkedRelationshipId"):    # implied by Structurizr from a line between children
                continue
            src, dst = by_id.get(r["sourceId"]), by_id.get(r["destinationId"])
            if not (src and dst):
                continue
            key = f"{src}->{dst}"
            desc, tags = r.get("description", ""), [t.strip() for t in r.get("tags", "").split(",") if t.strip()]
            if key in m.relations:    # a second line between the same two parts is drawn as one line with both labels
                had = m.relations[key]
                had["description"] = " / ".join(d for d in (had["description"], desc) if d)
                had["tags"] += [t for t in tags if t not in had["tags"]]
            else:
                m.relations[key] = {"description": desc, "tags": tags, "model": name}
            rel_by_id[r["id"]] = key
    for kind in VIEW_KINDS:
        for v in ws.get("views", {}).get(kind, ()):
            key = v.get("key")
            if not key:
                continue
            if key in m.views:
                m.errors.append(f"{name}: view key {key} is also in {m.views[key]['model']}")
            scope = [by_id[x] for x in (v.get("softwareSystemId"), v.get("containerId")) if x in by_id]
            m.views[key] = {"title": v.get("title") or v.get("name") or key, "model": name,
                            "elements": {by_id[x["id"]] for x in v.get("elements", ()) if x["id"] in by_id} | set(scope),
                            "relations": {rel_by_id[x["id"]] for x in v.get("relationships", ()) if x["id"] in rel_by_id}}
