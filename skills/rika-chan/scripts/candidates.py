"""Candidate generators for the cleanup ports (rika-chan Phase B).

Each generator reads the repository and returns a list of candidates, each a
dict with a content-addressed `id`. The orchestrator hands the list to the
port and the answer must give every id a disposition, so the count of what was
looked at and what was not comes from here, not from the filler's own tally.

Every candidate costs the filler a read, so a generator admits only what it
cannot classify away. Deciding that a file is a manifest entry point, a
hand-run tool or untouched upstream code needs no judgment, and doing it here
keeps the port for what is genuinely ambiguous. A subject is admitted for
review only when the facts that would make it reachable were all established
and none holds; a fact the generator could not establish makes the subject
`unknown`, never `internal`. What is not admitted is kept, with its reasons,
in the screened list the orchestrator writes beside the request.
"""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
from pathlib import Path, PurePosixPath

CODE_EXT = (".py", ".sh", ".js", ".ts", ".tsx", ".jsx", ".mjs", ".cjs", ".mts", ".cts",
            ".rs", ".go", ".rb", ".lua")
JS_EXT = (".ts", ".tsx", ".mts", ".cts", ".js", ".jsx", ".mjs", ".cjs")
# Removed definitions, read from the `-` side of a unified diff. A name that
# is re-added on the `+` side was moved or edited, not removed.
DEF_RE = re.compile(r"^\s*(?:export\s+(?:default\s+)?)?(?:async\s+)?"
                    r"(?:def|class|function\*?)\s+([A-Za-z_]\w{2,})"
                    r"|^\s*(?:export\s+)?(?:const|let|var)\s+([A-Za-z_]\w{2,})\s*=\s*"
                    r"(?:async\s*)?(?:function|\()")
HISTORY = (":(exclude,glob)**/decisions/**", ":(exclude,glob)**/archive/**",
           ":(exclude,glob)**/failures/**")
INLINE = 40
MAX_BYTES = 1_000_000
WORD_RE = re.compile(r"[A-Za-z_]\w*")
TEST_NAME_RE = re.compile(r"\.(?:spec|test)\.[A-Za-z]+$")
ENTRY_STEMS = frozenset({"__init__", "__main__", "main", "index", "cli", "setup", "conftest"})
TOOL_DIRS = ("_dev/scripts", "scripts", "tools", "bin")
UPSTREAM_REMOTE = "upstream"


class GitError(RuntimeError):
    """A git command failed in a way its caller did not declare as an answer."""


def _run(repo: Path, *args: str, ok: tuple[int, ...] = (0,)) -> str:
    p = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True)
    if p.returncode not in ok:
        raise GitError(f"git {' '.join(args[:3])} exited {p.returncode}: {p.stderr.strip()[:300]}")
    return p.stdout


def _grep(repo: Path, needle: str, *, word: bool) -> list[str]:
    flags = ["-n", "-F"] + (["-w"] if word else [])
    out = _run(repo, "grep", *flags, "-e", needle, "--", ".", *HISTORY, ok=(0, 1))
    return out.splitlines()


def cid(prefix: str, kind: str, *subject: str) -> str:
    """Content-addressed: the id of a candidate does not move when another
    candidate appears or disappears before it."""
    h = hashlib.sha256(json.dumps([prefix, kind, *subject]).encode()).hexdigest()[:12]
    return f"{prefix}-{kind}-{h}"


def _unique(items: list[dict]) -> list[dict]:
    seen = set()
    for c in items:
        if c["id"] in seen:
            raise ValueError(f"candidate id collision: {c['id']}")
        seen.add(c["id"])
    return items


def ripple(drift_output: str) -> list[dict]:
    """One candidate per (changed mechanism, unchanged doc that names it)."""
    out, mech = [], None
    for line in drift_output.splitlines():
        m = re.match(r"^  (\S.*)$", line)
        d = re.match(r"^    ↳ .*?(\d+)回参照\): (.+)$", line)
        if d and mech:
            out.append({"id": cid("R", "pair", mech, d.group(2)), "mechanism": mech,
                        "doc": d.group(2), "refs": int(d.group(1))})
        elif m:
            mech = m.group(1)
    return _unique(out)


