#!/usr/bin/env python3
"""rika: repository maintenance with no model in the loop.

The script owns every step: the leak audit, the hook preflight, the C0
checkpoint, the verify baseline, the fixes and the close commit. It applies
only fixes with exactly one correct form. A fix that changes code is checked
alone with the repository's own verify command and kept only when that stays
green.
A finding without one correct fix is not reported: whoever meets it fixes it.

Fixes, in order:
  rewrite   a renamed path or identifier named in current-role Markdown
            becomes the new name (rewrite.py). The rename comes from git
            history alone, and its outcome must be certain now. Prose only,
            so nothing is verified.
  deletion  each reachability subject the generator proved internal
            (candidates.deadcode, tier `review`) is deleted, verified, and
            restored when the verify command goes red. Generation repeats
            until a round keeps nothing, so a second-order orphan goes too.
            A definition's span comes from a parser: Python's ast, and for
            JS/TS the repository's own `typescript` package through node.
            No verify command, or a red baseline whose failures cannot be
            compared, means no deletion.

usage:
  rika.py run <path> [--allow-concurrent] [--verify-cmd CMD] [--trailer LINE]...
  rika.py resume <run-id>
  rika.py report <run-id>

exit: 0 DONE, 1 BLOCKED, 2 usage or internal error
"""
from __future__ import annotations

import ast
import base64
import fcntl
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import candidates as cand  # noqa: E402
import rewrite  # noqa: E402

HERE = Path(__file__).resolve().parent
HARNESS = HERE.parent.parent.parent
PRIMS = HARNESS / "scripts"

EXIT_DONE, EXIT_BLOCKED, EXIT_ERROR = 0, 1, 2
MAX_ROUNDS = 10

# Fixed order. Each name is a method `_step_<name>` on Run.
STEPS = ("leak_audit", "concurrency", "hook_preflight", "c0", "baseline", "rewrite", "deletion",
         "close")


def _env_path(name: str, default: Path) -> Path:
    v = os.environ.get(name)
    return Path(v).expanduser() if v else default


def state_root() -> Path:
    return _env_path("RIKA_STATE_ROOT",
                     Path.home() / ".local/state/agent-harness/rika-chan")


def leak_cmd() -> list[str]:
    v = os.environ.get("RIKA_LEAK_SCAN")
    return shlex.split(v) if v else ["sh", str(HARNESS / "skills/leak-check/leak_scan.sh")]


def probe_cmd() -> list[str]:
    v = os.environ.get("RIKA_PROBE")
    return shlex.split(v) if v else [sys.executable, str(PRIMS / "parallel_probe.py")]


def hook_cmd() -> list[str]:
    v = os.environ.get("RIKA_HOOK")
    return shlex.split(v) if v else ["git", "hook", "run", "--ignore-missing", "pre-commit"]


# --- small utilities ---------------------------------------------------------

class Blocked(Exception):
    def __init__(self, code: str, reason: str):
        super().__init__(f"{code}: {reason}")
        self.code, self.reason = code, reason


def sh(cmd, cwd: Path | None = None, shell: bool = False,
       timeout: float | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, cwd=cwd, shell=shell, capture_output=True,
                          text=True, timeout=timeout)


def git(repo: Path, *args: str) -> str:
    p = sh(["git", "-C", str(repo), *args])
    if p.returncode != 0:
        raise Blocked("GIT", f"git {' '.join(args)}: {p.stderr.strip()[-400:]}")
    return p.stdout


def tail(text: str, n: int = 20) -> str:
    return "\n".join(text.strip().splitlines()[-n:])


def atomic_write(path: Path, doc: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".tmp-")
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, ensure_ascii=False, indent=1, sort_keys=True)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, path)


def resolve_target(path: str) -> tuple[Path, Path]:
    real = Path(os.path.realpath(os.path.expanduser(path)))
    if not real.exists():
        raise Blocked("RESOLVE", f"{real} does not exist")
    where = real if real.is_dir() else real.parent
    p = sh(["git", "-C", str(where), "rev-parse", "--show-toplevel"])
    if p.returncode != 0:
        raise Blocked("RESOLVE", f"{real} is not inside a git repository")
    return real, Path(p.stdout.strip())


