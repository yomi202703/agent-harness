from __future__ import annotations

import os
from pathlib import Path

import board_store as B

Refused = B.Refused


def caller_key(caller: dict) -> str:
    if caller["kind"] == "inv":
        return B.inv_key(caller["repository"], caller["name"])
    if caller["kind"] == "worker":
        return B.worker_key(caller["repository"], caller["lane"], str(caller["round"]), caller["role"])
    raise Refused("a main session has no place on the board but to post into the thread of a work it started")


def work_of_lane(root, lane: str) -> str:
    import kept
    import records
    data = kept.load(Path(root), lane)
    if data and data.get("investigation"):
        return data["investigation"]
    try:
        row = next(each["row_id"] for each in records.lanes(Path(root)) if each["lane"] == lane)
    except (StopIteration, KeyError):
        return lane
    return work_of_row(root, row) or lane


def work_of_row(root, row: str | None) -> str | None:
    import json
    import kept
    if not row:
        return None
    for path in sorted((Path(root) / kept.EXPLORE).glob("*/status.json")):
        try:
            if json.loads(path.read_text(encoding="utf-8")).get("idea_row") == row:
                return path.parent.name
        except (OSError, ValueError):
            continue
    return None


def ensure_investigation_thread(directory, root, name: str) -> str:
    tid = B.open_thread(directory, root, name)
    with B.locked(directory, tid) as thread:
        B.add_investigation(thread, root, name)
        for key in linked_investigations(root, name):
            B.add_investigation(thread, key["repository"], key["name"])
    return tid


def linked_investigations(root, name: str) -> list[dict]:
    import investigation_links as L
    found = []
    try:
        partners = L.partners(Path(root), name)
    except (OSError, ValueError, L.LinksError):
        return found
    for other in partners:
        where, other_name = L.place(Path(root), other)
        found.append(dict(repository=os.path.realpath(where), name=other_name))
    return found


def ensure_lane_thread(directory, root, lane: str, row: str | None = None) -> str:
    work = work_of_lane(root, lane)
    tid = B.open_thread(directory, root, work, lane=lane, row=row)
    if work != lane:
        ensure_investigation_thread(directory, root, work)
    return tid


def thread_for(directory, caller: dict) -> str:
    if caller["kind"] == "inv":
        return ensure_investigation_thread(directory, caller["repository"], caller["name"])
    if caller["kind"] == "worker":
        return ensure_lane_thread(directory, caller["repository"], caller["lane"])
    raise Refused("a main session names the work with --thread")


def target_thread(directory, root, work: str, repository: str | None) -> str:
    where = Path(repository or root)
    tid = B.find(directory, where, work)
    if tid is None:
        raise Refused(f"no thread of {work!r} exists in {where}")
    return tid


def worker_recipients_changed(directory, root, lane: str, workers: list[dict]) -> None:
    tid = ensure_lane_thread(directory, root, lane)
    with B.locked(directory, tid) as thread:
        B.set_workers(thread, [dict(key=B.worker_key(root, lane, str(each["round"]), each["role"]),
                                    repository=os.path.realpath(root), lane=lane, round=str(each["round"]),
                                    role=each["role"], name=each.get("name")) for each in workers])


def post(directory, caller: dict, *, text: str, to: list[str] | None, work: str | None, repository: str | None,
         root: Path, is_main_of=lambda work: False) -> dict:
    text = (text or "").strip()
    if not text:
        raise Refused("post needs --text TEXT")
    if caller["kind"] == "main":
        if not work or not is_main_of(work):
            raise Refused("a main session posts only with --thread WORK, for a work it started")
        tid = target_thread(directory, root, work, repository)
        author, writer = "main", None
    else:
        writer = caller_key(caller)
        own = thread_for(directory, caller)
        tid = own if not work else target_thread(directory, root, work, repository)
        author = writer
    other = caller["kind"] != "main" and tid != own
    if other and caller["kind"] == "worker":
        raise Refused("a worker posts to the thread of its own work only")
    linked = None
    if other and caller["kind"] == "inv":
        linked = link_threads(directory, caller, tid)
    try:
        with B.locked(directory, tid) as thread:
            if thread is None:
                raise Refused("no such thread")
            if thread["closed_at"]:
                raise Refused(f"the thread of {thread['work']} is closed and takes no post")
            if writer is not None:
                if linked is not None:
                    B.add_investigation(thread, caller["repository"], caller["name"])
                if writer not in B.participant_keys(thread):
                    raise Refused("you are no participant of this thread now, so you read it but do not post")
            recipients = B.resolve_names(thread, to) if to else [key for key in B.participant_keys(thread)
                                                                    if key != writer]
            if writer is not None and writer in recipients:
                recipients.remove(writer)
            seq = B.write_text(thread, kind="post", author=author, body=text, recipients=recipients,
                               to=list(to or []))
            work_name = thread["work"]
    except Refused:
        if linked:
            take_back_link(linked)
        raise
    if linked:
        with B.locked(directory, own) as own_thread:
            B.add_investigation(own_thread, linked["there"], linked["other"])
    return dict(thread=work_name, seq=seq, recipients=[B.describe(each) for each in recipients],
                linked=bool(linked and linked.get("new")))


