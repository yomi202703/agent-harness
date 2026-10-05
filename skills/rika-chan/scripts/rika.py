#!/usr/bin/env python3
"""rika-chan orchestrator: the fixed pipeline as a state machine.

The script owns ordering, gates, commits, verification, run state and the DONE
block. Judgment enters only through ports: `next` stops with exit 3 and prints
a request, the caller does the work the pass's reference doc describes, and
`submit` hands back an answer that is validated before the run moves on. The
filler is the in-session agent.

The cleanup ports carry candidates generated here (candidates.py). The answer
gives every candidate id a disposition, and the pass's unobserved count is
computed from those dispositions, not reported by the filler.

usage:
  rika.py start <path> [--only G,..] [--disable G,..] [--skip-blind-sweep REASON]
                       [--verify-cmd CMD] [--trailer LINE]...
  rika.py next <run-id>
  rika.py submit <run-id> <port> <answer.json>
  rika.py report <run-id>

groups for --only / --disable: blind-sweep, cleanup, skill-shape

exit: 0 DONE, 1 BLOCKED, 2 usage or internal error, 3 awaiting a port
"""
from __future__ import annotations

import fcntl
import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import candidates as cand  # noqa: E402

HERE = Path(__file__).resolve().parent
SKILL = HERE.parent
HARNESS = SKILL.parent.parent
PRIMS = HARNESS / "scripts"
REFERENCE = SKILL / "reference"

EXIT_DONE, EXIT_BLOCKED, EXIT_ERROR, EXIT_AWAIT = 0, 1, 2, 3
GROUPS = ("blind-sweep", "cleanup", "skill-shape")
EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"

# Fixed order. Each name is a method `_step_<name>` on Run.
STEPS = ("leak_audit", "concurrency", "hook_preflight", "blind_init", "blind_wait", "c0",
         "baseline", "ripple", "supersession", "deadcode", "ripple_rerun",
         "skill_shape", "verify", "disposition", "close")

CLEANUP = {
    "ripple": ("3a", "掃除 3a 整合追従", "ripple-check.md"),
    "supersession": ("3b", "掃除 3b 残骸", "supersession.md"),
    "deadcode": ("3c", "掃除 3c 到達性", "deadcode.md"),
    "ripple_rerun": ("3a-rerun", "掃除 3a 再走", "ripple-check.md"),
}


def _env_path(name: str, default: Path) -> Path:
    v = os.environ.get(name)
    return Path(v).expanduser() if v else default


def state_root() -> Path:
    return _env_path("RIKA_STATE_ROOT",
                     Path.home() / ".local/state/agent-harness/rika-chan")


def blind_root() -> Path:
    return _env_path("RIKA_BLIND_ROOT",
                     Path.home() / ".local/state/agent-harness/blind-sweep")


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


class Await(Exception):
    def __init__(self, port: str, request: dict):
        super().__init__(port)
        self.port, self.request = port, request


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


# --- answer validation -------------------------------------------------------

def _require(ans: dict, key: str, kind, enum=None) -> None:
    if key not in ans:
        raise ValueError(f"missing key {key!r}")
    v = ans[key]
    if kind is int and (isinstance(v, bool) or not isinstance(v, int) or v < 0):
        raise ValueError(f"{key!r} must be a non-negative integer")
    if kind is not int and not isinstance(v, kind):
        raise ValueError(f"{key!r} must be {kind.__name__}")
    if enum and v not in enum:
        raise ValueError(f"{key!r} must be one of {sorted(enum)}")
    if kind is str and not v.strip():
        raise ValueError(f"{key!r} must not be empty")


PASS_SCHEMA = {"status": "RAN | CLEAN | UNKNOWN", "unobserved": "int >= 0",
               "unobserved_detail": "str (what could not be observed; '-' when 0)",
               "summary": "str (one line: what was done)",
               "removed_identifiers": "[str] (identifiers deleted or renamed away)"}