def supersession(repo: Path, rng: str) -> list[dict]:
    """Removed paths and removed definitions that something still names."""
    names: dict[str, str] = {}
    for line in _run(repo, "diff", "-M", "--name-status", rng).splitlines():
        parts = line.split("\t")
        if parts[0].startswith(("D", "R")):
            old = parts[1]
            names.setdefault(old, "path")
            stem = Path(old).name
            names.setdefault(stem, "basename")
    minus, plus = set(), set()
    for line in _run(repo, "diff", "-U0", rng, "--", *[f"*{e}" for e in CODE_EXT]).splitlines():
        if line.startswith(("---", "+++")):
            continue
        if line[:1] in "-+":
            m = DEF_RE.match(line[1:])
            if m:
                (minus if line[0] == "-" else plus).add(m.group(1) or m.group(2))
    for name in sorted(minus - plus):
        names.setdefault(name, "identifier")
    out = []
    for name, kind in sorted(names.items()):
        hits = _grep(repo, name, word=kind == "identifier")
        if hits:
            out.append({"id": cid("S", kind, name), "kind": kind, "name": name,
                        "count": len(hits), "hits": hits[:5]})
    return _unique(out)


def _is_test(path: str) -> bool:
    name = Path(path).name
    return ("/tests/" in f"/{path}" or "/__tests__/" in f"/{path}"
            or name.startswith("test_") or name.endswith("_test.py")
            or bool(TEST_NAME_RE.search(name)))


class RepoIndex:
    """What the reachability pass reads, gathered once.

    Tracked text outside the history paths, the index mode of every tracked
    file, which files hold each token, the package manifests, and the upstream
    baseline. A file too large or unreadable is counted, never silently
    dropped.
    """

    def __init__(self, repo: Path):
        self.repo = repo
        self.modes: dict[str, str] = {}
        for line in _run(repo, "ls-files", "-s", "-z").split("\0"):
            if line:
                meta, path = line.split("\t", 1)
                self.modes[path] = meta.split()[0]
        self.texts: dict[str, str] = {}
        self.skipped = 0
        for f in _run(repo, "ls-files", "-z", "--", ".", *HISTORY).split("\0"):
            if not f:
                continue
            try:
                raw = (repo / f).read_bytes()
            except OSError:
                self.skipped += 1
                continue
            if len(raw) > MAX_BYTES:
                self.skipped += 1
                continue
            if b"\0" in raw[:8192]:
                continue  # binary: holds no name a reader could follow
            self.texts[f] = raw.decode("utf-8", errors="replace")
        self.occurrences: dict[str, int] = {}
        self.holders: dict[str, set[str]] = {}
        for f, text in self.texts.items():
            for tok in WORD_RE.findall(text):
                self.occurrences[tok] = self.occurrences.get(tok, 0) + 1
                self.holders.setdefault(tok, set()).add(f)
        self._packages: dict[str, Package] = {}
        self._upstream: Upstream | None = None

    def named_elsewhere(self, stem: str, own: str) -> bool:
        if WORD_RE.fullmatch(stem):
            return bool(self.holders.get(stem, set()) - {own})
        return any(stem in t for f, t in self.texts.items() if f != own)

    def package_for(self, path: str) -> Package | None:
        """The nearest tracked package.json at or above the file's directory."""
        d = PurePosixPath(path).parent
        while True:
            manifest = "package.json" if str(d) == "." else f"{d}/package.json"
            if manifest in self.texts:
                if manifest not in self._packages:
                    self._packages[manifest] = Package(self, manifest)
                return self._packages[manifest]
            if str(d) == ".":
                return None
            d = d.parent

    def pyproject_for(self, path: str) -> str | None:
        d = PurePosixPath(path).parent
        while True:
            for name in ("pyproject.toml", "setup.py", "setup.cfg"):
                p = name if str(d) == "." else f"{d}/{name}"
                if p in self.texts:
                    return p
            if str(d) == ".":
                return None
            d = d.parent

    def upstream(self) -> Upstream:
        if self._upstream is None:
            self._upstream = Upstream(self.repo)
        return self._upstream


