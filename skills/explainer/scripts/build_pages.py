"""The deck: one HTML page per page file, with the engine's deck.css and deck.js inlined, and the outline.

A page's H2 is "label：ask". Its left column is the rendered fragment; its right pane shows the figure of the section
being read and lights the parts that section's sub-headings are about. Section and sub-heading ids are not shown;
each heading carries its id as the element id, so #<id> opens the page there.
"""
from __future__ import annotations

import html
import json
import re

from compose import Context, page_sources, render
from project import ASSETS, Project, write_atomic

TPL = '''<!doctype html>
<html lang="ja">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{label}</title>
<style>
{css}
</style>
<style>body {{ word-break: auto-phrase; }}</style>
</head>
<body data-page="{page}">
<header class="top">
  <h1><a href="{first}">{title}</a></h1>
  <h2>{h2}</h2>
  <div class="modes">{links}</div>
</header>

<main class="deck">
<section class="scr on" data-title="{h2}">
  <div class="left">
{left}
    <p class="src">{srcline}</p>
  </div>
  <div class="right">
    <p class="figcap"></p>
    <div class="fig">{svgs}</div>
  </div>
</section>
</main>

<footer class="nav">
  <span class="ctl"><button id="prev">◀</button></span>
  <span class="ctl"><button id="next">▶</button></span>
  <span class="where"></span>
</footer>

<script src="outline.js"></script>
<script src="figs.js"></script>
<script src="src/sources.local.js"></script>
{sheets}<script>
{js}
</script>
<script>EXPL.init();</script>
</body>
</html>
'''


def build(project: Project, pages: list[dict], ctx: Context, *, log=print) -> None:
    out = project.inside(project.path("out_dir"))
    css = (ASSETS / "deck.css").read_text(encoding="utf-8")
    js = (ASSETS / "deck.js").read_text(encoding="utf-8")
    links = []
    if project.config.get("features", {}).get("docs_index"):
        label = html.escape(project.config["features"]["docs_label"])
        links.append(f'<a class="docs" href="src/docs/index.html" target="_blank">{label}</a>')
    links += [f'<a class="docs" href="{html.escape(x["href"])}">{html.escape(x["label"])}</a>'
              for x in project.config.get("extra_pages", ())]
    sheets = '<script src="src/sheets.local.js"></script>\n' if "sheets" in project.config.get("features", {}) else ""
    first = f"{pages[0]['id']}.html" if pages else "index.html"
    parts = []
    for part in project.config["parts"]:
        mine = [p for p in pages if p["part"] == part["id"]]
        parts.append({"p": part["id"].upper(), "t": part["tab"], "name": part["name"],
                      "h2s": [{"q": f"{p['label']}：{p['ask']}", "file": f"{p['id']}.html",
                               "flow": [[s["q"], s["id"], [[h["h"], h["id"]] for h in s["subs"]]] for s in p["sections"]]}
                              for p in mine]})
    write_atomic(out / "outline.js", "// written by explainer.py build\nwindow.EXPL = window.EXPL || {};\nEXPL.outline = "
                 + json.dumps({"title": project.config["title"], "parts": parts}, ensure_ascii=False, indent=1) + ";\n")
    for p in pages:
        left = render(p, ctx)
        figs = list(dict.fromkeys(s["fig"] for s in p["sections"]))
        svgs = "".join(f'<svg class="fg" id="{f}" viewBox="0 0 760 500" role="img"></svg>' for f in figs)
        srcs = page_sources(p, ctx)
        srcline = "根拠（クリックで原本）：" + " · ".join(
            f'<a class="cite" data-src="{k}">{html.escape(project.sources()[k]["label"])}</a>' for k in srcs) if srcs else ""
        h2 = html.escape(f"{p['label']}：{p['ask']}")
        page = TPL.format(label=html.escape(p["label"]), page=p["id"], first=first, title=html.escape(project.config["title"]),
                          h2=h2, links="".join(links), left=left.rstrip("\n"), srcline=srcline, svgs=svgs, sheets=sheets,
                          css=css, js=js)
        write_atomic(out / f"{p['id']}.html", page)
        log(f"built {p['id']}.html: {len(p['sections'])} sections, {sum(len(s['subs']) for s in p['sections'])} sub-headings")
    if "sheets" in project.config.get("features", {}):
        from compose import read_feature
        data = read_feature(project, "sheets")
        write_atomic(out / "src" / "sheets.local.js", "window.EXPL = window.EXPL || {};\nEXPL.sheets = "
                     + json.dumps(data, ensure_ascii=False) + ";\n")
    if pages:
        write_atomic(out / "index.html", f'<!doctype html><meta charset="utf-8"><meta http-equiv="refresh" content="0; url={first}">'
                     f'<a href="{first}">{html.escape(project.config["title"])}</a>\n')


def shots(pages: list[dict]) -> list[tuple[str, int]]:
    return list(dict.fromkeys((x["source"], x["page"]) for p in pages for s in p["sections"] for h in s["subs"]
                              for x in h.get("shots", ())))


ID = re.compile(r"^[sh][0-9]+$")
