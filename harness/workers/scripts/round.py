#!/usr/bin/env python3
from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
import uuid

import _common as C
import _run_state as R
import _reports as P
import _worker_failure as F
import _worktree as W
import _spec as S
import lane_stage
import lane_tests
import providers
import wait_any as A

VERB = "round"
SCRIPTS = Path(__file__).resolve().parent
ROOT = Path(__file__).resolve().parents[3]
EXITS = {"ok": 0, "changes-needed": 10}
STOP_STATES = set(F.STOP_STATES)
WRITER_ROLES = ["writer", "reviewer"]
AFTER_WORKERS = ("review_summary", "outside_check", "acceptance_run", "cleanup")


class RoundParser(C.ArgumentParser):
    def error(self, message):
        C.emit_error(Path(self.prog.split()[0]).stem, "round_usage", message, exit_code=2)


class Refusal(Exception):
    def __init__(self, error, stop_state="terminal", exit_code=None):
        self.error = error
        self.event, self.stop_state, default_exit = F.refusal(error, stop_state)
        self.exit_code = exit_code if exit_code is not None else default_exit
        super().__init__(error["message"])


def refuse(code, message, stop_state="terminal"):
    raise Refusal({"code": code, "message": message}, stop_state)


def run_child(script, args):
    proc = subprocess.run([sys.executable, str(SCRIPTS / script), *map(str, args)],
                          capture_output=True, text=True)
    return proc.returncode, proc.stdout


def call(script, *args):
    since = time.time()
    returncode, stdout = run_child(script, args)
    try:
        out = json.loads(stdout)
        pointer = out.get("detail_path") or out.get("result", {}).get("detail_path")
        if pointer:
            out = R.read_json(pointer)
        if returncode or "error" in out:
            error = out.get("error") or {"code": "child_failed", "message": script}
            event = F.child_event(error, returncode, script)
            if event in (F.WORKER_GONE, F.TRANSIENT_FAILURE) and F.held(since, settle=True):
                error = {**error, "observed_failure": event, "since": since,
                         "observed_at": time.time(), **F.fields(F.INFRASTRUCTURE_HELD)}
                event = F.INFRASTRUCTURE_HELD
            raise Refusal(error, event)
        return out["result"]
    except (ValueError, KeyError, TypeError) as exc:
        refuse("child_output", f"{script}: invalid JSON envelope: {exc}",
               F.child_event({}, returncode, script))


def finding_form(finding):
    if isinstance(finding, str):
        tagged = re.fullmatch(r"- \[(?:blocking|minor)\] (.*)", finding, re.S)
        if tagged:
            return "finding: " + tagged[1]
    return finding


def located(finding):
    finding = finding_form(finding)
    match = (re.fullmatch(r"finding: (\S+):([1-9][0-9]*) \S.*", finding)
             if isinstance(finding, str) else None)
    return match.groups() if match else None


def location(finding):
    where = located(finding)
    if where is None:
        refuse("round_history", "a saved finding has an invalid location")
    return where


def loop_round(record):
    return record["loop_round"]


def roles(record):
    return record["roles"]


def items_of(record):
    return record["open_items"] if isinstance(record.get("open_items"), list) else record["findings"]


ITEM_KEYS = ("source", "test", "output", "amendment", "path", "object")
UNLOCATED = ("acceptance", "worktree", "verdict", "rejoin", "lane-test", "amendment", "publication-scan",
             "lane-branch")
BRANCH_REFUSED = "lane_branch_refused"


def prior_findings(previous):
    rows = []
    for record in previous:
        for index, old in enumerate(items_of(record), 1):
            item = {"finding": old} if isinstance(old, str) else old
            text = finding_form(item.get("finding"))
            if item.get("source") in UNLOCATED:
                if not isinstance(text, str) or not text.strip():
                    refuse("round_history", "a saved open item has no text")
            else:
                location(text)
            row = {"id": f"{loop_round(record)}:{index}", "finding": text}
            row.update({key: item[key] for key in ITEM_KEYS if key in item})
            rows.append(row)
    closed = {item["id"] for record in previous for item in record.get("closed_items", [])}
    return [row for row in rows if row["id"] not in closed]


def queue_rows(worktree):
    try:
        return S.V3.record_rows(Path(worktree))
    except S.V3.V3Error as error:
        refuse("round_row", str(error))


def main_status(worktree, identity, status):
    home = S.V3.records.main_checkout(Path(worktree))
    if not (home / S.V3.records.ROWS).is_dir():
        return status
    rows = S.V3.record_rows(S.V3.row_tree(home, identity))
    return next((row.get("status") for row in rows if row.get("id") == identity), status)


def handed_branch(args, previous=None):
    try:
        rows = prior_findings(history(Path(args.round_dir).expanduser().resolve()) if previous is None
                              else previous)
    except (Refusal, OSError, KeyError, TypeError, ValueError):
        return []
    return [(row["path"], row.get("object")) for row in rows
            if row.get("source") == "lane-branch" and isinstance(row.get("path"), str)]


def branch_stop_text(found):
    named = "\n".join(f"- {item['issue']} (lane commits in base..head that touch it: "
                      f"{', '.join(item['commits']) or 'none found'})" for item in found)
    return ("The lane branch's content fails the check the round makes before any worker runs, so correct the "
            "branch before you answer, as an answer while it still carries what was found meets this stop again.\n"
            f"{named}")


def assignment(args, previous=None):
    rows = queue_rows(args.worktree)
    matches = [row for row in rows if row.get("id") == args.row]
    if len(matches) != 1:
        refuse("round_row", "row id must identify exactly one TODO row")
    if main_status(args.worktree, args.row, matches[0].get("status")) != "open":
        refuse("round_row", "row status must be open")
    try:
        S.V3.validate_lane(Path(args.worktree), args.lane, *S.V3.load(Path(args.worktree)),
                           handed=handed_branch(args, previous))
    except S.V3.LaneBranchRefused as exc:
        found = [{key: item[key] for key in ("path", "issue", "object", "commits")} for item in exc.found]
        raise Refusal({"code": BRANCH_REFUSED, "message": branch_stop_text(exc.found), "found": found})
    return S.V3.worker_brief(Path(args.worktree), args.row)


QUOTATION = "\nWorkers may update Execution notes, not adopt new requirements.\n"


def handed_items(previous, record):
    rows = prior_findings(previous)
    if not rows:
        return []
    handing = loop_round(record) - 1
    for old in reversed(previous):
        if loop_round(old) == handing and old.get("stop_state") and not items_of(old):
            handing -= 1
    prefix = f"{handing}:"
    return [row for row in rows if row["id"].startswith(prefix)]


