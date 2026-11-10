"""Durable run events, scan transactions and advisory locks (local filesystem).

Call mutation helpers under state.lock. Complete events are append-only;
recovery repairs only a torn last record, using the fsynced scan journal.
"""
from __future__ import annotations

from contextlib import contextmanager
import copy
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import uuid

import _common as C

_STATUS_KEY = re.compile(r"\[key=([a-zA-Z0-9][a-zA-Z0-9_.-]*)\]")


def status_key(position, line):
    explicit = _STATUS_KEY.search(line)
    return explicit[1] if explicit else f"line-{position.replace(':', '-')}"


def status_lines(path, worker):
    """Read complete new spans only; cursor identity comes from the opened file."""
    cursor = worker.setdefault("cursor", {"epoch": 0, "offset": 0})
    try:
        with Path(path).open("rb") as fh:
            stat = os.fstat(fh.fileno())
            identity = [stat.st_dev, stat.st_ino]
            if cursor.get("identity") != identity or stat.st_size < cursor["offset"]:
                cursor.update(identity=identity, offset=0, epoch=cursor["epoch"] + 1)
            fh.seek(cursor["offset"])
            data = fh.read()
    except FileNotFoundError:
        return []
    lines = []
    for raw in data.splitlines(keepends=True):
        if not raw.endswith(b"\n"):
            break
        offset = cursor["offset"]
        cursor["offset"] += len(raw)
        line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
        if line.strip():
            lines.append((f"{cursor['epoch']}:{offset}", line))
    return lines


class RunIdentityMismatch(ValueError):
    """The directory is already owned by another run identity."""


class LockBusy(Exception):
    pass


def run_dir(ledger_path):
    return Path(ledger_path).absolute().parent


def read_json(path, default=None):
    try:
        with Path(path).open(encoding="utf-8") as fh:
            return json.load(fh)
    except FileNotFoundError:
        return copy.deepcopy(default)


