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
from dataclasses import dataclass
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import tempfile

from external import LABELS
from inspect_unit import Inspection, SEATS, inspect_unit, lanes_at
from round_adapter import extend_prompt
from process_scope import RunError, StepError, invoke
from complete_adapter import ACCEPTANCE_OPEN_EXIT, ACCEPTANCE_UNEVALUATED_EXIT
from spec_contract import Contract, ScopeError, spec_reference, task_contract

DEADLINES = {"round": 3600, "acceptance": 600, "seat": 1800, "chatgpt-app": 1200}
STALE_READY = 3  # integrate.sh --check-only: ready against an older main; landing revalidates it
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

import check_todo  # noqa: E402  the queue's own admission rule, imported, not copied


@dataclass(frozen=True)
class RoundOutcome:
    verdict: str
    findings: list
    prerequisites: list
    repeated: bool
    question: str
    roots: tuple = ()


# round.py's machinery errors on the outside check (d-ah-20261010-161500 R6):
# the loop stops at once and spends no round.
OUTSIDE_ERRORS = ("outside_incomplete", "outside_unreadable")


class OutsideError(RunError):
    """The round's outside check did not complete or could not be read."""


@dataclass(frozen=True)
class Acceptance:
    passed: bool
    detail: str = ""


@dataclass(frozen=True)
class Derivation:
    derived: bool
    question: str
    row: dict
    linked_row: str | None = None
    returning: bool = False


class CompletionError(RunError):
    """The completion machinery itself failed; not an acceptance outcome.

    A RunError, so retry_step lets it through after one attempt.
    """


def atomic_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + ".tmp")
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
    temp.replace(path)