DISPOSITIONS = ("acted", "dismissed", "surfaced", "unobserved")
CLEANUP_SCHEMA = {
    "status": "RAN | CLEAN | UNKNOWN",
    "candidates": "{<id>: {disposition: acted | dismissed | surfaced | unobserved, "
                  "note: str}} ── every id in the request, no other",
    "extra_unobserved": "int >= 0 (what the reference counts as unobserved that is not "
                        "a candidate, e.g. intent that could not be traced)",
    "unobserved_detail": "str (breakdown of extra_unobserved; '-' when 0)",
    "summary": "str (one line: what was done, including anything found outside the candidates)",
    "removed_identifiers": "[str] (identifiers deleted or renamed away)"}
SCHEMAS = {
    "concurrency": {"proceed": "bool", "owner_words": "str (the owner's reply, quoted)"},
    "blind_sweep": {"outcome": "verdict | bootstrap | blocked",
                    "coverage": "str (included/skipped/failed/unassigned)",
                    "reason": "str (bootstrap blocker or block reason; '-' for verdict)"},
    "pass": PASS_SCHEMA,
    "cleanup": CLEANUP_SCHEMA,
    "deadcode": {**CLEANUP_SCHEMA, "reintroduced_inconsistency":
                 "bool (did 3c's deletions break a reference 3a must follow)"},
    "disposition": {"destination": "mechanism | reference | decision | none",
                    "ref": "str|null (repo path, or decision unit id)",
                    "note": "str"},
}


def _validate_candidates(ans: dict, ids: list[str]) -> None:
    if "unobserved" in ans:
        raise ValueError("'unobserved' is computed by the orchestrator from the candidate "
                         "dispositions; report what is not a candidate as 'extra_unobserved'")
    got = ans.get("candidates")
    if not isinstance(got, dict):
        raise ValueError("'candidates' must be an object keyed by candidate id")
    missing = [i for i in ids if i not in got]
    unknown = sorted(set(got) - set(ids))
    if missing or unknown:
        raise ValueError(f"'candidates' must cover exactly the request's ids; missing "
                         f"{missing[:10]}{'...' if len(missing) > 10 else ''}, unknown {unknown[:10]}")
    for i, v in got.items():
        if not isinstance(v, dict) or v.get("disposition") not in DISPOSITIONS:
            raise ValueError(f"candidate {i}: disposition must be one of {list(DISPOSITIONS)}")
        note = v.get("note")
        if not isinstance(note, str):
            raise ValueError(f"candidate {i}: 'note' must be a string")
        if v["disposition"] in ("surfaced", "unobserved") and not note.strip():
            raise ValueError(f"candidate {i}: a {v['disposition']} candidate needs a note")
    _require(ans, "extra_unobserved", int)
    if ans["status"] == "CLEAN" and any(v["disposition"] == "acted" for v in got.values()):
        raise ValueError("status CLEAN with an acted candidate; a pass that edited is RAN")


