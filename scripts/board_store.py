from __future__ import annotations

from contextlib import contextmanager
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import time

BOARD = "board"
PAGE_TEXTS = 20
PAGE_CHARS = 24000
LEASE_SECONDS = 30
FIRST_NOTICE_SECONDS = 30
LAST_NOTICE_SECONDS = 3600


class Refused(ValueError):
    pass


def state_directory() -> Path:
    return Path(os.environ.get("AGENT_SUPERVISOR_STATE_DIR",
                               "~/.local/state/agent-harness/supervisor")).expanduser().resolve()


def board_dir(directory=None) -> Path:
    path = Path(directory or state_directory()) / BOARD
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    return path


def now() -> float:
    return time.time()


def thread_id(repository, work: str) -> str:
    digest = hashlib.sha256(f"{os.path.realpath(repository)}\0{work}".encode()).hexdigest()[:10]
    return f"{re.sub(r'[^A-Za-z0-9._-]+', '-', work)[:60]}-{digest}"


def inv_key(repository, name: str) -> str:
    return f"inv|{os.path.realpath(repository)}|{name}"


def worker_key(repository, lane: str, round_: str, role: str) -> str:
    return f"worker|{os.path.realpath(repository)}|{lane}|{round_}|{role}"


def describe(key: str) -> str:
    kind, *parts = key.split("|")
    if kind == "inv":
        return f"investigation {parts[1]}"
    return f"the {parts[3]} of round {parts[2]} of lane {parts[1]}"


def key_parts(key: str) -> dict:
    kind, *parts = key.split("|")
    if kind == "inv":
        return dict(kind=kind, repository=parts[0], name=parts[1])
    return dict(kind=kind, repository=parts[0], lane=parts[1], round=parts[2], role=parts[3])


def path_of(directory, tid: str) -> Path:
    return board_dir(directory) / f"{tid}.json"