def linked_specs(args):
    spec = next((row.get("spec") for row in queue_rows(args.worktree) if row.get("id") == args.row), None)
    if not spec:
        return ""
    import investigation_links
    home = S.V3.records.main_checkout(Path(args.worktree)).resolve()
    return investigation_links.worker_text(home, Path(spec).stem)


def task_text(args, previous, record, role):
    text = assignment(args, previous) + QUOTATION + linked_specs(args)
    findings = prior_findings(previous) if role == "writer" else []
    if findings:
        text += "\nUnclosed previous round findings (verify on the current branch):\n" + json.dumps(findings, ensure_ascii=False) + "\n"
    handed = handed_items(previous, record) if role == "reviewer" else []
    if handed:
        text += ("\nOpen items handed to this round's reviewer. Verify each on the current branch. "
                 "Close it as fixed, already resolved, wrong or out of scope:\n"
                 + json.dumps(handed, ensure_ascii=False) + "\n")
    answers = [R.read_json(path) for path in Path(args.round_dir).expanduser().resolve().glob("round-*/answer-*.json")]
    answers.sort(key=lambda a: (a["question_key"], a["sequence"]))
    record["answers"] = [answer for answer in answers if answer.get("question_kind") == "needs_decision"]
    if record["answers"]:
        text += "\nRecorded answers to needs_decision:\n" + "\n\n".join(R.answer_prompt(a) for a in record["answers"]) + "\n"
    given = {a.get("item") for old in previous for a in old.get("escalation_answers", [])}
    escalations = [a for a in R.lane_answers(getattr(args, "judgments", "")) if a.get("item") not in given]
    record["escalation_answers"] = escalations
    if escalations:
        text += "\n" + R.escalation_answers_text(escalations)
    judgments = R.lane_judgments(getattr(args, "judgments", ""))
    record["judgments"] = [j.get("item") for j in judgments]
    if judgments:
        text += "\n" + R.judgments_text(judgments)
    amended = lane_stage.told(args)
    if amended:
        text += "\n" + amended
    record["amendments_told"] = lane_stage.amendment_count(args)
    return text


def merge_ask(main, files):
    named = ("Conflicted files: " + ", ".join(files)) if files else "No file is left conflicted"
    return (f"The round's script has started the merge of main commit {main} into this lane worktree and it is "
            f"in progress. {named}. Resolve the conflicts within the row's requirements, stage the files and finish "
            "the merge with a `git commit` that names no path.")


def merge_brief(args):
    being = lane_tests.merge_head(args.worktree)
    if not being:
        return ""
    return ("\nMerge of main in progress. " + merge_ask(being, lane_tests.unmerged(args.worktree))
            + " Finish it before committing anything else. This task authorizes that commit despite the generic "
            "worker no-merge wording. Run no other merge, and do not rebase or discard work. Ask, as you ask any "
            "question, about what the Spec does not settle.\n")


def publication_scan(worktree, commit):
    started = time.monotonic()
    done = subprocess.run([sys.executable, str(ROOT / "scripts/repo_policy.py"), "--root", str(worktree),
                           "scan-publication", commit], capture_output=True, text=True, errors="replace")
    output = (done.stdout + done.stderr).replace(str(Path.home()), "~")
    return done.returncode, output, round(time.monotonic() - started, 1)


def publication_findings(args, record, after):
    import repo_policy
    worktree = Path(args.worktree)
    config = repo_policy.settings(worktree)
    if not config or config["service"] == "local":
        return []
    integrate = S.farm_integrate()
    controller = S.controller_root(worktree)
    head = head_of(worktree)
    main = repo_policy.selected_main_ref(config)
    parent = W.git(worktree, "merge-base", head, main).stdout.strip()
    inputs = integrate.lane_input_files(S.V3.records.main_checkout(worktree), args.lane)
    outside = [path for path in inputs if W.git(worktree, "cat-file", "-e", f"{head}:{path}",
                                                check=False).returncode]

    def scan(tree):
        commit = integrate.publication_commit(controller, tree, parent, outside)
        code, output, seconds = publication_scan(controller, commit)
        record.setdefault("publication_scans", []).append(
            {"after": after, "head": head, "commit": commit, "seconds": seconds, "passed": not code})
        if code and "publication history leak scan failed" not in output:
            refuse("publication_scan", f"the publication scan did not run: {output[-2000:]}", F.TRANSIENT_FAILURE)
        return code, output

    code, output = scan(f"{head}^{{tree}}")
    if not code:
        return []
    if outside:
        records_code, records_output = scan(f"{parent}^{{tree}}")
        if records_code:
            refuse("publication_scan", "a finding in the lane's input records, which no lane role can change: "
                   f"{records_output[-4000:]}", F.TRANSIENT_FAILURE)
    named = [line for line in output.splitlines() if line.startswith("publication: ")]
    return [{"source": "publication-scan",
             "finding": (f"the publication scan of the lane's tree at {head[:12]} fails, so its PR cannot be "
                         "published; take what it found out of the files its output names with an ordinary "
                         "commit, rewriting no history. " + " ".join(named)).strip(),
             "output": output}]


def writer_scan_text(args, record):
    found = publication_findings(args, record, "writer")
    if not found:
        return ""
    return ("\nA finding of this round, from the publication scan of the writer's commits. Fix it on the current "
            "branch; the script scans again after your turn:\n" + json.dumps(found, ensure_ascii=False) + "\n")


def restore_text(item):
    path = shlex.quote(item["path"])
    restore = f"git --literal-pathspecs restore --source={item['source']} --staged --worktree -- {path}"
    if item["spec"]:
        how = (f"restore the Spec's content outside its Execution notes to its content at {item['source']}, and keep "
               f"the lane's Execution notes: save the Execution notes of `git show HEAD:{item['path']}`, run "
               f"`{restore}`, then put the saved Execution notes back in place of the restored ones")
    else:
        how = f"run `{restore}`, which restores a path that exists at {item['source']} and removes a path the lane added"
    return how + ", and commit the result as an ordinary commit on the current branch"


def branch_items(args):
    worktree = Path(args.worktree)
    found = S.V3.lane_check(worktree, args.lane, *S.V3.load(worktree))
    return [{"source": "lane-branch", "path": item["path"], "object": item["object"],
             "finding": (f"the lane branch carries {item['issue']}; the lane commits that touch it: "
                         f"{', '.join(item['commits']) or 'none found'}. To undo it, {restore_text(item)}. "
                         "Do not revert the named commits: one of them can be a merge of main.")}
            for item in found]