def sync_dir(directory):
    fd = os.open(directory, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def atomic_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    try:
        with tmp.open("w", encoding="utf-8") as fh:
            json.dump(value, fh, ensure_ascii=False)
            fh.write("\n")
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
        sync_dir(path.parent)
    finally:
        if tmp.exists():
            tmp.unlink()


@contextmanager
def lock(path, blocking=True, owner=None):
    """Never unlink lock files: doing so lets two processes lock different inodes."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+") as fh:
        try:
            fcntl.flock(fh, fcntl.LOCK_EX | (0 if blocking else fcntl.LOCK_NB))
        except BlockingIOError:
            raise LockBusy(str(path)) from None
        try:
            if owner is not None:
                fh.seek(0)
                fh.truncate()
                json.dump(owner, fh)
                fh.flush()
                os.fsync(fh.fileno())
            yield fh
        finally:
            fcntl.flock(fh, fcntl.LOCK_UN)


def waiter_info(directory):
    path = Path(directory) / "wait.lock"
    try:
        with path.open("r") as fh:
            try:
                fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                try:
                    owner = json.load(fh)
                except ValueError:
                    owner = None
                return {"held": True, "owner": owner}
            fcntl.flock(fh, fcntl.LOCK_UN)
    except FileNotFoundError:
        pass
    return {"held": False, "owner": None}


def attempt(entry):
    if entry.get("attempt_id"):
        return entry["attempt_id"]
    identity = {k: entry.get(k) for k in ("name", "pane_id", "tab_id", "created_at", "report")}
    return "legacy-" + hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()[:16]


def validate_identity(state, run_id):
    if state["version"] != 1:
        raise ValueError("unsupported wait state version")
    if state["run_id"] != run_id:
        raise RunIdentityMismatch(
            f"directory wait state belongs to run {state['run_id']}, not {run_id}")


@contextmanager
def admission_source(path):
    """Name the authoritative file that refused directory admission."""
    try:
        yield
    except OSError as exc:
        raise type(exc)(f"{path}: {exc}") from exc
    except (ValueError, KeyError, TypeError) as exc:
        raise ValueError(f"{path}: {exc}") from exc


def is_ledger(value):
    return isinstance(value, dict) and "run_id" in value and isinstance(value.get("created"), list)


def admit_ledger(ledger_path, ledger, claim=False):
    """Under ledger.lock, refuse a different run before any worker allocation.

    The owner record covers arbitrary future ledger filenames. Discover legacy
    JSON ledgers and durable wait state without rewriting or recovering them.
    """
    directory = run_dir(ledger_path)
    run_id = ledger["run_id"] if ledger else None
    owners = []
    owner_path = directory / "run-owner.json"
    with admission_source(owner_path):
        owner = read_json(owner_path)
        if owner is not None:
            owners.append((owner["run_id"], f"{owner_path}; ledger {owner['created_file']}"))
    for name in ("wait-state.json", "wait-journal.json"):
        with admission_source(directory / name):
            value = read_json(directory / name)
            if value is not None:
                state = value["state"] if name == "wait-journal.json" else value
                if state["version"] != 1:
                    raise ValueError("unsupported wait state version")
                owners.append((state["run_id"], str(directory / name)))
    for path in directory.iterdir():
        if not path.is_file() or path.name in {
                "run-owner.json", "wait-state.json", "wait-journal.json",
                "events.jsonl", "wait.lock", "state.lock", "ledger.lock"}:
            continue
        # Known ledger names are authoritative, even when unreadable. Other
        # legacy names need a cheap header marker before full JSON parsing.
        named_ledger = path.name == "ledger.json" or path.name.endswith(("-ledger.json", ".ledger"))
        if not named_ledger:
            try:
                with path.open("rb") as fh:
                    header = fh.read(4096)
            except OSError:
                continue  # Unrelated unreadable files do not veto admission.
            if b'"run_id"' not in header or b'"created"' not in header:
                continue
        if named_ledger:
            with admission_source(path):
                value = read_json(path)
                if not is_ledger(value):
                    raise ValueError("expected ledger object with run_id and created list")
        else:
            try:
                value = read_json(path)
            except (OSError, ValueError):
                continue  # Markers in briefs/reports are only a discovery hint.
        if is_ledger(value):
            owners.append((value["run_id"], str(path)))
    for existing_id, source in owners:
        if existing_id != run_id:
            raise RunIdentityMismatch(
                f"directory belongs to run {existing_id} ({source}); selected ledger run is {run_id or 'new'}")
    if claim:
        if run_id is None:
            raise ValueError("cannot claim a directory without a ledger run_id")
        if owner is None:
            with admission_source(owner_path):
                atomic_json(owner_path, {
                    "run_id": run_id, "created_file": str(Path(ledger_path).absolute())})


def initial_state(run_id):
    return {"version": 1, "run_id": run_id, "last_seq": 0, "ack_seq": 0,
            "workers": {}, "open_questions": {}}


def event_log(directory, repair=False):
    path = Path(directory) / "events.jsonl"
    events = []
    try:
        with path.open("rb+" if repair else "rb") as fh:
            while True:
                position = fh.tell()
                line = fh.readline()
                if not line:
                    break
                if not line.endswith(b"\n"):
                    if repair:
                        fh.seek(position)
                        fh.truncate()
                        fh.flush()
                        os.fsync(fh.fileno())
                    break
                event = json.loads(line)
                if event["seq"] != len(events) + 1:
                    raise ValueError("event sequence is not contiguous")
                events.append(event)
    except FileNotFoundError:
        pass
    return events


def stored_state(directory, run_id):
    """Validate the authoritative state before recovery or reading event history."""
    directory = Path(directory)
    journal = read_json(directory / "wait-journal.json")
    state = journal["state"] if journal else read_json(directory / "wait-state.json", initial_state(run_id))
    validate_identity(state, run_id)
    return state, journal


def close_answered_questions(directory, state):
    """An answer record, independent of delivery, closes exactly its revision."""
    changed = False
    for answer in answers(directory, state["run_id"]):
        key = answer["question_key"]
        current = state["open_questions"].get(key)
        if current is not None and answer["question_event"] == current["event_id"]:
            del state["open_questions"][key]
            changed = True
    return changed


def snapshot(directory, run_id, *, reconcile_answers=True):
    """Disk-only consistent transaction view; does not repair or create files."""
    state, journal = stored_state(directory, run_id)
    events = event_log(directory)
    if journal:
        known = {e["event_id"] for e in events}
        events += [e for e in journal["events"] if e["event_id"] not in known]
    if reconcile_answers:
        close_answered_questions(directory, state)
    return state, events


def recover(directory):
    directory = Path(directory)
    journal_path = directory / "wait-journal.json"
    journal = read_json(journal_path)
    if journal is None:
        return
    events = event_log(directory, repair=True)
    known = {e["event_id"] for e in events}
    missing = [e for e in journal["events"] if e["event_id"] not in known]
    with (directory / "events.jsonl").open("a", encoding="utf-8") as fh:
        for event in missing:
            if event["seq"] != len(events) + 1:
                raise ValueError("journal/event sequence mismatch")
            fh.write(json.dumps(event, ensure_ascii=False) + "\n")
            events.append(event)
        fh.flush()
        os.fsync(fh.fileno())
    atomic_json(directory / "wait-state.json", journal["state"])
    journal_path.unlink()
    sync_dir(directory)


def commit(directory, state, events):
    """Publish intent, persist events, then advance cursors/ack/questions."""
    directory = Path(directory)
    atomic_json(directory / "wait-journal.json", {"state": state, "events": events})
    recover(directory)


def load(directory, run_id):
    # Validate before journal recovery: a wrong-ledger call must not mutate state.
    stored_state(directory, run_id)
    recover(directory)
    state, events = snapshot(directory, run_id, reconcile_answers=False)
    if state["last_seq"] != len(events):
        raise ValueError("state/event sequence mismatch; preserve files for inspection")
    if close_answered_questions(directory, state):
        commit(directory, state, [])
    return state, events


def answers(directory, run_id):
    values = []
    for path in sorted(Path(directory).glob("answer-*.json")):
        value = read_json(path)
        if (not isinstance(value, dict) or value.get("run_id") != run_id
                or path.name != f"answer-{value.get('answer_id')}.json"
                or type(value.get("sequence")) is not int or value["sequence"] < 1
                or not all(isinstance(value.get(k), str) for k in
                           ("answer_id", "answer", "question_key", "question_event", "attempt_id", "question_kind"))):
            raise ValueError(f"invalid answer record: {path}")
        values.append(value)
    return sorted(values, key=lambda a: (a["question_key"], a["sequence"]))


def record_answer(directory, run_id, question, text):
    """Under state.lock, commit exact caller input before any pane send."""
    sequence = 1 + max((a["sequence"] for a in answers(directory, run_id)
                        if a["question_key"] == question["question_key"]), default=0)
    value = {"run_id": run_id, "answer_id": uuid.uuid4().hex, "answer": text,
             "sequence": sequence,
             "question_key": question["question_key"], "question_event": question["event_id"],
             "attempt_id": question["attempt_id"], "question_kind": question["kind"],
             "recorded_at": C.now_iso()}
    atomic_json(Path(directory) / f"answer-{value['answer_id']}.json", value)
    return value


def answer_prompt(value):
    return (f"Answer id: {value['answer_id']}\nQuestion key: {value['question_key']}\n"
            "An answer id already applied is acknowledged and not applied twice.\n"
            "Exact answer text follows:\n" + value["answer"])


def close_question(directory, run_id, key, event_id):
    with lock(Path(directory) / "state.lock"):
        state, _ = load(directory, run_id)
        current = state["open_questions"].get(key)
        if current is None:
            return  # idempotent close
        if current["event_id"] != event_id:
            raise ValueError("a newer question occupies this key; old answer cannot close it")
        del state["open_questions"][key]
        commit(directory, state, [])


def emit_batch(verb, result, directory):
    """No lossy event reduction: a full batch or explicit immutable detail pointer."""
    envelope = {"id": f"herdr-ops:{verb}", "result": result}
    full = json.dumps(envelope, ensure_ascii=False, separators=(",", ":")) + "\n"
    if len(full.encode()) <= C.STDOUT_CAP:
        C.emit_result(verb, result)
    path = Path(directory) / f"detail-{verb}-{uuid.uuid4().hex}.json"
    atomic_json(path, envelope)  # fail before printing an apparently complete batch
    C.emit_result(verb, {"kind": result.get("kind", "pending"), "overflow": True,
                        "detail_path": str(path), "event_count": len(result.get("events", [])),
                        "last_seq": result.get("last_seq"), "events": []})


JUDGMENTS_HEADING = ("Lane review judgments (the main session's, and the owner's answers to its questions; "
                     "they accumulate and each still stands). Follow them where they settle a point:\n")


def lane_judgments(path):
    """Every judgment the controller kept for this lane (docs/specs/lane-review.md Finished 4)."""
    if not path:
        return []
    try:
        record = json.loads(Path(path).expanduser().read_text(encoding="utf-8"))
    except FileNotFoundError:
        return []
    return [entry for entry in record.get("judgments", []) if entry.get("judgment")]


def judgments_text(judgments):
    return JUDGMENTS_HEADING + "\n".join(
        f"- cycle {j.get('cycle')} ({j.get('by', 'session')}, item {j.get('item')}): {j['judgment']}"
        for j in judgments) + "\n"
