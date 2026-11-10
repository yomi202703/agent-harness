"""The originals the deck's claims rest on, so that a click on a source shows the cited places.

Writes <out>/src/sources.local.js (EXPL.sources[key] = {label, title, path, url, text}) and one PNG per shown page
(shots). The text is each cited place as the claims locate it, passed through the project's masks. A book shows its
title only: its excerpt goes to the judgment and never to a page. Keep the build directory on the machine when the
originals are private.
"""
from __future__ import annotations

import json
import re
import subprocess

from project import Project, source_path, write_atomic


def mask(project: Project, text: str) -> str:
    for m in project.config.get("masks", ()):
        text = re.sub(m["pattern"], m["with"], text)
    return text


def place(loc: dict) -> str:
    if "lines" in loc:
        return f"lines {loc['lines'][0]}-{loc['lines'][1]}"
    if "sheet" in loc:
        return f"{loc['sheet']} {loc.get('range', '')}".strip()
    if "page" in loc:
        return f"p{loc['page']}"
    return loc.get("heading", "")


def build(project: Project, claims: list[dict], keys: list[str], shots: list[tuple[str, int]]) -> None:
    out_dir = project.inside(project.path("out_dir") / "src")
    out_dir.mkdir(parents=True, exist_ok=True)
    cited: dict[str, list[dict]] = {}
    for c in claims:
        for loc in c.get("evidence", ()):
            if loc["source"] in keys and loc not in cited.setdefault(loc["source"], []):
                cited[loc["source"]].append(loc)
    reg = {}
    for k in keys:
        s = project.sources()[k]
        parts = []
        if s["kind"] not in ("book", "url"):
            for loc in cited.get(k, ()):
                text, why = project.located(loc)
                parts.append(f"── {place(loc)}\n{text if why is None else why}")
        reg[k] = {"label": s["label"], "title": s.get("title", s["label"]), "kind": s["kind"],
                  "path": mask(project, "" if s["kind"] == "book" else source_path(s)), "url": s.get("url", ""),
                  "text": mask(project, "\n\n".join(parts))}
    for key, page in shots:
        s = project.sources()[key]
        pdf = project.root / s["path"] if s["kind"] == "pdf" else project.sent_pdf(s)
        png = out_dir / f"shot_{key}_p{page}"
        if not png.with_suffix(".png").exists():
            subprocess.run(["pdftoppm", "-r", "110", "-f", str(page), "-l", str(page), "-png", "-singlefile", str(pdf), str(png)],
                           check=True, capture_output=True)
    write_atomic(out_dir / "sources.local.js", "// written by explainer.py build; quotes local originals\n"
                 "window.EXPL = window.EXPL || {};\nEXPL.sources = " + json.dumps(reg, ensure_ascii=False, indent=1) + ";\n")