class Upstream:
    """The fork's baseline: the merge base with the remote named `upstream`.

    No remote of that name means the repository makes no upstream claim, which
    is a known fact, not an unknown one. A remote whose head cannot be resolved
    locally, or a history with more than one merge base, is unknown. Nothing is
    fetched: the comparison is against what this clone already holds, and the
    commits used are recorded.
    """

    def __init__(self, repo: Path):
        self.present = False
        self.unknown: str | None = None
        self.base: dict[str, str] = {}
        self.tip: dict[str, str] = {}
        self.head: dict[str, str] = {}
        self.evidence: dict[str, str] = {}
        if UPSTREAM_REMOTE not in _run(repo, "remote").split():
            return
        self.present = True
        ref = _run(repo, "symbolic-ref", "-q", f"refs/remotes/{UPSTREAM_REMOTE}/HEAD",
                   ok=(0, 1)).strip()
        if not ref:
            self.unknown = f"refs/remotes/{UPSTREAM_REMOTE}/HEAD is not set in this clone"
            return
        bases = _run(repo, "merge-base", "--all", "HEAD", ref, ok=(0, 1)).split()
        if len(bases) != 1:
            self.unknown = f"{len(bases)} merge bases between HEAD and {ref}"
            return
        tip = _run(repo, "rev-parse", ref).strip()
        self.evidence = {"ref": ref, "tip": tip, "merge_base": bases[0]}
        self.base = self._blobs(repo, bases[0])
        self.tip = self._blobs(repo, tip)
        self.head = self._blobs(repo, "HEAD")

    @staticmethod
    def _blobs(repo: Path, rev: str) -> dict[str, str]:
        out = {}
        for line in _run(repo, "ls-tree", "-r", "-z", rev).split("\0"):
            if line:
                meta, path = line.split("\t", 1)
                out[path] = meta.split()[2]
        return out

    def classify(self, path: str) -> tuple[str, str] | None:
        """(class, reason) for a path, or None when upstream says nothing."""
        if not self.present:
            return None
        if self.unknown:
            return "unknown", f"upstream baseline unresolved: {self.unknown}"
        blob = self.head.get(path)
        if blob is None:
            return None  # not committed yet: the working tree is local work
        if self.base.get(path) == blob:
            return "upstream", "identical to the merge base with upstream"
        if self.tip.get(path) == blob:
            return "upstream", "identical to upstream's current tip"
        if path in self.base:
            return "upstream_modified", "inherited from upstream and changed in this fork"
        return None


# --- JS/TS package surface ------------------------------------------------

def _strip_js_comments(src: str) -> str:
    """Comments removed, strings and templates kept, so a commented-out
    `export * from` is not an edge."""
    out, i, n = [], 0, len(src)
    while i < n:
        c = src[i]
        if c == "/" and i + 1 < n and src[i + 1] in "/*":
            if src[i + 1] == "/":
                j = src.find("\n", i)
                i = n if j < 0 else j
            else:
                j = src.find("*/", i + 2)
                i = n if j < 0 else j + 2
            continue
        if c in "'\"`":
            j = i + 1
            while j < n and src[j] != c:
                j += 2 if src[j] == "\\" else 1
            out.append(src[i:j + 1])
            i = j + 1
            continue
        out.append(c)
        i += 1
    return "".join(out)