def validate(port: str, ans: dict, ids: list[str] | None = None) -> None:
    if not isinstance(ans, dict):
        raise ValueError("answer must be a JSON object")
    if port == "concurrency":
        _require(ans, "proceed", bool)
        _require(ans, "owner_words", str)
    elif port == "blind_sweep":
        _require(ans, "outcome", str, {"verdict", "bootstrap", "blocked"})
        _require(ans, "coverage", str)
        _require(ans, "reason", str)
    elif port in ("ripple", "supersession", "deadcode", "ripple_rerun", "skill_shape"):
        _require(ans, "status", str, {"RAN", "CLEAN", "UNKNOWN"})
        if port == "skill_shape":
            _require(ans, "unobserved", int)
        else:
            _validate_candidates(ans, ids or [])
        _require(ans, "unobserved_detail", str)
        _require(ans, "summary", str)
        ids = ans.setdefault("removed_identifiers", [])
        if not isinstance(ids, list) or not all(isinstance(i, str) and i.strip() for i in ids):
            raise ValueError("'removed_identifiers' must be a list of non-empty strings")
        if port == "deadcode":
            _require(ans, "reintroduced_inconsistency", bool)
    elif port == "disposition":
        _require(ans, "destination", str, {"mechanism", "reference", "decision", "none"})
        _require(ans, "note", str)
        ref = ans.get("ref")
        if ans["destination"] == "none":
            if ref not in (None, ""):
                raise ValueError("'ref' must be null when destination is none")
        elif not isinstance(ref, str) or not ref.strip():
            raise ValueError("'ref' is required for this destination")
    else:
        raise ValueError(f"unknown port {port!r}")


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

    # selection
    def group_state(self, group: str) -> str | None:
        if group in self.s["disabled"]:
            return "DISABLED"
        if self.s["only"] and group not in self.s["only"]:
            return "SKIPPED"
        return None

    def set_pass(self, name: str, status: str, summary: str,
                 unobserved: int | None = 0, detail: str = "-", **extra) -> None:
        self.s["passes"][name] = {"status": status, "summary": summary,
                                  "unobserved": unobserved, "detail": detail, **extra}

    def answer(self, port: str) -> dict | None:
        return self.s["answers"].get(port)

    # driver
    def advance(self) -> int:
        if self.s.get("blocked"):
            return EXIT_BLOCKED
        while self.s["cursor"] < len(STEPS):
            step = STEPS[self.s["cursor"]]
            try:
                getattr(self, f"_step_{step}")()
            except Await as a:
                self.s["awaiting"] = {"port": a.port, "request": a.request}
                self.save()
                atomic_write(self.dir / f"request-{a.port}.json", a.request)
                return EXIT_AWAIT
            except Blocked as b:
                self.s["blocked"] = {"step": step, "code": b.code, "reason": b.reason}
                self.save()
                return EXIT_BLOCKED
            self.s["awaiting"] = None
            self.s["cursor"] += 1
            self.save()
        return EXIT_DONE

    def await_port(self, port: str, schema_key: str, request: dict) -> dict:
        ans = self.answer(port)
        if ans is not None:
            return ans
        request = {**request, "answer_schema": SCHEMAS[schema_key],
                   "submit": f"python3 {HERE / 'rika.py'} submit {self.s['run_id']} "
                             f"{port} <answer.json>"}
        raise Await(port, request)

    # --- git helpers ---
    def changed_since(self, rev: str) -> list[tuple[str, str]]:
        out = git(self.repo, "diff", "-M", "--name-status", rev)
        rows = []
        for line in out.splitlines():
            parts = line.split("\t")
            rows.append((parts[0][0], parts[-1]))
        for p in git(self.repo, "ls-files", "--others", "--exclude-standard").splitlines():
            rows.append(("A", p))
        return rows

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

    def scope_range(self) -> str:
        start = self.s["start_head"]
        has_parent = sh(["git", "-C", str(self.repo), "rev-parse", "--verify", "-q",
                         f"{start}~1"]).returncode == 0
        base = f"{start}~1" if has_parent else EMPTY_TREE
        return f"{base}..{self.s['c0']}"

    def scope_files(self) -> list[str]:
        files = set(git(self.repo, "diff", "--name-only", self.scope_range()).split())
        files |= {p for _, p in self.changed_since(self.s["c0"])}
        center = self.target.relative_to(self.repo).as_posix() if self.target != self.repo else ""
        return sorted(f for f in files if not center or f == center or f.startswith(center + "/"))

    # --- steps ---
    def _step_leak_audit(self) -> None:
        if self.s["only"]:
            self.set_pass("leak-check", "SKIPPED", "narrow run: no full-tracked audit")
            return
        p = sh(leak_cmd() + ["--tracked"], cwd=self.repo)
        if p.returncode != 0:
            raise Blocked("LEAK_TRACKED", f"leak_scan --tracked exit {p.returncode}: a committed "
                          f"leak goes to the owner; history is not rewritten here\n"
                          f"{tail(p.stdout + p.stderr)}")
        self.set_pass("leak-check", "CLEAN", "全数監査 clean(既知種のみ)")

    def _step_concurrency(self) -> None:
        if "concurrency" not in self.s["answers"]:
            p = sh(probe_cmd() + [str(self.repo)])
            if p.returncode == 0:
                self.s["answers"]["concurrency"] = {"proceed": True, "owner_words": "-",
                                                    "probe": "quiet"}
                return
            if p.returncode != 1:
                raise Blocked("PROBE_UNMEASURED", f"parallel_probe exit {p.returncode}: "
                              f"exclusivity could not be measured\n{tail(p.stdout + p.stderr)}")
            self.await_port("concurrency", "concurrency", {
                "why": "another writer is visible; ask the owner whether to run anyway",
                "probe": tail(p.stdout, 30)})
        if not self.s["answers"]["concurrency"]["proceed"]:
            raise Blocked("OWNER_STOP", "owner chose not to run beside another writer")

    def _step_hook_preflight(self) -> None:
        """Run the commit hooks before any work, against the set C0 will stage.

        The hooks gate both commits this run makes. A hook that is already red
        on the tree as it stands would otherwise let every pass run and then
        refuse the close commit. The staged set is simulated in a throwaway
        index, so the real index is not touched. A hook that only reads the
        staged diff sees the dirty tree here; one that reads the run's own
        later edits can still refuse at close.
        """
        if "hooks" in self.s["passes"]:
            return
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
        self.set_pass("hooks", "CLEAN", "pre-commit hook green on the C0 set", unobserved=None)

    def _step_blind_init(self) -> None:
        st = self.group_state("blind-sweep")
        if self.s["skip_blind_sweep"]:
            st = "DISABLED"
        if st:
            why = (f"owner skip: {self.s['skip_blind_sweep']}" if self.s["skip_blind_sweep"]
                   else "特定パス走行で名指しなし" if st == "SKIPPED" else "owner 指示")
            self.set_pass("blind-sweep", st, why, unobserved=None)
            self.s["gate"] = st.lower()
            return
        if self.s.get("blind"):
            return
        root = blind_root()
        root.mkdir(parents=True, exist_ok=True)
        p = sh([sys.executable, str(PRIMS / "blind_sweep.py"), "init", str(root),
                self.s["run_id"], str(self.target)])
        if p.returncode != 0:
            raise Blocked("BLIND_INIT", tail(p.stderr or p.stdout))
        init = json.loads(p.stdout)
        self.s["blind"] = {"root": str(root), "run_id": self.s["run_id"],
                           "manifest_hash": init["manifest_hash"], "files": init["files"]}

    def _step_blind_wait(self) -> None:
        if self.s.get("gate"):
            return
        b = self.s["blind"]
        ans = self.await_port("blind_sweep", "blind_sweep", {
            "why": "drive the blind-sweep cycle to finalize; edit nothing under the target",
            "reference": str(REFERENCE / "blind-sweep.md"),
            "cli": f"python3 {PRIMS / 'blind_sweep.py'} <cmd> {b['root']} {b['run_id']} ...",
            "lane_prompt": f"python3 {PRIMS / 'lane_prompt.py'} {b['root']} {b['run_id']} <lane>",
            "target": str(self.target), "files": b["files"]})
        if ans["outcome"] == "blocked":
            raise Blocked("BLIND_SWEEP", ans["reason"])
        if ans["outcome"] == "bootstrap":
            self.set_pass("blind-sweep", "RAN", f"blocked(bootstrap):{ans['reason']}・次走行で verdict",
                          unobserved=None, coverage=ans["coverage"])
            self.s["gate"] = "bootstrap"
            return
        doc = json.loads((Path(b["root"]) / b["run_id"] / "run.json").read_text(encoding="utf-8"))
        final = doc.get("final")
        if not isinstance(final, dict) or final.get("manifest_hash") != b["manifest_hash"]:
            raise Blocked("BLIND_NO_VERDICT", "outcome verdict submitted but the run holds no "
                          "finalize verdict bound to the init snapshot")
        self._assert_target_unmoved()
        verdict = "clean" if final.get("clean") else f"open {final.get('open')}"
        self.set_pass("blind-sweep", "RAN", f"{ans['coverage']} ── verdict {verdict}",
                      unobserved=None)
        self.s["gate"] = "verdict"

    def _assert_target_unmoved(self) -> None:
        sys.path.insert(0, str(PRIMS))
        from evidence_state import snapshot  # noqa: E402
        try:
            now = snapshot(self.target)["manifest_hash"]
        except Exception as exc:  # SnapshotUnstable and friends
            raise Blocked("TARGET_MOVING", str(exc))
        if now != self.s["blind"]["manifest_hash"]:
            raise Blocked("ORDER", "target changed between blind-sweep init and C0; the "
                          "verdict no longer describes the tree. Rerun from the top.")

    def _step_c0(self) -> None:
        if self.s.get("c0"):
            return
        if self.s.get("gate") not in ("verdict", "bootstrap", "skipped", "disabled"):
            raise Blocked("ORDER", "C0 reached without a blind-sweep verdict, bootstrap or skip")
        if self.s["gate"] == "verdict":
            self._assert_target_unmoved()
        sha = self.commit("C0", f"rika-chan: checkpoint C0 ({self.s['run_id']})")
        self.s["c0"] = sha or git(self.repo, "rev-parse", "HEAD").strip()
        self.s["c0_seed"] = sha is None

    def _verify_command(self) -> str | None:
        if self.s.get("verify_cmd"):
            return self.s["verify_cmd"]
        r = self.repo
        # package.json's own test script first: a `tests/` directory says
        # nothing about the language, and pytest over a TypeScript tree
        # collects nothing (exit 5) and records a red baseline.
        pkg = r / "package.json"
        if pkg.is_file():
            try:
                if json.loads(pkg.read_text()).get("scripts", {}).get("test"):
                    return "npm test --silent"
            except ValueError:
                pass
        if any((r / f).is_file() for f in ("pytest.ini", "conftest.py")) or (
                (r / "tests").is_dir() and any((r / "tests").rglob("*.py"))):
            return "python3 -m pytest -q -rfE -p no:cacheprovider"
        mk = r / "Makefile"
        if mk.is_file() and re.search(r"^test:", mk.read_text(errors="replace"), re.M):
            return "make test"
        return None

    def _run_verify(self, label: str) -> dict:
        cmd = self._verify_command()
        p = sh(cmd, cwd=self.repo, shell=True)
        out = p.stdout + p.stderr
        (self.dir / f"verify-{label}.log").write_text(out, encoding="utf-8")
        failed = sorted(set(re.findall(r"^(?:FAILED|ERROR) (\S+)", out, re.M)))
        return {"cmd": cmd, "exit": p.returncode, "failed": failed,
                "parsed": cmd.startswith("python3 -m pytest")}

    def _step_baseline(self) -> None:
        if self.group_state("cleanup") or "baseline" in self.s:
            return
        self.s["baseline"] = self._run_verify("baseline") if self._verify_command() else None

    def _cleanup_step(self, port: str) -> None:
        code, label, ref = CLEANUP[port]
        st = self.group_state("cleanup")
        if st:
            self.set_pass(port, st, "owner 指示" if st == "DISABLED" else "名指しなし")
            return
        if port in self.s["passes"]:
            return
        cands, skipped, screening = self._candidates(port)
        full = self.dir / f"candidates-{port}.json"
        request = {"pass": code, "reference": str(REFERENCE / ref),
                   "center": str(self.target), "radius": str(self.repo),
                   "c0": self.s["c0"], "scope_range": self.scope_range(),
                   "candidates_total": len(cands), "candidates_file": str(full),
                   "candidates": cand.brief(cands),
                   "why": "run this pass per its reference, starting from the candidates; "
                          "give every candidate id a disposition; edit the tree directly; "
                          "ambiguous items are surfaced, not acted on"}
        if skipped:
            request["unscanned_files"] = skipped
        if screening:
            # Counts only: a screened subject is not the filler's to read.
            request["screening"] = {k: v for k, v in screening.items() if k != "screened"}
        ans = self.await_port(port, "deadcode" if port == "deadcode" else "cleanup", request)
        disp = [v["disposition"] for v in ans["candidates"].values()]
        n = {d: disp.count(d) for d in DISPOSITIONS}
        unobs = n["unobserved"] + ans["extra_unobserved"] + skipped
        detail = (f"候補 unobserved {n['unobserved']} / 候補外 {ans['extra_unobserved']}"
                  f"({ans['unobserved_detail']})" + (f" / 未走査 {skipped} files" if skipped else ""))
        tally = (f"候補 {len(cands)}: acted {n['acted']} / dismissed {n['dismissed']} / "
                 f"surfaced {n['surfaced']} / unobserved {n['unobserved']}"
                 + (f"; 選別で外した {screening['raw'] - screening['review']}"
                    f"(protected {screening['protected']} / shadow {screening['shadow']})"
                    if screening else ""))
        self.set_pass(port, ans["status"], f"{ans['summary']} ── {tally}", unobs, detail)
        self.s["removed_identifiers"] += ans["removed_identifiers"]

    def _candidates(self, port: str) -> tuple[list[dict], int, dict | None]:
        """Generated once per port and kept, so a resubmit is checked against
        the same ids the request showed. The screened subjects go to the
        run directory only."""
        kept = self.s.setdefault("candidates", {}).get(port)
        if kept is not None:
            return kept["items"], kept["skipped"], kept.get("screening")
        try:
            items, skipped, screening = self._generate(port)
        except cand.GitError as exc:
            # An empty list from a failed git call would read as "nothing to
            # look at"; the run stops instead.
            raise Blocked("CANDIDATES", f"{port}: {exc}") from exc
        self.s["candidates"][port] = {"items": items, "skipped": skipped, "screening": screening}
        atomic_write(self.dir / f"candidates-{port}.json",
                     {"items": items, "skipped": skipped, "screening": screening})
        self.save()
        return items, skipped, screening

    def _generate(self, port: str) -> tuple[list[dict], int, dict | None]:
        skipped, screening = 0, None
        if port in ("ripple", "ripple_rerun"):
            # The rerun follows 3c's uncommitted edits: drift_scan's default
            # scope is staged plus working, which is everything since C0.
            arg = [self.scope_range()] if port == "ripple" else []
            d = sh(["sh", str(REFERENCE / "drift_scan.sh"), *arg], cwd=self.repo)
            items = cand.ripple(d.stdout)
        elif port == "supersession":
            items = cand.supersession(self.repo, self.scope_range().split("..")[0])
        else:
            items, skipped, screening = cand.deadcode(self.repo, self.target)
        return items, skipped, screening

    def _step_ripple(self) -> None:
        self._cleanup_step("ripple")

    def _step_supersession(self) -> None:
        self._cleanup_step("supersession")

    def _step_deadcode(self) -> None:
        self._cleanup_step("deadcode")

    def _step_ripple_rerun(self) -> None:
        dead = self.answer("deadcode")
        if not dead or not dead["reintroduced_inconsistency"]:
            return
        self._cleanup_step("ripple_rerun")

    def _step_skill_shape(self) -> None:
        st = self.group_state("skill-shape")
        if st:
            self.set_pass("skill-shape", st, "owner 指示" if st == "DISABLED" else "名指しなし")
            return
        if "skill-shape" in self.s["passes"]:
            return
        docs = [f for f in self.scope_files() if (self.repo / f).is_file() and (
            Path(f).name == "SKILL.md" or ("/reference/" in f"/{f}" and f.endswith(".md")))]
        if not docs:
            self.set_pass("skill-shape", "SKIPPED", "scope に SKILL.md / reference/*.md の変更なし")
            return
        skills = set()
        for f in docs:
            d = (self.repo / f).parent
            while d != self.repo and not (d / "SKILL.md").is_file():
                d = d.parent
            if (d / "SKILL.md").is_file():
                skills.add(d)
        gate = {str(d): tail(sh([sys.executable, str(REFERENCE / "shape_gate.py"), "skill",
                                 str(d)]).stdout, 40) for d in sorted(skills)}
        det = sh(["sh", str(REFERENCE / "detect.sh"), *docs], cwd=self.repo)
        ans = self.await_port("skill_shape", "pass", {
            "pass": "skill-shape", "reference": str(REFERENCE / "skill-shape.md"),
            "docs": docs, "shape_gate": gate, "detect": tail(det.stdout, 80),
            "why": "fix structural violations; judge detector hits (use vs mention)"})
        self.set_pass("skill-shape", ans["status"], ans["summary"], ans["unobserved"],
                      ans["unobserved_detail"])
        self.s["removed_identifiers"] += ans["removed_identifiers"]

    def _step_verify(self) -> None:
        rows = self.changed_since(self.s["c0"])
        # Any change outside prose can break behaviour, not only a delete or a
        # rename: a cleanup pass that fixes a bug edits code in place.
        structural = [p for k, p in rows if k in ("D", "R") or not p.endswith(".md")]
        ids = sorted(set(self.s["removed_identifiers"]))
        if not structural and not ids:
            self.set_pass("検証", "SKIPPED", "コード変更・削除・移動・改名なし")
            return
        changed = [p for _, p in rows]
        if self._verify_command():
            post = self._run_verify("post")
            base = self.s.get("baseline")
            label = f"`{post['cmd']}` exit {post['exit']}"
            if post["exit"] == 0:
                self.set_pass("検証", "CLEAN", f"{label} ── green")
                return
            if base is None or base["exit"] == 0:
                raise Blocked("VERIFY_RED", f"{label}; baseline was green. Changed since C0 "
                              f"{self.s['c0'][:8]}: {changed}. Revert the cause, then rerun.")
            if post["parsed"] and base["parsed"]:
                new = sorted(set(post["failed"]) - set(base["failed"]))
                if new:
                    raise Blocked("VERIFY_RED", f"{label}; new failures {new}")
                self.set_pass("検証", "CLEAN", f"{label} ── baseline も赤・新規失敗 0")
                return
            self.set_pass("検証", "UNKNOWN", f"{label} ── baseline も赤で失敗を比較できない",
                          unobserved=1, detail="baseline red, failures not comparable")
            return
        if not ids:
            self.set_pass("検証", "UNKNOWN", "テスト・build なし、削除した識別子の申告もなし",
                          unobserved=1, detail="no verify command, no identifiers")
            return
        hits = {}
        for ident in ids:
            p = sh(["git", "-C", str(self.repo), "grep", "-n", "-w", "-F", "-e", ident, "--",
                    ".", ":(exclude,glob)**/decisions/**", ":(exclude,glob)**/archive/**"])
            if p.stdout.strip():
                hits[ident] = p.stdout.splitlines()[:5]
        if hits:
            raise Blocked("VERIFY_RESIDUE", f"removed identifiers still referenced: {hits}")
        self.set_pass("検証", "CLEAN", f"残参照ゼロ(git grep -w): {ids}")

    def _step_disposition(self) -> None:
        if "発見の行き先" in self.s["passes"]:
            return
        ans = self.await_port("disposition", "disposition", {
            "why": "place what this run learned in exactly one place, or none",
            "order": "(a) fix a mechanism (b) a pass reference, forward voice "
                     "(c) a decision unit; otherwise none",
            "passes": {k: v["summary"] for k, v in self.s["passes"].items()}})
        dest, ref = ans["destination"], ans.get("ref")
        if dest in ("mechanism", "reference") and not (self.repo / ref).exists() \
                and not Path(ref).exists():
            raise Blocked("DISPOSITION", f"{dest} ref {ref!r} does not exist")
        if dest == "decision" and not list(self.repo.glob(f"**/decisions/units/{ref}.md")):
            raise Blocked("DISPOSITION", f"decision unit {ref!r} not found")
        self.set_pass("発見の行き先", "RAN" if dest != "none" else "CLEAN",
                      f"{dest} {ref}" if dest != "none" else "なし")

    def _step_close(self) -> None:
        if "締め commit" in self.s["passes"]:
            return
        sha = self.commit("close", f"rika-chan: maintenance run {self.s['run_id']}")
        self.set_pass("締め commit", "RAN" if sha else "CLEAN", sha or "変更なし")


