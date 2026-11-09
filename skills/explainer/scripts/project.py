"""The project side of an explainer deck: explainer.json, the schemas, the write lock, sources and evidence classes.

A project is the directory holding explainer.json. Every path in it is relative to that directory, except source
paths, which resolve against `source_root` (default the project). The engine writes only inside the project.
"""
from __future__ import annotations

import contextlib
import fcntl
import fnmatch
import functools
import hashlib
import json
import os
import re
import shutil
import subprocess
import threading
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCHEMAS = HERE / "schemas"
ASSETS = HERE / "assets"
CONFIG = "explainer.json"
STATE = ".explainer"   # the write lock and engine caches that are not judgments

GIT_PATH = re.compile(r"^[\w./-]+:[^/]")   # <ref>:<path>, read with git show
DEFAULTS = {"ledger": "claims.jsonl", "pages_dir": "pages", "layouts_dir": "figures", "out_dir": "build"}
JUDGE_DEFAULTS = {"model": "claude-sonnet-5-5", "api_key_env": "ANTHROPIC_API_KEY", "max_tokens": 600}

# The two supplied sets. A class admits a source when the source's kind is one of its kinds, the source's path (the
# URL, the book title, the command line, or script@commit) matches one of its patterns and none of its excludes, or
# a command source's argv starts with one of its command prefixes. `*` also matches `/`.
CODE = ["*.py", "*.js", "*.ts", "*.tsx", "*.go", "*.rs", "*.java", "*.kt", "*.c", "*.h", "*.cc", "*.cpp", "*.sh",
        "*.rb", "*.swift", "*.sql", "*.toml", "*.yaml", "*.yml", "*.json", "Makefile", "Dockerfile", "*.dsl"]
# Code kept under data/ is not an original; data formats (JSON, YAML, CSV, SQL, TOML) stay originals. A machine
# read-out (a cloud or system capture) sits where the project says: evidence.readouts names its path patterns, and a
# source matching one is evidence of no class.
NOT_ORIGINAL = [p for p in CODE if p not in ("*.sql", "*.toml", "*.yaml", "*.yml", "*.json")]
EVIDENCE_SETS = {
    "business": [
        {"name": "decision", "kinds": ["file", "command"], "paths": ["docs/decisions/*", "main:docs/decisions/*"]},
        {"name": "received", "kinds": ["file", "pdf", "xlsx"], "paths": ["data/received/*"], "exclude": NOT_ORIGINAL},
        {"name": "original", "kinds": ["file", "pdf", "xlsx"], "paths": ["data/*"], "exclude": NOT_ORIGINAL},
        {"name": "sent-deck", "kinds": ["sent"], "paths": ["*"]},
        {"name": "knowledge", "kinds": ["file"], "paths": []},
    ],
    "study": [
        # Official documentation is a file kept under official/, or a path evidence.official names: neither a PDF nor
        # a text file is official by its extension, and either may hold an explanation an AI wrote.
        {"name": "official-doc", "kinds": ["pdf", "file"], "paths": ["official/*"]},
        {"name": "book", "kinds": ["book"], "paths": ["*"]},
        {"name": "web-page", "kinds": ["url"], "paths": ["http://*", "https://*"]},
        {"name": "code", "kinds": ["file"], "paths": CODE},
        {"name": "command-output", "kinds": ["output"], "paths": ["*"]},
    ],
}
# Paths and commands a project names in its evidence entry, added to a class of the set.
NAMED = {"knowledge": ("knowledge", "paths"), "official": ("official-doc", "paths"),
         "decision_tool": ("decision", "commands")}


class ProjectError(Exception):
    """A failure the caller fixes; the message names it."""


def find_project(start: Path | None) -> Path:
    here = (start or Path.cwd()).resolve()
    if start is not None:
        return here
    for d in (here, *here.parents):
        if (d / CONFIG).is_file():
            return d
    raise ProjectError(f"no {CONFIG} here or above {here}; pass --project")