# --- definition spans --------------------------------------------------------

def py_span(text: str, name: str) -> tuple[int, int] | str:
    """1-based inclusive lines of the top-level def or class `name`,
    decorators included; a string says why there is none."""
    try:
        tree = ast.parse(text)
    except SyntaxError as exc:
        return f"python parse failed: {exc.msg}"
    hits = [n for n in tree.body
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
            and n.name == name]
    if len(hits) != 1:
        return f"{len(hits)} top-level definitions named {name}"
    n = hits[0]
    start = min([n.lineno] + [d.lineno for d in n.decorator_list])
    return start, n.end_lineno or n.lineno


# Run by node with the repository's own typescript. Overloads are one span
# when they are contiguous statements. A span must own its lines: nothing
# else may share its first or last line.
TS_SPAN = r"""
const [file, name] = process.argv.slice(1);
const path = require('path');
let ts;
try {
  ts = require(require.resolve('typescript', {paths: [path.dirname(file)]}));
} catch (e) { console.log(JSON.stringify({error: 'no typescript package'})); process.exit(0); }
const text = require('fs').readFileSync(file, 'utf8');
const sf = ts.createSourceFile(file, text, ts.ScriptTarget.Latest, true);
const named = st => {
  if ((ts.isFunctionDeclaration(st) || ts.isClassDeclaration(st) || ts.isInterfaceDeclaration(st)
       || ts.isTypeAliasDeclaration(st) || ts.isEnumDeclaration(st)) && st.name) return st.name.text;
  if (ts.isVariableStatement(st)) {
    const ds = st.declarationList.declarations;
    if (ds.length === 1 && ts.isIdentifier(ds[0].name)) return ds[0].name.text;
  }
  return null;
};
const idx = sf.statements.map((st, i) => named(st) === name ? i : -1).filter(i => i >= 0);
if (!idx.length || idx[idx.length - 1] - idx[0] !== idx.length - 1) {
  console.log(JSON.stringify({error: `${idx.length} statements named ${name}, not contiguous`}));
  process.exit(0);
}
const first = sf.statements[idx[0]], last = sf.statements[idx[idx.length - 1]];
const s = first.getStart(sf, true), e = last.end;
const lineOf = p => sf.getLineAndCharacterOfPosition(p).line;
const ls = sf.getLineStarts();
const before = text.slice(ls[lineOf(s)], s);
const endLine = lineOf(e);
const after = text.slice(e, endLine + 1 < ls.length ? ls[endLine + 1] : text.length);
if (before.trim() || after.replace(/;/g, '').trim()) {
  console.log(JSON.stringify({error: 'span shares a line with other code'}));
  process.exit(0);
}
console.log(JSON.stringify({start: lineOf(s) + 1, end: endLine + 1}));
"""