def decode(proc):
    try:
        value = json.loads(proc.stdout)
        pointer = value.get("detail_path") or value.get("result", {}).get("detail_path")
        if pointer:
            value = json.loads(Path(pointer).read_text())
        if not isinstance(value, dict):
            raise ValueError("not an object")
        value = value.get("result", value)
        if not isinstance(value, dict):
            raise ValueError("result is not an object")
        return value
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
    def __init__(self, repo, unit, *, lane=None, main="main", no_seats=None, commands=None, deadlines=None, executor=invoke):
        if not re.fullmatch(r"[a-z][a-z0-9-]+", unit):
            raise RunError("invalid unit id")
        self.repo = Path(repo).resolve()
        self.unit = unit
        self.lane = lane or "unit-" + unit
        self.branch = "lane/" + self.lane
        self.main_ref = main
        self.requested_no_seats = no_seats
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
        if "queue_hash" not in self.state:
            if self.path.exists():
                raise RunError("legacy checkpoint has no committed queue hash; preserve it for inspection")
            self.state["queue_hash"] = hashlib.sha256(
                self.git("show", "HEAD:docs/TODO.jsonl", binary=True).stdout).hexdigest()
        if self.state["unit"] != unit or self.state["branch"] != self.branch:
            raise RunError("runtime belongs to a different unit or branch")
        self.select_seat_mode()
        self.contract = None
        self.contract_prepared = False
        self.completion_failure = None
        self.stale_ready = None

    def select_seat_mode(self):
        """Omission inherits the checkpoint; old checkpoints always mean seats."""
        recorded = self.state.get("no_seats", False)
        if type(recorded) is not bool:
            raise RunError("checkpoint no_seats must be a boolean")
        if self.path.exists():
            if self.requested_no_seats is not None and self.requested_no_seats != recorded:
                raise RunError("seat mode differs from checkpoint; resume with the recorded choice")
        else:
            recorded = bool(self.requested_no_seats)
        self.state["no_seats"] = recorded

    def prepare_contract(self):
        reference = spec_reference(self.unit_text())
        if "spec_ref" in self.state and reference != self.state["spec_ref"]:
            raise RunError("admitted spec_ref changed; preserve the stopped unit and spec")
        if reference is not None:
            # Existing scope is an admission precondition. Allowed deletions or
            # renames must not turn it into a new precondition on the resumed tree.
            existing = set(self.git("ls-tree", "-r", "-t", "--name-only", "-z",
                                    self.state["base"]).stdout.split("\0"))
            self.contract = Contract.read(self.repo, reference, existing_paths=existing)
        else:
            self.contract = None
        self.state["spec_ref"] = reference
        if self.contract:
            snapshot = self.directory / "admitted-spec.json"
            snapshot.parent.mkdir(parents=True, exist_ok=True)
            if snapshot.exists():
                if snapshot.read_bytes() != self.contract.data:
                    raise RunError("admitted spec snapshot differs; refusing to replace it")
            else:
                snapshot.write_bytes(self.contract.data)
        self.contract_prepared = True

    def check_contract_completion(self):
        if not self.contract_prepared:
            self.prepare_contract()
        if not self.contract:
            return
        if spec_reference(self.unit_text()) != self.contract.reference:
            raise RunError("admitted spec_ref changed; completion refused")
        self.contract.unchanged(self.repo)
        # Queue changes belong to the controller's existing safety protocol;
        # workers touching it are refused by round_touched_queue separately.
        paths = self.git("diff", "--name-only", "--no-renames", "-z", self.state["base"]).stdout.split("\0")
        untracked = self.git("ls-files", "--others", "--exclude-standard", "-z").stdout.split("\0")
        paths += [p for p in untracked if not self.is_receipt_path(p)]
        paths = [p for p in paths if p and p != "docs/TODO.jsonl"]
        existing = set(self.git("ls-tree", "-r", "--name-only", "-z", self.state["base"]).stdout.split("\0"))
        self.contract.check_paths(paths, existing)

    def save(self):
        atomic_json(self.path, self.state)

    def git(self, *args, check=True, binary=False):
        options = {"text": False} if binary else {}
        result = self.executor(["git", *map(str, args)], cwd=self.repo, timeout=60, **options)
        if check and result.returncode:
            raise RunError(result.stderr.strip() or result.stdout.strip())
        return result

    def head(self):
        return self.git("rev-parse", "HEAD").stdout.strip()

    def is_receipt_path(self, path):
        return path.startswith("_dev/farm/receipts/" + self.lane + "/")

    def dirty(self):
        """The `git status` entries other than the lane's own receipt directory,
        which the farm writes untracked and integrate.py's clean check passes over;
        every other untracked or modified path counts. --untracked-files=all lists
        a new directory as its files, so a stray file beside the receipts shows."""
        records = iter(self.git("status", "--porcelain", "-z", "--untracked-files=all").stdout.split("\0"))
        dirty = []
        for record in records:
            if not record:
                continue
            paths = [record[3:]] + ([next(records, "")] if set(record[:2]) & set("RC") else [])
            if not all(self.is_receipt_path(p) for p in paths):
                dirty.append(record)
        return dirty

    def landing_repo(self):
        """The main worktree of the lane's repository, the one whose main the lane
        lands on: integrate.sh reads its contracts/lanes.jsonl and takes its HEAD
        as main. The lane worktree's registry predates the row open_lane commits
        on main, so it never holds the lane."""
        first = self.git("worktree", "list", "--porcelain").stdout.split("\n", 1)[0]
        if not first.startswith("worktree "):
            raise RunError("git worktree list names no main worktree")
        return Path(first[len("worktree "):])

    def rows(self):
        return [json.loads(line) for line in self.queue.read_text().splitlines() if line.strip()]

    def selected(self):
        return [r for r in self.rows() if r.get("decision") == self.unit]

    def initial_rows(self):
        """The unit's admitted rows, those without origin, oldest id first."""
        return sorted((r for r in self.selected() if "origin" not in r), key=lambda r: r["id"])

    def admission_problem(self):
        """Why the unit's initial rows cannot be admitted, else None: one or
        more rows, each after the first listing the one before it."""
        initial = self.initial_rows()
        if not initial:
            return "admission requires one or more initial rows"
        rows = {r["id"]: r for r in initial}
        return next((problem for r in initial
                     if (problem := check_todo.admission_problem(rows, r["id"]))), None)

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
            "cleanup": [sys.executable, str(ROOT / "skills/herdr-ops/scripts/cleanup.py")],
        }
        if name in ("naked-agent", "chatgpt-app", "derive"):
            return [sys.executable, str(HERE / "external.py"), name, "--tools-root", str(ROOT)]
        return defaults[name]

    def call(self, name, args=(), *, kind="seat", payload=None, env=None):
        options = {}
        env = dict(os.environ if env is None else env)
        if name == "round":
            options.update(phase_path=env["GRILL_PHASE_PATH"],
                           ledger=Path(args[args.index("--round-dir") + 1]) / "owned/ledger.json",
                           cleanup=self.tool("cleanup"))
        if name in ("round", "complete", "seats", "naked-agent", "chatgpt-app", "derive"):
            env["GRILL_OWNED_GROUP"] = "1"
        env["GRILL_STEP_SECONDS"] = str(self.deadlines[kind])
        return self.executor(self.tool(name) + list(map(str, args)), cwd=self.repo,
            timeout=(self.deadlines[kind] if name not in ("check", "update", "integrate") else DEADLINES["acceptance"]),
            payload=json.dumps(payload, ensure_ascii=False) if payload is not None else None,
            env=env, **options)

    def retry_step(self, policy, attempt):
        """Policy is a durable step key with one retry; attempt returns an accepted value.

        Only the callable knows how to execute or judge its step. The retry
        boundary has no output stages and never inspects its return value.
        """
        errors = self.state["steps"].setdefault(policy, [])
        while len(errors) < 2:
            try:
                result = attempt()
                self.state["steps"].pop(policy, None)
                self.save()
                return result
            except (StepError, OSError, ValueError, TypeError, KeyError) as error:
                errors.append(str(error))
                self.save()
        raise StepError("; ".join(errors))

    def require_success(self, result):
        if result.returncode:
            raise StepError(f"exit {result.returncode}: {result.stderr[-2000:]} {result.stdout[-2000:]}")
        return result

    def check_queue_write(self):
        """The sole pre-write check, against the controller's last committed hash."""
        if hashlib.sha256(self.queue.read_bytes()).hexdigest() != self.state["queue_hash"]:
            raise RunError("queue differs from run.py's last committed write; refusing queue write")

    def commit_queue(self, message):
        self.git("add", "--", "docs/TODO.jsonl")
        if self.git("diff", "--cached", "--quiet", "--", "docs/TODO.jsonl", check=False).returncode:
            self.git("commit", "--only", "-m", message, "--", "docs/TODO.jsonl")
            committed = hashlib.sha256(self.git("show", "HEAD:docs/TODO.jsonl", binary=True).stdout).hexdigest()
            self.state["queue_hash"] = committed
            self.save()

    def update(self, row, changes):
        self.check_queue_write()
        self.require_success(self.call("update", ["update", "--queue", self.queue, "--id", row], payload=changes))
        self.commit_queue(f"Update grill-run row {row}")

    def add(self, body, *, origin, status="open", reason=None, owned_paths=None, p=1, acceptance=None):
        return self.add_row(self.row_payload(body, origin=origin, status=status, reason=reason,
            owned_paths=owned_paths, p=p, acceptance=acceptance))

    def row_payload(self, body, *, origin, status="open", reason=None, owned_paths=None, p=1, acceptance=None):
        paths = owned_paths if owned_paths is not None else sorted({p for r in self.selected() for p in r.get("owned_paths", [])})
        # Grandfathered rows can lack ownership until the adoption inventory.
        if not paths:
            raise StepError("a new row requires owned_paths; inventory the admitted row first")
        row = dict(body=body, p=p, decision=self.unit, owned_paths=paths, origin=origin, status=status)
        # A derived row inherits its origin row's quotation (d-ah-20261007-111159);
        # a seat names no row, so its row inherits the unit's first quoting initial row's.
        rows = {r["id"]: r for r in self.selected()}
        source = rows.get(origin) or next((r for r in self.initial_rows() if "quote" in r), {})
        if "quote" in source:
            row["quote"] = source["quote"]
        if reason:
            row["reason"] = reason
        if acceptance is not None:
            row["acceptance"] = acceptance
        return row

    def validate_row(self, row):
        """Check the exact proposed payload with the queue's existing validator.

        Use a disposable queue, policy and read-only unit link. No real row id
        is allocated and no queue write happens during a derivation attempt.
        """
        rows = self.rows()
        taken = {r["id"] for r in rows}
        number = 0
        while (candidate := f"t-ah-29990101-{number:06d}") in taken:
            number += 1
        with tempfile.TemporaryDirectory(prefix="grill-validate-") as temporary:
            # The repository's shape, linked read-only, so a quotation resolves
            # from the same root it would in docs/TODO.jsonl.
            directory = Path(temporary)
            docs = directory / "docs"
            docs.mkdir()
            for entry in self.repo.iterdir():
                if entry.name not in ("docs", ".git"):
                    (directory / entry.name).symlink_to(entry, target_is_directory=entry.is_dir())
            for entry in self.queue.parent.iterdir():
                if entry.name not in ("TODO.jsonl", "TODO.policy.json"):
                    (docs / entry.name).symlink_to(entry, target_is_directory=entry.is_dir())
            queue = docs / "TODO.jsonl"
            queue.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n"
                for r in [*rows, dict(id=candidate, **row)]))
            (docs / "TODO.policy.json").write_bytes((self.queue.parent / "TODO.policy.json").read_bytes())
            self.require_success(self.call("check", [queue]))

    def add_row(self, row):
        """Apply an already prepared row; derivability never runs after retry."""
        self.check_queue_write()
        proc = self.require_success(self.call("update", ["add", "--queue", self.queue], payload=row))
        row_id = proc.stdout.strip()
        if row_id not in {r["id"] for r in self.rows()}:
            raise RunError("queue writer did not return its new row id")
        self.commit_queue(f"Add grill-run finding from {row['origin']}")
        return row_id

    def wait(self, row, reason):
        earlier = next(r for r in self.selected() if r["id"] == row).get("reason", "")
        self.update(row, {"status": "waiting_owner", "reason": reason + ("\nEarlier reason:\n" + earlier if earlier else "")})

    def round_touched_queue(self, start_head):
        """Read every commit diff, including edits restored by a later commit."""
        return bool(self.git("log", "-m", "--format=", "--name-only", f"{start_head}..HEAD",
                             "--", "docs/TODO.jsonl").stdout.strip())

    def round_progress(self, row):
        return self.state["rows"].setdefault(row, {"spent": 0, "history": [], "attempts": [], "cycle": 0})

    def work_row(self, row_id):
        # Direct callers receive the same pre-dispatch contract gate as run().
        if not self.contract_prepared:
            self.prepare_contract()
        progress = self.round_progress(row_id)

        def round_attempt():
            # Each launch gets a new directory, including retries and answers.
            # Stopped or exhausted round.py records are never rewritten/revived.
            directory = self.directory / "rows" / row_id / ("attempt-" + str(len(progress["attempts"]) + 1))
            directory.mkdir(parents=True, exist_ok=False)
            record = dict(directory=str(directory), start_head=self.head())
            progress["attempts"].append(record)
            self.save()
            history_path = directory / "controller-findings.json"
            atomic_json(history_path, progress["history"])
            reason = next(r for r in self.selected() if r["id"] == row_id).get("reason", "")
            assignment = task_contract(self.contract, row_id) if self.contract else "Work TODO row " + row_id
            (directory / "loop-prompt.txt").write_text(extend_prompt(assignment, progress["history"], reason))
            phase_path = directory / "phase.json"
            env = dict(os.environ, GRILL_ROUND_SECONDS=str(self.deadlines["round"]),
                       GRILL_PHASE_PATH=str(phase_path), GRILL_HISTORY=str(history_path), GRILL_REASON=reason,
                       GRILL_OWNED_LEDGER=str(directory / "owned/ledger.json"),
                       GRILL_ROUND_TOOL=str(ROOT / "skills/herdr-ops/scripts/round.py"))
            if self.contract:
                env.update(GRILL_SPEC_SNAPSHOT=str(self.directory / "admitted-spec.json"),
                           GRILL_SPEC_REF=json.dumps(self.contract.reference))
            # The loop round continues across attempt directories: a writer
            # works loop round 1 only (d-ah-20261013-124703).
            args = ["--lane", self.lane, "--worktree", self.repo, "--branch", self.branch,
                    "--base", self.state["base"], "--unit", self.unit, "--row", row_id,
                    "--round-dir", directory, "--timeout-ms", int(self.deadlines["round"] * 1000),
                    "--round-offset", progress["spent"]]
            try:
                proc = self.call("round", args, kind="round", env=env)
            finally:
                if self.round_touched_queue(record["start_head"]):
                    progress["spent"] += 1
                    progress["history"].append({"round": progress["spent"], "findings": [
                        "worker/reviewer touched docs/TODO.jsonl; round refused"]})
                    self.state["guard_failure"] = "worker/reviewer commit touched docs/TODO.jsonl; round refused"
                    self.save()
                    raise RunError(self.state["guard_failure"])
            result = decode(proc)
            record["result"] = result
            self.save()
            error = result.get("error", {})
            if not isinstance(error, dict):
                raise StepError("round error is not an object")
            outcome = result.get("stop_state") or error.get("stop_state")
            if error.get("code") in OUTSIDE_ERRORS:
                raise OutsideError("outside check machinery error, no round spent: " + str(error.get("message"))
                                   + " NEXT: " + str(error.get("next", "Inspect the outside-check error.")))
            needs_answer = outcome == "needs_decision" or proc.returncode == 12
            if not needs_answer and (proc.returncode not in (0, 10, 11, 13, 14) or outcome in ("died", "exhausted", "terminal")):
                raise StepError("round failure: " + str(result))
            # Exits 13 and 14 are completed rounds whose verdict stands beside a left_behind mark.
            expected = "needs_decision" if needs_answer else {0: "ok", 10: "changes-needed", 11: "blocking"}.get(
                proc.returncode, result.get("verdict"))
            # A round's open items (outside findings, failing acceptance tests,
            # unfixed reviewer findings) are what the next round is handed.
            findings = result.get("open_items", result.get("findings", [] if needs_answer else None))
            if (not isinstance(findings, list) or (not needs_answer and (result.get("verdict") != expected
                    or expected not in ("ok", "changes-needed", "blocking")))
                    or not isinstance(result.get("prerequisites", []), list)):
                raise StepError("round returned invalid reviewer verdict/findings")
            question = error.get("message", "needs_decision: answer the round's question")
            if not isinstance(question, str) or not question.strip():
                raise StepError("round returned an invalid owner question")
            repeats = result.get("repeats", 0)
            if type(repeats) is not int or repeats < 0:
                raise StepError("round returned an invalid repeat count")
            for finding in findings:
                text = finding.get("finding") if isinstance(finding, dict) else finding
                if not isinstance(text, str) or not text.strip():
                    raise StepError("round returned an invalid finding")
                if isinstance(finding, dict) and "same_theme_as" in finding and (
                        not isinstance(finding["same_theme_as"], str) or not finding["same_theme_as"].strip()
                        or finding.get("label") not in LABELS):
                    raise StepError("round returned an invalid finding theme or label")
            # d-ah-20261010-130955: only a left_behind finding is a recurrence;
            # an introduced or moved repeat goes to the next round.
            left_behind = any(isinstance(f, dict) and f.get("label") == "left_behind" for f in findings)
            if not needs_answer and (result.get("left_behind", left_behind) is not left_behind
                                     or (proc.returncode in (13, 14)) is not left_behind):
                raise StepError("round's left_behind exit, flag and labels disagree")
            items = result.get("left_behind_items", [dict(root=f["same_theme_as"]) for f in findings
                                if isinstance(f, dict) and f.get("label") == "left_behind"])
            if not isinstance(items, list) or not all(isinstance(i, dict) and isinstance(i.get("root"), str)
                                                      and i["root"].strip() for i in items) or (bool(items) is not left_behind):
                raise StepError("round's left_behind items name no root")
            prerequisites = [self.normalise_finding(f) for f in result.get("prerequisites", [])]
            return RoundOutcome(expected, findings, prerequisites, left_behind, question,
                                tuple(sorted({i["root"] for i in items})))

        key = "round:" + row_id + ":" + str(progress["cycle"])
        try:
            result = self.retry_step(key, round_attempt)
        except StepError as error:
            self.wait(row_id, "round failure after retry: " + str(error))
            return
        except OutsideError as error:
            # R6: a machinery error, never no findings; the row blocks, no round is spent.
            self.completion_failure = str(error)
            self.update(row_id, {"status": "blocked", "reason": self.completion_failure})
            return
        except RunError:
            if self.state.get("guard_failure"):
                return
            raise
        progress["cycle"] += 1
        findings = result.findings
        if result.verdict == "needs_decision":
            if findings:
                # A question's evidence, not a round's open items: it takes no round id.
                progress["history"].append({"round": progress["cycle"], "kind": "question", "findings": findings})
            self.wait(row_id, result.question)
            self.save()
            return
        progress["spent"] += 1
        loop_round = progress["spent"]
        if result.repeated:
            # R5 as amended: the first left_behind on an item goes to the
            # controller, which changes the approach by a new reviewer brief and
            # never starts a writer again; a second on that item goes to the owner.
            orchestrated = progress.setdefault("orchestrated", [])
            again = sorted(set(result.roots) & set(orchestrated))
            if again:
                progress["history"].append({"round": loop_round, "findings": findings})
                self.wait(row_id, "repeat: left_behind again after the controller's approach change on "
                          + ", ".join(again) + "; the owner decides it")
                self.save()
                return
            orchestrated.extend(result.roots)
            brief = ("Approach change after loop round " + str(loop_round) + ": the open items "
                     + ", ".join(result.roots) + " were left behind after a reviewer was handed them. Do not "
                     "repeat the earlier fix: find where the defect originates and fix it there at every "
                     "sibling site, or report it unfixed with the reason when it needs the owner or an "
                     "irreversible act. A further left_behind on these items goes to the owner.")
            progress.setdefault("approach_changes", []).append(
                dict(after_round=loop_round, kind="reviewer_brief", roots=list(result.roots), text=brief))
            progress["history"].append({"round": loop_round, "findings": findings, "approach_change": brief})
            self.save()
            return
        prerequisites = result.prerequisites
        if prerequisites:
            dependencies = list(next(r for r in self.rows() if r["id"] == row_id).get("depends_on", []))
            for index, prerequisite in enumerate(prerequisites):
                try:
                    verdict_row = self.retry_step("prerequisite:" + row_id + ":" + str(progress["spent"]) + ":" + str(index),
                                                  lambda: self.derive_attempt(prerequisite, "round-prerequisite", origin=row_id))
                except StepError as error:
                    self.wait(row_id, "prerequisite derivability deadline after retry: " + str(error))
                    self.save()
                    return
                if not verdict_row.derived:
                    self.wait(row_id, verdict_row.question)
                    self.save()
                    return
                dependencies.append(self.add_row(verdict_row.row))
            self.update(row_id, {"depends_on": dependencies})
            findings = findings + ["New prerequisites must finish before this row: " + ", ".join(dependencies)]
            progress["history"].append({"round": loop_round, "findings": findings})
            self.save()
            return
        if result.verdict == "ok":
            row = next(r for r in self.rows() if r["id"] == row_id)
            check = self.complete(row)
            # A second acceptance timeout waits for the owner; a completion
            # machinery error blocks the row. Neither spends a round.
            if check is None:
                progress["spent"] -= 1
                self.save()
                return
            if check:
                self.save()
                return
            findings = [self.state.pop("acceptance_finding")]
        progress["history"].append({"round": loop_round, "findings": findings})
        self.save()

    def complete(self, row):
        """The queue script both checks acceptance and applies reviewer ok."""
        try:
            self.check_contract_completion()
        except ScopeError as error:
            self.state["acceptance_finding"] = "spec scope verification failed after reviewer ok: " + str(error)
            return False
        env = dict(os.environ, GRILL_DONE_TOOL=str(ROOT / "scripts/run_todo_done.py"))
        def completion_attempt():
            self.check_queue_write()
            result = self.call("complete", [self.queue, "--reviewer-ok", row["id"]], kind="acceptance", env=env)
            # The adapter signals an acceptance outcome only by a dedicated
            # exit it emits from its own evaluate path; the output is never
            # searched, since a traceback can quote any text. Every other
            # exit, and a missing or unparseable result, is a completion
            # machinery error: one attempt, then BLOCKED (d-ah-20261010-113044).
            if result.returncode == ACCEPTANCE_UNEVALUATED_EXIT:
                raise StepError(result.stderr)
            if result.returncode == ACCEPTANCE_OPEN_EXIT:
                return Acceptance(False, "acceptance failed after reviewer ok: " + result.stdout + result.stderr)
            if result.returncode != 0:
                raise CompletionError(f"completion machinery error (exit {result.returncode}): "
                                      + result.stderr[-4000:] + result.stdout[-2000:])
            try:
                current = next((r for r in self.rows() if r["id"] == row["id"]), None)
            except (ValueError, KeyError, TypeError) as error:
                raise CompletionError("completion machinery error: queue unparseable after completion: "
                                      + str(error)) from error
            if current is None or current.get("status") != "done":
                raise CompletionError("completion machinery error: queue completion returned success "
                                      "without setting done: " + result.stderr[-4000:] + result.stdout[-2000:])
            return Acceptance(True)
        try:
            result = self.retry_step("acceptance:" + row["id"] + ":" + str(self.round_progress(row["id"])["cycle"]), completion_attempt)
        except CompletionError as error:
            self.completion_failure = str(error)
            self.update(row["id"], {"status": "blocked", "reason": self.completion_failure})
            return None
        except StepError as error:
            self.wait(row["id"], "acceptance deadline/failure after retry: " + str(error))
            return None
        if result.passed:
            self.commit_queue(f"Complete reviewed grill-run row {row['id']}")
            return True
        self.state["acceptance_finding"] = result.detail
        return False

    def description(self, head):
        return self.git("diff", "--stat", self.state["base"], head).stdout + "\n" + self.git(
            "diff", self.state["base"], head, "--", ".", ":(exclude)docs/TODO.jsonl").stdout

    def normalise_finding(self, finding):
        """The final finding check shared by writer requests and all six seats."""
        if not isinstance(finding, dict):
            raise StepError("finding is not an object")
        if not all(isinstance(finding.get(k), str) and finding[k].strip()
                   for k in ("claim", "evidence", "proposed_action")):
            raise StepError("finding has missing/empty text")
        scope = finding.get("affected_scope")
        if not isinstance(scope, list) or not all(isinstance(p, str) and p.strip() for p in scope):
            raise StepError("finding scope must be paths")
        theme = finding.get("same_theme_as")
        if theme is not None and (not isinstance(theme, str) or theme not in {r["id"] for r in self.selected()}):
            raise StepError("same_theme_as names no row of this unit")
        if (finding.get("label") not in LABELS) if theme is not None else finding.get("label") is not None:
            raise StepError("same_theme_as needs one label (left_behind, introduced or moved) and only with a mark")
        return dict(finding)

    def seat_attempt(self, seat, head, destination):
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
            env = dict(os.environ, GRILL_SEATS_TOOL=str(ROOT / "skills/grill-run/seats/scripts/dispatch.py"),
                       GRILL_SEAT_CONTEXT=str(context))
            result = self.call("seats", ["--repo", self.repo, "--rev", head, "--run", plan,
                              "--runtime", "claude", "--dest", destination / "dispatch"], kind="seat", env=env)
            self.require_success(result)
            ledger = destination / "dispatch/ledger.jsonl"
            records = [json.loads(line) for line in ledger.read_text().splitlines() if line.strip()]
            if len(records) != 1 or not isinstance(records[0], dict) or records[0].get("seat") != seat:
                raise StepError("seat dispatch did not produce exactly its requested seat")
            record = records[0]
            if record.get("status") == "none":
                return []
            if not str(record.get("status", "")).startswith("admitted:"):
                raise StepError("seat hole/unverified: " + json.dumps(record))
            return [self.normalise_finding(dict(claim=record["claim"], evidence=json.dumps(record, ensure_ascii=False),
                         affected_scope=scope, proposed_action="Fix the replayed defect the unit derives.",
                         same_theme_as=record.get("same_theme_as"), label=record.get("label")))]
        kind = "chatgpt-app" if seat == "chatgpt-app" else "seat"
        request = dict(self.seat_context(head), deadline=self.deadlines[kind])
        result = decode(self.require_success(self.call(seat, kind=kind, payload=request)))
        findings = result.get("findings")
        if not isinstance(findings, list):
            raise StepError("outside seat did not return findings")
        return [self.normalise_finding(finding) for finding in findings]

    def seat_context(self, head):
        return dict(unit=self.unit, unit_text=self.unit_text(), head=head,
                    rows=[{k: r[k] for k in ("id", "body", "owned_paths", "acceptance") if k in r}
                          for r in self.selected()], change_description=self.description(head))

    def unit_text(self):
        return (self.repo / "docs/decisions/units" / (self.unit + ".md")).read_text()

    def derive_attempt(self, finding, seat, *, origin=None):
        """Return the final row/link, including all queue and theme checks."""
        if not self.contract_prepared:
            self.prepare_contract()
        request = dict(finding=finding, seat=seat, rows=self.selected(),
                       repo=str(self.repo), deadline=self.deadlines["seat"])
        if self.contract:
            request["task_contract"] = task_contract(self.contract, origin or "proposed repair",
                                                     self.directory / "admitted-spec.json")
        else:
            request["unit_text"] = self.unit_text()
        result = decode(self.require_success(self.call("derive", payload=request)))
        if type(result.get("derived")) is not bool:
            raise StepError("derivability reviewer returned no boolean verdict")
        if result["derived"] and (not result.get("body") or not result.get("owned_paths")):
            raise StepError("derived finding has no task or ownership")
        theme = result.get("same_theme_as")
        if theme is not None and (not isinstance(theme, str) or theme not in {r["id"] for r in self.selected()}):
            raise StepError("same_theme_as names no row of this unit")
        label = result.get("label")
        if (label not in LABELS) if theme is not None else label is not None:
            raise StepError("same_theme_as needs one label (left_behind, introduced or moved) and only with a mark")
        if finding.get("same_theme_as") and theme and (finding["same_theme_as"], finding.get("label")) != (theme, label):
            raise StepError("seat and derivability reviewer name different themes or labels")
        if finding.get("same_theme_as"):
            theme, label = finding["same_theme_as"], finding.get("label")
        question = result.get("question", "")
        if not isinstance(question, str) or (not result["derived"] and not question.strip()):
            raise StepError("underived finding has no owner question")
        match = next((r for r in self.selected() if r["id"] == theme), None)
        # Only a left_behind defect of a done row returns to the owner; an
        # introduced or moved one becomes an open row for the next round.
        returning = origin is None and match is not None and match["status"] == "done" and label == "left_behind"
        waiting = returning or not result["derived"]
        reason = "repeat: left_behind defect returning after " + theme if returning else question
        paths = result.get("owned_paths")
        if not result["derived"] and paths == []:
            paths = None  # an owner question inherits the admitted scope
        body = result.get("body")
        if body is None or (not result["derived"] and body == ""):
            body = finding["claim"]
        payload = self.row_payload(body, origin=origin or "seat:" + seat,
            status="waiting_owner" if waiting else "open", reason=reason if waiting else None,
            owned_paths=paths, acceptance=result.get("acceptance"))
        self.validate_row(payload)
        return Derivation(result["derived"], reason, payload,
            match["id"] if origin is None and match and match["status"] != "done" else None, returning)

    def admit_finding(self, finding, verdict, seat):
        """Apply a derivation's accepted decision without rejudging its output."""
        if verdict.linked_row:
            self.state["links"].append(dict(seat=seat, row=verdict.linked_row, finding=finding))
            self.save()
            return False
        self.add_row(verdict.row)
        if verdict.returning:
            self.state["seats_stopped"] = True
        self.save()
        return True

    def next_seat(self):
        if self.state["no_seats"]:
            raise RunError("seats are disabled for this run")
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
                def seat_attempt():
                    number = pending.get("attempts", 0) + 1
                    pending["attempts"] = number
                    self.save()
                    return self.seat_attempt(seat, head, destination / ("attempt-" + str(number)))
                pending["findings"] = self.retry_step(key, seat_attempt)
                pending["applied"] = 0
                self.save()
            added = pending.get("added", False)
            for i in range(pending["applied"], len(pending["findings"])):
                finding = pending["findings"][i]
                verdict = self.retry_step(key + ":derive:" + str(i), lambda: self.derive_attempt(finding, seat))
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
        """Recheck acceptance and merge against the current main, never a cached main.

        integrate.sh --check-only exit 3 is stale-ready: the lane is ready against
        an older main and landing re-runs acceptance on the merge, so it counts as
        ready when every other check holds (d-ah-20261006-162028).
        """
        self.stale_ready = None
        try:
            self.check_contract_completion()
        except ScopeError as error:
            if mutate:
                initial = self.initial_rows()[0]
                self.add("Restore the admitted spec scope: " + str(error), origin=initial["id"])
            return False, str(error)
        head = self.head()
        for row in self.selected():
            if not row.get("acceptance"):
                continue
            def final_acceptance_attempt():
                result = self.executor(row["acceptance"], cwd=self.repo, timeout=self.deadlines["acceptance"], shell=True)
                if self.head() != head or self.dirty():
                    raise StepError("head/worktree changed during acceptance")
                return Acceptance(result.returncode == 0, result.stdout + result.stderr)
            try:
                result = self.retry_step("final-acceptance:" + row["id"] + ":" + head, final_acceptance_attempt)
            except StepError as error:
                if mutate:
                    self.add("Resolve acceptance deadline for " + row["id"], origin=row["id"],
                             status="waiting_owner", reason=str(error), owned_paths=row.get("owned_paths"))
                return False, "acceptance deadline/validation failed after retry"
            if not result.passed:
                if mutate:
                    self.add("Restore acceptance for " + row["id"], origin=row["id"],
                             owned_paths=row.get("owned_paths"), acceptance=row["acceptance"])
                return False, "acceptance failed on the final head"
        main = self.git("rev-parse", self.main_ref).stdout.strip()
        integrated = self.call("integrate", [self.lane, "--repo", self.landing_repo(), "--check-only"])
        merged = self.git("merge-tree", "--write-tree", main, self.branch, check=False)
        if integrated.returncode not in (0, STALE_READY) or merged.returncode:
            return False, "current-main integration/merge-tree check failed"
        if self.git("rev-parse", self.main_ref).stdout.strip() != main or self.head() != head:
            return False, "main or branch moved during readiness checks"
        if self.dirty():
            return False, "worktree changed during readiness checks"
        self.check_contract_completion()
        if integrated.returncode == STALE_READY:
            base = self.git("merge-base", main, head, check=False).stdout.strip()
            self.stale_ready = dict(base=base, main=main)
        return True, ""

    def inspect(self, *, busy=False, proof=False):
        return inspect_unit(self.rows(), self.unit, busy=busy, first_pass=self.state["first_pass"],
            final_head=self.state["final_head"], head=self.head(), sweep_active=self.state["sweep"] is not None,
            seats_stopped=self.state["seats_stopped"], no_seats=self.state["no_seats"],
            acceptance_ok=proof, merge_ok=proof, lanes=lanes_at(self.queue.parent))

    def answer(self, row_id, words):
        """Record the answer; subsequent work allocates a new immutable attempt."""
        row = next((r for r in self.selected() if r["id"] == row_id), None)
        if not row or row["status"] != "waiting_owner":
            raise RunError("answer requires a waiting_owner row")
        self.update(row_id, {"status": "open", "reason": row.get("reason", "") + "\nOwner: " + words})
        progress = self.round_progress(row_id)
        progress["cycle"] += 1  # a new retry budget, never recovery of an old record
        self.state["seats_stopped"] = False
        self.save()

    def run(self, *, inspect_only=False, answer=None):
        if inspect_only and answer:
            return Inspection("BLOCKED", reason="inspect_unit cannot apply owner answers")
        with unit_lock(self.lock_path) as acquired:
            if not acquired:
                return Inspection("BUSY")
            if self.path.exists():
                self.state = json.loads(self.path.read_text())
            self.select_seat_mode()
            if self.git("branch", "--show-current").stdout.strip() != self.branch:
                return Inspection("BLOCKED", reason="worktree must be on " + self.branch)
            if self.dirty():
                return Inspection("BLOCKED", reason="worktree/index must be clean at entry")
            validation = self.call("check", [self.queue])
            if validation.returncode:
                return Inspection("BLOCKED", reason="queue validation failed: " + validation.stdout + validation.stderr)
            if not self.path.exists() and (problem := self.admission_problem()):
                return Inspection("BLOCKED", reason=problem)
            try:
                self.prepare_contract()
            except (RunError, OSError) as error:
                return Inspection("BLOCKED", reason=str(error))
            if answer:
                self.answer(*answer)
            self.save()
            while True:
                if self.state.get("guard_failure"):
                    return Inspection("BLOCKED", reason=self.state["guard_failure"])
                view = self.inspect()
                if view.state == "RUNNABLE" and not inspect_only:
                    self.work_row(view.row)
                    if self.completion_failure:
                        view = self.inspect()
                        return Inspection("BLOCKED", reason=self.completion_failure,
                                          questions=view.questions, blocked=view.blocked)
                elif view.state == "NEEDS_SEATS" and not inspect_only:
                    self.next_seat()
                elif (self.selected() and all(r["status"] == "done" for r in self.selected())
                      and (self.state["no_seats"] or self.state["final_head"] == self.head())):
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
            if self.state["no_seats"]:
                done = "席なしモードで全行のレビューと受け入れ確認が完了し、"
            else:
                done = "全行のレビューと受け入れ確認、6席の最終確認が完了し、"
            stale = self.stale_ready
            if stale:
                out["stale_ready"] = stale
                out["message"] = (done + "統合確認は stale-ready でした。受け入れ結果は古い main "
                                  + (stale["base"][:12] or "?") + " に対して取得したもので、main は現在 "
                                  + stale["main"][:12] + " です。取り込み時に integrate.sh がマージ結果で"
                                  "受け入れ確認を再実行します。所有者がこのブランチを取り込めます。")
            else:
                out["message"] = done + "現在の main への統合確認も通りました。所有者がこのブランチを取り込めます。"
        return out


def main(argv=None, *, inspect_only=False):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("unit")
    parser.add_argument("--repo", type=Path, default=Path.cwd())
    parser.add_argument("--lane")
    parser.add_argument("--main", default="main")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--no-seats", dest="no_seats", action="store_true", default=None,
                      help="skip every seat pass; fixed in the unit checkpoint")
    mode.add_argument("--seats", dest="no_seats", action="store_false",
                      help="explicitly require the default six-seat mode")
    parser.add_argument("--commands", type=Path, help="JSON object mapping tool names to argv arrays")
    parser.add_argument("--answer", nargs=2, metavar=("ROW", "WORDS"))
    args = parser.parse_args(argv)
    try:
        runner = Runner(args.repo, args.unit, lane=args.lane, main=args.main, no_seats=args.no_seats,
                        commands=json.loads(args.commands.read_text()) if args.commands else None)
        result = runner.run(inspect_only=inspect_only, answer=args.answer)
        print(json.dumps(runner.report(result), ensure_ascii=False))
        return result.exit_code
    except (RunError, OSError, ValueError, KeyError) as error:
        print(json.dumps(Inspection("BLOCKED", reason=str(error)).as_dict()))
        return 22


if __name__ == "__main__":
    raise SystemExit(main())
