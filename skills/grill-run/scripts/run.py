#!/usr/bin/env python3
"""Work an admitted unit on its lane until READY_TO_LAND or an owner/error stop.

Runtime checkpoints and locks live in the per-worktree git directory. Queue
writes and reviewer completion always go through the existing queue tools.
Use --commands JSON to replace subprocess boundaries (primarily for fakes).
No command lands, pushes, rebases, or edits a decision unit.
"""
from __future__ import annotations

import argparse
from collections import Counter
from contextlib import contextmanager
import fcntl
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import time

from inspect_unit import Inspection, SEATS, inspect_unit
from round_adapter import extend_prompt

DEADLINES = {"round": 3600, "acceptance": 600, "seat": 1800, "chatgpt-app": 1200}
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]


class RunError(RuntimeError):
    pass


class StepError(RunError):
    pass


def atomic_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + ".tmp")
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
    temp.replace(path)


def invoke(argv, *, cwd, timeout, payload=None, env=None, shell=False, phase_path=None):
    """Own the subprocess group so a deadline also stops acceptance descendants."""
    with subprocess.Popen(argv, cwd=cwd, stdin=subprocess.PIPE if payload is not None else subprocess.DEVNULL,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                          env=env, shell=shell, start_new_session=True) as process:
        end = time.monotonic() + timeout
        phase = None
        try:
            while True:
                if phase_path and Path(phase_path).exists():
                    checkpoint = json.loads(Path(phase_path).read_text())
                    if checkpoint["phase"] != phase:
                        phase = checkpoint["phase"]
                        end = time.monotonic() + max(0, checkpoint["deadline"] - time.time())
                remaining = end - time.monotonic()
                if remaining <= 0:
                    raise subprocess.TimeoutExpired(argv, timeout)
                try:
                    stdout, stderr = process.communicate(payload, timeout=min(remaining, 0.1) if phase_path else remaining)
                    break
                except subprocess.TimeoutExpired:
                    payload = None  # communicate retains the pending input
                    if not phase_path:
                        raise
        except subprocess.TimeoutExpired:
            # Give adapters a chance to close the nested sessions they own.
            if env and env.get("GRILL_OWNED_GROUP") == "1":
                try:
                    os.killpg(process.pid, signal.SIGTERM)
                except ProcessLookupError:
                    pass
                try:
                    process.communicate(timeout=1)
                except subprocess.TimeoutExpired:
                    pass
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            process.communicate()
            raise StepError(f"deadline exceeded ({timeout}s)")
        # A successful parent must not leave background work behind either.
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        return subprocess.CompletedProcess(argv, process.returncode, stdout, stderr)


def decode(proc):
    try:
        value = json.loads(proc.stdout)
        pointer = value.get("detail_path") or value.get("result", {}).get("detail_path")
        if pointer:
            value = json.loads(Path(pointer).read_text())
        if not isinstance(value, dict):
            raise ValueError("not an object")
        return value.get("result", value)
    except (ValueError, TypeError, AttributeError, OSError) as error:
        raise StepError(f"invalid subprocess result: {error}; {proc.stderr[-1000:]}") from error


@contextmanager
def unit_lock(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+") as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            yield False
            return
        try:
            yield True
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)


