#!/usr/bin/env python3
"""Build an explainer deck from one claim ledger: model, ledger, judgment, pages, figures, build.

The project is the directory holding explainer.json (--project, default: found from the working directory up).
Agents write the ledger, pages, figure layouts and configuration only through these subcommands, passing JSON with
--json TEXT or --file PATH (- for stdin); the model and its views are Structurizr DSL, edited directly. A write
validates its input against its schema, runs every check that needs no model judgment, and writes nothing when one
fails, printing each failure as ERROR. Exit 0 passes, 1 means a refusal, 2 a usage error.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import ops  # noqa: E402
from project import CONFIG, Project, ProjectError, config_errors, dump, find_project, write_atomic  # noqa: E402


def payload(a) -> object:
    if a.json is not None:
        text = a.json
    elif a.file == "-":
        text = sys.stdin.read()
    elif a.file:
        text = Path(a.file).read_text(encoding="utf-8")
    else:
        raise ProjectError("pass the input as --json TEXT or --file PATH")
    try:
        return json.loads(text)
    except ValueError as exc:
        raise ProjectError(f"input is not JSON: {exc}") from exc


def report(errs: list[str], warns: list[str] = (), ok: str = "ok") -> int:
    for w in warns:
        print("WARN", w)
    for e in errs:
        print("ERROR", e)
    if not errs and ok:
        print(ok)
    return 1 if errs else 0


def cmd_init(a, _):
    d = Path(a.project or ".").resolve()
    if (d / CONFIG).exists():
        raise ProjectError(f"{d / CONFIG}: exists; change it with explainer.py config set")
    cfg = {"title": a.title, "evidence": {"set": a.evidence}, "models": [a.model],
           "parts": [{"id": "a", "name": a.title, "tab": a.title}]}
    errs = config_errors(cfg)
    if not errs:
        write_atomic(d / CONFIG, dump(cfg))
    return report(errs, ok=f"wrote {d / CONFIG}")


def cmd_config(a, p: Project):
    if a.action == "show":
        print(dump(p.config), end="")
        return 0
    if a.action == "set":
        return report(ops.config_set(p, a.key, payload(a)))
    return report(ops.config_set(p, a.key, None))


def cmd_source(a, p: Project):
    if a.action == "remove":
        return report(ops.source_remove(p, a.key))
    return report(ops.source_write(p, a.key, payload(a), new=a.action == "add"))


def cmd_export(_, p: Project):
    st = ops.state(p, export=True)
    print(f"{len(st.model.elements)} parts, {len(st.model.relations)} lines, views: {', '.join(sorted(st.model.views))}")
    return report(st.model.errors)


def cmd_claim(a, p: Project):
    if a.action == "list":
        import ledger
        claims, errs = ledger.read(p)
        for c in claims:
            print(json.dumps({**c, "class": ledger.evidence_classes(p, c)} if c["kind"] == "fact" else c, ensure_ascii=False))
        return report(errs, ok="")
    if a.action == "remove":
        return report(ops.claim_remove(p, a.id))
    obj = payload(a)
    if a.action == "add":
        return report(ops.claim_add(p, obj), ok="")
    return report(ops.claim_replace(p, a.id, obj))


def cmd_page(a, p: Project):
    if a.action == "show":
        import compose
        path = compose.page_path(p, a.id)
        if not path.exists():
            raise ProjectError(f"page {a.id}: not found")
        print(path.read_text(encoding="utf-8"), end="")
        return 0
    if a.action == "remove":
        return report(ops.page_remove(p, a.id))
    if a.action == "remove-item":
        return report(ops.page_remove_item(p, a.id))
    obj = payload(a)
    if a.action in ("add", "replace"):
        return report(ops.page_write(p, obj, new=a.action == "add"))
    if a.action == "edit":
        return report(ops.page_edit(p, a.id, obj))
    if a.action == "add-sub":
        return report(ops.page_add_sub(p, a.after, obj))
    return report(ops.page_add_section(p, a.after, obj))


def cmd_layout(a, p: Project):
    if a.action == "remove":
        return report(ops.layout_remove(p, a.id))
    return report(ops.layout_write(p, payload(a), new=a.action == "add"))


def cmd_judge(_, p: Project):
    return report(ops.run_judge(p))


def cmd_check(_, p: Project):
    return report(*ops.check(p))


def cmd_build(a, p: Project):
    errs, warns = ops.build(p, pages_only=a.pages_only)
    return report(errs, warns, ok=f"built {p.path('out_dir')}")


def cmd_cms(a, p: Project):
    import cms_server
    cms_server.serve(p, a.port)
    return 0


def cmd_import(a, _):
    import importer
    try:   # an existing project above the working directory is the default, as for every other command
        d = find_project(Path(a.project) if a.project else None)
    except ProjectError:   # no project yet: import starts one here
        d = Path.cwd().resolve()
    return report(*importer.run(Path(a.source).resolve(), d), ok=f"imported into {d}")


class Parser(argparse.ArgumentParser):
    def error(self, message):
        self.exit(2, f"ERROR: {message}\nNEXT: run explainer.py --help\n")


def inputs(sp):
    g = sp.add_mutually_exclusive_group()
    g.add_argument("--json", help="the input as JSON text")
    g.add_argument("--file", help="the input as a JSON file; - reads stdin")


def parser() -> argparse.ArgumentParser:
    ap = Parser(prog="explainer.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--project", help="the project directory (default: the one holding explainer.json)")
    sub = ap.add_subparsers(dest="cmd", required=True, parser_class=Parser)

    s = sub.add_parser("init", help="write a first explainer.json")
    s.add_argument("--title", required=True, help="the deck title")
    s.add_argument("--evidence", required=True, choices=["business", "study"], help="the supplied set of evidence classes")
    s.add_argument("--model", default="model/model.dsl", help="the first model file")
    s.set_defaults(fn=cmd_init, bare=True)

    s = sub.add_parser("config", help="show or change one top-level entry of explainer.json")
    cs = s.add_subparsers(dest="action", required=True, parser_class=Parser)
    cs.add_parser("show", help="print explainer.json")
    x = cs.add_parser("set", help="set one entry to the JSON input")
    x.add_argument("key")
    inputs(x)
    x = cs.add_parser("unset", help="remove one entry")
    x.add_argument("key")
    s.set_defaults(fn=cmd_config)

    s = sub.add_parser("source", help="register, replace or remove a source (an original that evidence locates)")
    cs = s.add_subparsers(dest="action", required=True, parser_class=Parser)
    for name, what in (("add", "register a source"), ("replace", "replace a registered source")):
        x = cs.add_parser(name, help=what)
        x.add_argument("key")
        inputs(x)
    x = cs.add_parser("remove", help="remove a source no claim cites")
    x.add_argument("key")
    s.set_defaults(fn=cmd_source)

    s = sub.add_parser("export", help="export every model DSL to workspace JSON and report the model")
    s.set_defaults(fn=cmd_export)

    s = sub.add_parser("claim", help="add, replace, remove or list claims of the ledger")
    cs = s.add_subparsers(dest="action", required=True, parser_class=Parser)
    x = cs.add_parser("add", help="add one claim or a list; a claim without id gets the next one, printed")
    inputs(x)
    x = cs.add_parser("replace", help="replace a claim, keeping its id")
    x.add_argument("id")
    inputs(x)
    x = cs.add_parser("remove", help="remove a claim nothing refers to")
    x.add_argument("id")
    cs.add_parser("list", help="print the ledger, with each fact's evidence classes")
    s.set_defaults(fn=cmd_claim)

    s = sub.add_parser("page", help="write pages; address a section or sub-heading by its id")
    cs = s.add_subparsers(dest="action", required=True, parser_class=Parser)
    for name, what in (("add", "add a page; sections and sub-headings without id get new ones"),
                       ("replace", "replace a whole page")):
        x = cs.add_parser(name, help=what)
        inputs(x)
    x = cs.add_parser("edit", help="change fields of one section or sub-heading (a null value removes a field)")
    x.add_argument("id", help="a section id (s<n>) or sub-heading id (h<n>)")
    inputs(x)
    x = cs.add_parser("add-sub", help="add a sub-heading after a sub-heading, or first under a section")
    x.add_argument("--after", required=True, help="a sub-heading or section id")
    inputs(x)
    x = cs.add_parser("add-section", help="add a section after a section")
    x.add_argument("--after", required=True, help="a section id")
    inputs(x)
    x = cs.add_parser("remove-item", help="remove one section or sub-heading")
    x.add_argument("id")
    x = cs.add_parser("remove", help="remove a page")
    x.add_argument("id")
    x = cs.add_parser("show", help="print a page")
    x.add_argument("id")
    s.set_defaults(fn=cmd_page)

    s = sub.add_parser("layout", help="add, replace or remove the drawing of one model view")
    cs = s.add_subparsers(dest="action", required=True, parser_class=Parser)
    for name, what in (("add", "add a layout"), ("replace", "replace a layout")):
        x = cs.add_parser(name, help=what)
        inputs(x)
    x = cs.add_parser("remove", help="remove a layout")
    x.add_argument("id")
    s.set_defaults(fn=cmd_layout)

    s = sub.add_parser("judge", help="judge, through the configured backend, the claims and sentences that changed")
    s.set_defaults(fn=cmd_judge)
    s = sub.add_parser("check", help="every check; exit 1 naming each failure")
    s.set_defaults(fn=cmd_check)
    s = sub.add_parser("build", help="check, then draw the figures and write the deck; nothing is written when check fails")
    s.add_argument("--pages-only", action="store_true", help="rewrite the pages and sources only, keeping figures")
    s.set_defaults(fn=cmd_build)
    s = sub.add_parser("cms", help="serve the editor on 127.0.0.1: pages as articles, edited through the same checks")
    s.add_argument("--port", type=int, default=8820)
    s.set_defaults(fn=cmd_cms)
    s = sub.add_parser("import", help="write a project from a deck of parts/<p>/<page>.yaml, never overwriting a file")
    s.add_argument("source", help="the existing deck directory")
    s.set_defaults(fn=cmd_import, bare=True)
    return ap


def main(argv=None) -> int:
    a = parser().parse_args(argv)
    try:
        if getattr(a, "bare", False):
            return a.fn(a, None)
        return a.fn(a, Project(find_project(Path(a.project) if a.project else None)))
    except ProjectError as exc:
        print(f"ERROR {exc}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