def link_threads(directory, caller: dict, tid: str) -> dict | None:
    import investigation_links as L
    thread = B.read_thread(directory, tid)
    if thread is None or not thread["inv"]:
        raise Refused("this thread is no investigation's, so no link is made")
    others = [each for each in thread["inv"]
              if (each["repository"], each["name"]) != (os.path.realpath(caller["repository"]), caller["name"])
              and each["name"] == thread["work"]]
    if not others:
        return None
    other = others[0]
    here = Path(caller["repository"])
    there = Path(other["repository"])
    new, both = False, None
    try:
        if L.same_root(here, there):
            with L.changing(here) as links:
                new = not any(L.matches(each, caller["name"], other["name"]) for each in links)
                L.put(links, caller["name"], other["name"])
        else:
            both = L.across(here, str(there))
            theirs = L.Foreign(both.other_line, other["name"])
            mine_ref = L.Foreign(both.own_line, caller["name"])
            with L.changing_many([(both.own, both.own_stat), (both.other, both.other_stat)]) as held:
                new = not any(L.matches(each, caller["name"], theirs) for each in held.of(both.own))
                L.put(held.of(both.own), caller["name"], theirs)
                L.put(held.of(both.other), other["name"], mine_ref)
    except (OSError, ValueError) as error:
        raise Refused(f"the link was not made, so nothing is written: {error}") from error
    return dict(here=here, there=there, name=caller["name"], other=other["name"], new=new, both=both)


def take_back_link(linked: dict) -> None:
    import investigation_links as L
    if not linked.get("new"):
        return
    both = linked["both"]
    try:
        if both is None:
            with L.changing(linked["here"]) as links:
                links[:] = [each for each in links if not L.matches(each, linked["name"], linked["other"])]
            return
        theirs = L.Foreign(both.other_line, linked["other"])
        mine = L.Foreign(both.own_line, linked["name"])
        with L.changing_many([(both.own, both.own_stat), (both.other, both.other_stat)]) as held:
            own, other = held.of(both.own), held.of(both.other)
            own[:] = [each for each in own if not L.matches(each, linked["name"], theirs)]
            other[:] = [each for each in other if not L.matches(each, linked["other"], mine)]
    except (OSError, ValueError):
        pass


def pending_item_of(thread: dict, item: str) -> dict:
    found = B.pending_items(thread).get(item)
    if found is None:
        raise Refused(f"{item!r} is no pending item of the thread of {thread['work']}, so nothing is changed")
    return found


def up(directory, caller: dict, *, text: str, item: str | None) -> dict:
    if caller["kind"] == "main":
        raise Refused("a main session answers items and does not use `up`")
    text = (text or "").strip()
    if not text:
        raise Refused("up needs --text TEXT")
    tid = thread_for(directory, caller)
    writer = caller_key(caller)
    with B.locked(directory, tid) as thread:
        if thread["closed_at"]:
            raise Refused(f"the thread of {thread['work']} is closed and takes no `up`")
        if writer not in B.participant_keys(thread):
            raise Refused("you are no participant of this thread now, so you read it but do not use `up`")
        if item is None:
            return dict(thread=thread["work"], tid=tid, request=dict(
                kind="board-up", repository=thread["repository"], work=thread["work"], tid=tid, author=writer,
                text=text, lane=caller.get("lane") or (thread["lanes"] or [None])[-1], row=thread.get("row")))
        found = pending_item_of(thread, item)
        add_to_record(thread["repository"], item, dict(at=B.now(), author=B.describe(writer), text=text))
        found.setdefault("additions", []).append(dict(at=B.now(), author=writer, text=text))
        recipients = [] if found.get("recipient") != "kept" else [
            each["key"] for each in thread["inv"] if each["name"] == thread["work"] and each["key"] != writer]
        B.write_text(thread, kind="addition", author=writer, body=f"Addition to item {item}:\n{text}",
                     recipients=recipients, item=item)
        return dict(thread=thread["work"], tid=tid, addition=item, request=dict(
            kind="board-addition", repository=thread["repository"], work=thread["work"], tid=tid, item=item,
            author=writer, text=text, recipient=found.get("recipient")))