def writer_branch_text(args):
    found = branch_items(args)
    if not found:
        return ""
    return ("\nA finding of this round, from the check of the lane branch after the writer's turn. The branch "
            "carries what the round refuses; undo it yourself as the finding says, since the script checks again "
            "after your turn and a round with such a finding does not pass:\n"
            + json.dumps(found, ensure_ascii=False) + "\n")


def tell(failed, text, *options):
    try:
        call("deliver.py", *options)
    except Refusal as exc:
        failed.append({"text": text, "reason": f"{exc.error.get('code')}: {exc.error.get('message')}",
                       "nothing_sent": exc.error.get("nothing_sent") is True})


def keep_failed(record, role, failed):
    if failed:
        R.atomic_json(Path(record["paths"]["directory"]) / "failed-texts" / f"{uuid.uuid4().hex}.json",
                      {"attempt_id": record[role]["attempt_id"], "role": role, "texts": failed})


def wait(entry, ledger, cutoff=0, checkpoint=lambda seq: None):
    while True:
        saved = C.load_ledger(str(ledger))
        with R.lock(R.run_dir(ledger) / "state.lock"):
            state, _ = R.snapshot(R.run_dir(ledger), saved["run_id"])
        questions = list(state["open_questions"].values())
        if not questions and state["workers"].get(entry["attempt_id"], {}).get("terminal") == "result":
            checkpoint(state["last_seq"])
            return state["last_seq"]
        if questions:
            batch = {"open_questions": questions, "last_seq": state["last_seq"], "events": []}
        else:
            batch = call("wait_any.py", "--created-file", ledger, "--after-seq", cutoff)
        checkpoint(batch["last_seq"])
        questions = batch.get("open_questions", [])
        if questions:
            question = questions[0]
            raise Refusal({"code": question["kind"], "message": question["line"],
                           "questions": questions, "ledger": str(ledger)}, F.NEEDS_DECISION)
        for event in batch.get("events", []):
            if event["attempt_id"] != entry["attempt_id"]:
                continue
            kind = event["kind"]
            if kind == "infrastructure_hold":
                if event["payload"].get("code") == "reboot_recovery":
                    raise Refusal({"code": "reboot_recovery", "message": "worker identity requires reboot recovery"}, F.INFRASTRUCTURE_HELD)
                continue
            if kind in ("died", "failed"):
                raise Refusal({"code": kind, "message": str(event["payload"])},
                              event["payload"].get("failure_event") or F.normalize(condition=kind))
        if any(e["kind"] == "result" and e["attempt_id"] == entry["attempt_id"]
               for e in batch.get("events", [])):
            return batch["last_seq"]
        cutoff = batch["last_seq"]
        if batch.get("kind") == "run_complete":
            refuse("missing_result", "run completed without this attempt's result", F.TRANSIENT_FAILURE)


def ledger_entry(ledger, entry):
    saved = C.load_ledger(str(ledger)) or {}
    matches = [e for e in saved.get("created", []) if e.get("attempt_id") == entry.get("attempt_id")]
    return matches[0] if len(matches) == 1 else None


def completed_report(ledger, entry, observed=None):
    bound = ledger_entry(ledger, entry)
    return bool(bound) and P.complete(bound, observed)


def published_report(ledger, entry):
    bound = ledger_entry(ledger, entry)
    return bool(bound) and P.prepared(bound)


def sealable_report(ledger, entry, observed):
    bound = ledger_entry(ledger, entry)
    if not bound or not P.prepared(bound) or not observed or observed.get("exit") != 0:
        return False
    result = (observed.get("json") or {}).get("result")
    agent = result.get("agent") if isinstance(result, dict) else None
    return (isinstance(agent, dict) and agent.get("agent_status") in ("done", "idle")
            and P.matches_agent(bound, agent))


def worker_evidence(ledger, entry, observed=None):
    saved = C.load_ledger(str(ledger))
    directory = R.run_dir(ledger)
    with R.lock(directory / "state.lock"):
        state, _ = R.load(directory, saved["run_id"])
        worker = state["workers"].get(entry.get("attempt_id"), {})
        if ((completed_report(ledger, entry) or sealable_report(ledger, entry, observed))
                and worker.get("terminal") != "result"):
            worker.pop("terminal", None)
        state, events = A.scan(saved, state, 0, observe_panes=False)
        R.commit(directory, state, events)
        state, _ = R.load(directory, saved["run_id"])
    return state


def worker_role(stage):
    step, _, role = stage.partition("_")
    return role if step in ("spawn", "deliver", "wait") and role in ("writer", "reviewer") else None


DISPATCH_NAME = "dispatch_name_0"


def reboot_events(record, saved):
    events = P.recorded_reboots()
    if record.get("boot_id"):
        boot = record["boot_id"]
        crossed = []
        for event in events:
            if event["previous_boot_id"] == boot:
                crossed.append(event)
                boot = event["boot_id"]
        current = P.current_boot_id()
        if current and current != boot:
            crossed.append({"at": C.now_iso(), "previous_boot_id": boot, "boot_id": current,
                            "source": "boot_id"})
        return crossed
    began = record.get("boot_observed_at") or (saved or {}).get("started_at")
    if not began:
        began = _dt.datetime.fromtimestamp(Path(record["paths"]["record"]).stat().st_mtime,
                                          _dt.timezone.utc).isoformat()
    monitor = F.infrastructure()
    return [event for event in events if monitor.timestamp(event["at"]) >= monitor.timestamp(began)]


def tab_label(args, record, role, name):
    lane = getattr(args, "lane", None)
    if not lane:
        return name
    try:
        import tomllib
        spec = tomllib.loads((Path(args.worktree) / "contracts" / f"{lane}.toml").read_text()).get("spec", "")
    except (OSError, ValueError):
        spec = ""
    return f"{Path(spec).stem if spec else lane} · {role} r{record['round']}"


def choice_of(record, key):
    try:
        return providers.require_choice(key, record.get(key))
    except providers.ChoiceRefused as exc:
        refuse("round_no_choice", f"round {record['round']} of lane {record.get('lane')} is not continued: {exc}; "
               "it was stored before roles took their provider, model and effort from models.toml, "
               "and the lane's work goes on in a round allocated after that")


