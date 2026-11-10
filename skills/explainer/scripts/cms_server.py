"""The editor people use: each page shown as an article with the deck's ids, its text edited in place.

Saving goes through the same schema and checks as `explainer.py page replace`, and the light model judges the
sentences whose result is not cached; when any fails nothing is written and every failure is shown. A saved page is
rebuilt in the deck when the whole project passes its check. stdlib HTTP, bound to 127.0.0.1 only.
"""
from __future__ import annotations

import json
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import compose
import ops
from project import ASSETS, Project, ProjectError

STATIC = {".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".png": "image/png",
          ".svg": "image/svg+xml", ".json": "application/json"}


def handler(start: Project):
    class Handler(BaseHTTPRequestHandler):

        def log_message(self, format, *args):  # noqa: A002
            pass

        def send(self, body: bytes, ctype: str, code: int = 200):
            self.send_response(code)
            self.send_header("Content-Type", ctype + "; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def json(self, obj, code: int = 200):
            self.send(json.dumps(obj, ensure_ascii=False).encode(), "application/json", code)

        def do_GET(self):
            project = Project(start.dir)   # read afresh, so a change made through the subcommands is seen
            path = self.path.split("?")[0]
            if path == "/":
                return self.send((ASSETS / "cms.html").read_bytes(), "text/html")
            if path == "/api/pages":
                pages, errs = compose.read_pages(project)
                return self.json({"title": project.config["title"], "errors": errs,
                                  "pages": [{"id": p["id"], "part": p["part"], "label": p["label"], "ask": p["ask"]} for p in pages]})
            m = re.fullmatch(r"/api/page/([a-z][a-z0-9-]*)", path)
            if m:
                st = ops.state(project)
                page = next((p for p in st.pages if p["id"] == m.group(1)), None)
                if page is None:
                    return self.json({"error": "not found"}, 404)
                ctx = st.ctx(project, full=True)
                ids = {c for ids in ops.refs(page) for c in ids}
                errs = compose.page_errors(page, ctx) or compose.judged_errors(project, page, ctx)
                return self.json({"page": page, "errors": errs,
                                  "claims": {c: ctx.claims[c] for c in ids if c in ctx.claims}})
            out = project.path("out_dir")
            if path.startswith("/deck/"):
                f = (out / path[len("/deck/"):]).resolve()
                if f.is_file() and out.resolve() in f.parents and f.suffix in STATIC:
                    return self.send(f.read_bytes(), STATIC[f.suffix])
            self.json({"error": "not found"}, 404)

        def do_POST(self):
            project = Project(start.dir)
            m = re.fullmatch(r"/api/page/([a-z][a-z0-9-]*)", self.path)
            if not m:
                return self.json({"error": "not found"}, 404)
            # Only the editor's own page may write: a JSON body cannot be sent cross-origin without a preflight,
            # which this server never answers, and a browser names the sending page in Origin.
            origin = self.headers.get("Origin")
            own = {f"http://{h}:{self.server.server_port}" for h in ("127.0.0.1", "localhost")}
            if (self.headers.get("Content-Type") or "").split(";")[0].strip() != "application/json" \
                    or (origin is not None and origin not in own):
                return self.json({"errors": ["only the editor page may save"], "built": False}, 403)
            try:
                page = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            except ValueError as exc:
                return self.json({"errors": [f"not JSON: {exc}"], "built": False})
            if not isinstance(page, dict):
                return self.json({"errors": ["the body is not a JSON object"], "built": False})
            if page.get("id") != m.group(1):
                return self.json({"errors": ["the page id does not match the address"], "built": False})
            try:
                errs = ops.page_write(project, page, new=False, judged=True)
            except ProjectError as exc:
                errs = [str(exc)]
            built, build_errs = False, []
            if not errs:
                try:
                    build_errs, _ = ops.build(project, log=lambda *_: None, pages_only=True)
                    built = not build_errs
                except ProjectError as exc:
                    build_errs = [str(exc)]
            self.json({"errors": errs, "built": built, "build_errors": build_errs})

    return Handler


def serve(project: Project, port: int) -> None:
    print(f"http://127.0.0.1:{port}/")
    ThreadingHTTPServer(("127.0.0.1", port), handler(project)).serve_forever()
