#!/usr/bin/env python3
"""Allocate TODO ids and write queue rows or their mutable state.

A row id is t-ah-YYYYMMDD-HHMMSS (d-ah-20261006-210203, replaced by
d-ah-20261007-021526), taken from the clock
at the moment of writing, for the reason `new_decision.py` gives for decision
ids: an id read now and used later is a race. Two worktrees of one repository
each have their own queue file and meet only at merge, so inside git the id is
first claimed in `<git common dir>/todo-ids` with O_EXCL, which every worktree
shares, and a taken second steps to the next one. Outside git there is no
second worktree and the claim is skipped. An id already in the queue, or in
TODO.done.jsonl beside it, is taken as well, whatever the claim directory says.

Usage, from anywhere:

    python3 scripts/new_todo.py add [--queue docs/TODO.jsonl] [--quote-file PATH --quote TEXT] < row.json
    python3 scripts/new_todo.py backfill [--queue docs/TODO.jsonl]
    python3 scripts/new_todo.py update --id ROW [--queue docs/TODO.jsonl] < changes.json
    python3 scripts/new_todo.py renew --id ROW [--queue docs/TODO.jsonl] <<< '{"kept": "why"}'
    python3 scripts/new_todo.py drop --id ROW [--queue docs/TODO.jsonl] <<< '{"reason": "won't do (d-...)"}'

`add` reads one JSON object without an `id` on stdin, refuses a queue with no
policy file beside it (there an id is an unexpected key), puts the allocated id
first, validates the queue as it would stand with the row appended (policy
included, so a row with no `decision` is refused where the policy requires
one), and writes rows sorted by (p, id). A refused row costs nothing but the
claimed second. The id is printed on stdout.

A row's quotation (d-ah-20261007-111159) is given with `--quote-file PATH
--quote TEXT`, written as `quote`, and checked by check_todo.quote_problem, the
validator's own check. A row of an adopted queue whose policy holds
`quote_from` is refused without one where check_todo.quote_applies says the
rule applies; where it does not, a given quotation is written unchecked, as
check_todo.py leaves it. A row with `origin` naming a row of the queue, or a
swept row of TODO.done.jsonl, inherits that row's quote unless one is given;
the stdin row may carry `quote` itself instead of the flags, never both. A unit's initial rows (no `origin`) may be several:
each after the first lists the unit's previous initial row in `depends_on`
(check_todo.admission_problem); every other further row carries `origin`.

A v2 row is written with `checked` set to today. `renew` records that a row
is still needed: it reads exactly `{"kept": "..."}`,
refuses a missing or blank reason and a done row, and sets `checked` to today
and `kept` to the reason, through the same receipt as `update`. `update` never
writes `checked` or `kept`.

`drop` is the one way a row becomes `dropped` (d-ah-20261011-142414): it reads
exactly `{"reason": "..."}`, refuses a blank reason, one naming no decision unit
(d-...) that exists under the queue's decisions/units, and a row that is done or
already dropped, then sets status `dropped` and `reason`, through the same
receipt as `update`. `update` and `renew` refuse a dropped row, and `add` and
`update` never write `dropped`. Inside git a row HEAD holds as dropped is
frozen as committed too, so no write goes through while the working file has
changed it, receipt or not; outside git the file's prior content decides.

A `depends_on` entry, written by `add` or `update`, is a row id or
`lane:<name>` (d-ah-20261011-135836); any other entry, and an entry that
closes a `depends_on` cycle among rows (d-ah-20261011-151827), is refused by
the same queue validation, so nothing is written.

`move` is the writer of a sweep (d-ah-20261013-122756): run_todo_done.py
hands it lines of the queue, which it appends byte for byte to the end of
TODO.done.jsonl, then writes the queue without them, recording the receipt
the staged guard asks of a move. It refuses as `write_queue` does when the
queue holds unscripted changes or changed while the move was prepared.

`backfill` is the one-time step that turns the policy on: it gives every
id-less row an id whose timestamp is the commit that first added that row (the
earliest commit whose queue holds the row's body), stepping forward past a
second another row already took, and writes `TODO.policy.json` beside the
queue listing exactly those ids as grandfathered. A row no commit holds yet
takes the current time. It refuses to run where a policy file already exists,
because the grandfathered list is fixed once written.
"""