def fullauto_profile(args, role, choice):
    if role != "writer" or choice["provider"] != "claude":
        return []
    scripts = str(Path(__file__).resolve().parents[3] / "scripts")
    if scripts not in sys.path:
        sys.path.append(scripts)
    import fullauto
    return ["--profile", "fullauto"] if fullauto.is_fullauto_lane(Path(args.worktree)) else []


def spawn_worker(args, record, role, name, ledger):
    choice = choice_of(record, role)
    return call("spawn.py", "--name", name, "--label", tab_label(args, record, role, name),
                "--kind", choice["provider"], "--model", choice["model"], "--effort", choice["effort"],
                *fullauto_profile(args, role, choice),
                "--cwd", args.worktree,
                "--created-file", ledger, "--write", "--worktree", args.worktree,
                "--role", role, "--round", record['round'], "--loop-round", loop_round(record),
                "--task-id", args.row)


def run(args, previous, record, save, resume=False):
    directory = Path(record["paths"]["directory"])
    if "ledger" not in record["paths"]:
        record["pin"] = call("pin_check.py")
        save()
        directory.mkdir(exist_ok=True)
        ledger = directory / "ledger.json"
        task = directory / "task.txt"
        registry = directory / "prior-findings.json"
        R.atomic_json(registry, prior_findings(previous))
        record["paths"].update(ledger=str(ledger), task=str(task), prior_findings=str(registry))
    if resume:
        record.pop("error", None)
        record.pop("exit_code", None)
        record["verdict"] = None
        record["stop_state"] = None
        record.pop("question", None)
        save()
    ledger = Path(record["paths"]["ledger"])
    task = Path(record["paths"]["task"])
    registry = directory / "prior-findings.json"
    told = record.get("amendments_told", 0)
    briefs = {role: task_text(args, previous, record, role) for role in roles(record)}
    first_role = (worker_role(record["stage"]) or ("reviewer" if record["stage"] == "pane_close"
                  else record["stage"])) if resume else roles(record)[0]
    if record["stage"] == "allocated":
        first_role = roles(record)[0]
    for role in roles(record):
        if resume and first_role in AFTER_WORKERS:
            continue
        if role == "writer" and first_role == "reviewer":
            continue
        if (role == "reviewer" and "writer" in roles(record) and "closed" not in record["writer"]
                and record["stage"] in ("wait_writer", "pane_close")):
            record["stage"] = "pane_close"
            save()
            record["writer"]["closed"] = call("cleanup.py", "--created-file", ledger,
                                              "--attempt-id", record["writer"]["attempt_id"])
            record["stage"] = "spawn_reviewer"
            save()
        failed = []
        if not resume or role != first_role or record["stage"] in ("allocated", "spawn_" + role):
            record["stage"] = "spawn_" + role
            save()
            lane = re.sub(r"[^a-z0-9_-]", "-", args.lane.lower())[:8]
            name = record[role].setdefault(DISPATCH_NAME,
                f"{role[0]}-{lane}-r{record['round']}-{uuid.uuid4().hex[:12]}")
            save()
            lane_stage.place_references(args)
            if role == "reviewer":
                record[role]["amendments"] = lane_stage.amendment_count(args)
            entry = spawn_worker(args, record, role, name, ledger)
            record[role].update({key: entry.get(key) for key in
                                 ("model", "attempt_id", "dispatch_id", "report", "status_file", "pane_id")})
            record["stage"] = "deliver_" + role
            save()
        elif record["stage"] in ("deliver_" + role, "wait_" + role):
            state = worker_evidence(ledger, record[role])
            if published_report(ledger, record[role]) or state["open_questions"]:
                record["stage"] = "wait_" + role
            elif record["stage"] == "wait_" + role:
                saved = C.load_ledger(str(ledger))
                latest = {a["question_key"]: a for a in R.answers(directory, saved["run_id"])
                          if a["attempt_id"] == record[role]["attempt_id"]}
                for answer in latest.values():
                    state = worker_evidence(ledger, record[role])
                    if published_report(ledger, record[role]) or state["open_questions"]:
                        break
                    tell(failed, R.answer_prompt(answer), "--target", record[role]["pane_id"], "--created-file", ledger,
                         "--answer-id", answer["answer_id"])
        if (resume and role == first_role and record["stage"] == "wait_" + role
                and lane_stage.amendment_count(args) > told and not published_report(ledger, record[role])):
            amended = lane_stage.told(args)
            tell(failed, amended, "--target", record[role]["pane_id"], "--created-file", ledger,
                 "--attempt-id", record[role]["attempt_id"], "--text", amended)
        keep_failed(record, role, failed)
        if record["stage"] == "deliver_" + role:
            entry = record[role]
            options = ["--writer"] if role == "writer" else ["--reviewer", "--fixing", "--base",
                judged_base(args.worktree, args.base), "--branch", args.branch]
            after_writer = role == "reviewer" and "writer" in roles(record)
            scanned = (writer_scan_text(args, record) + writer_branch_text(args)) if after_writer else ""
            task.write_text(briefs[role] + merge_brief(args) + scanned, encoding="utf-8")
            try:
                call("deliver.py", "--target", entry["pane_id"], "--created-file", ledger,
                     "--attempt-id", entry["attempt_id"], "--task-file", task, *options)
            except Refusal:
                if (ledger_entry(ledger, entry) or {}).get("spawn_state") not in ("submitted", "running"):
                    raise
        record["stage"] = "wait_" + role
        save()
        def checkpoint(seq):
            record["wait_seq"] = seq
            save()
        cutoff = record.get("wait_seq", record["writer"].get("last_seq", 0))
        record[role]["last_seq"] = wait(record[role], ledger, cutoff, checkpoint)
        save()
    if record["stage"] not in ("acceptance_run", "cleanup"):
        record["stage"] = "review_summary"
        save()
        summary = call("review_summary.py", "--report", record["reviewer"]["report"], "--prior-findings", registry)
        record["closed_items"] = summary["closed_items"]
        lane_stage.note_returned(args, record, prior_findings(previous))
        if "closed" not in record["reviewer"] and record["reviewer"].get("attempt_id"):
            record["reviewer"]["closed"] = call("cleanup.py", "--created-file", ledger,
                                                "--attempt-id", record["reviewer"]["attempt_id"])
        record["stage"] = "acceptance_run"
        save()
    if record["stage"] == "acceptance_run":
        found = branch_items(args) + publication_findings(args, record, "reviewer")
        if found:
            record["judged_commit"] = head_of(args.worktree)
            record["clean"] = worktree_clean(args.worktree)
        else:
            acceptance(args, record, save)
        judge(args, previous, record, found)
        lane_stage.end_of_round(args, record)
        record["stage"] = "cleanup"
        save()
    record["verdict"] = round_verdict(record)
    open_pr(args, record, save)
    record["cleanup"] = call("cleanup.py", "--created-file", ledger)
    record.update(stage="complete", stop_state=None, exit_code=EXITS[record["verdict"]])
    save()