def add_to_record(root, identity: str, addition: dict) -> None:
    import records as R
    import todo_v3 as V
    home = R.main_checkout(Path(root))
    addition = dict(addition, text=addition["text"].replace(str(Path.home()) + "/", "~/"))
    with V.queue_lock(home):
        if any(record.get("input") == identity for directory in (R.INPUT_ANSWERS, R.INPUT_WITHDRAWALS)
               for _, record in R.listing(home, directory)):
            raise Refused(f"item {identity} is answered or withdrawn, so nothing is changed")
        for path in R.files(home, R.INPUT_ITEMS):
            record = R.read(path)
            if record.get("id") != identity:
                continue
            if not path.is_relative_to(home / R.STORE):
                raise Refused(f"item {identity} is no longer kept in the record store, so nothing is changed")
            record.setdefault("additions", []).append(addition)
            R.refuse_home(record)
            R.replace_whole(path, R.dump(record))
            return
    raise Refused(f"item {identity} has no record, so nothing is changed")


def thread_of_item(directory, root, item: dict) -> str | None:
    evidence = item.get("evidence") if isinstance(item.get("evidence"), dict) else {}
    if evidence.get("tid") and B.read_thread(directory, evidence["tid"]) is not None:
        return evidence["tid"]
    lane = item.get("lane")
    work = work_of_lane(root, lane) if lane else work_of_row(root, (item.get("rows") or [None])[0])
    return B.find(directory, root, work) if work else None


def correctable(directory, root, item: dict) -> bool:
    tid = thread_of_item(directory, root, item)
    thread = B.read_thread(directory, tid) if tid else None
    return bool(thread and not thread["closed_at"] and item["id"] in thread["items"])


def system_text(root, name: str, *, kind: str, body: str) -> int | None:
    directory = B.state_directory()
    tid = ensure_investigation_thread(directory, root, name)
    with B.locked(directory, tid) as thread:
        return B.write_text(thread, kind=kind, author="system", body=body,
                            recipients=[B.inv_key(root, name)])


def agent_alive(root, name: str) -> bool:
    import kept
    status = kept.status_of(Path(root), name)
    herdr = status.get("herdr") or {}
    return bool(status) and status.get("agent_state") != "ended" and bool(herdr.get("ledger") or herdr.get("host_agent"))


def agent_key(thread: dict) -> str | None:
    work = thread["work"]
    if work in thread["lanes"] and not any(each["name"] == work for each in thread["inv"]):
        return None
    return B.inv_key(thread["repository"], work) if agent_alive(thread["repository"], work) else None


def record_merge(directory, root, lane: str, merge: str) -> None:
    import investigation_links as L
    tid = ensure_lane_thread(directory, root, lane)
    with B.locked(directory, tid) as thread:
        work = thread["work"]
        agent = agent_key(thread)
        B.write_text(thread, kind="merge", author="system", recipients=[agent] if agent else [],
                     once=f"merge:{lane}", body=f"The PR of lane {lane} of {work} is merged ({merge[:12]}).")
    if work == lane:
        return
    try:
        partners = L.partners(Path(root), work)
    except (OSError, ValueError, L.LinksError):
        return
    for other in partners:
        where, name = L.place(Path(root), other)
        linked = B.find(directory, where, name)
        found = B.read_thread(directory, linked) if linked else None
        if found is None or found["closed_at"]:
            continue
        with B.locked(directory, linked) as found:
            agent = agent_key(found)
            across = "" if L.same_root(root, where) else f", of the repository {os.path.realpath(root)},"
            B.write_text(found, kind="merge", author="system", recipients=[agent] if agent else [],
                         once=f"merge:{os.path.realpath(root)}:{work}:{lane}",
                         body=(f"The PR of lane {lane} of {work}{across} is merged ({merge[:12]}), and {work} is "
                               "linked with your investigation."))
