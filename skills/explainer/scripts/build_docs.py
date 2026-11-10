"""The original-documents index: every file under the configured directories, viewable in the browser.

Reads features.docs_index (directories under source_root) and features.docs_label (its title), and writes <out>/src/docs/index.html. A workbook becomes
HTML, a slide deck or Word file a PDF (LibreOffice), and a PDF one image per page (pdftoppm); anything else is shown
from its place. What is converted holds the originals' content, so the build directory stays on the machine.
"""
from __future__ import annotations

import hashlib
import html
import json
import os
import shutil
import subprocess
from datetime import datetime
from pathlib import Path

from project import Project, write_atomic

KIND = {".xlsx": "表", ".xlsm": "表", ".xls": "表", ".pptx": "スライド", ".docx": "文書", ".pdf": "PDF",
        ".png": "画像", ".jpg": "画像", ".jpeg": "画像", ".md": "文字", ".txt": "文字", ".html": "HTML"}
DOCS = {".xlsx", ".xlsm", ".xls", ".pptx", ".docx", ".pdf"}
STYLE = ("<style>body{font-family:-apple-system,'Hiragino Sans',sans-serif;margin:12px;word-break:auto-phrase}"
         "td{vertical-align:top}h1{font-size:18px}hr{margin:24px 0}</style>")


def soffice() -> str:
    return shutil.which("soffice") or "/Applications/LibreOffice.app/Contents/MacOS/soffice"


def convert(project: Project, src: Path, out: Path, force: bool) -> str | None:
    """The page to show for src, relative to out; converted again when src is newer."""
    ext = src.suffix.lower()
    if ext not in DOCS:
        return os.path.relpath(src, out)
    d = out / "conv" / hashlib.sha1(str(src.relative_to(project.root)).encode()).hexdigest()[:12]
    page = d / (f"{src.stem}.html" if KIND[ext] == "表" else "pages.html")
    if not force and page.exists() and page.stat().st_mtime >= src.stat().st_mtime:
        return page.relative_to(out).as_posix()
    d.mkdir(parents=True, exist_ok=True)
    pdf = src
    if ext != ".pdf":
        to = "html" if KIND[ext] == "表" else "pdf"
        subprocess.run([soffice(), "--headless", "--convert-to", to, "--outdir", str(d), str(src)],
                       capture_output=True, text=True, timeout=900)
        made = d / f"{src.stem}.{to}"
        if not made.exists():
            return None
        if to == "html":
            made.write_text(made.read_text(encoding="utf-8", errors="replace").replace("</head>", STYLE + "</head>", 1),
                            encoding="utf-8")
            return page.relative_to(out).as_posix()
        pdf = made
    for old in d.glob("p-*.png"):
        old.unlink()
    subprocess.run(["pdftoppm", "-r", "110", "-png", str(pdf), str(d / "p")], check=True, capture_output=True)
    imgs = sorted(d.glob("p-*.png"), key=lambda x: int(x.stem.split("-")[1]))
    body = "".join(f'<figure><img src="{i.name}" loading="lazy" alt="{n}"><figcaption>{n} / {len(imgs)}</figcaption></figure>'
                   for n, i in enumerate(imgs, 1))
    page.write_text(f"""<!doctype html><html lang="ja"><head><meta charset="utf-8"><title>{html.escape(src.name)}</title>
<style>body{{margin:0;background:#E9ECEA;font:12px -apple-system,'Hiragino Sans',sans-serif}}
figure{{margin:16px auto;max-width:1100px}}img{{width:100%;display:block;background:#fff;box-shadow:0 1px 3px #0003}}
figcaption{{text-align:center;color:#56645F;padding-top:4px}}</style></head><body>{body}</body></html>""", encoding="utf-8")
    return page.relative_to(out).as_posix()


PAGE = (Path(__file__).resolve().parent / "assets" / "docs.html")


def build(project: Project, *, force: bool = False, log=print) -> None:
    out = project.inside(project.path("out_dir") / "src" / "docs")
    out.mkdir(parents=True, exist_ok=True)
    rows = []
    for base in project.config["features"]["docs_index"]:
        top = project.root / base
        for p in sorted(top.rglob("*")) if top.is_dir() else []:
            if not p.is_file() or p.name.startswith((".", "~$")) or p.suffix.lower() not in KIND:
                continue
            rel = p.relative_to(project.root)
            folder = rel.parent.relative_to(base).as_posix()
            rows.append({"path": rel.as_posix(), "name": p.name, "folder": base + ("/" + folder if folder != "." else ""),
                         "kind": KIND[p.suffix.lower()], "doc": p.suffix.lower() in DOCS, "size": p.stat().st_size,
                         "view": convert(project, p, out, force), "orig": os.path.relpath(p, out)})
    page = (PAGE.read_text(encoding="utf-8").replace("__ROWS__", json.dumps(rows, ensure_ascii=False).replace("</", "<\\/"))
            .replace("__TITLE__", html.escape(project.config["features"]["docs_label"])).replace("__COUNT__", str(len(rows))).replace("__WHEN__", datetime.now().strftime("%m-%d %H:%M")))
    write_atomic(out / "index.html", page)
    log(f"documents index: {len(rows)} files, {sum(not r['view'] for r in rows)} not converted")