def open_pr(args, record, save):
    if S.row(args.worktree, args.row) and record["verdict"] == "ok" and not record.get("lane_stop"):
        try:
            record["human_input"] = S.landing_input(args.worktree, args.lane, record["judged_commit"], record)
        except (OSError, ValueError) as exc:
            refuse("landing_input", str(exc),
                   F.TRANSIENT_FAILURE)
        save()


def go_on(args, record, path):
    if not record or record["stage"] != "complete" or not record.get("lane_stop"):
        refuse("round_go_on", "the last round did not stop for its lane's kept agent")
    def save():
        R.atomic_json(path, record)
    try:
        lane_stage.go_on(args, record)
        record["verdict"] = round_verdict(record)
        record["exit_code"] = EXITS[record["verdict"]]
        open_pr(args, record, lambda: None)
    except (OSError, ValueError, KeyError, TypeError, W.WorktreeError) as exc:
        refuse("round_go_on", str(exc), F.TRANSIENT_FAILURE)
    save()
    return record


def head_of(worktree):
    return W.git(worktree, "rev-parse", "HEAD").stdout.strip()


def worktree_clean(worktree):
    return not W.git(worktree, "status", "--porcelain", "--", ".", ":(exclude)_dev/farm/").stdout.strip()


def judged_base(worktree, base):
    joined = W.git(worktree, "merge-base", "HEAD", S.V3.selected_main_ref(Path(worktree)), check=False)
    if joined.returncode:
        return base
    joined = joined.stdout.strip()
    if W.git(worktree, "merge-base", "--is-ancestor", base, joined, check=False).returncode:
        return base
    return joined


def run_acceptance(command, worktree):
    proc = subprocess.run(command, shell=True, cwd=worktree, capture_output=True, text=True, check=False)
    return proc.returncode, proc.stdout + proc.stderr


def failing_tests(output):
    tests = re.findall(r"^(?:FAILED|ERROR) (?!\()(\S+)", output, re.M)
    tests += [f"{m[0]} ({m[1]})" for m in re.findall(r"^(?:FAIL|ERROR): (\S+) \(([^)]+)\)", output, re.M)]
    return list(dict.fromkeys(tests))



def failure_output(test, output):
    lines = output.splitlines(keepends=True)
    pytest_label = ".".join(test.split("::")[1:])
    unittest_label = test
    starts = []
    for index, line in enumerate(lines):
        match = re.fullmatch(r"_+ (.+?) _+\s*", line)
        if match:
            label = re.sub(r"^ERROR at (?:setup|teardown) of ", "", match[1])
            starts.append((index, label))
        else:
            match = re.match(r"^(?:FAIL|ERROR): (\S+) \(([^)]+)\)", line)
            if match:
                starts.append((index, f"{match[1]} ({match[2]})"))
    selected = []
    for number, (start, label) in enumerate(starts):
        if label not in (pytest_label, unittest_label):
            continue
        end = starts[number + 1][0] if number + 1 < len(starts) else len(lines)
        for index in range(start + 1, end):
            if re.match(r"^=+ short test summary info =+", lines[index]) or re.match(r"^Ran \d+ tests?", lines[index]):
                end = index
                break
        selected.append("".join(lines[start:end]))
    if not selected:
        return output
    summary = [line for line in lines if re.match(r"^(?:FAILED|ERROR) " + re.escape(test) + r"(?:\s|$)", line)]
    return "".join(selected + summary)


def joined_main(worktree, main, head):
    return W.git(worktree, "merge-base", "--is-ancestor", main, head, check=False).returncode == 0


def planned_rejoin(worktree, given):
    if not given:
        return {}
    main = W.git(worktree, "rev-parse", "--verify", given + "^{commit}").stdout.strip()
    if joined_main(worktree, main, "HEAD"):
        reason = "the lane has it already"
    elif not worktree_clean(worktree):
        reason = "the worktree was not clean"
    else:
        return {"main": main, "state": "merging", "conflicts": []}
    return {"main": main, "state": "settled", "conflicts": [], "reason": reason}


def new_rejoin(worktree, last, given):
    before = (last or {}).get("rejoin") or {}
    if before.get("state") == "merging":
        return {"main": before["main"], "state": "merging", "conflicts": []}
    being = lane_tests.merge_head(worktree)
    if being:
        return {"main": being, "state": "conflicted", "conflicts": lane_tests.unmerged(worktree)}
    return planned_rejoin(worktree, given)


def merge_git(worktree, *args):
    return subprocess.run(["git", "-C", str(worktree), *args], capture_output=True, text=True,
                          stdin=subprocess.DEVNULL, env=lane_tests.environment())


def take_main(args, record, save, left_merging):
    worktree = Path(args.worktree)
    if left_merging:
        lane_tests.restore(worktree)
        planned = planned_rejoin(args.worktree, args.rejoin_main)
        if planned:
            record["rejoin"] = planned
        else:
            record.pop("rejoin", None)
        save()
    rejoin = record.get("rejoin")
    if not rejoin or rejoin["state"] != "merging":
        return
    main = rejoin["main"]
    named = f"{main[:12]} into {args.branch}"
    command = ["merge", "--no-ff", "--no-commit", "-m", f"Merge main {named}", main]
    done = merge_git(worktree, *command)
    if done.returncode == 0:
        command = ["commit", "--quiet", "-m", f"farm: merge main {named}"]
        done = merge_git(worktree, *command)
        if done.returncode == 0:
            rejoin["state"] = "settled"
            return save()
    elif done.returncode == 1 and command[0] == "merge" and lane_tests.merge_head(worktree):
        rejoin.update(state="conflicted", conflicts=lane_tests.unmerged(worktree))
        return save()
    message = f"git {' '.join(command)} exited {done.returncode}: {(done.stderr or done.stdout).strip()[-500:]}"
    try:
        lane_tests.restore(worktree)
    except ValueError as exc:
        raise ValueError(f"{message}, and the worktree could not be put back: {exc}") from exc
    rejoin["state"] = "settled"
    save()
    raise ValueError(message)