# --- report ------------------------------------------------------------------

def render(s: dict) -> str:
    p = s["passes"]

    def line(name: str, label: str) -> str:
        r = p.get(name)
        if not r:
            return f"- {label}: (未到達)"
        obs = "" if r["unobserved"] is None else f" ── 未観測 {r['unobserved']}({r['detail']})"
        return f"- {label}: {r['status']} ── {r['summary']}{obs}"

    unknown = sum(1 for r in p.values() if r["status"] == "UNKNOWN")
    scope = "総合" if not s["only"] else ",".join(s["only"])
    head = (f"BLOCKED rika-chan({scope}) ── {s['blocked']['step']}: {s['blocked']['code']}: "
            f"{s['blocked']['reason']}" if s.get("blocked")
            else f"DONE rika-chan({scope}) ── UNKNOWN {unknown}件")
    c0 = s.get("c0")
    ck = (f"- checkpoint: clean・種=直近commit {c0[:8]}" if c0 and s.get("c0_seed")
          else f"- checkpoint: C0 {c0[:8]}" if c0 else "- checkpoint: (未到達)")
    rows = [head, f"- run: {s['run_id']} ── {s['target']}", line("hooks", "hook preflight"),
            line("blind-sweep", "blind-sweep"), ck, line("leak-check", "leak-check")]
    for port, (_, label, _) in CLEANUP.items():
        if port != "ripple_rerun" or port in p:
            rows.append(line(port, label))
    for name in ("skill-shape", "検証", "発見の行き先", "締め commit"):
        rows.append(line(name, name))
    return "\n".join(rows)