@functools.cache
def schema(name: str) -> dict:
    return json.loads((SCHEMAS / f"{name}.schema.json").read_text(encoding="utf-8"))


def validate(name: str, obj, where: str) -> list[str]:
    """Schema failures of obj, each naming where it is and the JSON path inside it."""
    try:
        from jsonschema import Draft202012Validator
    except ImportError as exc:  # the engine needs it; say how to get it
        raise ProjectError("python package jsonschema is missing: pip install jsonschema") from exc
    out = []
    for e in sorted(Draft202012Validator(schema(name)).iter_errors(obj), key=lambda e: list(map(str, e.path))):
        at = "/".join(map(str, e.absolute_path))
        out.append(f"{where}{'/' + at if at else ''}: {e.message}")
    return out


def write_atomic(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def dump(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=1) + "\n"


def canonical(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def digest(obj) -> str:
    return hashlib.sha256(canonical(obj).encode()).hexdigest()


class Project:
    def __init__(self, directory: Path):
        self.dir = directory.resolve()
        path = self.dir / CONFIG
        if not path.is_file():
            raise ProjectError(f"{path}: missing; run explainer.py init")
        self.config = json.loads(path.read_text(encoding="utf-8"))
        self._text: dict = {}
        self.dry = False   # a configuration trial: checks keep no cache
        self._held_back: dict | None = None   # sentence results of a write not yet known to land
        self._held = threading.local()
        self._thread_lock = threading.Lock()

    # ---------- paths
    def path(self, key: str) -> Path:
        return self.inside(self.dir / self.config.get(key, DEFAULTS[key]))

    @property
    def ledger(self) -> Path:
        return self.path("ledger")

    @property
    def judged(self) -> Path:
        """Claim judgments, beside the ledger."""
        return self.ledger.with_name(self.ledger.stem + ".judged.json")

    @property
    def sentences_judged(self) -> Path:
        """Sentence judgments and mechanical results, beside the ledger."""
        return self.ledger.with_name("sentences.judged.json")

    @property
    def root(self) -> Path:
        return (self.dir / self.config.get("source_root", ".")).resolve()

    def inside(self, path: Path) -> Path:
        path = path.resolve()
        if path != self.dir and self.dir not in path.parents:
            raise ProjectError(f"{path}: outside the project {self.dir}; the engine writes only inside it")
        return path

    def models(self) -> list[Path]:
        return [self.inside(self.dir / m) for m in self.config["models"]]

    def judge_config(self) -> dict:
        return {**JUDGE_DEFAULTS, **self.config.get("judge", {})}

    # ---------- the lock every write takes
    @contextlib.contextmanager
    def lock(self):
        """The project's write lock, held across processes; re-entered freely by the thread holding it."""
        if getattr(self._held, "depth", 0):
            self._held.depth += 1
            try:
                yield
            finally:
                self._held.depth -= 1
            return
        d = self.dir / STATE
        d.mkdir(exist_ok=True)
        with self._thread_lock, open(d / "lock", "w") as fh:
            fcntl.flock(fh, fcntl.LOCK_EX)
            # another writer may have saved since this object read it; write over what is on disk now
            self.config = json.loads((self.dir / CONFIG).read_text(encoding="utf-8"))
            self._held.depth = 1
            try:
                yield
            finally:
                self._held.depth = 0
                fcntl.flock(fh, fcntl.LOCK_UN)

    def keep_sentences(self, fresh: dict[str, dict]) -> None:
        """Merge {key: {field: result}} into the sentence cache; a trial keeps nothing, a write holds it back."""
        if not fresh or self.dry:
            return
        if self._held_back is not None:
            for k, v in fresh.items():
                self._held_back.setdefault(k, {}).update(v)
            return
        with self.lock():
            try:
                cache = json.loads(self.sentences_judged.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                cache = {}
            for k, v in fresh.items():
                cache.setdefault(k, {}).update(v)
            write_atomic(self.sentences_judged, dump(cache))

    def hold_back(self, write) -> list[str]:
        """Run a write, holding its sentence results back; keep them only when it returns no failure."""
        self._held_back = {}
        try:
            errs = write()
        finally:
            held, self._held_back = self._held_back, None
        if not errs:
            self.keep_sentences(held)
        return errs

    def save_config(self, config: dict) -> list[str]:
        errs = config_errors(config)
        if not errs:
            write_atomic(self.dir / CONFIG, dump(config))
            self.config = config
        return errs

    # ---------- evidence classes
    def classes(self) -> list[dict]:
        ev = self.config.get("evidence", {})
        fields = ("kinds", "paths", "exclude", "commands")
        out = [{"name": c["name"], **{f: list(c.get(f, [])) for f in fields}} for c in EVIDENCE_SETS.get(ev.get("set"), [])]
        named = [{"name": NAMED[k][0], NAMED[k][1]: [ev[k]] if k == "decision_tool" else ev[k]} for k in NAMED if ev.get(k)]
        for c in [*named, *ev.get("classes", [])]:
            same = next((o for o in out if o["name"] == c["name"]), None)
            if same is None:
                same = {"name": c["name"], **{f: [] for f in fields}}
                out.append(same)
            for f in fields:
                same[f] += [x for x in c.get(f, []) if x not in same[f]]
        for c in out:   # read-outs the project names are evidence of no class
            c["exclude"] += [x for x in ev.get("readouts", []) if x not in c["exclude"]]
        return [c for c in out if c["kinds"] and (c["paths"] or c["commands"])]

    def engine_written(self, path: Path) -> bool:
        """Whether path is a project file agents write: configuration, ledger, judgments, pages, layouts, build
        output, engine state, import reports, and the model files with their exported workspace JSON."""
        path = path.resolve()
        files = {self.dir / CONFIG, self.ledger, self.judged, self.sentences_judged,
                 *(f for m in self.models() for f in (m, m.with_suffix(".json")))}
        dirs = [self.dir / STATE, *(self.path(k) for k in ("pages_dir", "layouts_dir", "out_dir"))]
        return (path in files or any(d == path or d in path.parents for d in dirs)
                or (path.parent == self.dir and fnmatch.fnmatchcase(path.name, "import-report-*.json")))

    def sources(self) -> dict[str, dict]:
        return self.config.get("sources", {})

    def source_class(self, key: str) -> str | None:
        """The evidence class a registered source belongs to, derived from its kind and registered path."""
        s = self.sources()[key]
        where = source_path(s)
        base = self.dir if s["kind"] == "output" else self.root   # where source_lines reads it from
        if "path" in s and self.engine_written(base / s["path"]):
            return None   # what agents wrote through the engine is no evidence of itself

        def admits(c: dict) -> bool:
            if s["kind"] not in c["kinds"] or any(fnmatch.fnmatchcase(where, p) for p in c["exclude"]):
                return False
            return (any(fnmatch.fnmatchcase(where, p) for p in c["paths"])
                    or (s["kind"] == "command" and any(s["command"][:len(p)] == p for p in c["commands"])))

        return next((c["name"] for c in self.classes() if admits(c)), None)

    # ---------- the text at a locator
    def located(self, loc: dict) -> tuple[str | None, str | None]:
        """(text, None) for the text at the locator, or (None, why the place does not exist).

        A web page is fetched once per project read; a fetched page that lacks the heading is a missing place, while a
        page that cannot be fetched is left to the judgment, which then reports it."""
        key = loc["source"]
        if key not in self.sources():
            return None, f"source {key} is not registered"
        s = self.sources()[key]
        kind = s["kind"]
        place = {k for k in loc if k != "source"}
        want = {"file": [{"lines"}, {"heading"}], "output": [{"lines"}], "command": [{"lines"}, {"heading"}],
                "pdf": [{"page"}], "sent": [{"page"}], "xlsx": [{"sheet", "range"}], "url": [{"heading"}],
                "book": [{"page", "excerpt"}]}[kind]
        if place not in want:
            return None, f"a {kind} source {key} is located by {' or '.join('+'.join(sorted(w)) for w in want)}, not {'+'.join(sorted(place)) or 'nothing'}"
        try:
            if kind == "url":
                from judge import page_lacks
                why = page_lacks(self, s["url"], loc["heading"])
                return (None, why) if why else (f"{s['url']} § {loc['heading']}", None)
            if kind == "book":
                return loc["excerpt"], None
            if kind in ("pdf", "sent"):
                pdf = self.root / s["path"] if kind == "pdf" else self.sent_pdf(s)
                return pdf_page(pdf, loc["page"])
            if kind == "xlsx":
                return xlsx_range(self.root / s["path"], loc["sheet"], loc["range"])
            lines = self.source_lines(key)
            if lines is None:
                return None, f"source {key}: {source_path(s)} is not readable"
            if "lines" in loc:
                a, b = loc["lines"]
                if not 1 <= a <= b <= len(lines):
                    return None, f"source {key} has lines 1-{len(lines)}, not {a}-{b}"
                return "\n".join(lines[a - 1:b]), None
            return heading_text(lines, loc["heading"], key)
        except ProjectError as exc:
            return None, str(exc)

    def source_lines(self, key: str) -> list[str] | None:
        if key in self._text:
            return self._text[key]
        s = self.sources()[key]
        text = None
        if s["kind"] == "file" and GIT_PATH.match(s["path"]) and not (self.root / s["path"]).exists():
            r = subprocess.run(["git", "show", s["path"]], cwd=self.root, capture_output=True, text=True)
            text = r.stdout if r.returncode == 0 else None
        elif s["kind"] in ("file", "output"):
            p = (self.dir if s["kind"] == "output" else self.root) / s["path"]
            if s["kind"] == "output":
                try:
                    self.inside(p)
                except ProjectError:
                    p = None
            if p is not None and p.is_file():
                text = p.read_text(encoding="utf-8", errors="replace")
        elif s["kind"] == "command":
            r = subprocess.run(s["command"], cwd=self.root, capture_output=True, text=True)
            text = r.stdout if r.returncode == 0 else None
        self._text[key] = None if text is None else text.splitlines()
        return self._text[key]

    def sent_pdf(self, s: dict) -> Path:
        """A deck the owner sent, rebuilt by its generator as of the sent commit, as a PDF under the project state.

        The script's directory is taken from git at that commit; explainer.json `sent.build` runs at that tree's root
        and must write `sent.pdf` ({script} and {stem} name the source's script). Each source and generator has its
        own copy."""
        name, gen = f"{s['script']}@{s['commit']}", self.config.get("sent")
        if not gen:
            raise ProjectError(f"{name}: {CONFIG} names no sent generator; set sent.build and sent.pdf")
        fill = lambda x: x.replace("{script}", s["script"]).replace("{stem}", Path(s["script"]).stem)
        key = hashlib.sha256(json.dumps([s["script"], s["commit"], gen], sort_keys=True).encode()).hexdigest()[:16]
        work = self.dir / STATE / "sent" / key
        pdf = work / fill(gen["pdf"])
        if pdf.is_file():
            return pdf
        work.mkdir(parents=True, exist_ok=True)
        steps = [(["git", "archive", s["commit"], str(Path(s["script"]).parent)], self.root, None),
                 (["tar", "-x", "-C", str(work)], work, "archive"), ([fill(x) for x in gen["build"]], work, None)]
        out = b""
        for argv, cwd, feed in steps:
            r = subprocess.run(argv, cwd=cwd, input=out if feed else None, capture_output=True)
            if r.returncode:
                shutil.rmtree(work, ignore_errors=True)
                tail = r.stderr.decode(errors="replace").strip().splitlines()[-1:] or [f"exit {r.returncode}"]
                raise ProjectError(f"{name}: {argv[0]} failed: {tail[0]}")
            out = r.stdout
        if not pdf.is_file():
            shutil.rmtree(work, ignore_errors=True)
            raise ProjectError(f"{name}: sent.build wrote no {fill(gen['pdf'])}")
        return pdf


def source_path(s: dict) -> str:
    """The registered path a source's evidence class is derived from."""
    return {"url": lambda: s["url"], "book": lambda: s["book"], "command": lambda: " ".join(s["command"]),
            "sent": lambda: f"{s['script']}@{s['commit']}"}.get(s["kind"], lambda: s["path"])()


def heading_text(lines: list[str], heading: str, key: str) -> tuple[str | None, str | None]:
    """The lines from a heading to the next heading of the same or a higher level (Markdown), or to the end."""
    want = heading.strip().lstrip("#").strip()
    for i, line in enumerate(lines):
        m = re.match(r"(#+)\s+(.*?)\s*#*\s*$", line)
        if (m and m.group(2) == want) or (not m and line.strip() == want):
            level = len(m.group(1)) if m else 99
            end = next((j for j in range(i + 1, len(lines))
                        if (n := re.match(r"(#+)\s", lines[j])) and len(n.group(1)) <= level), len(lines))
            return "\n".join(lines[i:end]), None
    return None, f"source {key} has no heading {heading!r}"


@functools.cache
def pdf_pages(pdf: Path) -> int:
    r = subprocess.run(["pdfinfo", str(pdf)], capture_output=True, text=True)
    m = re.search(r"^Pages:\s+(\d+)", r.stdout, re.M)
    if r.returncode or not m:
        raise ProjectError(f"{pdf}: pdfinfo cannot read it")
    return int(m.group(1))


def pdf_page(pdf: Path, page: int) -> tuple[str | None, str | None]:
    if not pdf.is_file():
        return None, f"{pdf}: missing"
    n = pdf_pages(pdf)
    if not 1 <= page <= n:
        return None, f"{pdf.name} has pages 1-{n}, not {page}"
    r = subprocess.run(["pdftotext", "-f", str(page), "-l", str(page), "-layout", str(pdf), "-"],
                       capture_output=True, text=True)
    return (r.stdout, None) if r.returncode == 0 else (None, f"{pdf.name}: pdftotext failed")


@functools.cache
def _workbook(path: Path):
    import openpyxl
    return openpyxl.load_workbook(path, read_only=True, data_only=True)


def xlsx_range(path: Path, sheet: str, rng: str | None) -> tuple[str | None, str | None]:
    if not path.is_file():
        return None, f"{path}: missing"
    try:
        wb = _workbook(path)
    except Exception as exc:  # noqa: BLE001 - openpyxl raises many kinds for a file it cannot read
        return None, f"{path.name}: not a readable workbook: {exc}"
    if sheet not in wb.sheetnames:
        return None, f"{path.name} has no sheet {sheet!r}"
    ws = wb[sheet]
    if rng:
        from openpyxl.utils import range_boundaries
        c1, r1, c2, r2 = range_boundaries(rng if ":" in rng else f"{rng}:{rng}")
        rows = ws.iter_rows(min_col=c1, min_row=r1, max_col=c2, max_row=r2, values_only=True)
    else:
        rows = ws.iter_rows(values_only=True)
    out = []
    for row in rows:
        cells = [str(c) for c in row if c is not None]
        if cells:
            out.append(" | ".join(cells))
    if not out:
        return None, f"{path.name} {sheet} {rng or ''} is empty"
    return "\n".join(out), None


def config_errors(config: dict) -> list[str]:
    errs = validate("config", config, CONFIG)
    if errs:
        return errs
    probe = object.__new__(Project)
    probe.config = config
    if not probe.classes():
        errs.append(f"{CONFIG}: evidence admits no class; name the set business or study, or list classes with kinds and paths")
    for key in DEFAULTS:
        if key in config and (Path(config[key]).is_absolute() or ".." in Path(config[key]).parts):
            errs.append(f"{CONFIG}: {key} {config[key]!r} leaves the project; the engine writes only inside it")
    ids = [p["id"] for p in config["parts"]]
    if len(ids) != len(set(ids)):
        errs.append(f"{CONFIG}: parts repeat an id")
    return errs