def judge_rejoin(args, record, items):
    rejoin = record.get("rejoin")
    if not rejoin or rejoin.get("reason"):
        return
    being = lane_tests.merge_head(args.worktree)
    if "state" not in rejoin:
        if not being:
            return
        rejoin.update(main=being, conflicts=lane_tests.unmerged(args.worktree))
    rejoin["state"] = "conflicted" if being else "settled"
    if joined_main(args.worktree, rejoin["main"], record["judged_commit"]):
        return
    if being:
        finding = merge_ask(rejoin["main"], lane_tests.unmerged(args.worktree))
    else:
        finding = (f"The merge of main {rejoin['main']} was ended without a commit. The round's script takes in "
                   "main at the start of the next round; this item asks nothing of a worker.")
    items.append({"source": "rejoin", "finding": finding})


ACCEPTANCE_PREFIX = "farm-acceptance-"
ACCEPTANCE_TREE = "acceptance-tree"


def listed_worktrees(worktree):
    out = W.git(worktree, "worktree", "list", "--porcelain").stdout
    return {os.path.realpath(line[len("worktree "):]) for line in out.splitlines() if line.startswith("worktree ")}


def is_listed(worktree, tree):
    return os.path.realpath(tree) in listed_worktrees(worktree)


def remove_acceptance_tree(worktree, tree):
    tree = Path(tree)
    if is_listed(worktree, tree) or tree.exists():
        W.git(worktree, "worktree", "remove", "--force", "--force", str(tree), check=False)
    scratch = tree.parent
    if scratch.name.startswith(ACCEPTANCE_PREFIX):
        shutil.rmtree(scratch, ignore_errors=True)
    W.git(worktree, "worktree", "prune", check=False)
    return is_listed(worktree, tree)


def remove_leftover(args):
    marker = Path(args.round_dir).expanduser().resolve() / ACCEPTANCE_TREE
    try:
        left = marker.read_text(encoding="utf-8").strip()
    except OSError:
        return
    if left and Path(left).parent.name.startswith(ACCEPTANCE_PREFIX):
        if remove_acceptance_tree(args.worktree, left):
            refuse("acceptance_worktree", f"the acceptance worktree {left} a former run left is still listed",
                   F.TRANSIENT_FAILURE)


def fresh_acceptance(args, command, commit):
    remove_leftover(args)
    scratch = Path(tempfile.mkdtemp(prefix=ACCEPTANCE_PREFIX))
    tree = scratch / "tree"
    marker = Path(args.round_dir).expanduser().resolve() / ACCEPTANCE_TREE
    marker.write_text(str(tree) + "\n", encoding="utf-8")
    try:
        W.git(args.worktree, "worktree", "add", "--detach", "--quiet", str(tree), commit)
        W.link_untracked(S.V3.records.main_checkout(Path(args.worktree)), tree)
        try:
            line = S.V3.check_command(tree)
        except S.V3.V3Error:
            line = None
        code, output = run_acceptance(command, tree)
        unchanged = head_of(tree) == commit and not W.git(tree, "status", "--porcelain").stdout.strip()
    except W.WorktreeError as exc:
        refuse("acceptance_worktree", str(exc), F.TRANSIENT_FAILURE)
    finally:
        listed = remove_acceptance_tree(args.worktree, tree)
    if listed:
        refuse("acceptance_worktree", f"the acceptance worktree {tree} is still listed after its removal",
               F.TRANSIENT_FAILURE)
    return code, output, line, unchanged


def acceptance(args, record, save):
    command = shlex.join([sys.executable, str(SCRIPTS.parents[2] / "scripts/todo_v3.py"),
                          "acceptance", "--row", args.row])
    commit = record["judged_commit"] = head_of(args.worktree)
    record["clean_before_check"] = worktree_clean(args.worktree)
    save()
    code, output, line, unchanged = fresh_acceptance(args, command, commit)
    if head_of(args.worktree) != commit:
        refuse("round_commit_moved", "the lane moved while acceptance judged it", F.TRANSIENT_FAILURE)
    path = Path(record["paths"]["directory"]) / "acceptance.txt"
    path.write_text(output, encoding="utf-8")
    failed = [] if code == 0 else (failing_tests(output) or [command])
    record["acceptance"] = {"command": command, "commit": commit, "passed": code == 0, "exit": code,
                            "output": str(path), "failed": failed, "fresh": True, "check_line": line}
    record["clean"] = record["clean_before_check"] and worktree_clean(args.worktree) and unchanged
    save()


def judge(args, previous, record, scanned):
    items = list(scanned)
    judge_rejoin(args, record, items)
    acceptance = record.get("acceptance") or {}
    output = Path(acceptance["output"]).read_text(encoding="utf-8") if acceptance.get("output") else ""
    for test in acceptance.get("failed", []):
        item = {"source": "acceptance", "test": test,
                "finding": f"acceptance test {test} fails on {record['judged_commit'][:12]}",
                "output": failure_output(test, output)}
        items.append(item)
    if not record.get("clean", False):
        items.append({"source": "worktree", "finding": "the worktree is not clean at the judged commit; "
                      "commit or remove the changes"})
    lane_stage.judge_amendments(args, record, items, prior_findings(previous))
    number = loop_round(record)
    for index, item in enumerate(items, 1):
        item["id"] = f"{number}:{index}"
    record["open_items"] = items
    record["done"] = (not items and record["acceptance"]["passed"] and record.get("clean", False)
                      and record["acceptance"]["commit"] == record["judged_commit"])
    record["verdict"] = round_verdict(record)


def round_verdict(record):
    return "ok" if record["done"] else "changes-needed"


def stop(record, exc):
    exc.stop_state, exc.error, exc.exit_code = F.persist_stop(record, exc.error, exc.event)


def ledger_for(record):
    path = record["paths"].get("ledger")
    first = roles(record)[0]
    unspawned = record["stage"] in ("allocated", "spawn_" + first) and not record[first].get("attempt_id")
    if not path or not Path(path).exists():
        if unspawned and not (Path(record["paths"]["directory"]) / "run-owner.json").exists():
            return None
        refuse("ledger_missing", "the round's ledger is missing")
    try:
        saved = C.load_ledger(path)
    except (OSError, ValueError) as exc:
        refuse("ledger_invalid", f"round ledger {path}: {exc}")
    if (not R.is_ledger(saved) or not isinstance(saved["run_id"], str) or not saved["run_id"]
            or any(not isinstance(e, dict) for e in saved["created"])):
        refuse("ledger_invalid", "the round's ledger is corrupt")
    with R.lock(R.run_dir(path) / "ledger.lock"):
        R.admit_ledger(path, saved)
    return saved