class Runner:
    def __init__(self, repo, unit, *, lane=None, main="main", commands=None, deadlines=None, executor=invoke):
        if not re.fullmatch(r"[a-z][a-z0-9-]+", unit):
            raise RunError("invalid unit id")
        self.repo = Path(repo).resolve()
        self.unit = unit
        self.lane = lane or "unit-" + unit
        self.branch = "lane/" + self.lane
        self.main_ref = main
        self.executor = executor
        self.deadlines = dict(DEADLINES if deadlines is None else deadlines)
        self.commands = commands or {}
        self.queue = self.repo / "docs/TODO.jsonl"
        directory = Path(self.git("rev-parse", "--absolute-git-dir").stdout.strip())
        self.directory = directory / "grill-run" / unit
        self.path = self.directory / "state.json"
        self.lock_path = self.directory / "unit.lock"
        self.state = json.loads(self.path.read_text()) if self.path.exists() else {
            "unit": unit, "branch": self.branch, "base": self.head(), "rows": {},
            "first_pass": 0, "sweep": None, "final_head": None, "seats_stopped": False,
            "seat_records": [], "links": [], "steps": {}}
        if self.state["unit"] != unit or self.state["branch"] != self.branch:
            raise RunError("runtime belongs to a different unit or branch")

    def save(self):
        atomic_json(self.path, self.state)

    def git(self, *args, check=True):
        result = self.executor(["git", *map(str, args)], cwd=self.repo, timeout=60)
        if check and result.returncode:
            raise RunError(result.stderr.strip() or result.stdout.strip())
        return result

    def head(self):
        return self.git("rev-parse", "HEAD").stdout.strip()

    def rows(self):
        return [json.loads(line) for line in self.queue.read_text().splitlines() if line.strip()]

    def selected(self):
        return [r for r in self.rows() if r.get("decision") == self.unit]

    def tool(self, name):
        if name in self.commands:
            return list(self.commands[name])
        scripts = ROOT / "scripts"
        defaults = {
            "round": [sys.executable, str(HERE / "round_adapter.py")],
            "check": [sys.executable, str(scripts / "check_todo.py")],
            "update": [sys.executable, str(scripts / "new_todo.py")],
            "complete": [sys.executable, str(HERE / "complete_adapter.py")],
            "seats": [sys.executable, str(HERE / "seats_adapter.py")],
            "integrate": ["bash", str(ROOT / "harness/farm/integrate.sh")],
            "deliver": [sys.executable, str(ROOT / "skills/herdr-ops/scripts/deliver.py")],
        }
        if name in ("naked-agent", "chatgpt-app", "derive"):
            return [sys.executable, str(HERE / "external.py"), name, "--tools-root", str(ROOT)]
        return defaults[name]

    def call(self, name, args=(), *, kind="seat", payload=None, env=None):
        options = {}
        if name == "round":
            options["phase_path"] = env["GRILL_PHASE_PATH"]
        env = dict(os.environ if env is None else env)
        if name in ("round", "complete", "seats", "naked-agent", "chatgpt-app", "derive"):
            env["GRILL_OWNED_GROUP"] = "1"
        return self.executor(self.tool(name) + list(map(str, args)), cwd=self.repo,
            timeout=(self.deadlines[kind] if name not in ("check", "update", "integrate") else DEADLINES["acceptance"]),
            payload=json.dumps(payload, ensure_ascii=False) if payload is not None else None,
            env=env, **options)

    def retry_step(self, key, function):
        """One durable retry for a timed out/failed step; successful steps reset."""
        errors = self.state["steps"].setdefault(key, [])
        while len(errors) < 2:
            try:
                result = function()
                self.state["steps"].pop(key, None)
                self.save()
                return result
            except (StepError, OSError) as error:
                errors.append(str(error))
                self.save()
        raise StepError("; ".join(errors))

    def require_success(self, result):
        if result.returncode:
            raise StepError(f"exit {result.returncode}: {result.stderr[-2000:]} {result.stdout[-2000:]}")
        return result

    def refresh_queue_guards(self):
        """Only controller queue writes advance unfinished rounds' baselines.

        Each agent invocation is guarded before any controller write is allowed,
        so edit-and-revert commits cannot be hidden by a status change.
        """
        for progress in self.state["rows"].values():
            if "start_head" in progress:
                progress["start_head"] = self.head()
                progress["queue_before"] = self.queue.read_bytes().hex()
        self.save()

    def commit_queue(self, message):
        self.git("add", "--", "docs/TODO.jsonl")
        if self.git("diff", "--cached", "--quiet", "--", "docs/TODO.jsonl", check=False).returncode:
            self.git("commit", "--only", "-m", message, "--", "docs/TODO.jsonl")
        self.refresh_queue_guards()

    def update(self, row, changes):
        self.require_success(self.call("update", ["update", "--queue", self.queue, "--id", row], payload=changes))
        self.commit_queue(f"Update grill-run row {row}")

    def add(self, body, *, origin, status="open", reason=None, owned_paths=None, p=1, acceptance=None):
        paths = owned_paths if owned_paths is not None else sorted({p for r in self.selected() for p in r.get("owned_paths", [])})
        # Grandfathered rows can lack ownership until the adoption inventory.
        if not paths:
            raise RunError("a new row requires owned_paths; inventory the admitted row first")
        row = dict(body=body, p=p, decision=self.unit, owned_paths=paths, origin=origin, status=status)
        if reason:
            row["reason"] = reason
        if acceptance:
            row["acceptance"] = acceptance
        proc = self.require_success(self.call("update", ["add", "--queue", self.queue], payload=row))
        row_id = proc.stdout.strip()
        if row_id not in {r["id"] for r in self.rows()}:
            raise RunError("queue writer did not return its new row id")
        self.commit_queue(f"Add grill-run finding from {origin}")
        return row_id

    def wait(self, row, reason):
        self.update(row, {"status": "waiting_owner", "reason": reason})

    def guard_queue(self, start_head, before):
        """Catch edit+revert commits too, as well as uncommitted queue writes."""
        touched = self.git("log", "--format=%H", f"{start_head}..HEAD", "--", "docs/TODO.jsonl").stdout.strip()
        return bool(touched or self.queue.read_bytes() != before or
                    self.git("diff", "--cached", "--name-only", "--", "docs/TODO.jsonl").stdout.strip())

    def round_progress(self, row):
        return self.state["rows"].setdefault(row, {"spent": 0, "history": [], "retry": 0, "recovery": None})

    def work_row(self, row_id):
        progress = self.round_progress(row_id)
        directory = self.directory / "rows" / row_id
        directory.mkdir(parents=True, exist_ok=True)
        history_path = directory / "controller-findings.json"
        atomic_json(history_path, progress["history"])
        # This prompt artifact also makes adapter input reviewable without a live agent.
        (directory / "loop-prompt.txt").write_text(extend_prompt("Work TODO row " + row_id, progress["history"]))
        phase_path = directory / "phase.json"
        phase_path.unlink(missing_ok=True)
        env = dict(os.environ, GRILL_ROUND_SECONDS=str(self.deadlines["round"]),
                   GRILL_PHASE_PATH=str(phase_path), GRILL_HISTORY=str(history_path),
                   GRILL_ROUND_TOOL=str(ROOT / "skills/herdr-ops/scripts/round.py"))
        args = ["--lane", self.lane, "--worktree", self.repo, "--branch", self.branch,
                "--base", self.state["base"], "--unit", self.unit, "--row", row_id,
                "--round-dir", directory, "--timeout-ms", int(self.deadlines["round"] * 1000)]
        if progress["recovery"]:
            args.append("--" + progress["recovery"])
        start = progress.setdefault("start_head", self.head())
        before = bytes.fromhex(progress.setdefault("queue_before", self.queue.read_bytes().hex()))
        self.save()
        try:
            proc = self.call("round", args, kind="round", env=env)
            result = decode(proc)
        except (StepError, OSError) as error:
            result = {"stop_state": "died", "error": {"message": str(error)}}
            proc = subprocess.CompletedProcess([], 2)
        if self.guard_queue(start, before):
            progress["spent"] += 1
            progress["history"].append({"round": progress["spent"], "findings": ["worker/reviewer touched docs/TODO.jsonl; round refused"]})
            self.state["guard_failure"] = "worker/reviewer commit or working edit touched docs/TODO.jsonl; round refused"
            self.save()
            return
        error = result.get("error", {})
        outcome = result.get("stop_state") or error.get("stop_state")
        if not outcome and proc.returncode == 12:
            outcome = "needs_decision"
        if outcome == "needs_decision":
            progress.update(recovery="resume", question=result)
            self.save()
            self.wait(row_id, error.get("message", "needs_decision: answer the round's question"))
            return
        if proc.returncode not in (0, 10, 11) or outcome in ("died", "exhausted", "terminal"):
            if progress["retry"] == 0 and outcome not in ("exhausted", "terminal"):
                progress.update(retry=1, recovery="retry")
            else:
                self.wait(row_id, "round failure after retry or terminal refusal: " + str(error or result))
            self.save()
            return
        findings = result.get("findings")
        verdict = result.get("verdict")
        expected = {0: "ok", 10: "changes-needed", 11: "blocking"}[proc.returncode]
        if not isinstance(findings, list) or verdict != expected:
            self.wait(row_id, "round returned an invalid reviewer verdict/findings")
            return
        progress["spent"] += 1
        progress.update(retry=0, recovery=None)
        progress.pop("start_head", None)
        progress.pop("queue_before", None)
        if any(isinstance(f, dict) and f.get("same_theme_as") for f in findings) or result.get("repeats", 0):
            progress["history"].append({"round": progress["spent"], "findings": findings})
            self.save()
            self.wait(row_id, "repeat: an earlier finding returned after its fix")
            return
        prerequisites = result.get("prerequisites", [])
        if prerequisites:
            dependencies = list(next(r for r in self.rows() if r["id"] == row_id).get("depends_on", []))
            for index, prerequisite in enumerate(prerequisites):
                try:
                    verdict_row = self.retry_step("prerequisite:" + row_id + ":" + str(progress["spent"]) + ":" + str(index),
                                                  lambda: self.derive(prerequisite, "round-prerequisite"))
                except StepError as error:
                    self.wait(row_id, "prerequisite derivability deadline after retry: " + str(error))
                    self.save()
                    return
                if not verdict_row["derived"]:
                    self.wait(row_id, verdict_row["question"])
                    self.save()
                    return
                dependencies.append(self.add(verdict_row["body"], origin=row_id, p=1,
                    owned_paths=verdict_row["owned_paths"], acceptance=verdict_row.get("acceptance")))
            self.update(row_id, {"depends_on": dependencies})
            findings = findings + ["New prerequisites must finish before this row: " + ", ".join(dependencies)]
            progress["history"].append({"round": progress["spent"], "findings": findings})
            self.save()
            return
        if verdict == "ok":
            row = next(r for r in self.rows() if r["id"] == row_id)
            check = self.complete(row)
            if check is None:  # second acceptance timeout => waiting_owner, no round spent
                progress["spent"] -= 1
                self.save()
                return
            if check:
                self.save()
                return
            findings = [self.state.pop("acceptance_finding")]
        progress["history"].append({"round": progress["spent"], "findings": findings})
        self.save()

    def complete(self, row):
        """The queue script both checks acceptance and applies reviewer ok."""
        env = dict(os.environ, GRILL_DONE_TOOL=str(ROOT / "scripts/run_todo_done.py"))
        def perform():
            result = self.call("complete", [self.queue, "--reviewer-ok", row["id"]], kind="acceptance", env=env)
            # The existing script distinguishes unevaluated (2) and a failed check (1).
            if result.returncode == 2 and ("unevaluated" in result.stderr or "no answer in" in result.stderr):
                raise StepError(result.stderr)
            return result
        try:
            result = self.retry_step("acceptance:" + row["id"], perform)
        except StepError as error:
            self.wait(row["id"], "acceptance deadline/failure after retry: " + str(error))
            return None
        if result.returncode == 0:
            current = next(r for r in self.rows() if r["id"] == row["id"])
            if current["status"] != "done":
                raise RunError("queue completion returned success without setting done")
            self.commit_queue(f"Complete reviewed grill-run row {row['id']}")
            return True
        if result.returncode != 1:
            raise RunError("queue completion refused: " + result.stderr)
        self.state["acceptance_finding"] = "acceptance failed after reviewer ok: " + result.stdout + result.stderr
        return False

    def description(self, head):
        return self.git("diff", "--stat", self.state["base"], head).stdout + "\n" + self.git(
            "diff", self.state["base"], head, "--", ".", ":(exclude)docs/TODO.jsonl").stdout

    def seat_findings(self, seat, head, destination):
        if seat in SEATS[:4]:
            scope = sorted({p for r in self.selected() for p in r.get("owned_paths", [])})
            if not scope:
                raise StepError("seat scope is absent; adoption inventory required")
            spec = dict(seat=seat, locus=seat, mode="mutation-gap", phase="pre-fix", scope=scope,
                        budget_s=int(self.deadlines["seat"]))
            plan = destination / "run.json"
            atomic_json(plan, {"kind": "normal", "seats": [spec]})
            context = destination / "context.json"
            atomic_json(context, self.seat_context(head))
            env = dict(os.environ, GRILL_SEATS_TOOL=str(ROOT / "skills/seats/scripts/dispatch.py"),
                       GRILL_SEAT_CONTEXT=str(context))
            result = self.call("seats", ["--repo", self.repo, "--rev", head, "--run", plan,
                              "--runtime", "claude", "--dest", destination / "dispatch"], kind="seat", env=env)
            self.require_success(result)
            ledger = destination / "dispatch/ledger.jsonl"
            records = [json.loads(line) for line in ledger.read_text().splitlines() if line.strip()]
            if len(records) != 1 or records[0].get("seat") != seat:
                raise StepError("seat dispatch did not produce exactly its requested seat")
            record = records[0]
            if record.get("status") == "none":
                return []
            if not str(record.get("status", "")).startswith("admitted:"):
                raise StepError("seat hole/unverified: " + json.dumps(record))
            return [dict(claim=record["claim"], evidence=json.dumps(record, ensure_ascii=False),
                         affected_scope=scope, proposed_action="Fix the replayed defect the unit derives.",
                         same_theme_as=record.get("same_theme_as"))]
        kind = "chatgpt-app" if seat == "chatgpt-app" else "seat"
        request = dict(self.seat_context(head), deadline=self.deadlines[kind])
        result = decode(self.require_success(self.call(seat, kind=kind, payload=request)))
        findings = result.get("findings")
        if not isinstance(findings, list):
            raise StepError("outside seat did not return findings")
        for finding in findings:
            if not isinstance(finding, dict) or any(k not in finding for k in ("claim", "evidence", "affected_scope", "proposed_action")):
                raise StepError("outside finding is not normalised")
            if not all(isinstance(finding[k], str) and finding[k].strip() for k in ("claim", "evidence", "proposed_action")):
                raise StepError("outside finding has empty text")
            if not isinstance(finding["affected_scope"], list):
                raise StepError("outside finding scope must be paths")
        return findings

    def seat_context(self, head):
        return dict(unit=self.unit, unit_text=self.unit_text(), head=head,
                    rows=[{k: r[k] for k in ("id", "body", "owned_paths", "acceptance") if k in r}
                          for r in self.selected()], change_description=self.description(head))

    def unit_text(self):
        return (self.repo / "docs/decisions/units" / (self.unit + ".md")).read_text()

    def derive(self, finding, seat):
        request = dict(finding=finding, seat=seat, unit_text=self.unit_text(), rows=self.selected(),
                       repo=str(self.repo), deadline=self.deadlines["seat"])
        result = decode(self.require_success(self.call("derive", payload=request)))
        if type(result.get("derived")) is not bool:
            raise StepError("derivability reviewer returned no boolean verdict")
        if result["derived"] and (not result.get("body") or not result.get("owned_paths")):
            raise StepError("derived finding has no task or ownership")
        if not result["derived"] and not result.get("question"):
            raise StepError("underived finding has no owner question")
        return result

    def admit_finding(self, finding, verdict, seat):
        theme = finding.get("same_theme_as") or verdict.get("same_theme_as")
        match = next((r for r in self.selected() if r["id"] == theme), None)
        if theme and match is None:
            raise StepError("same_theme_as names no row of this unit")
        if match and match["status"] != "done":
            self.state["links"].append(dict(seat=seat, row=match["id"], finding=finding))
            self.save()
            return False
        returning = match is not None
        waiting = returning or not verdict["derived"]
        reason = "repeat: returning defect after " + theme if returning else verdict.get("question")
        self.add(verdict.get("body") or finding["claim"], origin="seat:" + seat,
                 status="waiting_owner" if waiting else "open", reason=reason if waiting else None,
                 owned_paths=verdict.get("owned_paths") or None, acceptance=verdict.get("acceptance"))
        if returning:
            self.state["seats_stopped"] = True
        self.save()
        return True

    def next_seat(self):
        first = self.state["first_pass"] < len(SEATS)
        if first:
            sequence = "first"
            index = self.state["first_pass"]
        else:
            if self.state["sweep"] is None:
                self.state["sweep"] = {"index": 0, "added": False, "number": 1 + sum(
                    r["seat"] == "subject" and r["sequence"] != "first" for r in self.state["seat_records"])}
            index = self.state["sweep"]["index"]
            sequence = "sweep-" + str(self.state["sweep"]["number"])
        seat = SEATS[index]
        destination = self.directory / sequence / seat
        key = sequence + ":" + seat
        # Pin head once; retries must use that same head.
        pending = self.state.setdefault("pending_seat", dict(seat=seat, head=self.head(), sequence=sequence))
        head = pending["head"]
        self.save()
        try:
            if "findings" not in pending:
                pending["findings"] = self.retry_step(key, lambda: self.seat_findings(seat, head, destination))
                pending["applied"] = 0
                self.save()
            added = pending.get("added", False)
            for i in range(pending["applied"], len(pending["findings"])):
                finding = pending["findings"][i]
                verdict = self.retry_step(key + ":derive:" + str(i), lambda: self.derive(finding, seat))
                added = self.admit_finding(finding, verdict, seat) or added
                pending.update(applied=i + 1, added=added)
                self.save()
                if self.state["seats_stopped"]:
                    break
        except (StepError, OSError, ValueError) as error:
            self.add("Resolve seat " + seat, origin="seat:" + seat, status="waiting_owner",
                     reason="seat hole/deadline after retry: " + str(error))
            added = True
        self.state["seat_records"].append(dict(seat=seat, head=head, sequence=sequence, added=added))
        self.state.pop("pending_seat", None)
        if first:
            self.state["first_pass"] += 1
        else:
            sweep = self.state["sweep"]
            sweep["index"] += 1
            sweep["added"] |= added
            if added or sweep["index"] == len(SEATS):
                if not sweep["added"]:
                    self.state["final_head"] = self.head()
                self.state["sweep"] = None
        self.save()

    def readiness(self, *, mutate):
        """Recheck acceptance and merge against the current main, never a cached main."""
        head = self.head()
        for row in self.selected():
            if not row.get("acceptance"):
                continue
            def check():
                return self.executor(row["acceptance"], cwd=self.repo, timeout=self.deadlines["acceptance"], shell=True)
            try:
                result = self.retry_step("final-acceptance:" + row["id"], check)
            except StepError as error:
                if mutate:
                    self.add("Resolve acceptance deadline for " + row["id"], origin=row["id"],
                             status="waiting_owner", reason=str(error), owned_paths=row.get("owned_paths"))
                return False, "acceptance timed out after retry"
            if result.returncode:
                if mutate:
                    self.add("Restore acceptance for " + row["id"], origin=row["id"],
                             owned_paths=row.get("owned_paths"), acceptance=row["acceptance"])
                return False, "acceptance failed on the final head"
        if self.head() != head or self.git("status", "--porcelain").stdout.strip():
            return False, "head/worktree changed during acceptance"
        main = self.git("rev-parse", self.main_ref).stdout.strip()
        integrated = self.call("integrate", [self.lane, "--repo", self.repo, "--check-only"])
        merged = self.git("merge-tree", "--write-tree", main, self.branch, check=False)
        if integrated.returncode or merged.returncode:
            return False, "current-main integration/merge-tree check failed"
        if self.git("rev-parse", self.main_ref).stdout.strip() != main or self.head() != head:
            return False, "main or branch moved during readiness checks"
        if self.git("status", "--porcelain").stdout.strip():
            return False, "worktree changed during readiness checks"
        return True, ""

    def inspect(self, *, busy=False, proof=False):
        return inspect_unit(self.rows(), self.unit, busy=busy, first_pass=self.state["first_pass"],
            final_head=self.state["final_head"], head=self.head(), sweep_active=self.state["sweep"] is not None,
            seats_stopped=self.state["seats_stopped"], acceptance_ok=proof, merge_ok=proof)

    def answer(self, row_id, words, *, ledger=None, target=None, key=None):
        row = next((r for r in self.selected() if r["id"] == row_id), None)
        if not row or row["status"] != "waiting_owner":
            raise RunError("answer requires a waiting_owner row")
        progress = self.state["rows"].get(row_id, {})
        if progress.get("recovery") == "resume":
            if not all((ledger, target, key)):
                raise RunError("round answer requires --answer-ledger, --answer-target and --resolve-key")
            result = self.call("deliver", ["--created-file", ledger, "--target", target,
                               "--resolve-key", key, "--text", words], kind="round")
            # A durable answer is authoritative even if pane delivery is unconfirmed.
            if result.returncode:
                recorded = [json.loads(p.read_text()) for p in Path(ledger).parent.rglob("answer-*.json")]
                if not any(a.get("answer") == words and key in (a.get("question_key"), str(a.get("question_key", "")).split(":", 1)[-1]) for a in recorded):
                    raise RunError("owner answer was not durably recorded: " + result.stderr)
        else:
            progress.update(retry=0, recovery=None)
        self.update(row_id, {"status": "open", "reason": row.get("reason", "") + "\nOwner: " + words})
        self.state["seats_stopped"] = False
        self.save()

    def run(self, *, inspect_only=False, answer=None, answer_options=None):
        if inspect_only and answer:
            return Inspection("BLOCKED", reason="inspect_unit cannot apply owner answers")
        with unit_lock(self.lock_path) as acquired:
            if not acquired:
                return Inspection("BUSY")
            if self.path.exists():
                self.state = json.loads(self.path.read_text())
            if self.git("branch", "--show-current").stdout.strip() != self.branch:
                return Inspection("BLOCKED", reason="worktree must be on " + self.branch)
            if self.git("status", "--porcelain").stdout.strip():
                return Inspection("BLOCKED", reason="worktree/index must be clean at entry")
            validation = self.call("check", [self.queue])
            if validation.returncode:
                return Inspection("BLOCKED", reason="queue validation failed: " + validation.stdout + validation.stderr)
            if not self.path.exists() and len([r for r in self.selected() if "origin" not in r]) != 1:
                return Inspection("BLOCKED", reason="admission requires exactly one initial row")
            if answer:
                self.answer(*answer, **(answer_options or {}))
            self.save()
            while True:
                if self.state.get("guard_failure"):
                    return Inspection("BLOCKED", reason=self.state["guard_failure"])
                view = self.inspect()
                if view.state == "RUNNABLE" and not inspect_only:
                    self.work_row(view.row)
                elif view.state == "NEEDS_SEATS" and not inspect_only:
                    self.next_seat()
                elif (self.selected() and all(r["status"] == "done" for r in self.selected())
                      and self.state["final_head"] == self.head()):
                    before = self.head()
                    ready, reason = self.readiness(mutate=not inspect_only)
                    if self.head() != before and not inspect_only:
                        continue
                    return self.inspect(proof=True) if ready else Inspection("BLOCKED", reason=reason)
                else:
                    return view

    def report(self, view):
        out = view.as_dict()
        out["added_rows_by_origin"] = dict(Counter(r["origin"] for r in self.selected() if "origin" in r))
        if view.state == "READY_TO_LAND":
            out["message"] = "全行のレビューと受け入れ確認、6席の最終確認が完了し、現在の main への統合確認も通りました。所有者がこのブランチを取り込めます。"
        return out


def main(argv=None, *, inspect_only=False):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("unit")
    parser.add_argument("--repo", type=Path, default=Path.cwd())
    parser.add_argument("--lane")
    parser.add_argument("--main", default="main")
    parser.add_argument("--commands", type=Path, help="JSON object mapping tool names to argv arrays")
    parser.add_argument("--answer", nargs=2, metavar=("ROW", "WORDS"))
    parser.add_argument("--answer-ledger")
    parser.add_argument("--answer-target")
    parser.add_argument("--resolve-key")
    args = parser.parse_args(argv)
    try:
        runner = Runner(args.repo, args.unit, lane=args.lane, main=args.main,
                        commands=json.loads(args.commands.read_text()) if args.commands else None)
        result = runner.run(inspect_only=inspect_only, answer=args.answer, answer_options={
            "ledger": args.answer_ledger, "target": args.answer_target, "key": args.resolve_key})
        print(json.dumps(runner.report(result), ensure_ascii=False))
        return result.exit_code
    except (RunError, OSError, ValueError, KeyError) as error:
        print(json.dumps(Inspection("BLOCKED", reason=str(error)).as_dict()))
        return 22


if __name__ == "__main__":
    raise SystemExit(main())