from __future__ import annotations

import argparse
import errno
import json
import os
import subprocess
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import check_todo

PREFIX = "t-ah-"
CLAIMS = "todo-ids"
# A queue somehow full of future-dated ids fails loudly rather than spinning;
# concurrent sessions need one or two steps.
MAX_STEPS = 120


def claim_dir(directory: Path) -> Path | None:
    """Where row ids are claimed across worktrees: `<git common dir>/todo-ids`.

    Mirrors `new_decision.claim_dir`, which names its own directory. None
    outside git.
    """
    try:
        done = subprocess.run(
            ("git", "-C", str(directory), "rev-parse", "--git-common-dir"),
            capture_output=True, text=True, check=False)
    except OSError:
        return None
    if done.returncode != 0 or not done.stdout.strip():
        return None
    claims = Path(directory, done.stdout.strip()).resolve() / CLAIMS
    claims.mkdir(exist_ok=True)
    return claims


def row_id(stamp: datetime) -> str:
    return f"{PREFIX}{stamp:%Y%m%d-%H%M%S}"


def claim(claims: Path | None, taken: set[str], start: datetime) -> str:
    """The first id from `start` that is neither in `taken` nor claimed."""
    for step in range(MAX_STEPS):
        candidate = row_id(start + timedelta(seconds=step))
        if candidate in taken:
            continue
        if claims is not None:
            try:
                os.close(os.open(claims / candidate,
                                 os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644))
            except OSError as error:
                if error.errno != errno.EEXIST:
                    raise
                continue
        return candidate
    raise SystemExit(
        f"no free id within {MAX_STEPS}s of {start:%Y-%m-%d %H:%M:%S}")


def queue_ids(text: str) -> set[str]:
    return set(check_todo._rows_by_id(text))


def compose(row_id_value: str, row: dict) -> str:
    """The row as one line, the id first."""
    return json.dumps({"id": row_id_value, **row}, ensure_ascii=False)


def sorted_queue(text: str) -> str:
    """Write validated rows by priority then oldest id, preserving each line."""
    def rank(line: str) -> tuple[int, str]:
        row = json.loads(line)
        return row["p"], row["id"]
    chunks = sorted(text.splitlines(keepends=True), key=rank)
    return "".join(chunk if chunk.endswith("\n") or index == len(chunks) - 1
                   else chunk + "\n" for index, chunk in enumerate(chunks))