def ts_span(path: Path, name: str) -> tuple[int, int] | str:
    node = shutil.which("node")
    if not node:
        return "node not found"
    p = sh([node, "-e", TS_SPAN, str(path), name], timeout=120)
    try:
        out = json.loads(p.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        return f"node exit {p.returncode}: {tail(p.stderr, 3)}"
    return out["error"] if "error" in out else (out["start"], out["end"])


def cut_lines(text: str, start: int, end: int, comment: str) -> str:
    """Remove lines start..end (1-based, inclusive), the comment block directly
    above them, and the blank lines the cut would double."""
    lines = text.splitlines(keepends=True)
    s, e = start - 1, end
    while s > 0 and lines[s - 1].lstrip().startswith(comment):
        s -= 1
    pre = 0
    while s - pre > 0 and not lines[s - pre - 1].strip():
        pre += 1
    post = 0
    while e + post < len(lines) and not lines[e + post].strip():
        post += 1
    if s == 0 or e == len(lines) or e + post == len(lines):
        # At either edge of the file no blank line separates anything.
        drop_before = pre if e + post == len(lines) else 0
        return "".join(lines[:s - drop_before] + lines[e + post:])
    return "".join(lines[:s] + lines[e + min(pre, post):])


# --- the run -----------------------------------------------------------------

class Run:
    def __init__(self, run_id: str):
        self.dir = state_root() / run_id
        self.path = self.dir / "state.json"
        if not self.path.is_file():
            raise FileNotFoundError(f"no run {run_id} under {state_root()}")
        self._lockfh = open(self.dir / "lock", "w")
        try:
            fcntl.flock(self._lockfh, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise SystemExit(f"run {run_id} is held by another rika.py process")
        self.s = json.loads(self.path.read_text(encoding="utf-8"))
        self.repo = Path(self.s["repo"])
        self.target = Path(self.s["target"])

    def save(self) -> None:
        atomic_write(self.path, self.s)

    def set_pass(self, name: str, status: str, summary: str) -> None:
        self.s["passes"][name] = {"status": status, "summary": summary}

    # driver
    def advance(self) -> int:
        if self.s.get("blocked"):
            return EXIT_BLOCKED
        while self.s["cursor"] < len(STEPS):
            step = STEPS[self.s["cursor"]]
            try:
                getattr(self, f"_step_{step}")()
            except Blocked as b:
                self.s["blocked"] = {"step": step, "code": b.code, "reason": b.reason}
                self.save()
                return EXIT_BLOCKED
            self.s["cursor"] += 1
            self.save()
        return EXIT_DONE

    # --- git helpers ---
    def commit(self, phase: str, title: str) -> str | None:
        """Commit everything with run trailers; None when there is nothing."""
        marker = [f"Rika-Run: {self.s['run_id']}", f"Rika-Phase: {phase}"]
        if self.s.get("pending") == phase:
            body = git(self.repo, "log", "-1", "--format=%B")
            if all(m in body for m in marker):
                self.s["pending"] = None
                return git(self.repo, "rev-parse", "HEAD").strip()
        if not git(self.repo, "status", "--porcelain").strip():
            return None
        self.s["pending"] = phase
        self.save()
        git(self.repo, "add", "-A")
        leak = sh(leak_cmd() + ["--staged"], cwd=self.repo)
        if leak.returncode != 0:
            raise Blocked("LEAK_STAGED", f"leak_scan --staged exit {leak.returncode} before "
                          f"{phase}; staged set left as is\n{tail(leak.stdout + leak.stderr)}")
        msg = "\n".join([title, "", *marker, *self.s["trailers"]]) + "\n"
        p = subprocess.run(["git", "-C", str(self.repo), "commit", "-q", "-F", "-"],
                           input=msg, capture_output=True, text=True)
        if p.returncode != 0:
            raise Blocked("COMMIT", f"{phase} commit failed: {tail(p.stdout + p.stderr)}")
        self.s["pending"] = None
        return git(self.repo, "rev-parse", "HEAD").strip()

    # --- steps ---
    def _step_leak_audit(self) -> None:
        p = sh(leak_cmd() + ["--tracked"], cwd=self.repo)
        if p.returncode != 0:
            raise Blocked("LEAK_TRACKED", f"leak_scan --tracked exit {p.returncode}: a committed "
                          f"leak goes to the owner; history is not rewritten here\n"
                          f"{tail(p.stdout + p.stderr)}")
        self.set_pass("leak-check", "CLEAN", "全数監査 clean(既知種のみ)")

    def _step_concurrency(self) -> None:
        p = sh(probe_cmd() + [str(self.repo)])
        if p.returncode == 0:
            return
        if p.returncode != 1:
            raise Blocked("PROBE_UNMEASURED", f"parallel_probe exit {p.returncode}: "
                          f"exclusivity could not be measured\n{tail(p.stdout + p.stderr)}")
        if not self.s["allow_concurrent"]:
            raise Blocked("CONCURRENT", "another writer is visible; rerun with "
                          f"--allow-concurrent only if the owner said so\n{tail(p.stdout, 30)}")
        self.set_pass("並走", "RAN", "another writer visible; --allow-concurrent given")

    def _step_hook_preflight(self) -> None:
        """Run the commit hooks before any work, against the set C0 will stage.

        The hooks gate both commits this run makes. A hook that is already red
        on the tree as it stands would otherwise let every fix run and then
        refuse the close commit. The staged set is simulated in a throwaway
        index, so the real index is not touched. A hook that only reads the
        staged diff sees the dirty tree here; one that reads the run's own
        later edits can still refuse at close.
        """
        real = git(self.repo, "rev-parse", "--git-path", "index").strip()
        real = (self.repo / real) if not os.path.isabs(real) else Path(real)
        with tempfile.TemporaryDirectory() as tmp:
            idx = Path(tmp) / "index"
            if real.is_file():
                idx.write_bytes(real.read_bytes())
            env = {**os.environ, "GIT_INDEX_FILE": str(idx)}
            subprocess.run(["git", "-C", str(self.repo), "add", "-A"], env=env,
                           capture_output=True)
            p = subprocess.run(hook_cmd(), cwd=self.repo, env=env, capture_output=True,
                               text=True)
        if p.returncode != 0:
            raise Blocked("HOOK_PREFLIGHT", f"the pre-commit hook refuses the tree as it stands "
                          f"(exit {p.returncode}); every commit this run makes would be refused. "
                          f"Fix it or ask the owner, then rerun.\n{tail(p.stdout + p.stderr)}")
        self.set_pass("hooks", "CLEAN", "pre-commit hook green on the C0 set")

    def _step_c0(self) -> None:
        if self.s.get("c0"):
            return
        sha = self.commit("C0", f"rika-chan: checkpoint C0 ({self.s['run_id']})")
        self.s["c0"] = sha or git(self.repo, "rev-parse", "HEAD").strip()
        self.s["c0_seed"] = sha is None

    def _verify_command(self) -> str | None:
        if self.s.get("verify_cmd"):
            return self.s["verify_cmd"]
        r = self.repo
        # package.json's own scripts first: a `tests/` directory says nothing
        # about the language, and pytest over a TypeScript tree collects
        # nothing (exit 5) and records a red baseline. A deletion can break
        # the types or leave an unused import while every test still passes,
        # so typecheck and lint run before the tests when the package has them.
        pkg = r / "package.json"
        if pkg.is_file():
            try:
                scripts = json.loads(pkg.read_text()).get("scripts", {})
            except ValueError:
                scripts = {}
            if scripts.get("test"):
                steps = [f"npm run -s {k}" for k in ("typecheck", "lint") if scripts.get(k)]
                return " && ".join(steps + ["npm test --silent"])
        if any((r / f).is_file() for f in ("pytest.ini", "conftest.py")) or (
                (r / "tests").is_dir() and any((r / "tests").rglob("*.py"))):
            return "python3 -m pytest -q -rfE -p no:cacheprovider"
        mk = r / "Makefile"
        if mk.is_file() and re.search(r"^test:", mk.read_text(errors="replace"), re.M):
            return "make test"
        return None

    def _run_verify(self, label: str) -> dict:
        cmd = self._verify_command()
        assert cmd, "verify runs only when a command exists"
        p = sh(cmd, cwd=self.repo, shell=True)
        out = p.stdout + p.stderr
        (self.dir / f"verify-{label}.log").write_text(out, encoding="utf-8")
        failed = sorted(set(re.findall(r"^(?:FAILED|ERROR) (\S+)", out, re.M)))
        return {"cmd": cmd, "exit": p.returncode, "failed": failed,
                "parsed": cmd.startswith("python3 -m pytest")}

    def _step_baseline(self) -> None:
        if "baseline" in self.s:
            return
        self.s["baseline"] = self._run_verify("baseline") if self._verify_command() else None

    def _green(self, post: dict) -> bool:
        """Green, or red only where the baseline already was."""
        if post["exit"] == 0:
            return True
        base = self.s["baseline"]
        return bool(base["parsed"] and post["parsed"] and post["failed"]
                    and not set(post["failed"]) - set(base["failed"]))

    def _step_rewrite(self) -> None:
        if "書き換え" in self.s["passes"]:
            return
        try:
            edits = rewrite.apply(self.repo, self.target)
        except cand.GitError as exc:
            raise Blocked("CANDIDATES", f"rewrite: {exc}") from exc
        atomic_write(self.dir / "rewrite.json", {"edits": edits})
        n = {k: sum(e["kind"] == k for e in edits) for k in ("path", "identifier")}
        files = sorted({e["file"] for e in edits})
        self.set_pass("書き換え", "RAN" if edits else "CLEAN",
                      f"パス {n['path']} / 識別子 {n['identifier']} 箇所"
                      + (f": {', '.join(files)}" if files else ""))

    def _step_deletion(self) -> None:
        if "3c 削除" in self.s["passes"]:
            return
        base = self.s.get("baseline")
        if base is None:
            self.set_pass("3c 削除", "SKIPPED", "verify command なし: 削除しない")
            return
        if base["exit"] != 0 and not base["parsed"]:
            self.set_pass("3c 削除", "SKIPPED",
                          f"`{base['cmd']}` が C0 で赤、失敗を比較できない: 削除しない")
            return
        d = self.s.setdefault("deletion", {"round": 0, "tried": {}, "inflight": None})
        if d["inflight"]:
            # Interrupted between the edit and its verdict: the edit is undone
            # and the subject is tried again.
            self._restore(d["inflight"])
            d["inflight"] = None
            self.save()
        while d["round"] < MAX_ROUNDS:
            try:
                review = cand.deadcode(self.repo, self.target)[0]
            except cand.GitError as exc:
                raise Blocked("CANDIDATES", f"deadcode: {exc}") from exc
            todo = [c for c in review if c["id"] not in d["tried"]]
            if not todo:
                break
            kept_before = sum(v["outcome"] == "kept" for v in d["tried"].values())
            for c in todo:
                d["tried"][c["id"]] = self._try_delete(c)
                self.save()
            d["round"] += 1
            self.save()
            if sum(v["outcome"] == "kept" for v in d["tried"].values()) == kept_before:
                break
        tried = d["tried"].values()
        kept = [v["subject"] for v in tried if v["outcome"] == "kept"]
        n = {k: sum(v["outcome"] == k for v in tried) for k in ("restored", "no_span")}
        self.set_pass("3c 削除", "RAN" if kept else "CLEAN",
                      f"削除 {len(kept)} 件{': ' + ', '.join(kept) if kept else ''} ── "
                      f"赤で戻した {n['restored']} / 範囲を取れず {n['no_span']}")

    def _try_delete(self, c: dict) -> dict:
        if c["kind"] == "file":
            rel, subject = c["name"], c["name"]
        else:
            rel = c["where"].rsplit(":", 1)[0]
            subject = f"{rel}:{c['name']}"
        path = self.repo / rel
        raw = path.read_bytes()
        saved = {"path": rel, "bytes": base64.b64encode(raw).decode(),
                 "mode": path.stat().st_mode & 0o777}
        if c["kind"] == "file":
            new = None
        else:
            text = raw.decode("utf-8")
            span = (py_span(text, c["name"]) if rel.endswith(".py")
                    else ts_span(path, c["name"]))
            if isinstance(span, str):
                return {"subject": subject, "outcome": "no_span", "why": span}
            new = cut_lines(text, *span, "#" if rel.endswith(".py") else "//")
        d = self.s["deletion"]
        d["inflight"] = saved
        self.save()
        if new is None:
            git(self.repo, "rm", "-q", "--", rel)
        else:
            path.write_text(new, encoding="utf-8")
        post = self._run_verify(f"del-{len(d['tried']) + 1}")
        if self._green(post):
            d["inflight"] = None
            return {"subject": subject, "outcome": "kept"}
        self._restore(saved)
        d["inflight"] = None
        return {"subject": subject, "outcome": "restored",
                "why": f"`{post['cmd']}` exit {post['exit']}"}

    def _restore(self, saved: dict) -> None:
        path = self.repo / saved["path"]
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(base64.b64decode(saved["bytes"]))
        path.chmod(saved["mode"])
        git(self.repo, "add", "--", saved["path"])

    def _step_close(self) -> None:
        if "締め commit" in self.s["passes"]:
            return
        sha = self.commit("close", f"rika-chan: maintenance run {self.s['run_id']}")
        self.set_pass("締め commit", "RAN" if sha else "CLEAN", sha or "変更なし")


# --- report ------------------------------------------------------------------

def render(s: dict) -> str:
    p = s["passes"]

    def line(name: str) -> str:
        r = p.get(name)
        return f"- {name}: {r['status']} ── {r['summary']}" if r else f"- {name}: (未到達)"

    head = (f"BLOCKED rika-chan ── {s['blocked']['step']}: {s['blocked']['code']}: "
            f"{s['blocked']['reason']}" if s.get("blocked") else "DONE rika-chan")
    c0 = s.get("c0")
    ck = (f"- checkpoint: clean・種=直近commit {c0[:8]}" if c0 and s.get("c0_seed")
          else f"- checkpoint: C0 {c0[:8]}" if c0 else "- checkpoint: (未到達)")
    rows = [head, f"- run: {s['run_id']} ── {s['target']}", line("leak-check")]
    if "並走" in p:
        rows.append(line("並走"))
    rows += [line("hooks"), ck, line("書き換え"), line("3c 削除"), line("締め commit")]
    return "\n".join(rows)


# --- CLI ---------------------------------------------------------------------

def cmd_run(argv: list[str]) -> int:
    import argparse
    ap = argparse.ArgumentParser(prog="rika.py run")
    ap.add_argument("path")
    ap.add_argument("--allow-concurrent", action="store_true",
                    help="proceed when another writer is visible (the owner's call)")
    ap.add_argument("--verify-cmd")
    ap.add_argument("--trailer", action="append", default=[],
                    help="one whole commit trailer line; repeat for more")
    a = ap.parse_args(argv)
    try:
        target, repo = resolve_target(a.path)
    except Blocked as b:
        print(f"BLOCKED rika-chan ── {b.code}: {b.reason}")
        return EXIT_BLOCKED
    head = sh(["git", "-C", str(repo), "rev-parse", "HEAD"])
    if head.returncode != 0:
        print("BLOCKED rika-chan ── RESOLVE: repository has no commit yet")
        return EXIT_BLOCKED
    base = f"{repo.name}-{time.strftime('%Y%m%d-%H%M%S')}"
    run_id, n = base, 0
    while True:
        try:
            (state_root() / run_id).mkdir(parents=True)
            break
        except FileExistsError:
            n += 1
            run_id = f"{base}{chr(ord('a') + n - 1)}"
    state = {"schema": 2, "run_id": run_id, "repo": str(repo), "target": str(target),
             "start_head": head.stdout.strip(), "allow_concurrent": a.allow_concurrent,
             "verify_cmd": a.verify_cmd, "trailers": a.trailer, "cursor": 0,
             "passes": {}, "blocked": None, "pending": None, "c0": None}
    atomic_write(state_root() / run_id / "state.json", state)
    print(f"run {run_id} ── resume with: python3 {HERE / 'rika.py'} resume {run_id}",
          file=sys.stderr)
    return cmd_resume(run_id)


def cmd_resume(run_id: str) -> int:
    run = Run(run_id)
    code = run.advance()
    print(render(run.s))
    return code


def main(argv: list[str]) -> int:
    usage = (__doc__ or "").split("usage:")[1].strip()
    if not argv or argv[0] in ("-h", "--help"):
        print(usage, file=sys.stderr)
        return EXIT_ERROR if not argv else EXIT_DONE
    cmd, rest = argv[0], argv[1:]
    try:
        if cmd == "run":
            return cmd_run(rest)
        if cmd == "resume" and len(rest) == 1:
            return cmd_resume(rest[0])
        if cmd == "report" and len(rest) == 1:
            print(render(json.loads((state_root() / rest[0] / "state.json")
                                    .read_text(encoding="utf-8"))))
            return EXIT_DONE
    except FileNotFoundError as exc:
        print(str(exc), file=sys.stderr)
        return EXIT_ERROR
    print(usage, file=sys.stderr)
    return EXIT_ERROR


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