SPEC = r"""['"]([^'"]+)['"]"""
STAR_RE = re.compile(r"\bexport\s+(?:type\s+)?\*\s*(?:as\s+\w+\s*)?from\s*" + SPEC)
NS_IMPORT_RE = re.compile(r"\bimport\s+(?:type\s+)?\*\s+as\s+(\w+)\s+from\s*" + SPEC)
LOCAL_EXPORT_RE = re.compile(r"\bexport\s+(?:type\s+)?\{([^}]*)\}(?!\s*from)")
CJS_RE = re.compile(r"\bmodule\.exports\b|^\s*exports\.\w+\s*=|\bexport\s*=", re.M)
DYN_IMPORT_RE = re.compile(r"\bimport\(\s*(?!['\"`])")


class Package:
    """A package.json and the source modules its declared surface exposes.

    With `exports` present, Node refuses deep imports, so what the package
    exposes is what its entry modules export, followed through `export *`,
    `export * as` and namespace re-exports. Without `exports`, any module can be
    imported by path, so every export stays possibly public. Mapping an entry
    in `dist/` back to its source uses only facts written down in the
    manifest: a source path given directly, the `source` field, or a literal
    `tsdown`/`tsup` entry list. A target none of them maps leaves the surface
    unknown.
    """

    def __init__(self, idx: RepoIndex, manifest: str):
        self.idx = idx
        self.manifest = manifest
        self.dir = str(PurePosixPath(manifest).parent)
        self.unknown: str | None = None
        self.closed = False
        self.roots: set[str] = set()
        self.exposed: set[str] = set()
        try:
            data = json.loads(idx.texts[manifest])
        except ValueError as e:
            self.unknown = f"{manifest} does not parse: {e}"
            return
        if not isinstance(data, dict):
            self.unknown = f"{manifest} is not an object"
            return
        self.closed = "exports" in data
        targets: set[str] = set()
        for key in ("main", "module", "types", "typings", "browser"):
            if isinstance(data.get(key), str):
                targets.add(data[key])
        bin_ = data.get("bin")
        if isinstance(bin_, str):
            targets.add(bin_)
        elif isinstance(bin_, dict):
            targets.update(v for v in bin_.values() if isinstance(v, str))
        if self.closed:
            problem = self._export_targets(data["exports"], targets)
            if problem:
                self.unknown = problem
                return
        entries = self._build_entries(data)
        for t in sorted(targets):
            src = self._map(t, data, entries)
            if src is None:
                self.unknown = f"{manifest}: entry {t!r} maps to no source module"
                return
            self.roots.add(src)
        if self.closed:
            self._walk()

    def _rel(self, p: str) -> str:
        p = p[2:] if p.startswith("./") else p
        return p if self.dir == "." else f"{self.dir}/{p}"

    def _export_targets(self, node, out: set[str]) -> str | None:
        if node is None:
            return None
        if isinstance(node, str):
            if "*" in node:
                return f"{self.manifest}: subpath pattern {node!r} is not followed"
            out.add(node)
            return None
        if isinstance(node, list):
            for x in node:
                if (p := self._export_targets(x, out)):
                    return p
            return None
        if isinstance(node, dict):
            for k, v in node.items():
                if "*" in k:
                    return f"{self.manifest}: subpath pattern {k!r} is not followed"
                if (p := self._export_targets(v, out)):
                    return p
            return None
        return f"{self.manifest}: exports value of type {type(node).__name__}"

    def _build_entries(self, data: dict) -> dict[str, str] | None:
        """Output stem -> source path, from a literal tsdown/tsup config in
        the manifest. None when the manifest declares no build entries."""
        found: dict[str, str] = {}
        for key in ("tsdown", "tsup"):
            cfg = data.get(key)
            for c in (cfg if isinstance(cfg, list) else [cfg] if isinstance(cfg, dict) else []):
                entry = c.get("entry") if isinstance(c, dict) else None
                if isinstance(entry, str):
                    entry = [entry]
                if isinstance(entry, list):
                    for e in entry:
                        if isinstance(e, str):
                            found.setdefault(PurePosixPath(e).stem, self._rel(e))
                elif isinstance(entry, dict):
                    for name, e in entry.items():
                        if isinstance(e, str):
                            found.setdefault(name, self._rel(e))
        return found or None

    def _map(self, target: str, data: dict, entries: dict[str, str] | None) -> str | None:
        path = self._rel(target)
        if path in self.idx.modes and path.endswith(JS_EXT) and not path.endswith(".d.ts"):
            return path
        name = PurePosixPath(target).name
        stem = re.sub(r"(\.d)?\.[mc]?[jt]sx?$", "", name)
        if entries and stem in entries and entries[stem] in self.idx.modes:
            return entries[stem]
        src = data.get("source")
        if isinstance(src, str) and PurePosixPath(src).stem == stem and self._rel(src) in self.idx.modes:
            return self._rel(src)
        return None

    def _resolve(self, frm: str, spec: str) -> str | None:
        """A relative specifier to a tracked module; "" for a bare package
        name (outside this repository), None when it cannot be resolved."""
        if not spec.startswith("."):
            return None if spec.startswith("#") else ""
        base = PurePosixPath(frm).parent / spec
        parts = []
        for part in base.parts:
            if part == "..":
                if not parts:
                    return None
                parts.pop()
            elif part != ".":
                parts.append(part)
        p = "/".join(parts)
        stem = re.sub(r"\.[mc]?jsx?$", "", p)
        cands = [p, *(stem + e for e in JS_EXT), *(f"{p}/index{e}" for e in JS_EXT)]
        for c in cands:
            if c in self.idx.modes:
                return c
        return None

    def _walk(self) -> None:
        todo = sorted(self.roots)
        while todo:
            mod = todo.pop()
            if mod in self.exposed:
                continue
            self.exposed.add(mod)
            text = self.idx.texts.get(mod)
            if text is None:
                self.unknown = f"{mod} is exposed but was not read"
                return
            src = _strip_js_comments(text)
            if CJS_RE.search(src):
                self.unknown = f"{mod}: CommonJS or `export =` export is not followed"
                return
            if DYN_IMPORT_RE.search(src):
                self.unknown = f"{mod}: a computed import() is not followed"
                return
            specs = [m.group(1) for m in STAR_RE.finditer(src)]
            ns = {m.group(1): m.group(2) for m in NS_IMPORT_RE.finditer(src)}
            for m in LOCAL_EXPORT_RE.finditer(src):
                for item in m.group(1).split(","):
                    local = item.strip().split(" as ")[0].strip()
                    if local.startswith("type "):
                        local = local[5:].strip()
                    if local in ns:
                        specs.append(ns[local])
            for spec in specs:
                r = self._resolve(mod, spec)
                if r is None:
                    self.unknown = f"{mod}: re-export from {spec!r} does not resolve"
                    return
                if r:
                    todo.append(r)