# --- CLI ---------------------------------------------------------------------

def _groups(raw: str | None) -> list[str]:
    if not raw:
        return []
    out = [g.strip() for g in raw.split(",") if g.strip()]
    bad = [g for g in out if g not in GROUPS]
    if bad:
        raise SystemExit(f"unknown group(s) {bad}; known: {', '.join(GROUPS)}")
    return out


def cmd_start(argv: list[str]) -> int:
    import argparse
    ap = argparse.ArgumentParser(prog="rika.py start")
    ap.add_argument("path")
    ap.add_argument("--only")
    ap.add_argument("--disable")
    ap.add_argument("--skip-blind-sweep", metavar="REASON")
    ap.add_argument("--verify-cmd")
    ap.add_argument("--trailer", action="append", default=[])
    a = ap.parse_args(argv)
    try:
        target, repo = resolve_target(a.path)
    except Blocked as b:
        print(f"BLOCKED rika-chan ── {b.code}: {b.reason}")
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
    head = sh(["git", "-C", str(repo), "rev-parse", "HEAD"])
    if head.returncode != 0:
        print("BLOCKED rika-chan ── RESOLVE: repository has no commit yet")
        return EXIT_BLOCKED
    state = {"schema": 1, "run_id": run_id, "repo": str(repo), "target": str(target),
             "start_head": head.stdout.strip(), "only": _groups(a.only),
             "disabled": _groups(a.disable), "skip_blind_sweep": a.skip_blind_sweep,
             "verify_cmd": a.verify_cmd, "trailers": a.trailer, "cursor": 0,
             "answers": {}, "passes": {}, "removed_identifiers": [], "awaiting": None,
             "blocked": None, "pending": None, "gate": None, "blind": None, "c0": None}
    atomic_write(state_root() / run_id / "state.json", state)
    print(json.dumps({"run_id": run_id, "repo": str(repo), "target": str(target),
                      "next": f"python3 {HERE / 'rika.py'} next {run_id}"},
                     ensure_ascii=False))
    return EXIT_DONE