def write_queue(queue: Path, before: str, after: str) -> None:
    """Atomically write sorted rows and authorise these lines at commit.

    This is a cooperative commit guard, not a boundary against a caller who
    can forge files in .git. A previous manual change cannot acquire a receipt
    merely by asking the script for another update.
    """
    if check_todo.queue_shape(before) == "v3" or check_todo.queue_shape(after) == "v3":
        raise SystemExit("v3 writes use todo_v3.py controller operations; reviewer ok alone cannot complete work")
    head = _scripted_head(queue, before)
    policy, problem = check_todo.load_policy(queue.parent)
    if problem:
        raise SystemExit(problem)
    swept = check_todo.read_done(queue)
    result = check_todo.check_text(queue, after, policy, swept)
    if result.returncode:
        raise SystemExit("\n".join(result.errors + result.violations))
    after = sorted_queue(after)
    # Refuse immutable changes, removals and adoption rollback before writing.
    head_rows, after_rows = check_todo._rows_by_id(head or ""), check_todo._rows_by_id(after)
    view = check_todo.git_view(queue)
    moved, problem = check_todo.moved_lines(view.head_done, swept)
    if problem:
        raise SystemExit(problem)
    moved_text = swept[len(view.head_done or ""):]
    if moved_text and view.head_done and not view.head_done.endswith("\n"):
        moved_text = moved_text[1:]
    moved_rows = check_todo._rows_by_id(moved_text)
    if moved:
        if not check_todo.has_move_receipt(queue, view, before, swept):
            raise SystemExit("swept rows have no move receipt; nothing was written")
        separator = "\n" if before and not before.endswith("\n") else ""
        before_move = before + separator + moved_text
        if (check_todo.unordered_lines(before_move) != check_todo.unordered_lines(head)
                and not check_todo.has_write_receipt(queue, head, before_move)):
            raise SystemExit("swept rows have unscripted changes; nothing was written")
        after_rows = {**moved_rows, **after_rows}
    # An uncommitted sweep's rows are still the queue's before this write, so
    # a dropped or done row it moved is judged where it now stands.
    before_rows = {**moved_rows, **check_todo._rows_by_id(before)}
    for key, row in before_rows.items():
        if row.get("status") == "done" and after_rows.get(key, {}).get("status") != "done":
            raise SystemExit(f"done row {key} is final; a returning defect is a new row")
        if row.get("status") == "dropped" and after_rows.get(key) != row:
            raise SystemExit(f"dropped row {key} is final; work that comes back is "
                             "a new row with origin naming it")
    for key, row in head_rows.items():
        if key not in after_rows:
            raise SystemExit(f"v2 row {key} must be retained")
        expected = check_todo.migrated(row) if check_todo.queue_shape(head or "") == "legacy" else row
        if expected.get("status") == "done" and after_rows[key].get("status") != "done":
            raise SystemExit(f"done row {key} is final; a returning defect is a new row")
        # A row HEAD holds as dropped stays exactly as committed, even where
        # the working file reopened it under a receipt.
        if expected.get("status") == "dropped" and not (
                before_rows.get(key) == expected == after_rows[key]):
            raise SystemExit(f"dropped row {key} is final; work that comes back is "
                             "a new row with origin naming it")
        for field in check_todo.V2_IMMUTABLE:
            if expected.get(field) != after_rows[key].get(field):
                raise SystemExit(f"immutable field {field!r} of {key}; nothing was written")
    current = check_todo.read_utf8(queue) if queue.exists() else ""
    if current != before:
        raise SystemExit("queue changed while preparing write; retry")
    check_todo.record_write(queue, head, after)
    if moved:
        separator = "\n" if after and not after.endswith("\n") else ""
        check_todo.record_write(queue, head, after + separator + moved_text)
        check_todo.record_move(queue, view, after, swept)
    _replace(queue, after)


def _scripted_head(queue: Path, before: str) -> str | None:
    """HEAD's queue, once `before` is known to hold no unscripted change."""
    view = check_todo.git_view(queue)
    head = view.head_queue
    if view.undecodable_queue or view.undecodable_policy:
        raise SystemExit("queue git blobs cannot be evaluated")
    if (head is not None and
            check_todo.unordered_lines(before) != check_todo.unordered_lines(head)):
        migrated_rows = {key: check_todo.migrated(row)
                         for key, row in check_todo._rows_by_id(head).items()}
        migration = (check_todo.queue_shape(head) == "legacy" and
                     check_todo._rows_by_id(before) == migrated_rows)
        if not migration and not check_todo.has_write_receipt(queue, head, before):
            raise SystemExit("queue has unscripted changes; nothing was written")
    return head