# --- reachability ---------------------------------------------------------

def _tool_reasons(idx: RepoIndex, f: str) -> list[str]:
    reasons = []
    if any(f.startswith(d + "/") or f"/{d}/" in f"/{f}" for d in TOOL_DIRS):
        reasons.append("under a tool directory")
    if idx.texts.get(f, "").startswith("#!"):
        reasons.append("has a shebang")
    if idx.modes.get(f) == "100755":
        reasons.append("executable in the index")
    return reasons


TIER = {"internal": "review", "entry": "protected", "tool": "protected",
        "upstream": "protected", "public": "protected",
        "upstream_modified": "shadow", "possible_public": "shadow", "unknown": "shadow"}


def _classify_file(idx: RepoIndex, f: str) -> tuple[str, list[str]]:
    pkg = idx.package_for(f) if f.endswith(JS_EXT) else None
    if pkg and f in pkg.roots:
        return "entry", [f"entry point of {pkg.manifest}"]
    if (r := _tool_reasons(idx, f)):
        return "tool", r
    if (u := idx.upstream().classify(f)):
        return u[0], [u[1]]
    if pkg and pkg.unknown:
        return "unknown", [pkg.unknown]
    return "internal", ["no other tracked file names its stem"]


def _classify_definition(idx: RepoIndex, f: str, line: str) -> tuple[str, list[str]]:
    u = idx.upstream().classify(f)
    if u and u[0] in ("upstream", "unknown"):
        return u[0], [u[1]]
    if f.endswith(JS_EXT):
        if not line.lstrip().startswith("export"):
            return "internal", ["not exported and named nowhere else"]
        pkg = idx.package_for(f)
        if pkg is None:
            return "internal", ["exported, but no package.json makes it importable from outside"]
        if pkg.unknown:
            return "unknown", [pkg.unknown]
        if not pkg.closed:
            return "possible_public", [f"{pkg.manifest} has no `exports`, so any module is importable"]
        if f in pkg.exposed:
            return "public", [f"exported from a module {pkg.manifest} exposes"]
        return "internal", [f"{pkg.manifest} `exports` is closed and no entry re-exports this module"]
    m = DEF_RE.match(line)
    name = (m.group(1) or m.group(2)) if m else ""
    manifest = idx.pyproject_for(f)
    if manifest and not name.startswith("_"):
        return "possible_public", [f"public name in a distributable package ({manifest})"]
    return "internal", ["named nowhere else"]