def cmd_next(run_id: str) -> int:
    run = Run(run_id)
    code = run.advance()
    if code == EXIT_AWAIT:
        print(json.dumps({"run_id": run_id, "await": run.s["awaiting"]["port"],
                          "request": run.s["awaiting"]["request"]},
                         ensure_ascii=False, indent=1))
    else:
        print(render(run.s))
    return code


def cmd_submit(run_id: str, port: str, file: str) -> int:
    run = Run(run_id)
    waiting = (run.s.get("awaiting") or {}).get("port")
    if waiting != port:
        print(f"run {run_id} is not awaiting {port!r} (awaiting: {waiting})", file=sys.stderr)
        return EXIT_ERROR
    ans = json.loads(Path(file).read_text(encoding="utf-8"))
    ids = [c["id"] for c in run.s.get("candidates", {}).get(port, {}).get("items", [])]
    try:
        validate(port, ans, ids)
    except ValueError as exc:
        print(f"answer refused: {exc}", file=sys.stderr)
        return EXIT_ERROR
    run.s["answers"][port] = ans
    run.save()
    print(json.dumps({"recorded": port, "next": f"python3 {HERE / 'rika.py'} next {run_id}"}))
    return EXIT_DONE


def main(argv: list[str]) -> int:
    if not argv:
        print((__doc__ or "").split("usage:")[1].strip(), file=sys.stderr)
        return EXIT_ERROR
    cmd, rest = argv[0], argv[1:]
    try:
        if cmd == "start":
            return cmd_start(rest)
        if cmd == "next" and len(rest) == 1:
            return cmd_next(rest[0])
        if cmd == "submit" and len(rest) == 3:
            return cmd_submit(*rest)
        if cmd == "report" and len(rest) == 1:
            print(render(Run(rest[0]).s))
            return EXIT_DONE
    except FileNotFoundError as exc:
        print(str(exc), file=sys.stderr)
        return EXIT_ERROR
    print((__doc__ or "").split("usage:")[1].strip(), file=sys.stderr)
    return EXIT_ERROR


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