def resume_ready(record):
    question = record["question"]
    directory = Path(record["paths"]["directory"])
    saved = ledger_for(record)
    with R.lock(directory / "state.lock"):
        state, events = R.load(directory, saved["run_id"])
        latest_event = next((e["event_id"] for e in reversed(events)
                             if e["kind"] == "needs_decision" and e["attempt_id"] == question["attempt_id"]
                             and e["payload"].get("question_key") == question["question_key"]), question["event_id"])
        answered = (question["question_key"] not in state["open_questions"]
                    and any(a["question_key"] == question["question_key"]
                            and a["question_event"] == latest_event
                            and a["attempt_id"] == question["attempt_id"]
                            and a["question_kind"] == "needs_decision"
                            for a in R.answers(directory, saved["run_id"])))
    if not answered:
        raise Refusal(record["error"], "needs_decision")


def history(directory):
    try:
        paths = list(directory.glob("round-*.json"))
        previous = []
        for path in paths:
            try:
                value = R.read_json(path)
                if not isinstance(value, dict) or path.name != f"round-{value['round']}.json":
                    raise ValueError("invalid round record identity")
                previous.append(value)
            except (OSError, ValueError) as exc:
                raise ValueError(f"round record {path}: {exc}") from exc
        previous.sort(key=lambda r: r["round"])
        if [r["round"] for r in previous] != list(range(1, len(previous) + 1)):
            raise ValueError("round records are not contiguous")
        for path in directory.glob("round-*"):
            if path.is_dir() and not (directory / (path.name + ".json")).is_file():
                raise ValueError(f"missing round record for {path.name}")
        stages = {"allocated", "pane_close", "complete", *AFTER_WORKERS} | {
            f"{step}_{role}" for step in ("spawn", "deliver", "wait") for role in ("writer", "reviewer")}
        for index, old in enumerate(previous):
            if not isinstance(old, dict):
                raise ValueError("expected round record object")
            if old["stage"] not in stages or old.get("stop_state") not in STOP_STATES | {None}:
                raise ValueError("invalid round stage or stop_state")
            if old.get("retry_count", 0) not in (0, 1):
                raise ValueError("invalid round retry count")
            for key in ("lane", "branch", "base", "row", "worktree", "writer", "reviewer", "paths", "findings",
                        "roles", "loop_round"):
                old[key]
            if not isinstance(old["findings"], list) or not isinstance(old["paths"], dict):
                raise ValueError("invalid round findings or paths")
            for role in ("writer", "reviewer"):
                if not isinstance(old[role], dict) or (
                        old[role].get("kind") not in ("codex", "claude") and not (
                            old[role].get("provider") in providers.PROVIDERS
                            and isinstance(old[role].get("model"), str) and isinstance(old[role].get("effort"), str))):
                    raise ValueError("invalid round worker")
            for key in ("record", "directory"):
                if not isinstance(old["paths"][key], str):
                    raise ValueError("invalid round path")
            again = index > 0 and bool(previous[index - 1].get("stop_state")) and "writer" in roles(previous[index - 1])
            if roles(old) not in (WRITER_ROLES, ["reviewer"]) or (
                    type(old["loop_round"]) is not int or old["loop_round"] < old["round"]
                    or old["loop_round"] == 1 and roles(old) != WRITER_ROLES
                    or old["loop_round"] != 1 and roles(old) == WRITER_ROLES and not again):
                raise ValueError("invalid round roles or loop round")
            if "open_items" in old and not isinstance(old["open_items"], list):
                raise ValueError("invalid round open items")
            worker_roles = []
            if old["stage"].startswith(("wait_", "deliver_")):
                worker_roles.append(old["stage"].split("_", 1)[1])
            if old["stage"] in ("spawn_reviewer", "pane_close") and "writer" in roles(old):
                worker_roles.append("writer")
            if old["stage"] in (*AFTER_WORKERS, "complete"):
                worker_roles = list(roles(old))
            for role in worker_roles:
                if not all(isinstance(old[role][k], str) and old[role][k] for k in ("attempt_id", "pane_id", "report")):
                    raise ValueError("invalid round attempt identity")
            state = old.get("stop_state")
            if state:
                error = old["error"]
                if not isinstance(error, dict) or not all(isinstance(error[k], str) for k in ("code", "message")):
                    raise ValueError("invalid stopped round error")
            if state == "needs_decision":
                question = old["question"]
                if not isinstance(question, dict) or not all(isinstance(question[k], str) for k in ("question_key", "event_id")):
                    raise ValueError("invalid recorded question")
                if old["stage"] not in ("wait_writer", "wait_reviewer"):
                    raise ValueError("needs_decision must be at a worker wait")
            if old["stage"] == "complete" and state is not None:
                raise ValueError("completed round carries a stop state")
        prior_findings(previous)
        return previous
    except (OSError, ValueError, KeyError, TypeError, Refusal) as exc:
        error = exc.error if isinstance(exc, Refusal) else {"code": "round_history", "message": str(exc)}
        failure = {"stop_state": "terminal"}
        refusal = Refusal(error)
        stop(failure, refusal)
        R.atomic_json(directory / "stop.json", failure)
        raise refusal


ARG_DEFAULTS = {"rejoin_main": None, "round_offset": 0, "go_on": False}


def writer_again(last):
    if not last or not last.get("stop_state") or "writer" not in roles(last):
        return False
    ledger = last["paths"].get("ledger")
    return not (ledger and Path(ledger).exists() and last["writer"].get("attempt_id")
                and published_report(ledger, last["writer"]))