def move(queue: Path, before: str, lines: list[str]) -> None:
    """Move `lines` of the queue, byte for byte and in the order given, to the
    end of TODO.done.jsonl, and write the queue without them."""
    held = before.splitlines()
    # Every reader splits lines as str.splitlines does; a line it would split
    # where "\n" does not could not move byte for byte.
    chunks = before.splitlines(keepends=True)
    if any(chunk.rstrip("\r\n") != line or
           chunk[len(line):] not in ("", "\n", "\r\n")
           for chunk, line in zip(chunks, held)):
        raise SystemExit("the queue holds a line break other than \\n; nothing was written")
    if not lines or any(line not in held for line in lines):
        raise SystemExit("a move takes lines the queue holds; nothing was written")
    leaving = set(lines)
    if lines != [line for line in held if line in leaving]:
        raise SystemExit("a move preserves queue order; nothing was written")
    rows = check_todo._rows_by_id(before)
    moving = set(check_todo._rows_by_id("\n".join(lines)))
    swept = check_todo.read_done(queue)
    for vine in check_todo.vines(before, swept):
        if moving.intersection(vine) and (
                not moving.issuperset(vine)
                or any(rows[row_id].get("status") not in check_todo.TERMINAL
                       for row_id in vine)):
            raise SystemExit("a move takes finished whole vines; nothing was written")
    if check_todo._git_line(queue.resolve().parent, "symbolic-ref", "-q", "--short", "HEAD") != "main":
        raise SystemExit("a vine moves only on branch main; nothing was written")
    head = _scripted_head(queue, before)
    after = "".join(chunk for line, chunk in zip(held, chunks) if line not in leaving)
    done = check_todo.done_path(queue)
    done_existed = done.exists()
    separator = "\n" if swept and not swept.endswith("\n") else ""
    swept_after = swept + separator + "".join(chunk for line, chunk in zip(held, chunks) if line in leaving)
    policy, problem = check_todo.load_policy(queue.parent)
    if problem:
        raise SystemExit(problem)
    original = check_todo.check_text(queue, before, policy, swept)
    if original.returncode:
        raise SystemExit("\n".join(original.errors + original.violations))
    result = check_todo.check_text(queue, after, policy, swept_after)
    if result.returncode:
        raise SystemExit("\n".join(result.errors + result.violations))
    current = check_todo.read_utf8(queue) if queue.exists() else ""
    if current != before:
        raise SystemExit("queue changed while preparing write; retry")
    if check_todo.read_done(queue) != swept:
        raise SystemExit("done file changed while preparing write; retry")
    check_todo.record_write(queue, head, after)
    check_todo.record_move(queue, check_todo.git_view(queue), after, swept_after)
    # The done file first: a stop between the two writes leaves a row in both
    # files, which the id check names, rather than in neither.
    try:
        _replace(done, swept_after)
        _replace(queue, after)
    except BaseException:
        # Restore the queue first, so a rollback failure leaves the archive
        # copy available. An ordinary write error leaves both inputs intact.
        if check_todo.read_utf8(queue) != before:
            _replace(queue, before)
        if done_existed:
            _replace(done, swept)
        else:
            done.unlink(missing_ok=True)
        raise


def update(queue: Path, row_id_value: str, changes: object, *, reviewer_ok: bool = False) -> None:
    """State/dependency update; v3 completion belongs to post-landing reconciliation."""
    import todo_v3
    if todo_v3.v3_queue(queue):
        try:
            todo_v3.update(todo_v3.queue_root(queue), row_id_value, changes)
        except todo_v3.V3Error as error:
            raise SystemExit(str(error)) from error
        return
    if not isinstance(changes, dict) or not changes or set(changes) - check_todo.UPDATE_FIELDS:
        raise SystemExit("updates hold only status, reason and depends_on; "
                         "checked and kept are written by renew")
    if changes.get("status") == "done" and not reviewer_ok:
        raise SystemExit("only run_todo_done.py --reviewer-ok may set status done")
    if changes.get("status") == "dropped":
        raise SystemExit("status dropped is written by drop, with a reason naming its unit")
    before, rows, match = _one_row(queue, row_id_value)
    if match.get("status") == "done" and changes.get("status", "done") != "done":
        raise SystemExit(f"done row {row_id_value} is final; a returning defect is a new row")
    _refuse_dropped(row_id_value, match)
    match.update(changes)
    after = "".join(
        json.dumps(match, ensure_ascii=False) + ("\r\n" if chunk.endswith("\r\n") else "\n")
        if json.loads(chunk).get("id") == row_id_value else chunk
        for chunk in before.splitlines(keepends=True))
    write_queue(queue, before, after)