def read_thread(directory, tid: str) -> dict | None:
    try:
        return json.loads(path_of(directory, tid).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None


def write_atomically(path: Path, value) -> None:
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    os.replace(temporary, path)


@contextmanager
def lock(directory, name: str):
    with (board_dir(directory) / f"{name}.lock").open("a") as stream:
        fcntl.flock(stream, fcntl.LOCK_EX)
        yield


@contextmanager
def locked(directory, tid: str):
    with lock(directory, tid):
        thread = read_thread(directory, tid)
        before = json.dumps(thread, sort_keys=True)
        yield thread
        if thread is not None and json.dumps(thread, sort_keys=True) != before:
            write_atomically(path_of(directory, tid), thread)


def all_ids(directory=None) -> list[str]:
    return sorted(path.stem for path in board_dir(directory).glob("*.json") if not path.name.startswith("."))


def open_thread(directory, repository, work: str, *, lane: str | None = None, row: str | None = None) -> str:
    tid = thread_id(repository, work)
    with lock(directory, tid):
        thread = read_thread(directory, tid)
        before = json.dumps(thread, sort_keys=True)
        if thread is None:
            thread = dict(id=tid, repository=os.path.realpath(repository), work=work, opened_at=now(), closed_at=None,
                          lanes=[], row=row, inv=[], workers=[], former=[], texts=[], items={}, keys=[], links=[],
                          logged=[])
        if lane and lane not in thread["lanes"]:
            thread["lanes"].append(lane)
        if row and not thread.get("row"):
            thread["row"] = row
        if json.dumps(thread, sort_keys=True) != before:
            write_atomically(path_of(directory, tid), thread)
    return tid


def find(directory, repository, work: str) -> str | None:
    here = os.path.realpath(repository)
    first = thread_id(here, work)
    if read_thread(directory, first) is not None:
        return first
    for tid in all_ids(directory):
        thread = read_thread(directory, tid)
        if thread and thread["repository"] == here and work in thread["lanes"]:
            return tid
    return None


def add_investigation(thread: dict, repository, name: str) -> str:
    key = inv_key(repository, name)
    if not any(each["key"] == key for each in thread["inv"]):
        thread["inv"].append(dict(key=key, repository=os.path.realpath(repository), name=name))
    if key in thread["former"]:
        thread["former"].remove(key)
    return key


def set_workers(thread: dict, workers: list[dict]) -> None:
    wanted = {each["key"]: each for each in workers}
    for each in thread["workers"]:
        if each["key"] not in wanted and each["key"] not in thread["former"]:
            thread["former"].append(each["key"])
    known = {each["key"] for each in thread["workers"]}
    for key, each in wanted.items():
        if key not in known:
            thread["workers"].append(each)
        if key in thread["former"]:
            thread["former"].remove(key)


def participants(thread: dict) -> list[dict]:
    active = [each for each in thread["workers"] if each["key"] not in thread["former"]]
    return [*[each for each in thread["inv"] if each["key"] not in thread["former"]], *active]


def participant_keys(thread: dict) -> list[str]:
    return [each["key"] for each in participants(thread)]


def names_of(each: dict) -> set[str]:
    if "role" in each:
        return {each["name"], f"{each['lane']}:{each['round']}:{each['role']}"} if each.get("name") else {
            f"{each['lane']}:{each['round']}:{each['role']}"}
    return {each["name"]}


def resolve_names(thread: dict, names: list[str]) -> list[str]:
    keys = []
    for name in names:
        found = [each["key"] for each in participants(thread) if name in names_of(each)]
        if not found:
            raise Refused(f"{name!r} is no participant of the thread of {thread['work']}, so nothing is written")
        keys += [key for key in found if key not in keys]
    return keys


def write_text(thread: dict, *, kind: str, author: str, body: str, recipients: list[str], once: str | None = None,
               item: str | None = None, **fields) -> int | None:
    if once is not None:
        if once in thread["keys"]:
            return None
        thread["keys"].append(once)
    seq = len(thread["texts"]) + 1
    thread["texts"].append(dict(seq=seq, at=now(), kind=kind, author=author, body=body,
                                recipients=list(dict.fromkeys(recipients)), read_by=[], item=item, **fields))
    return seq


def pending_items(thread: dict) -> dict:
    return {identity: each for identity, each in thread["items"].items() if each["state"] == "pending"}


def can_close(thread: dict) -> bool:
    return not pending_items(thread)


def close(directory, tid: str) -> bool:
    with locked(directory, tid) as thread:
        if thread is None or thread["closed_at"]:
            return bool(thread)
        if not can_close(thread):
            return False
        thread["closed_at"] = now()
    return True


def rendered(thread: dict, text: dict) -> str:
    who = "the Supervisor" if text["author"] == "system" else (
        "the main session" if text["author"] == "main" else describe(text["author"]))
    head = f"#{text['seq']} {time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(text['at']))} {text['kind']} by {who}"
    if text.get("item"):
        head += f" (item {text['item']})"
    return f"{head}\n{text['body'].rstrip()}"


def shown_page(thread: dict, recipient: str) -> tuple[str, list[dict]]:
    head = (f"Thread of {thread['work']} ({thread['repository']}), "
            f"{'closed' if thread['closed_at'] else 'open'}; lanes: {', '.join(thread['lanes']) or 'none'}")
    pending = pending_items(thread)
    lines = [head, "Pending items: " + ("; ".join(f"{identity} ({each['type']}, for {each['recipient']})"
                                                  for identity, each in pending.items()) if pending else "none")]
    chosen, size = [], 0
    for text in reversed(thread["texts"]):
        length = len(text["body"]) + 200
        if chosen and (len(chosen) >= PAGE_TEXTS or size + length > PAGE_CHARS):
            break
        chosen.append(text)
        size += length
    chosen.reverse()
    if len(chosen) < len(thread["texts"]):
        lines.append(f"({len(thread['texts']) - len(chosen)} earlier texts are not shown on this page)")
    seen = [dict(thread=thread["id"], seq=text["seq"]) for text in chosen
            if recipient in text["recipients"] and recipient not in text["read_by"]]
    return "\n".join(lines + [""] + [rendered(thread, each) for each in chosen]), seen


def lease_path(directory, recipient: str) -> Path:
    return board_dir(directory) / f".lease-{hashlib.sha256(recipient.encode()).hexdigest()[:16]}.json"


def unread(directory, recipient: str, tids: list[str] | None = None) -> list[tuple[str, dict, dict]]:
    found = []
    for tid in tids or all_ids(directory):
        thread = read_thread(directory, tid)
        if thread is None:
            continue
        found += [(tid, thread, text) for text in thread["texts"]
                  if recipient in text["recipients"] and recipient not in text["read_by"]
                  and recipient not in text.get("logged", [])]
    return sorted(found, key=lambda each: (each[2]["at"], each[0], each[2]["seq"]))


def page(directory, recipient: str, token: str, reader=None, alive=lambda reader: True) -> dict:
    with lock(directory, "leases"):
        held = lease_path(directory, recipient)
        try:
            current = json.loads(held.read_text(encoding="utf-8"))
        except (FileNotFoundError, ValueError):
            current = None
        if (current and current["until"] > now() and current["token"] != token
                and (current.get("reader") is None or alive(current["reader"]))):
            raise Refused("another read of yours is running, so run `board read --unread` again when it has ended")
        found = unread(directory, recipient)
        chosen, size = [], 0
        for tid, thread, text in found:
            length = len(text["body"]) + 200
            if chosen and (len(chosen) >= PAGE_TEXTS or size + length > PAGE_CHARS):
                break
            chosen.append((tid, thread, text))
            size += length
        if chosen:
            write_atomically(held, dict(token=token, until=now() + LEASE_SECONDS, reader=reader))
    return dict(texts=[dict(thread=tid, work=thread["work"], seq=text["seq"], text=rendered(thread, text))
                       for tid, thread, text in chosen],
                more=len(found) > len(chosen))


def acknowledge(directory, recipient: str, token: str, done: list[dict]) -> int:
    count = 0
    for each in done:
        with locked(directory, each["thread"]) as thread:
            if thread is None:
                continue
            for text in thread["texts"]:
                if text["seq"] == each["seq"] and recipient in text["recipients"] and recipient not in text["read_by"]:
                    text["read_by"].append(recipient)
                    count += 1
    with lock(directory, "leases"):
        held = lease_path(directory, recipient)
        try:
            if json.loads(held.read_text(encoding="utf-8")).get("token") == token:
                held.unlink()
        except (FileNotFoundError, ValueError):
            pass
    notices = Notices(directory)
    notices.reset(recipient)
    return count


class Notices:

    def __init__(self, directory):
        self.directory = directory
        self.path = board_dir(directory) / ".notices.json"

    def load(self) -> dict:
        try:
            return json.loads(self.path.read_text(encoding="utf-8"))
        except (FileNotFoundError, ValueError):
            return {}

    def change(self, function) -> None:
        with lock(self.directory, "notices"):
            data = self.load()
            function(data)
            write_atomically(self.path, data)

    def reset(self, recipient: str) -> None:
        def change(data):
            held = data.get(recipient)
            if held:
                held.update(at=0, interval=FIRST_NOTICE_SECONDS)
        self.change(change)

    def touch(self, recipient: str) -> None:
        def change(data):
            held = data.setdefault(recipient, dict(at=0, interval=FIRST_NOTICE_SECONDS))
            held["interval"] = min(max(held.get("interval", FIRST_NOTICE_SECONDS), FIRST_NOTICE_SECONDS) * 2,
                                   LAST_NOTICE_SECONDS) if held.get("at") else FIRST_NOTICE_SECONDS
            held["at"] = now()
        self.change(change)

    def due(self, recipient: str) -> bool:
        held = self.load().get(recipient) or {}
        return now() - held.get("at", 0) >= held.get("interval", FIRST_NOTICE_SECONDS)

    def moved_told(self, recipient: str, move: str) -> bool:
        return (self.load().get(recipient) or {}).get("moved_told") == move

    def tell_moved(self, recipient: str, move: str) -> None:
        def change(data):
            data.setdefault(recipient, dict(at=0, interval=FIRST_NOTICE_SECONDS))["moved_told"] = move
        self.change(change)


def recipients_with_unread(directory) -> dict[str, list[str]]:
    found: dict[str, list[str]] = {}
    for tid in all_ids(directory):
        thread = read_thread(directory, tid)
        for text in (thread or {}).get("texts", []):
            for recipient in text["recipients"]:
                if recipient not in text["read_by"] and recipient not in text.get("logged", []):
                    threads = found.setdefault(recipient, [])
                    if tid not in threads:
                        threads.append(tid)
    return found


def notice_text(directory, recipient: str, tids: list[str]) -> str:
    names = []
    for tid in tids:
        thread = read_thread(directory, tid)
        if thread:
            names.append(thread["work"])
    return (f"[board] You have unread texts on the board, in the thread of {', '.join(names)}. Read them with "
            f"`~/harness/agent-harness/scripts/board read --unread`.")


def log_unread(directory, thread: dict, text: dict, recipient: str) -> None:
    line = json.dumps(dict(at=now(), thread=thread["work"], repository=thread["repository"], seq=text["seq"],
                           recipient=describe(recipient), recipient_key=recipient), ensure_ascii=False)
    with lock(directory, "unread-log"):
        with (board_dir(directory) / "unread.log").open("a", encoding="utf-8") as stream:
            stream.write(line + "\n")
    text.setdefault("logged", []).append(recipient)


def sweep(directory, gone) -> list[str]:
    deleted = []
    for tid in all_ids(directory):
        with locked(directory, tid) as thread:
            if thread is None or not thread["closed_at"]:
                continue
            for text in thread["texts"]:
                for recipient in text["recipients"]:
                    if recipient not in text["read_by"] and recipient not in text.get("logged", []) and gone(recipient):
                        log_unread(directory, thread, text, recipient)
            settled = all(recipient in text["read_by"] or recipient in text.get("logged", [])
                          for text in thread["texts"] for recipient in text["recipients"])
        if settled:
            with lock(directory, tid):
                path_of(directory, tid).unlink(missing_ok=True)
            deleted.append(tid)
    return deleted