def deadcode(repo: Path, center: Path) -> tuple[list[dict], int, dict]:
    """Code files and top-level definitions under the center that nothing
    reaches, classified before they are admitted.

    A file whose stem no other tracked file names, or a definition whose name
    occurs once in the repo, is lexically isolated. That is the start, not the
    verdict: manifest entry points, hand-run tools and untouched upstream code
    are reached by something other than a name, and exported definitions may
    be reached from outside the repository. Only `internal` subjects are
    returned for review. Test files are not candidates: a runner loads them by
    glob. Definitions are read for Python and JS/TS only; a file in another
    language is judged at file level alone.

    Returns the review candidates, the number of files that could not be read
    (counted as unobserved), and the screening: counts by tier and class, the
    upstream evidence used, and every screened subject with its reasons.
    """
    idx = RepoIndex(repo)
    rel = "" if center == repo else center.relative_to(repo).as_posix()
    files = [f for f in idx.texts if f.endswith(CODE_EXT) and not _is_test(f)
             and (not rel or f == rel or f.startswith(rel + "/"))]
    subjects = []
    for f in sorted(files):
        stem = Path(f).stem
        if stem not in ENTRY_STEMS and not idx.named_elsewhere(stem, f):
            cls, why = _classify_file(idx, f)
            subjects.append({"id": cid("D", "file", f), "kind": "file", "name": f,
                             "class": cls, "tier": TIER[cls], "reasons": why})
            continue
        if not f.endswith(JS_EXT + (".py",)):
            continue
        for n, line in enumerate(idx.texts[f].splitlines(), 1):
            if line[:1].isspace():
                continue
            m = DEF_RE.match(line)
            name = m and (m.group(1) or m.group(2))
            if not name or name in ENTRY_STEMS or idx.occurrences.get(name, 0) > 1:
                continue
            cls, why = _classify_definition(idx, f, line)
            subjects.append({"id": cid("D", "definition", f, name), "kind": "definition",
                             "name": name, "where": f"{f}:{n}",
                             "class": cls, "tier": TIER[cls], "reasons": why})
    _unique(subjects)
    review = [s for s in subjects if s["tier"] == "review"]
    screened = [s for s in subjects if s["tier"] != "review"]
    by_class: dict[str, int] = {}
    for s in screened:
        by_class[s["class"]] = by_class.get(s["class"], 0) + 1
    up = idx.upstream()
    screening = {"raw": len(subjects), "review": len(review),
                 "shadow": sum(s["tier"] == "shadow" for s in screened),
                 "protected": sum(s["tier"] == "protected" for s in screened),
                 "by_class": dict(sorted(by_class.items())),
                 "upstream": up.evidence or ({"unknown": up.unknown} if up.unknown else None),
                 "screened": screened}
    return review, idx.skipped, screening


def brief(cands: list[dict]) -> list[dict]:
    """What goes inline in a request; the full list is in the run directory."""
    return cands[:INLINE]