def renew(queue: Path, row_id_value: str, changes: object, today: date) -> None:
    """V2 renewal only; v3 rows carry no checked/kept."""
    import todo_v3
    if todo_v3.v3_queue(queue):
        raise SystemExit("v3 rows carry no checked/kept; renewal does not apply")
    if not isinstance(changes, dict) or set(changes) != {"kept"}:
        raise SystemExit('renew reads exactly {"kept": "why the row is still needed"}')
    kept = changes["kept"]
    if not (isinstance(kept, str) and kept.strip()):
        raise SystemExit("renew requires a non-empty kept reason")
    before, rows, match = _one_row(queue, row_id_value)
    if match.get("status") == "done":
        raise SystemExit(f"done row {row_id_value} is closed; it cannot be renewed")
    _refuse_dropped(row_id_value, match)
    match.update(checked=today.isoformat(), kept=kept)
    after = "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows)
    write_queue(queue, before, after)


def drop(queue: Path, row_id_value: str, changes: object) -> None:
    """Drop with a controller reason (v3) or a cited decision unit (v2)."""
    import todo_v3
    if todo_v3.v3_queue(queue):
        if not isinstance(changes, dict) or set(changes) != {"reason"}:
            raise SystemExit("drop requires only a reason")
        try:
            todo_v3.update(todo_v3.queue_root(queue), row_id_value, {"status": "dropped", **changes})
        except todo_v3.V3Error as error:
            raise SystemExit(str(error)) from error
        return
    if not isinstance(changes, dict) or set(changes) != {"reason"}:
        raise SystemExit('drop reads exactly {"reason": "why, naming the decision unit"}')
    reason = changes["reason"]
    problem = check_todo.drop_reason_problem(reason, queue.parent / check_todo.UNITS_DIR)
    if problem is not None:
        raise SystemExit(f"{problem}; nothing was written")
    before, rows, match = _one_row(queue, row_id_value)
    if match.get("status") == "done":
        raise SystemExit(f"done row {row_id_value} is final; it cannot be dropped")
    _refuse_dropped(row_id_value, match)
    match.update(status="dropped", reason=reason)
    after = "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows)
    write_queue(queue, before, after)


def _refuse_dropped(row_id_value: str, row: dict) -> None:
    if row.get("status") == "dropped":
        raise SystemExit(f"dropped row {row_id_value} is final; work that comes back "
                         "is a new row with origin naming it")


def _one_row(queue: Path, row_id_value: str) -> tuple[str, list[dict], dict]:
    """The v2 queue's text, its rows, and the one row with this id."""
    before = check_todo.read_utf8(queue)
    if check_todo.queue_shape(before) != "v2":
        raise SystemExit("state updates require an adopted v2 queue")
    rows = [json.loads(line) for line in before.splitlines()]
    matches = [row for row in rows if row.get("id") == row_id_value]
    if len(matches) != 1:
        raise SystemExit(f"expected exactly one row {row_id_value}")
    return before, rows, matches[0]