def drive(args, directory):
    with R.lock(directory / "round.lock", blocking=False):
        failure = R.read_json(directory / "stop.json")
        if failure:
            raise Refusal(failure["error"])
        for name, default in ARG_DEFAULTS.items():
            if not hasattr(args, name):
                setattr(args, name, default)
        previous = history(directory)
        lane_stage.restore_if_marked(args)
        identity = dict(lane=args.lane, branch=args.branch, base=args.base,
                        row=args.row, worktree=args.worktree)
        for index, old in enumerate(previous):
            if any(old[k] != v for k, v in identity.items()):
                refuse("round_identity", "round directory belongs to a different assignment")
            if old["stage"] != "complete" and not old.get("stop_state") and index != len(previous) - 1:
                refuse("round_incomplete", "a prior round is unfinished")
            if loop_round(old) != args.round_offset + old["round"]:
                refuse("round_identity", "--round-offset differs from the directory's loop rounds")
        last = previous[-1] if previous else None
        if args.go_on:
            return go_on(args, last, directory / f"round-{last['round']}.json" if last else None)
        record = last if last and last["stage"] != "complete" and last.get("stop_state") != "terminal" else None
        if args.rejoin_main and (args.resume or not previous):
            refuse("round_rejoin", "--rejoin-main requires a round on record, without --resume")
        if record and record.get("stop_state") not in (None, "needs_decision"):
            if args.resume:
                if record["stop_state"] != "blocked":
                    raise Refusal({"code": "round_resume", "message": "only an answered needs_decision can resume"},
                                  record["stop_state"], exit_code=2)
                args.resume = False
            record = None
        if record:
            path = directory / f"round-{record['round']}.json"
            def save():
                R.atomic_json(path, record)
            try:
                saved = ledger_for(record)
                events = reboot_events(record, saved)
                if events:
                    record["reboot_recovery"] = {"events": events}
                    stop(record, Refusal({"code": "reboot_recovery", "message": "unfinished round crossed a recorded reboot"}, F.INFRASTRUCTURE_HELD))
                    save()
                if "exit_code" not in record:
                    stop(record, Refusal({"code": "controller_died", "message": "the controller stopped without recording an outcome"}, F.TRANSIENT_FAILURE))
                    save()
            except R.RunIdentityMismatch as exc:
                refusal = Refusal({"code": "run_identity_mismatch", "message": str(exc)})
                stop(record, refusal)
                save()
                raise refusal
            except (OSError, ValueError, KeyError, TypeError) as exc:
                refusal = Refusal({"code": "round_state", "message": str(exc)})
                stop(record, refusal)
                save()
                raise refusal
            except Refusal as exc:
                stop(record, exc)
                save()
                raise
            state = record["stop_state"]
            if args.resume:
                if state != "needs_decision":
                    raise Refusal({"code": "round_resume", "message": "only an answered needs_decision can resume"},
                                  state, exit_code=2)
                previous.pop()
            elif state == "needs_decision":
                raise Refusal({"code": "round_incomplete", "message": "a prior round is unfinished"},
                              state, exit_code=2)
            else:
                record = None
        fresh = record is None
        left_merging = False
        if record is None:
            if args.resume:
                refuse("round_resume", "there is no unfinished round to recover")
            again = writer_again(last)
            stopped = last["paths"].get("ledger") if last and last.get("stop_state") else None
            if stopped and Path(stopped).exists():
                call("cleanup.py", "--created-file", stopped, "--discard-unfinished")
            number = len(previous) + 1
            path = directory / f"round-{number}.json"
            number_in_loop = args.round_offset + number
            left_merging = ((last or {}).get("rejoin") or {}).get("state") == "merging"
            rejoin = new_rejoin(args.worktree, last, args.rejoin_main)
            try:
                chosen = providers.committed_choices(("writer", "reviewer"), ROOT)
            except providers.ChoiceRefused as exc:
                refuse(exc.code, str(exc))
            record = {**identity, "round": number, "loop_round": number_in_loop,
                      "boot_id": P.current_boot_id(), "boot_observed_at": C.now_iso(),
                      "roles": WRITER_ROLES if number_in_loop == 1 or again else ["reviewer"],
                      "stage": "allocated", "stop_state": None, "verdict": None,
                      "findings": [],
                      **({"rejoin": rejoin} if rejoin else {}),
                      "writer": dict(chosen["writer"]),
                      "reviewer": dict(chosen["reviewer"]),
                      "paths": {"record": str(path), "directory": str(directory / f"round-{number}")}}
            def save():
                R.atomic_json(path, record)
        try:
            for role in roles(record):
                choice_of(record, role)
            if args.resume and record.get("stop_state") == "needs_decision":
                resume_ready(record)
            save()
            if fresh:
                take_main(args, record, save, left_merging)
            run(args, previous, record, save, resume=args.resume)
        except Refusal as exc:
            stop(record, exc)
            save()
            exc.error = {**exc.error, "round": record}
            raise
        except (OSError, ValueError, KeyError, TypeError, W.WorktreeError) as exc:
            refusal = Refusal({"code": "round_error", "message": str(exc)},
                              F.exception_event(exc))
            stop(record, refusal)
            save()
            refusal.error = {**refusal.error, "round": record}
            raise refusal
        return record


def main(argv=None):
    parser = RoundParser(prog="round.py", add_help=False)
    for flag in ("lane", "worktree", "branch", "base", "row", "round-dir"):
        parser.add_argument("--" + flag, required=True)
    recovery = parser.add_mutually_exclusive_group()
    recovery.add_argument("--resume", action="store_true")
    recovery.add_argument("--rejoin-main", metavar="COMMIT")
    recovery.add_argument("--go-on", action="store_true")
    parser.add_argument("--round-offset", type=int, default=0)
    parser.add_argument("--judgments", default="")
    args = parser.parse_args(argv)
    if args.round_offset < 0:
        parser.error("--round-offset must not be negative")
    try:
        if os.environ.get("HERDR_ENV") != "1":
            refuse("not_in_herdr", "HERDR_ENV is not 1")
        args.worktree = str(Path(args.worktree).expanduser().resolve())
        if W.branch_of(Path(args.worktree)) != args.branch:
            refuse("branch_mismatch", "worktree is not on the given branch")
        args.base = W.git(args.worktree, "rev-parse", "--verify", args.base + "^{commit}").stdout.strip()
        if W.git(args.worktree, "merge-base", "--is-ancestor", args.base, "HEAD", check=False).returncode:
            refuse("base_mismatch", "base is not an ancestor of the lane")
        assignment(args)
        directory = Path(args.round_dir).expanduser().resolve()
        directory.mkdir(parents=True, exist_ok=True)
        C.set_trace_path(str(directory / "round.json"))
        C.begin()
        record = drive(args, directory)
        if record.get("error"):
            C.error_diagnostic(VERB, record["error"])
        print(C.output_line({"id": "herdr-ops:round", "result": record}, VERB), end="")
        raise SystemExit(record["exit_code"])
    except R.LockBusy:
        C.emit_error(VERB, "round_busy", "another command holds the round lock", exit_code=2)
    except Refusal as exc:
        error = exc.error
        C.emit_error(VERB, error["code"], error["message"], exit_code=exc.exit_code,
                     extra={**error, "stop_state": exc.stop_state})
    except (OSError, ValueError, KeyError, TypeError, W.WorktreeError) as exc:
        C.emit_error(VERB, "round_error", str(exc), exit_code=2,
                     extra={"stop_state": "terminal"})


if __name__ == "__main__":
    main()