def add(queue: Path, row: object, now: datetime,
        quote: dict | None = None) -> str:
    """Append `row` under a freshly claimed id; return the id.

    `quote` is the `{"file", "text"}` quotation `--quote-file` and `--quote`
    give.
    """
    if not isinstance(row, dict):
        raise SystemExit("the row on stdin must be a JSON object")
    import todo_v3
    if "spec" in row or (queue.exists() and todo_v3.v3_queue(queue)):
        raise SystemExit("v3 root admission uses todo_v3.py admit --investigation NAME --adopt-args TEXT "
                         "or todo_v3.py admit --spec SPEC --why REASON --hold; "
                         "derived rows are created only by post-landing reconciliation")
    if "id" in row:
        raise SystemExit(
            "the row carries an 'id'; the id is allocated here, so write the "
            "row without one")
    if quote is not None:
        if "quote" in row:
            raise SystemExit("the row carries 'quote' and --quote-file/--quote "
                             "give one too; give it once")
        row = {**row, "quote": quote}
    before = check_todo.read_utf8(queue) if queue.exists() else ""
    text = before
    if text and not text.endswith("\n"):
        text += "\n"
    policy, problem = check_todo.load_policy(queue.parent)
    if problem is not None:
        raise SystemExit(problem)
    if policy is None:
        # Without a policy check_todo.py refuses an id as an unexpected key, so
        # a row written here would break the queue it was added to.
        raise SystemExit(
            f"no {check_todo.POLICY_NAME} beside {queue}; rows carry ids only "
            "where a policy enables them, and `backfill` writes the first one")
    done_text = check_todo.read_done(queue)
    v2 = check_todo.queue_shape(text + "\n" + done_text) == "v2" or bool(check_todo.V2_MARKERS.intersection(row)) or "done" not in row
    if v2:
        if check_todo.RENEW_FIELDS.intersection(row):
            raise SystemExit("checked is set here and kept by renew; write the row without them")
        row = {"status": "open", **row, "checked": now.date().isoformat()}
        if row["status"] == "done":
            raise SystemExit("new rows cannot be admitted as done")
        if row["status"] == "dropped":
            raise SystemExit("status dropped is written by drop, with a reason naming its unit")
        if "owned_paths" not in row:
            raise SystemExit("new v2 rows require owned_paths")
        existing = check_todo._rows_by_id(text)
        swept = check_todo._rows_by_id(check_todo.read_done(queue))
        origin_row = {**swept, **existing}.get(row.get("origin"))
        if "quote" not in row and origin_row is not None and "quote" in origin_row:
            row["quote"] = origin_row["quote"]
    elif "quote" in row:
        raise SystemExit("quote is a field of an adopted v2 queue's rows")
    taken = queue_ids(text) | queue_ids(check_todo.read_done(queue))
    new_id = claim(claim_dir(queue.parent), taken, now)
    if v2:
        problem = check_todo.admission_problem({**swept, **existing, new_id: row}, new_id)
        if problem is not None:
            raise SystemExit(f"{problem}; nothing was written")
        applies = check_todo.quote_applies({"id": new_id, **row}, policy)
        if "quote" in row and applies:
            problem = check_todo.quote_problem(queue, row)
            if problem is not None:
                raise SystemExit(f"{problem}; nothing was written")
        elif applies:
            raise SystemExit(
                f"row {new_id} is at or after quote_from {policy.quote_from}: give "
                "the passage it builds with --quote-file PATH --quote TEXT; "
                "nothing was written")
    line = compose(new_id, row)
    result = check_todo.check_text(queue, text + line + "\n", policy,
                                   check_todo.read_done(queue))
    if result.violations:
        raise SystemExit(
            "the row is not valid; nothing was written:\n"
            + "\n".join(f"  {message}" for message in result.violations))
    if v2:
        write_queue(queue, before, text + line + "\n")
        return new_id
    _replace(queue, sorted_queue(text + line + "\n"))
    return new_id


def first_added(queue: Path, line: str, row: dict) -> datetime | None:
    """The commit time of the earliest commit whose queue holds this row.

    The row is found by its body as written in the line, so a later change of
    its p does not move its birth; the whole line is the fallback for a body
    that cannot be located in the raw text.
    """
    needles = []
    body = row.get("body")
    if isinstance(body, str):
        for ascii_only in (True, False):
            encoded = json.dumps(body, ensure_ascii=ascii_only)
            if encoded in line and encoded not in needles:
                needles.append(encoded)
    needles.append(line)
    for needle in needles:
        try:
            done = subprocess.run(
                ("git", "-C", str(queue.parent), "log", "--reverse",
                 "--format=%ct", "-S", needle, "--", queue.name),
                capture_output=True, text=True, check=False)
        except OSError:
            return None
        if done.returncode != 0:
            return None
        stamps = done.stdout.split()
        if stamps:
            return datetime.fromtimestamp(int(stamps[0]))
    return None


def backfill(queue: Path, now: datetime) -> list[str]:
    """Give every id-less row an id and write the policy; return the new ids."""
    policy_path = queue.parent / check_todo.POLICY_NAME
    if policy_path.exists():
        raise SystemExit(
            f"{policy_path} already exists; the grandfathered list is fixed "
            "once written, so backfill runs only where there is none")
    text = check_todo.read_utf8(queue)
    lines = text.splitlines()
    rows = []
    for number, line in enumerate(lines, start=1):
        try:
            row = json.loads(line)
        except json.JSONDecodeError as error:
            raise SystemExit(f"{queue}:{number}: invalid JSON ({error.msg})")
        if not isinstance(row, dict):
            raise SystemExit(f"{queue}:{number}: row must be a JSON object")
        rows.append(row)
    taken = queue_ids(text)
    claims = claim_dir(queue.parent)
    out: list[str] = []
    new_ids: list[str] = []
    for line, row in zip(lines, rows):
        if "id" in row:
            out.append(line)
            continue
        born = first_added(queue, line, row) or now
        new_id = claim(claims, taken, born)
        taken.add(new_id)
        new_ids.append(new_id)
        # Spliced, not re-serialised, so the rest of the line stays byte for byte.
        out.append(f'{{"id": {json.dumps(new_id)}, {line.lstrip()[1:].lstrip()}'
                   if line.lstrip() != "{}" else compose(new_id, {}))
    new_text = "".join(f"{line}\n" for line in out)
    policy_text = json.dumps({"grandfathered": sorted(new_ids)}, indent=2) + "\n"
    policy, problem = check_todo.parse_policy(policy_path, policy_text)
    if problem is not None:
        raise SystemExit(problem)
    result = check_todo.check_text(queue, new_text, policy)
    if result.violations:
        raise SystemExit(
            "the backfilled queue would not validate; nothing was written:\n"
            + "\n".join(f"  {message}" for message in result.violations))
    _replace(queue, sorted_queue(new_text))
    _replace(policy_path, policy_text)
    return new_ids


def _replace(path: Path, text: str) -> None:
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(text, encoding="utf-8")
    os.replace(temporary, path)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("add", "backfill", "update", "renew", "drop"))
    parser.add_argument("--queue", type=Path, default=Path("docs/TODO.jsonl"),
                        help="the queue file (default: docs/TODO.jsonl)")
    parser.add_argument("--id", dest="row_id", help="the row to update, renew or drop")
    parser.add_argument("--quote-file", metavar="PATH",
                        help="add: the repo-relative file the row quotes")
    parser.add_argument("--quote", metavar="TEXT",
                        help="add: the verbatim passage of --quote-file the row builds")
    args = parser.parse_args(argv)
    queue = args.queue.resolve()
    if (args.quote_file is None) != (args.quote is None):
        parser.error("--quote-file and --quote are given together")
    if args.quote is not None and args.mode != "add":
        parser.error("--quote-file and --quote belong to add")
    if args.mode in ("add", "update", "renew", "drop"):
        try:
            row = json.loads(sys.stdin.read())
        except json.JSONDecodeError as error:
            raise SystemExit(f"stdin is not one JSON object ({error.msg})")
        if args.mode in ("update", "renew", "drop"):
            if not args.row_id:
                parser.error(f"{args.mode} requires --id")
            if args.mode == "update":
                update(queue, args.row_id, row)
            elif args.mode == "drop":
                drop(queue, args.row_id, row)
            else:
                renew(queue, args.row_id, row, date.today())
            print(args.row_id)
        else:
            quote = (None if args.quote is None
                     else {"file": args.quote_file, "text": args.quote})
            print(add(queue, row, datetime.now(), quote))
        return 0
    if not queue.is_file():
        raise SystemExit(f"{queue} does not exist")
    for new_id in backfill(queue, datetime.now()):
        print(new_id)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
