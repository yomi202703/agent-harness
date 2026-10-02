#!/usr/bin/env python3
"""Round ledger for a reviewer loop: count what the seats returned, refuse to
forget it, and keep the loop going until the same seats return zero.

Why this exists (owner ruling 2026-09-02, TDF grill-plan audit): the main
session ran 11 reviewer generations and did the round trip only once. It read
"converged when a fresh reviewer returns []" as "fresh reviewers are the test",
dropped each generation after one pass, and re-derived the same refuted claims
seven times at ~$12 a generation. The skill text already said to keep the same
reviewer in dialogue; nothing enforced it. This script is the enforcement:

- every landing is counted by a script, never by the session's reading;
- every finding must carry a disposition (folded / refuted / declined / owner)
  before the next round can be dispatched;
- the next round goes to the SAME seats. A seat on a resumable runtime is
  continued in its own session (`--resume <sid>`, measured 2026-09-02) with a
  short brief: its own previous findings with dispositions plus the unified
  diff of the plan since its last read, and, where its row names a compaction
  variable, that variable pinned so the CLI compacts the resumed context
  itself before the token cliff. A seat whose
  runtime cannot resume gets the base brief plus the history compacted
  into it (the ledger stays append-only on disk, the brief carries a digest,
  never the whole transcript). Resume is not optional where the runtime table
  says a runtime can resume: a seat that landed last round on such a runtime
  and recorded no session id raises rather than falling back to the digest,
  because that fallback is silent and expensive (the standing runtime's seats
  re-read the whole plan every round from 2026-08-06 until resume was wired on 2026-09-24).
  `--fresh` still forces the digest form for all seats, and now requires
  `--why <reason>`, which the ledger keeps; each round prints which seats were
  resumed and which went cold, with the reason;
- rounds_gate.py (a Stop hook) reads the same state and refuses to let the
  session stop while a round has open findings or a non-zero last count.

State lives outside any repo, under ~/.claude/seats-rounds/<slug>/, because
findings quote the audited text and the audited text can quote real data.
Nothing here calls a model except `run`, which shells out to dispatch.py.

Commands (all print one machine-readable status line last):
  open    --plan P --seats a,b,c --brief-file F [--brief-file-for seat=F]...
  run     [--state DIR] [--fresh --why TEXT] [--compact-percent N] [--dispatch-arg ...]
                                                   build briefs, dispatch, land, count
  land    --dest DIR [--state DIR]                 import a dispatch that ran elsewhere
  disposition --ids id[,id] --as folded|refuted|declined|owner --note TEXT [--state DIR]
  add-seat --seat S --brief-file F                 join a seat; counted from the next round
  count   [--state DIR]                             exit 0 only when the loop may stop
  status / pause --reason / resume / close --reason
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import difflib
import os
import shutil
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import runtimes  # noqa: E402
import catalog  # noqa: E402

HOME_STATE = Path(os.environ.get("SEATS_ROUNDS_HOME") or Path.home() / ".claude" / "seats-rounds")
REGISTRY = "registry.json"
STATE_FILE = "rounds.json"
DISPOSITIONS = ("folded", "refuted", "declined", "owner")
DISPATCH = Path(__file__).resolve().parent / "dispatch.py"

# How much of a settled item's disposition note the digest may retain, by
# disposition. The session writes these notes for the owner's final review and
# they run long: measured 2026-10-01 over the 65-round exsource-jev loop, the
# notes carried into the digest were 1300 to 1529 characters each and every
# one was carried forever, which is how a brief reached 72,213 characters and
# switched the `outside` seat off without an error. The caps are ordered by
# what a seat actually needs from each: a `declined` item needs the terms
# (which risk was accepted, what would reopen it) or the seat re-raises it
# correctly forever; `refuted` needs only the reason it was wrong; `owner`
# keeps the 400 it already had.
SETTLED_NOTE_CAP = {"refuted": 160, "declined": 300, "owner": 400}

# The same for the LAST round's listing, where every finding appears with its
# disposition whatever that was. This is where the digest's bulk actually is,
# and the row that opened the question did not have it: measured 2026-10-01 at
# round 47 of the exsource-jev loop, the digest was 32,848 bytes and 29,263 of
# them -- 89% -- were the last round's item lines, each carrying a FOLDED note
# of about 1,900 bytes. `folded` is 96% of every finding ever raised, so the
# disposition that was not capped at all was the one that dominates. What a
# seat needs from a fold is enough to check it landed, which is a sentence.
RECENT_NOTE_CAP = 300

# The whole digest's ceiling. The note caps bound each item; this bounds their
# number, which grows with the loop's length and nothing else. Over the cap the
# oldest `refuted` lines are dropped and the digest SAYS SO -- a silent
# truncation would reproduce the failure this cap exists to stop, one level
# down. refuted goes first because the panel was already shown to be wrong
# about it; declined and owner are never dropped (compact_history's docstring
# says why).
DIGEST_BYTE_CAP = 24_000


def now() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()


def slug_for(plan: Path) -> str:
    h = hashlib.sha1(str(plan).encode("utf-8")).hexdigest()[:8]
    stem = re.sub(r"[^\w.-]+", "-", plan.stem).strip("-") or "plan"  # \w keeps non-ASCII names readable
    return stem[:40] + "-" + h


def registry_path() -> Path:
    return HOME_STATE / REGISTRY


def load_registry() -> dict:
    p = registry_path()
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def save_registry(reg: dict) -> None:
    HOME_STATE.mkdir(parents=True, exist_ok=True)
    registry_path().write_text(json.dumps(reg, ensure_ascii=False, indent=1), encoding="utf-8")


def pane_id() -> str | None:
    """This session's terminal pane, or None outside herdr.

    The registry is keyed by cwd, and a repo that audits two plans at once has
    two open rows naming the same root. cwd cannot separate them because it is
    not what differs -- the session is. grill already keys its slot table on
    this variable for the same reason, so seats uses the same one rather than
    inventing a second notion of "which session".
    """
    return os.environ.get("HERDR_PANE_ID") or None


def session_id() -> str | None:
    """This session's own id, or None for a runtime that does not publish one.

    The second answer to "which session", and the one that works outside
    herdr. It is the same id a Stop hook payload carries under `session_id`,
    so the gate can compare what it was handed against what `open` recorded.
    """
    return os.environ.get("CLAUDE_CODE_SESSION_ID") or None


def owner_mismatch(st: dict, their_session: str | None = None) -> bool:
    """True only when the loop positively belongs to a different session.

    A session must not be held by another session's open loop: on 2026-09-29 a
    session whose own loop was closed was blocked twice by `doc-roles-3`, 37
    undispositioned findings belonging to somebody else's audit, and the only
    exits on offer were to disposition another session's findings or to wait
    out RELEASE_AFTER (d-ah-20260929-215049).

    Two keys, and the first one both sides answer decides. Pane before
    session, because a pane is a terminal and does not change while a session
    runs, while a session id can be reissued -- and the two failure directions
    are not symmetric: mistaking my own loop for somebody else's turns the gate
    off, which is worse than being held by a loop I can `pause`. Neither key
    present on both sides means the loop stays everybody's business rather than
    nobody's; measured 2026-10-02, 19 of the 21 loops on this machine were
    opened before either key was recorded and carry no owner at all.
    """
    for theirs, mine in ((st.get("pane"), pane_id()),
                         (st.get("session"), their_session or session_id())):
        if theirs and mine:
            return theirs != mine
    return False


def default_cwd(plan: Path) -> str:
    """The tree a loop over `plan` is about: its repository root.

    Not the plan's own directory, which is what this used to be, and which was
    the whole cause of a loop whose every finding missed. A plan lives in
    `_dev/plan/`, its briefs name paths the way the repository writes them, and
    a worker launched in `_dev/plan/` cannot open any of them: measured
    2026-10-02 over the 21 recorded loops, 2 fell back to the plan's parent and
    those 2 are the only 2 whose run root is not their own git toplevel, while
    all 19 that passed `--cwd` named the repository root. One of the two is
    `doc-roles-3`, where 15 rounds returned 123 findings, every one asserting a
    path that did not resolve from that root, 84 of them recorded `refuted` and
    0 held (d-ah-20261002-123142).

    Outside a repository there is no root to find and the plan's directory is
    all there is, so that stays the fallback rather than a refusal: seats runs
    on trees that are not git repositories, and `plan.validate` already decides
    what a non-repository may do.
    """
    out = subprocess.run(
        ("git", "-C", str(plan.parent), "rev-parse", "--show-toplevel"),
        capture_output=True, text=True, check=False)
    top = out.stdout.strip() if out.returncode == 0 else ""
    return str(Path(top).resolve()) if top else str(plan.parent.resolve())


def state_dir_for_session(their_session: str | None,
                          cwd: str | None = None) -> Path | None:
    """The loop THIS session opened, or None. The gate's resolver.

    The gate used to ask the registry which loop is registered for the
    stopping session's cwd, which is a question about the tree. A tree can
    hold several loops and a loop belongs to whoever opened it, so on
    2026-09-29 a session whose own loop was closed was held twice by another
    session's open audit -- 37 findings it had no business dispositioning, and
    no exit but waiting out RELEASE_AFTER (d-ah-20260929-215049).

    So the question asked here is "which loop did this session open", in the
    order the keys are trustworthy: the session id the payload carries, then
    the pane. Neither matching is not a free pass -- 19 of the 21 loops on
    this machine were opened before either key was recorded (measured
    2026-10-02) and would stop being gated at all -- so a row carrying
    NEITHER key still answers to the cwd, which is exactly the population the
    cwd rule was written for. A row that names an owner and does not name this
    one is never returned.
    """
    reg = load_registry()
    for key, mine in (("session", their_session), ("pane", pane_id())):
        if not mine:
            continue
        owned = sorted(s for s, meta in reg.items()
                       if (meta or {}).get(key) == mine)
        if owned:
            # More than one loop from one session is a real state -- two plans
            # audited in turn -- and the deepest cwd under the stopping
            # directory is the one being worked in. With no cwd to compare,
            # the first by name, which is stable.
            if cwd and len(owned) > 1:
                here = Path(cwd).resolve()
                under = [(len(str(Path((reg[s] or {}).get("cwd", "")).resolve())), s)
                         for s in owned
                         if _under(here, (reg[s] or {}).get("cwd"))]
                if under:
                    return Path(max(under)[1])
            return Path(owned[0])
    if cwd is None:
        return None
    ownerless = {s: meta for s, meta in reg.items()
                 if not (meta or {}).get("session") and not (meta or {}).get("pane")}
    if not ownerless:
        return None
    try:
        return resolve_state_dir(None, cwd, registry=ownerless)
    except SystemExit:
        return None


def _under(here: Path, root: str | None) -> bool:
    """Whether `here` is `root` or inside it. False on an unresolvable root."""
    if not root:
        return False
    try:
        base = Path(root).resolve()
    except OSError:
        return False
    return base == here or base in here.parents


def resolve_state_dir(explicit: str | None, cwd: str | None = None,
                      registry: dict | None = None) -> Path:
    """Explicit --state wins; otherwise the registry entry whose cwd is this
    directory or an ancestor of it. No match is an error, never a default.

    Several loops can share one cwd -- a repo that has audited more than one
    plan has one registry row per plan, and they all name the repo root. The
    deepest-root tie-break cannot separate them, so this used to return
    whichever row the dict happened to yield first. Measured 2026-09-24 in
    ~/harness/agent-harness: six loops share that root and the bare call
    resolved to `herdr-ops-skill`, a loop that converged weeks ago. A session
    working on a different plan then read `count` as green while its own loop
    was nowhere near zero -- a false green, and the worst kind, because the
    line it prints is well-formed and names a real loop.

    So an ambiguous cwd is only resolved by state: among the rows tied at the
    deepest root, an `open` one wins over a closed one, because a closed loop
    is not what a bare call is asking about. Two open loops on one root is a
    genuine ambiguity and is refused by name, with the --state spelling to
    copy, rather than guessed at."""
    if explicit:
        return Path(explicit).expanduser().resolve()
    here = Path(cwd or os.getcwd()).resolve()
    # `registry` is the ownerless subset when state_dir_for_session falls back
    # here, so the cwd tie-breaks below are written once and the fallback
    # cannot drift from the rule a bare call follows.
    reg = load_registry() if registry is None else registry
    matches: list[tuple[int, str]] = []
    for state_dir, meta in reg.items():
        root = Path(meta.get("cwd", "")).resolve()
        if root == here or root in here.parents:
            matches.append((len(str(root)), state_dir))
    if not matches:
        raise SystemExit(f"no open seats-rounds loop registered for {here} (registry {registry_path()})")
    deepest = max(d for d, _ in matches)
    tied = [s for d, s in matches if d == deepest]
    # This session's own loop wins outright, whatever its status: a converged
    # loop this pane opened is what a bare call here is asking about, and the
    # sibling session's open loop is not. Rows carry no pane until they are
    # opened by a build that records one, so an unmatched pane falls through to
    # the status tie-break below and nothing about older loops changes.
    for key, mine in (("pane", pane_id()), ("session", session_id())):
        if not mine:
            continue
        owned = [s for s in tied if (reg.get(s) or {}).get(key) == mine]
        if owned:
            tied = owned
            break
    if len(tied) == 1:
        return Path(tied[0])

    def is_open(state_dir: str) -> bool:
        try:
            st = json.loads((Path(state_dir) / STATE_FILE).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return False          # unreadable is not open; it is also not a silent winner
        return st.get("status") == "open"

    live = [s for s in tied if is_open(s)]
    if len(live) == 1:
        return Path(live[0])
    candidates = sorted(live or tied)
    which = "open loops" if live else "loops, none of them open,"
    raise SystemExit(
        f"{len(candidates)} {which} are registered for {here}, so a bare call cannot tell which "
        "one you mean. Name it:\n" + "\n".join(f"  --state {c}" for c in candidates))


def load_state(state_dir: Path) -> dict:
    p = state_dir / STATE_FILE
    if not p.exists():
        raise SystemExit(f"no {STATE_FILE} in {state_dir}")
    return json.loads(p.read_text(encoding="utf-8"))


def save_state(state_dir: Path, st: dict) -> None:
    tmp = state_dir / (STATE_FILE + ".tmp")
    tmp.write_text(json.dumps(st, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, state_dir / STATE_FILE)


# ---------------------------------------------------------------- counting

def seat_base(seat_id: str) -> str:
    """'refuter#0' -> 'refuter'. dispatch numbers seats per run; the loop keys on the role."""
    return seat_id.split("#", 1)[0]


def read_verdicts(dest: Path) -> dict:
    """The verdicts verify.py wrote beside the seat files, keyed `instance|n`.

    dispatch.py verifies every assertion it can -- it reads the file, runs the
    search, GETs the URL -- and writes the answer into ledger.json next to the
    per-seat files, keyed by the instance id and the finding's index within
    that instance. The audit loop then read `payload.findings` out of the seat
    files and never opened the ledger, so the verdicts were computed, written,
    and not read by the one consumer that decides what happens to a finding.

    Measured 2026-10-01 over the whole exsource-jev record, n=66 rounds: 135
    findings that the verifier had scored `refuted` -- its assertion checked
    against the tree and found false -- were folded into the plan anyway. The
    loop could not see the verdict, so each one cost a change to the document
    on the strength of a claim the machine had already disproved.

    A missing or unreadable ledger returns {} and nothing downstream blocks:
    a dispatch that ran before this existed, or a hand-landed directory, must
    still be landable.
    """
    try:
        rec = json.loads((dest / "ledger.json").read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return {}
    verdicts = rec.get("verdicts") if isinstance(rec, dict) else None
    return verdicts if isinstance(verdicts, dict) else {}


def _instance_row(row: dict) -> dict:
    return {k: row[k] for k in ("seat_id", "file", "ok", "error", "findings")}


def read_dest(dest: Path) -> dict:
    """Read every per-seat JSON dispatch wrote into dest. A seat whose file is
    missing or not ok is a hole; a hole is never a zero.

    Keyed by role, because that is what the loop is about: the roster, the
    briefs, the resume and the carrying all key on the role, and dispatch's
    instance numbering is per-run and does not survive to the next round.

    Two instances of one role therefore land in one key, and the merge is
    hole-wins: `ok` is the conjunction, `findings` the sum, and every instance
    is kept in `instances`. It used to be a plain assignment, so the last file
    read won and the others vanished -- a dead instance beside a live one left
    no trace at all, which turns a hole into a seat that looked and found
    nothing. That is the single misreading this skill names as its reason for
    existing. It is reachable without any rule being broken: `plan.py` refuses
    a duplicate readonly seat except in the `independence` group, where a panel
    of 3 is allowed so a majority exists, and the exsource-jev loop added
    `refuter` at round 46 (measured 2026-10-01, n=66 rounds, the log's
    add-seat events).

    Each finding is wrapped with its instance id and the verifier's verdict,
    which `items_from` unwraps onto the item. The wrapper is where the join
    happens: the ledger keys on the instance, the round keys on the role.
    """
    verdicts = read_verdicts(dest)
    seats: dict[str, dict] = {}
    for f in sorted(dest.glob("[0-9][0-9]-*.json")):
        j = json.loads(f.read_text(encoding="utf-8"))
        instance = str(j.get("seat") or f.stem.split("-", 1)[1])
        base = seat_base(instance)
        payload = j.get("payload") if isinstance(j.get("payload"), dict) else None
        ok = bool(j.get("ok")) and payload is not None and isinstance(payload.get("findings"), list)
        findings = payload.get("findings", []) if ok else []
        wrapped = []
        for i, x in enumerate(findings):
            v = verdicts.get(f"{instance}|{i}")
            v = v if isinstance(v, dict) else {}
            wrapped.append({"_finding": x, "_instance": instance,
                            "_verdict": v.get("verdict"),
                            "_verdict_detail": v.get("detail")})
        row = {
            "file": f.name,
            "seat_id": instance,
            "ok": ok,
            "error": None if ok else (j.get("error") or "no findings list"),
            "findings": len(findings),
            "cost_usd": j.get("cost_usd"),
            "runtime": j.get("runtime"),
            "session_id": j.get("session_id"),
            "resumed_from": j.get("resumed_from"),
            "verdicts_read": bool(verdicts),
        }
        prev = seats.get(base)
        if prev is None:
            row["instances"] = [_instance_row(row)]
            row["_items"] = wrapped
            seats[base] = row
            continue
        prev["instances"].append(_instance_row(row))
        prev["ok"] = bool(prev["ok"]) and ok
        prev["findings"] += len(findings)
        prev["error"] = prev["error"] or row["error"]
        if isinstance(prev["cost_usd"], (int, float)) and isinstance(row["cost_usd"], (int, float)):
            prev["cost_usd"] += row["cost_usd"]
        prev["_items"].extend(wrapped)
    return seats


def items_from(round_n: int, seats: dict) -> list[dict]:
    items = []
    for base, info in seats.items():
        for i, w in enumerate(info.pop("_items", [])):
            boxed = isinstance(w, dict) and "_finding" in w
            x = w["_finding"] if boxed else w
            a = x.get("assertion") if isinstance(x, dict) else None
            a = a if isinstance(a, dict) else {}
            items.append({
                "id": f"r{round_n}-{base}-{i}",
                "seat": base,
                "instance": w["_instance"] if boxed else None,
                "verdict": w["_verdict"] if boxed else None,
                "path": a.get("path"),
                "line": a.get("line"),
                "text": a.get("text"),
                "significance": (x.get("significance") if isinstance(x, dict) else None) or json.dumps(x, ensure_ascii=False)[:400],
                "disposition": None,
            })
    return items


def verdict_family(verdict: str | None) -> str | None:
    """`malformed:text_multiline` -> `malformed`. None stays None.

    verify.py's five families are held, refuted, interpretive (a finding with
    no assertion), malformed:<why> and unverifiable:<why>. Only the family is
    actionable at the loop's level; the reason belongs in the item's detail.
    """
    if not isinstance(verdict, str) or not verdict:
        return None
    return verdict.split(":", 1)[0]


def summarize(rnd: dict) -> dict:
    seats = rnd["seats"]
    holes = [s for s, v in seats.items() if not v["ok"]]
    total = sum(v["findings"] for v in seats.values())
    open_items = [it["id"] for it in rnd["items"] if it["disposition"] is None]
    by = {k: 0 for k in DISPOSITIONS}
    verdicts: dict[str, int] = {}
    folded_over_refuted = 0
    for it in rnd["items"]:
        d = it["disposition"]
        if d:
            by[d["as"]] = by.get(d["as"], 0) + 1
        fam = verdict_family(it.get("verdict"))
        if fam:
            verdicts[fam] = verdicts.get(fam, 0) + 1
        if fam == "refuted" and d and d["as"] == "folded":
            folded_over_refuted += 1
    return {"total": total, "holes": holes, "open": len(open_items),
            "open_ids": open_items, "by": by, "verdicts": verdicts,
            "folded_over_refuted": folded_over_refuted}


def self_audit_share(st: dict) -> tuple[int, int] | None:
    """(findings on text the previous round did not have, findings quoting text).

    None when it cannot be measured: no previous round, no kept snapshot, or no
    finding quoting anything. A finding whose quoted text is absent from the
    previous round's snapshot is a finding about this loop's own repair work,
    not about the draft the loop was opened to audit.
    """
    rnds = st.get("rounds") or []
    if len(rnds) < 2:
        return None
    prev = _round_snapshot(rnds[-2])
    if prev is None:
        return None
    quoting = [i for i in (rnds[-1].get("items") or []) if i.get("text")]
    if not quoting:
        return None
    return sum(1 for i in quoting if i["text"] not in prev), len(quoting)


def seat_cost(st: dict) -> tuple[float, int, int]:
    """(dollars recorded, priced seat-rounds, all seat-rounds) over the loop.

    The money was never missing from this record. `read_dest` has always kept
    `cost_usd` on every seat entry it lands, so `rounds.json` -- the one file
    `count` already reads -- holds it: measured 2026-10-02 across the 21 loops
    on this machine, 457 of 1273 seat-rounds are priced and they sum to
    $1069.05, with 16 of the 21 loops carrying at least one. What was missing
    is that nothing read it, so the owner's "is this loop paying for itself"
    was answered in findings and brief bytes (d-ah-20260929-215049). That
    unit's own reading stands for its date -- every priced round in the loop
    it was asking about landed after it.

    A re-landed round is counted once, from the entry that stands; the
    superseded one sits under `relanded` and was paid for, but reporting it
    would double a round the loop no longer reads.
    """
    total = 0.0
    priced = seen = 0
    for rnd in st.get("rounds", []):
        for entry in (rnd.get("seats") or {}).values():
            seen += 1
            cost = entry.get("cost_usd")
            if isinstance(cost, (int, float)) and not isinstance(cost, bool):
                total += cost
                priced += 1
    return total, priced, seen


def cost_line(st: dict) -> str:
    """One line beside the count, never inside it.

    `count_line`'s string is spliced by `rounds_gate.decide`, which appends
    its own next step to it, so a cost clause written into that sentence
    lands in the middle of the instruction the gate is giving. This is
    printed after it instead, wherever the count prints.
    """
    total, priced, seen = seat_cost(st)
    if not seen:
        return f"cost: no round has landed in {st['slug']}"
    if not priced:
        return f"cost: 0 of {seen} seat-rounds were priced by their runtime"
    if priced == seen:
        return f"cost: ${total:.2f} over {seen} seat-rounds"
    return (f"cost: ${total:.2f} over the {priced} of {seen} seat-rounds the "
            "runtime priced")


def count_line(st: dict) -> tuple[str, bool]:
    """The one line the session must read. Second value: the loop may stop.

    Zero findings is not the only fixed point, and waiting for it alone is what
    made every plan this instrument has audited grow. A seat returns zero when
    it has nothing to say about the text in front of it, so one fold anywhere
    writes a diff that gives every seat that had already returned zero
    something new to read. A loop of N seats can therefore only reach a clean
    zero on a round that produced no fold at all -- and until `declined`
    existed there was no way to answer a true finding except by folding it.
    Measured 2026-09-24 across all 17 loops in ~/.claude/seats-rounds: 2132
    folded, 65 refuted, 16 owner. 96.3% of every finding ever raised was
    answered by making the plan bigger, which made the next round's surface
    bigger. The doc-ops loop reached zero at round 37, a fifth seat joined at
    round 38 as the skill prescribes, and 17 rounds later it had not closed
    again while the plan passed 5400 lines.

    So the fixed point this reports is the plan standing still, not the panel
    falling silent: a landed round with no holes, every finding dispositioned,
    and none of them folded. The seats may still have plenty to say; what has
    stopped is anything worth doing about it. That state is stable -- no fold
    means no diff, which means the next round carries (`carried_seats`) and
    asks the same seats the same question about the same bytes.

    `declined` is what makes it reachable, and the owner is its guard: every
    decline is a risk knowingly accepted, it carries the note saying which, and
    they all surface at the owner's final review. A round of nothing but
    declines converges here and should -- and the trail says plainly that is
    what happened.

    Items handed to the owner are a separate stop, and they win over the folds
    beside them. The loop cannot fold them and cannot refute them; it is
    waiting on a person. Reporting that as "DO NOT STOP" sent the session back
    to grinding on a question only the owner can close, so it stops here too,
    under its own sentence -- including on a round that folded other things,
    because a round that both moves the plan and waits on the owner will
    otherwise re-raise the owner's question against text that has changed
    underneath it."""
    slug = st["slug"]
    if not st["rounds"]:
        return f"seats-rounds {slug}: no round landed yet — DO NOT STOP, run `rounds.py run`", False
    rnd = st["rounds"][-1]
    s = summarize(rnd)
    per = ", ".join(
        f"{k}={'HOLE' if not v['ok'] else ('carried' if v.get('carried_from') else v['findings'])}"
        for k, v in rnd["seats"].items())
    joined_later = {e["seat"] for e in st.get("log", []) if e.get("event") == "add-seat" and int(e.get("from_round", 0)) > int(rnd["n"])}
    expected = set(st["seats"]) - joined_later
    missing = sorted(expected - set(rnd["seats"]))
    if s["holes"] or missing:
        return (f"seats-rounds {slug} round {rnd['n']}: {s['total']} findings but holes {s['holes'] + missing} — a hole is not zero. DO NOT STOP", False)
    # A round that found nothing about the draft it was opened to audit is a
    # stop condition, not a count. Every finding quoting text the previous
    # round did not contain means the panel is reading this loop's own repairs,
    # and the next fold writes repairs on top of those. It is reported rather
    # than acted on, because whether a draft that only generates findings about
    # its own patches should keep being patched is the owner's call.
    #
    # The boundary is `all`, which needs no calibrated threshold, and the
    # record puts a real cliff there: measured 2026-10-01 over every loop
    # directory under ~/.claude/seats-rounds, n=210 rounds that had a previous
    # snapshot and at least one quoting finding, 50 (23%) were entirely on
    # self-added text while only 6 more sat between 90% and 100%. The mass is
    # at exactly 1.0, not spread near it, so this fires often enough to matter
    # and rarely enough not to be noise. The median round is 57%, which is why
    # no percentage rule is written here: a cut anywhere in that range is
    # calibrated on nothing.
    share = self_audit_share(st)
    if share and share[0] == share[1]:
        own, quoting = share
        return (f"seats-rounds {slug} round {rnd['n']}: all {own} of {quoting} "
                f"findings that quote the plan stand on text round "
                f"{st['rounds'][-2]['n']} did not have — the loop is auditing "
                f"its own repairs. STOP AND ASK THE OWNER", True)
    if s["total"] == 0:
        return f"seats-rounds {slug} round {rnd['n']}: 0 findings from all {len(rnd['seats'])} seats ({per}) — converged", True
    if s["open"]:
        # The verifier already judged these. Say so here, where the session is
        # about to choose a disposition, rather than only in the ledger nobody
        # opened.
        v = s["verdicts"]
        judged = (", verifier: " + ", ".join(f"{k} {v[k]}" for k in sorted(v))) if v else ""
        return (f"seats-rounds {slug} round {rnd['n']}: {s['total']} findings ({per}){judged}, "
                f"{s['open']} without disposition — NOT ZERO. DO NOT STOP", False)
    d = s["by"]
    if d["owner"]:
        # An owner item stops the loop whether or not this round also folded
        # something. Escalation is stage-asymmetric: a split the loop cannot
        # settle goes to the owner *before* either answer is written into the
        # draft, so folding the rest and re-dispatching would only re-raise it
        # against a plan that has meanwhile moved under it.
        folds = f"{d['folded']} folded, " if d["folded"] else "0 folded, "
        return (f"seats-rounds {slug} round {rnd['n']}: {s['total']} findings ({per}), {folds}"
                f"{d['owner']} waiting on the owner — STOP AND ASK THE OWNER", True)
    if d["folded"] == 0:
        return (f"seats-rounds {slug} round {rnd['n']}: {s['total']} findings ({per}), 0 folded "
                f"({d['declined']} declined, {d['refuted']} refuted) — converged: the plan did not move", True)
    return (f"seats-rounds {slug} round {rnd['n']}: {s['total']} findings ({per}), "
            f"{d['folded']} folded — NOT ZERO. DO NOT STOP", False)


# ---------------------------------------------------------------- briefs

def compact_history(st: dict, keep_full: int = 1) -> str:
    """The digest a stateless seat gets instead of its transcript. Rounds older
    than the last `keep_full` collapse to counts; the last one lists each
    finding with its disposition.

    Three dispositions survive compaction as one line each, because all are
    *settled* and re-raising any costs a finding, a round and the owner's
    patience: `refuted`, which the panel was already shown to be wrong about,
    `owner`, which is a decision the owner has made or been asked to make, and
    `declined`, which was granted as true and answered with a risk knowingly
    accepted. A declined item collapsed to a count is the worst of the three to
    lose, because the seat that raised it was right -- it will raise it again,
    correctly, forever. What it needs is not the verdict but the terms: the
    heading below tells it the two things that would reopen the question.
    An `owner` item collapsed to a bare count is invisible to a stateless seat,
    and it comes straight back: measured on the exsource-jev loop, round 30's
    coldread re-raised round 16's escalation verbatim, and the `outside` seat
    raised the same headed-mode question in four consecutive rounds.

    Both halves are now bounded. Each retained note is clipped to
    SETTLED_NOTE_CAP for its disposition, and the whole digest to
    DIGEST_BYTE_CAP by dropping the oldest `refuted` lines with a line saying
    how many went. Unbounded was not a neutral default: measured 2026-10-01
    over the same loop, `outside` last produced a finding at round 46 and
    returned zero for the 19 rounds after it, every one of them ok, 402 to 721
    bytes, findings empty -- the signature of a seat that stopped reading, not
    of a seat with nothing left to say, and the brief crossed 43,309 to 72,213
    characters over rounds 46 to 48."""
    counts = []
    rounds = st["rounds"]
    old, recent = rounds[:-keep_full] if keep_full else rounds, rounds[-keep_full:] if keep_full else []
    settled = {"refuted": [], "declined": [], "owner": []}
    for r in old:
        s = summarize(r)
        d = {k: 0 for k in DISPOSITIONS}
        for it in r["items"]:
            if it["disposition"]:
                kind = it["disposition"]["as"]
                d[kind] += 1
                if kind in settled:
                    note = _clip(str(it["disposition"].get("note") or ""),
                                 SETTLED_NOTE_CAP[kind])
                    settled[kind].append(
                        f"  - {it['id']} L{it['line']} {str(it['text'])[:80]!r}: {note}")
        counts.append(f"round {r['n']}: {s['total']} findings (folded {d['folded']}, "
                      f"refuted {d['refuted']}, declined {d['declined']}, owner {d['owner']})")
    tail = []
    for r in recent:
        tail.append(f"round {r['n']} (your previous pass), every finding and what was done with it:")
        # One note commonly answers a batch of findings -- the session writes
        # "all seven are the same hole" once and records it against seven ids.
        # Printed per item that is the same paragraph seven times. Said once
        # and pointed at, it is shorter AND truer: the seat can see that those
        # seven were answered together.
        seen = {}
        for it in r["items"]:
            d = it["disposition"]
            if not d:
                tag = "OPEN (no disposition yet)"
            else:
                note = str(d.get("note") or "")
                first = seen.get((d["as"], note))
                if first is not None:
                    tag = f"{d['as'].upper()}: same note as {first}"
                else:
                    seen[(d["as"], note)] = it["id"]
                    tag = f"{d['as'].upper()}: {_clip(note, RECENT_NOTE_CAP)}"
            tail.append(f"  - {it['id']} L{it['line']} {str(it['text'])[:100]!r} → {tag}")
    dropped = 0
    while True:
        text = _assemble_digest(counts, settled, tail, dropped)
        over = len(text.encode("utf-8")) - DIGEST_BYTE_CAP
        if over <= 0:
            return text
        if not settled["refuted"]:
            # Nothing further may be dropped, so the digest says it is over
            # rather than going over quietly. A cap that can be exceeded in
            # silence is the defect this whole change is about.
            return _assemble_digest(counts, settled, tail, dropped, over=over)
        settled["refuted"].pop(0)
        dropped += 1


def _clip(text: str, cap: int) -> str:
    """`text` whole, or its first `cap` characters and a mark that it was cut.

    The mark is load-bearing: a note that stops mid-sentence with nothing
    saying so reads as a note the session wrote badly, and a seat answers the
    half it was given.
    """
    return text if len(text) <= cap else text[:cap] + " …"


def _assemble_digest(counts: list, settled: dict, tail: list,
                     dropped: int, over: int = 0) -> str:
    """The digest's text from its parts. Separate from compact_history so the
    byte cap can rebuild it after dropping a line, rather than cutting the
    finished string at a byte boundary in the middle of a finding."""
    out = []
    if over > 0:
        out.append(
            f"(this digest is {over} bytes over its {DIGEST_BYTE_CAP}-byte cap "
            f"and nothing further may be dropped: what remains is your last "
            f"round in full plus every declined and owner item, none of which "
            f"is droppable. Read it, and if it is unusable say so in a finding "
            f"rather than answering half of it.)")
    out.extend(counts)
    if dropped:
        out.append(f"({dropped} older refuted items are not listed here: this "
                   f"digest is capped at {DIGEST_BYTE_CAP} bytes. They are in "
                   f"the loop's ledger, were answered, and were not reopened. "
                   f"Ask for one by id if an item below depends on it.)")
    if settled["refuted"]:
        out.append("refuted in earlier rounds (do not re-raise without new evidence):")
        out.extend(settled["refuted"])
    if settled["declined"]:
        out.append("declined in earlier rounds — granted as true, and answered by accepting the "
                   "risk rather than by growing the plan. The note on each says which risk was "
                   "accepted. Re-raise one only if you can show the risk is bigger than the note "
                   "says, or name a remedy that costs less than the one that was declined; "
                   "repeating the original finding does not reopen it:")
        out.extend(settled["declined"])
    if settled["owner"]:
        out.append("settled by the owner in earlier rounds (do not re-raise: the decision "
                   "is theirs and is already on the final-review list; raise it only if you "
                   "can show the decision itself rests on something false):")
        out.extend(settled["owner"])
    out.extend(tail)
    return "\n".join(out)


RULES = (
    "Rules for this pass: read the CURRENT plan file (line numbers moved; re-locate by text). "
    "Do not re-report an item marked FOLDED unless the fold itself is wrong or incomplete — then say what is still wrong. "
    "If you disagree with a REFUTED item, restate it with the evidence, or stay silent. "
    "Report new items only where an executor would stop, guess, or act wrongly. "
    "If nothing remains, return findings: []."
)

# The same rules for a seat whose catalogue withholds the tree. It is judging
# the material in its own brief; "read the CURRENT plan file" names a file it
# has no way to open, and a seat told to do the impossible either invents a
# reading or stalls.
RULES_NO_TREE = (
    "Rules for this pass: judge the material in this brief against live sources. "
    "Do not re-report an item marked FOLDED unless the fold itself is wrong or incomplete — then say what is still wrong. "
    "If you disagree with a REFUTED item, restate it with the evidence, or stay silent. "
    "Report new items only where an executor would stop, guess, or act wrongly. "
    "If nothing remains, return findings: []."
)

_SEAT_ROWS: dict | None = None


def reads_tree(seat: str) -> bool:
    """True unless the catalogue says this seat's tools cannot open a file.

    A seat the catalogue does not name keeps today's behaviour. The briefs are
    built for the loop that is running, not for the catalogue's completeness,
    and a row that is missing or unparseable must not silently strip a seat's
    diff -- that failure would look exactly like a converged round.
    """
    global _SEAT_ROWS
    if _SEAT_ROWS is None:
        try:
            _SEAT_ROWS = {s.id: s for s in catalog.load()}
        except (OSError, ValueError):
            _SEAT_ROWS = {}
    row = _SEAT_ROWS.get(seat)
    return catalog.reaches_tree(row) if row is not None else True


# Which launchers take resume=<sid> is the runtime table's to say, so a plan
# that is added or dropped does not leave a stale set behind here.
RESUMABLE = runtimes.resumable_names()

RESUME_HEAD = (
    "=== Round {n}: you are the same reviewer, resumed in your own session ===\n"
    "Your previous findings and what happened to each are listed below, then a\n"
    "unified diff of the plan since you last read it. Re-read only what the diff\n"
    "touches (and anything it makes you doubt); do not re-read the whole plan\n"
    "or the repo from scratch. Return findings in the same schema as before.\n"
    "\n"
    "The diff covers the plan FILE. Anything the plan points at -- a script it\n"
    "calls, a file it says it will edit -- is not in it and may well be where\n"
    "the answer to your last finding landed; the dispositions above name the\n"
    "file each fix went into. Open those yourself.\n"
)


NO_DIFF = "(no change since your last read"

EMPTY_DIFF_TAIL = (
    "\n=== the plan file has not moved since your last read ===\n"
    "You are dispatched anyway because what changed is above: a disposition on\n"
    "your own previous finding. Open the plan and re-check those items against\n"
    "the current text before you answer. Answering from memory alone is failed\n"
    "by the runtime as a reply that never looked, and it lands as a hole rather\n"
    "than as your zero.\n"
)


# A plan is a surface, not a file. grill-plan lets a plan keep a companion
# directory beside it -- `<topic>.md` with `<topic>/` holding the validation
# scripts and the per-phase documents -- and until 2026-10-02 everything here
# snapshotted and diffed the .md alone. Measured on the exsource-jev loop
# (d-ah-20260929-215049): from round 41 on, 79 of 143 findings landed on
# `checks/*.sh`, `verdict.md` and `wiring.md`, so every seat re-read them blind
# each round while the diff said nothing had moved and `carried_seats` carried
# seats whose surface had in fact changed under them.
COMPANION_SNAPSHOT = "plan.snapshot.d"


def companion_dir(plan: Path) -> Path | None:
    """`<topic>/` beside `<topic>.md`, when the plan has one."""
    candidate = plan.with_suffix("")
    return candidate if candidate.is_dir() else None


def surface_files(plan: Path) -> list[tuple[str, Path]]:
    """Every file a seat is expected to read, labelled as the brief names it.

    The plan first, then the companion files in path order, so two renderings
    of the same surface compare line for line.
    """
    out = [(plan.name, plan)]
    directory = companion_dir(plan)
    if directory:
        for path in sorted(p for p in directory.rglob("*") if p.is_file()):
            out.append((f"{directory.name}/{path.relative_to(directory)}", path))
    return out


def _read(path: Path) -> str:
    # errors="replace" rather than a skip: a file that stopped decoding is a
    # change to the surface, and dropping it would read as "nothing moved".
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def _snapshot_surface(snap: Path, plan: Path | None = None
                      ) -> list[tuple[str, Path]]:
    """The same listing, read back out of a round's snapshot.

    `plan` supplies the labels, because the snapshot does not carry them: the
    plan is stored as `plan.snapshot.md` whatever it is called, and the
    companion tree as `plan.snapshot.d/` whatever the directory is called. Pass
    the plan and both sides of a diff get the same name for the same file;
    leave it out and the labels are the snapshot's own, which is enough for
    concatenating the text but not for pairing it.
    """
    plan_label = plan.name if plan else snap.name.replace(".snapshot", "")
    prefix = f"{plan.with_suffix('').name}/" if plan else ""
    out = [(plan_label, snap)] if snap.exists() else []
    directory = snap.parent / COMPANION_SNAPSHOT
    if directory.is_dir():
        for path in sorted(p for p in directory.rglob("*") if p.is_file()):
            out.append((prefix + str(path.relative_to(directory)), path))
    return out


def _joined(parts: list[str]) -> str:
    """Concatenate file contents with nothing of our own added.

    No `=== label ===` headers: this string is measured in lines and searched
    for a finding's quoted text, so a header would be a line the surface does
    not have and, for a one-file plan, would make the count disagree with the
    plan itself. The only thing added is a trailing newline where a file lacks
    one, so the last line of one file and the first of the next stay two lines.
    """
    return "".join(part if part.endswith("\n") else part + "\n"
                   for part in parts if part)


def surface_text(plan: Path) -> str:
    """The whole surface as one string, for measuring what a round could read."""
    return _joined([_read(path) for _, path in surface_files(plan)])


def snapshot_surface(plan: Path, dest: Path) -> None:
    """Keep the plan AND its companion directory as this round read them."""
    shutil.copyfile(plan, dest / "plan.snapshot.md")
    directory = companion_dir(plan)
    target = dest / COMPANION_SNAPSHOT
    if target.exists():
        shutil.rmtree(target)
    if directory:
        shutil.copytree(directory, target)


def plan_diff(prev_snapshot: Path, plan: Path) -> str:
    """The diff across the whole surface, companion files included.

    Keyed by label so a file added or removed between rounds shows up as one
    side being empty, rather than silently falling out of the comparison.
    """
    before = dict(_snapshot_surface(prev_snapshot, plan))
    after = {label: path for label, path in surface_files(plan)}
    chunks = []
    for label in sorted(before | after):
        a = _read(before[label]).splitlines(keepends=True) if label in before else []
        b = _read(after[label]).splitlines(keepends=True) if label in after else []
        chunks.append("".join(difflib.unified_diff(
            a, b, fromfile=f"{label} (your last read)", tofile=f"{label} (now)", n=2)))
    d = "".join(chunks)
    return d or (NO_DIFF + " to the plan)\n")


REWRITTEN_HEAD = (
    "\n=== the draft was rewritten since your last read ===\n"
    "A unified diff of this round would be larger than the plan itself, so you\n"
    "are not being sent one: the pointer would cost more to read than the file\n"
    "it points into. Read the plan whole -- this overrides any line above that\n"
    "tells you not to. The ledger above still says which of your own findings\n"
    "were answered and how.\n"
)


def diff_for_brief(snap: Path, plan: Path) -> str:
    """The diff to put in a brief, or REWRITTEN_HEAD when it has outgrown the
    plan it describes.

    A diff is a pointer to where the draft moved. Once it is larger than the
    draft, the pointer costs more than the thing pointed at and the honest
    instruction is "read it whole". The bound is the plan's own size, not a
    constant: measured over this loop's 55 rounds, 3 trip it -- r2 and r4,
    while the plan was still doubling each round, and r55, the refactor that
    moved the validation scripts out and produced a diff 2.97x the plan it
    described. The other 52 are untouched, so this bounds the pathological
    case rather than imposing a new budget.
    """
    d = plan_diff(snap, plan)
    if d.startswith(NO_DIFF):
        return d
    # The bound is the whole surface, because the diff now covers the whole
    # surface; measuring a companion-file diff against the .md alone would
    # send REWRITTEN_HEAD for any plan whose companions outweigh it.
    return REWRITTEN_HEAD if len(d) > len(surface_text(plan)) else d


def seat_history(st: dict, seat: str, round_n: int) -> str:
    prev = [r for r in st["rounds"] if r["n"] == round_n - 1]
    if not prev:
        return "(no previous round)\n"
    out = []
    for it in prev[0]["items"]:
        if it["seat"] != seat:
            continue
        d = it["disposition"] or {}
        out.append(f"- {it['id']} L{it['line']}: {(it['text'] or '')[:100]} → {d.get('as')}: {d.get('note','')}")
    return ("\n".join(out) + "\n") if out else "(you returned zero findings last round)\n"


def carried_seats(st: dict, round_n: int, state_dir: Path | None,
                  resume: bool) -> dict:
    """Seats whose last answer already stands for the current draft.

    A resumed seat is sent the diff since its own last read, and when that diff
    is empty its brief says so and tells it not to re-read. A seat that then
    answers in one turn is precisely what a tooled runtime's guard calls a hole
    (`grok.py`: "worker answered without looking"). So a round dispatched over
    an unchanged plan turns clean seats into holes, and a hole is not a zero, so
    it forces another round over the same unchanged plan: the loop cannot close.
    It could not learn anything either -- the seat returned zero on this
    byte-identical draft last round, and re-asking buys that zero twice.
    Measured on the exsource-jev loop, round 25: three of four seats holed this
    way after a round whose only defect was a fifth seat's unparseable reply.

    Only a seat that landed `ok` with zero findings is carried. A seat that
    holed is dispatched -- that is the whole point of the re-run -- and so is a
    seat that found something, because its finding's disposition is new
    information even when the plan text did not move.

    Carrying does NOT require a resumable runtime. What is being carried is a
    fact about the draft -- this seat returned zero on these exact bytes -- and
    that fact does not live in a session. An earlier version required
    `runtime in RESUMABLE`, which meant that on a stateless runtime no seat was
    ever carried and every unchanged round re-read the whole plan five times
    over for five zeros already in hand.
    """
    if not resume or round_n < 2 or state_dir is None:
        return {}
    prev = [r for r in st["rounds"] if r["n"] == round_n - 1]
    if not prev:
        return {}
    snap = state_dir / f"r{round_n - 1}" / "plan.snapshot.md"
    if not snap.exists():
        return {}
    if not plan_diff(snap, Path(st["plan"])).startswith(NO_DIFF):
        return {}                      # the plan moved: everyone re-reads
    out = {}
    for seat, ps in (prev[0]["seats"] or {}).items():
        if seat not in st["seats"]:
            continue
        if not (ps.get("ok") and ps.get("findings") == 0):
            continue
        carried = {k: v for k, v in ps.items() if k != "_items"}
        carried["carried_from"] = round_n - 1
        out[seat] = carried
    return out


PHASE_BYTE_CAP = 16_000
# Close enough to the cap that a fold has nowhere to go but inward. The line
# cap could say "at the cap" exactly, because a phase lands on a whole number
# of lines; bytes never land on a round number, so the band is explicit.
PHASE_BYTE_NEAR = PHASE_BYTE_CAP * 19 // 20


def oversized_phases(plan: Path, cap: int = PHASE_BYTE_CAP) -> list[tuple[str, int]]:
    """Phases past the cap, in UTF-8 bytes. grill-plan's split trigger.

    A cap nothing enforces is the cap that was missing. The loop's only actor
    is the one that folds findings in; nothing ever took anything out, so the
    draft could only grow, and a bigger draft is a bigger surface for the next
    round to find in. Refusing the dispatch is what makes shrinking a step of
    the loop rather than something the session might remember to do: measured
    on the doc-ops loop, 54 rounds folded 420 findings and removed nothing.

    Bytes, not lines, by owner ruling 2026-10-01: 行数制限じゃなくてバイト数
    制限をかけた方が良い. A line count was a cap on a quantity that varies
    tenfold for the same number. Measured 2026-10-01 over n=21 plans carrying
    `### Phase` headings under `_dev/plan/` and `_dev/archive/plan/`, each
    plan's largest phase runs from 52 to 500 bytes per line, so the old cap
    admitted a 74-line phase of 36,987 bytes (grill-question-ledger.md) with
    126 lines to spare, and admitted doc-ops-skill.md -- one of the three
    plans the cap was derived to catch -- whose longest phase is 194 lines
    and whose heaviest is 165 lines holding 57,961 bytes.

    16,000 is where 200 lines sat for a plan written in English: the two
    phases that ended the old regime exactly at the cap measure 15,920 and
    15,851 bytes (doc-roles-3.md, exsource-jev.md), both about 79.5 bytes a
    line. The same number is also the widest gap in the corpus near that
    point: 15,920 below it, 17,653 above.

    Bytes rather than characters because the reviewer is a model and what it
    pays is tokens. Japanese is about one token a character and three UTF-8
    bytes; English is about four characters a token and four bytes. Bytes
    track tokens to within about a third across both; `chars/4`, which
    plan.py still uses for its prompt warning, is out by four on Japanese.

    What this does NOT reproduce is the old derivation's clean separation.
    By bytes the healthy and pathological sets overlap: exsource.md, recorded
    as converged, holds 35,732 bytes in its largest phase, more than
    rika-chan-retirement.md's 25,500, which is one of the three. So this cap
    is not a re-expression of the old one and is not claimed to be. It is
    stricter, and the plans it newly refuses include the one the line cap was
    built for and let through.

    Inert on anything that is not a grill-plan draft -- no `### Phase` heading
    means no opinion, because this ledger audits whatever it is pointed at.
    """
    try:
        lines = plan.read_text(encoding="utf-8", errors="replace").split("\n")
    except OSError:
        return []
    if lines and lines[-1] == "":
        lines.pop()            # the trailing newline is not a line of the last phase,
                               # and counting it would measure the last one differently
    heads = [(i, l) for i, l in enumerate(lines) if l.startswith("### Phase ")]
    if not heads:
        return []
    bounds = [i for i, _ in heads] + [len(lines)]
    out = []
    for k in range(len(heads)):
        size = len("\n".join(lines[bounds[k]:bounds[k + 1]]).encode("utf-8"))
        if size > cap:
            out.append((heads[k][1].strip(), size))
    return out


def resume_plan(st: dict, round_n: int, resume: bool) -> dict:
    """Per seat, `(session id or None, reason)` for this round's dispatch.

    Resume is the loop's default and, where the runtime table says a runtime
    can resume, it is not optional: a seat that answered last round on a
    resumable runtime and recorded no session id is a plumbing fault, not a
    seat to quietly re-brief. The old code fell back to the digest brief in
    that case, so the standing runtime's seats re-read the whole plan every round from
    2026-08-06 until resume was wired on 2026-09-24 and nothing in the output
    ever said so. This function raises instead, and every other non-resumed
    seat carries the reason it was not resumed so the caller can print it.
    """
    prev = [r for r in st["rounds"] if r["n"] == round_n - 1]
    prev_seats = prev[0]["seats"] if prev else {}
    plan = {}
    for seat in st["seats"]:
        ps = prev_seats.get(seat) or {}
        if not resume:
            plan[seat] = (None, "--fresh")
        elif round_n < 2:
            plan[seat] = (None, "first round")
        elif not ps:
            plan[seat] = (None, "no previous round for this seat")
        elif not ps.get("ok"):
            plan[seat] = (None, "previous round did not land")
        elif ps.get("runtime") not in RESUMABLE:
            plan[seat] = (None, f"runtime {ps.get('runtime')} is not resumable")
        elif not ps.get("session_id"):
            raise SystemExit(
                f"seat {seat}: runtime {ps.get('runtime')} is resumable and its round "
                f"{round_n - 1} landed, but no session id was recorded. Resume is not "
                "optional on a resumable runtime -- dispatching now would re-read the "
                "whole plan and call it a continuation. Fix the launcher's session id "
                "(it is `session_id` on the worker result), or pass --fresh --why "
                "'<reason>' to say in the ledger that this round is deliberately a "
                "cold read.")
        else:
            plan[seat] = (ps["session_id"], "resumed")
    return plan


def brief_bytes(briefs: list) -> dict:
    """{seat: UTF-8 bytes of the brief it is about to receive}."""
    return {b["seat"]: len(b["brief"].encode("utf-8")) for b in briefs}


def previous_brief_bytes(st: dict) -> dict:
    """The sizes recorded at the most recent dispatch, or {} on round 1.

    Read out of the log rather than kept as one current value, because the
    number that matters is the delta and a single slot would lose it the
    moment a round was re-run.
    """
    for event in reversed(st.get("log") or []):
        if event.get("event") == "dispatch" and event.get("brief_bytes"):
            return event["brief_bytes"]
    return {}


def brief_size_line(sizes: dict, previous: dict) -> str:
    """One line naming every brief's size and how much it moved.

    Nothing reported this, and the cost of not reporting it is measured: the
    `outside` seat's brief grew from 43,309 to 72,213 characters across rounds
    46 to 48 and the seat stopped answering, and 19 further rounds were paid
    for before anyone counted the characters. `plan.warn_prompt_budget` does
    not catch it -- its threshold is 180,000 TOKENS, roughly 720,000
    characters, so a brief can quadruple inside the quiet zone.
    """
    parts = []
    for seat, size in sorted(sizes.items(), key=lambda kv: (-kv[1], kv[0])):
        was = previous.get(seat)
        delta = f" ({size - was:+d})" if isinstance(was, int) else ""
        parts.append(f"{seat} {size}{delta}")
    return "brief bytes: " + "  ".join(parts)


def quiet_seat_lines(st: dict, round_n: int, sizes: dict,
                     previous: dict) -> list:
    """A seat that returned zero while its brief grew, named as a doubt.

    Zero findings is the loop's goal, so this cannot be a refusal and is not a
    warning about the seat's answer. It is the one signature that distinguishes
    a satisfied seat from a seat that stopped reading, and it was available
    every round of the loop where it mattered: `outside` returned ok, 402 to
    721 bytes, findings empty, for 19 consecutive rounds while its brief kept
    growing.
    """
    prev = [r for r in st["rounds"] if r["n"] == round_n - 1]
    if not prev:
        return []
    out = []
    for seat, data in sorted((prev[0]["seats"] or {}).items()):
        if seat not in sizes or not data.get("ok") or data.get("findings"):
            continue
        was = previous.get(seat)
        if not isinstance(was, int) or sizes[seat] <= was:
            continue
        out.append(
            f"note: {seat} returned zero last round and its brief grew "
            f"{sizes[seat] - was} bytes. A zero from a seat whose material is "
            f"still growing may be a seat that stopped reading rather than a "
            f"seat with nothing left to say. Check its result size.")
    return out


def build_briefs(st: dict, round_n: int, state_dir: Path | None = None,
                 resume: bool = False, compact_percent: int | None = None,
                 skip: dict | None = None) -> list[dict]:
    """One brief per seat. Default: base brief + compacted history (a fresh
    process). With resume=True a seat whose previous round recorded a session
    id is continued in that session with a short brief: its own previous
    findings with dispositions + the plan diff since the previous round's
    snapshot. A seat with no session id (a hole, or a runtime not in
    RESUMABLE) falls back to the
    fresh form. compact_percent pins the resumed seat's own compaction
    variable, where its runtime row names one, so the CLI compacts itself
    before its context cliff."""
    hist = compact_history(st)
    plan_rows = resume_plan(st, round_n, resume)
    prev = [r for r in st["rounds"] if r["n"] == round_n - 1]
    prev_seats = prev[0]["seats"] if prev else {}
    snap = (state_dir / f"r{round_n - 1}" / "plan.snapshot.md") if state_dir else None
    out = []
    for seat in st["seats"]:
        if skip and seat in skip:
            continue
        base = st["briefs"].get(seat) or st["briefs"].get("*")
        if not base:
            raise SystemExit(f"no base brief for seat {seat}")
        ps = prev_seats.get(seat) or {}
        # Only a runtime whose table row sets `resumable` is continued
        # (measured 2026-09-02); any other runtime records a
        # session id its launcher ignores, and the short diff brief alone
        # would under-brief a fresh process. Which seats those are is
        # `resume_plan`'s to say, and it raises rather than falling back where
        # a resumable runtime lost its session id.
        sid = plan_rows[seat][0]
        tree = reads_tree(seat)
        if sid:
            diff = (diff_for_brief(snap, Path(st["plan"])) if snap and snap.exists()
                    else "(no snapshot of your last read; re-read the plan)\n")
            text = (RESUME_HEAD.format(n=round_n)
                    + "\n--- your previous findings ---\n" + seat_history(st, seat, round_n)
                    + "\n--- plan diff ---\n" + diff + "\n" + RULES)
            # A seat reaches this line with an empty diff when its own finding
            # was refuted or handed to the owner: the disposition is new, the
            # plan text is not. RESUME_HEAD has just told it not to re-read, and
            # a tooled seat that obeys is failed as a reply that never looked.
            # Carrying is not available here -- the seat is dispatched precisely
            # because something about it changed -- so the brief must send it
            # back to the file instead.
            if diff.startswith(NO_DIFF):
                text += EMPTY_DIFF_TAIL
            row = {"seat": seat, "brief": text, "resume": sid}
            env = runtimes.compact_env(ps.get("runtime"), compact_percent)
            if env:
                row["env"] = env
            out.append(row)
            continue
        text = base
        if round_n > 1 and not tree:
            # This seat's catalogue withholds the repository tree (`outside`
            # carries `tools: web` and `withhold: the repository tree`). A plan
            # diff names a file it has no way to open, and every line around it
            # tells it to go read that file. Round 55 sent `outside` 345,423
            # characters of diff on top of its own material; the dispatch timed
            # out at 900s having answered nothing (`invocations: 0`) and landed
            # as a hole -- a full seat's cost spent on text it could not use.
            text += (f"\n\n=== Round {round_n} (same seat, append-only ledger) ===\n{hist}"
                     f"\n{RULES_NO_TREE}")
        elif round_n > 1:
            # A stateless seat gets the diff too. The resumed path has always sent
            # one; this path sent none, which is backwards -- a seat with no memory
            # of its last read needs to be told where the draft moved more than one
            # that can scroll back. It still reads the plan (it has not seen the
            # unchanged text either), so the header says "start here", not
            # "do not re-read".
            diff = (diff_for_brief(snap, Path(st["plan"]))
                    if snap and snap.exists()
                    else "(no snapshot of the previous round; read the plan whole)\n")
            text += (f"\n\n=== Round {round_n} (same seat, append-only ledger) ===\n{hist}"
                     f"\n\n--- what moved in the plan since the previous round ---\n"
                     f"You have no memory of the earlier text, so read the plan; but every\n"
                     f"fix listed in the ledger above landed in the hunks below, so start\n"
                     f"there and check the contracts they touch.\n{diff}"
                     f"\n{RULES}")
        out.append({"seat": seat, "brief": text})
    return out


# ---------------------------------------------------------------- commands

def oversize_text(over: list) -> str:
    """The one wording for a plan past the phase cap, for `open` and `run`.

    `open` prints it and opens anyway; `run` refuses with it. Two copies of
    this paragraph would be the cheapest way to let the warning promise
    something the refusal does not do, and the warning's whole value is that
    it is the refusal, said earlier.
    """
    return ("; ".join(f"{h} is {n} bytes" for h, n in over)
            + f"\nthe cap is {PHASE_BYTE_CAP} bytes and it is a split trigger, not a style note. Split the "
              "phase, or move the detail to a Target file and leave behind the command that runs "
              "it -- a validation written out in full is attack surface that buys findings which "
              "are answered with more of it. Dispatching over this spends a round widening the "
              "thing that made the round expensive.")


def cmd_open(a) -> int:
    plan = Path(a.plan).expanduser().resolve()
    if not plan.exists():
        raise SystemExit(f"plan not found: {plan}")
    seats = [s.strip() for s in a.seats.split(",") if s.strip()]
    briefs = {}
    if a.brief_file:
        briefs["*"] = Path(a.brief_file).read_text(encoding="utf-8")
    for spec in a.brief_file_for or []:
        seat, _, path = spec.partition("=")
        briefs[seat] = Path(path).read_text(encoding="utf-8")
    for s in seats:
        if s not in briefs and "*" not in briefs:
            raise SystemExit(f"seat {s} has no brief (--brief-file or --brief-file-for {s}=path)")
    slug = slug_for(plan)
    state_dir = HOME_STATE / slug
    if (state_dir / STATE_FILE).exists() and not a.force:
        raise SystemExit(f"loop already open at {state_dir} (use --force to re-open)")
    state_dir.mkdir(parents=True, exist_ok=True)
    cwd = str(Path(a.cwd).resolve()) if a.cwd else default_cwd(plan)
    st = {"slug": slug, "plan": str(plan), "cwd": cwd, "seats": seats, "briefs": briefs,
          "status": "open", "opened": now(), "rounds": [], "in_flight": None,
          "pane": pane_id(), "session": session_id(),
          "gate": {"blocks": 0, "fingerprint": None, "released": 0}, "log": []}
    save_state(state_dir, st)
    reg = load_registry()
    reg[str(state_dir)] = {"cwd": cwd, "plan": str(plan), "opened": st["opened"],
                           "pane": pane_id(), "session": session_id()}
    save_registry(reg)
    print(f"opened {state_dir} for {plan} seats={seats}")
    # Printed because it is the one field a session does not choose and cannot
    # see afterwards without reading the state file, and a wrong one makes
    # every finding in the loop miss.
    print(f"  run root: {cwd}" + ("" if a.cwd else " (the plan's repository)"))
    # Said at open, where splitting is free, rather than only at `run`, where
    # the briefs are already written. `run` is still the gate: this does not
    # refuse, because a loop that is not registered is a loop whose Stop hook
    # is not holding anyone to the split either.
    over = oversized_phases(plan)
    if over:
        print("warning: this plan is over the phase cap and `run` will refuse "
              "it until it is split:\n" + oversize_text(over), file=sys.stderr)
    print(count_line(st)[0])
    return 0


def _land(st: dict, state_dir: Path, dest: Path, round_n: int | None,
          carried: dict | None = None) -> dict:
    seats = read_dest(dest)
    # a carried seat wrote no file: its entry is last round's, marked. It is
    # merged before the count so the round is complete and `missing` in
    # count_line stays what it is for -- a seat that should have answered and
    # did not.
    for seat, entry in (carried or {}).items():
        seats.setdefault(seat, dict(entry))
    if not seats:
        raise SystemExit(f"nothing to land in {dest}: no NN-<seat>.json files")
    n = round_n or (len(st["rounds"]) + 1)
    rnd = {"n": n, "dest": str(dest), "landed": now(), "seats": {}, "items": []}
    items = items_from(n, seats)
    rnd["seats"] = seats
    rnd["items"] = items
    # Append-only, with one narrow replacement. A round that already landed and
    # whose findings carry dispositions is a record of work, and overwriting it
    # loses both the findings and the answers given to them. The comment that
    # used to sit here said this line replaced "an in-flight placeholder", but
    # `in_flight` is a separate field on the state and has never been a round
    # entry, so the filter only ever deleted a landed round. Measured
    # 2026-10-01 in the doc-ops loop: n=2 rounds landed twice (44 and 46), and
    # the first landing of each is gone. A re-land over an untouched round is
    # still allowed -- that is a dispatch being imported again after a crash --
    # and the superseded round is kept under `relanded` so the count is readable
    # afterwards.
    prior = [r for r in st["rounds"] if r["n"] == n]
    if prior:
        answered = [it["id"] for it in prior[0].get("items", [])
                    if it.get("disposition")]
        if answered:
            raise SystemExit(
                f"round {n} already landed on {prior[0].get('landed')} and "
                f"{len(answered)} of its findings carry a disposition "
                f"({', '.join(answered[:3])}{'...' if len(answered) > 3 else ''}). "
                "Landing over it would delete those answers. Land this dispatch "
                "as the next round, or name an unanswered round with --round.")
        rnd["relanded"] = [{k: v for k, v in prior[0].items() if k != "relanded"}]
        rnd["relanded"].extend(prior[0].get("relanded") or [])
    st["rounds"] = [r for r in st["rounds"] if r["n"] != n] + [rnd]
    st["rounds"].sort(key=lambda r: r["n"])
    st["in_flight"] = None
    line, converged = count_line(st)
    if converged:
        st["status"] = "converged"
    st["log"].append({"at": now(), "event": "land", "round": n, "line": line})
    save_state(state_dir, st)
    return rnd


def cmd_land(a) -> int:
    state_dir = resolve_state_dir(a.state)
    st = load_state(state_dir)
    _land(st, state_dir, Path(a.dest).expanduser().resolve(), a.round)
    print(count_line(st)[0])
    print(cost_line(st))
    return 0 if count_line(st)[1] else 1


def open_ids(st: dict) -> list[str]:
    return [it["id"] for r in st["rounds"] for it in r["items"] if it["disposition"] is None]


def cmd_run(a) -> int:
    state_dir = resolve_state_dir(a.state)
    st = load_state(state_dir)
    if st["status"] in ("closed", "converged"):
        raise SystemExit(f"loop is {st['status']}; nothing to run")
    if st["in_flight"]:
        raise SystemExit(f"round {st['in_flight']['round']} is in flight (pid {st['in_flight']['pid']}); land it or wait")
    pending = open_ids(st)
    if pending:
        raise SystemExit("cannot dispatch: findings without disposition: " + ", ".join(pending)
                         + "\nrecord each with `rounds.py disposition --ids ... --as folded|refuted|declined|owner --note ...`")
    over = oversized_phases(Path(st["plan"]))
    if over:
        raise SystemExit("cannot dispatch: " + oversize_text(over))
    n = len(st["rounds"]) + 1
    dest = state_dir / f"r{n}"
    dest.mkdir(exist_ok=True)
    resume = bool(getattr(a, "resume", False))
    fresh_why = getattr(a, "fresh_why", None)
    if not resume and not fresh_why:
        raise SystemExit(
            "--fresh without --why: a cold round re-reads the whole plan in every "
            "seat, which is the cost resume exists to remove, and a loop that took "
            "it silently is how 228 of 228 dispatches re-read one plan. Say "
            "why in one line (it goes in the ledger), or drop --fresh.")
    carried = carried_seats(st, n, state_dir, resume)
    briefs = build_briefs(st, n, state_dir=state_dir, resume=resume,
                          compact_percent=getattr(a, "compact_percent", None),
                          skip=carried)
    if not briefs:
        raise SystemExit(
            f"round {n} would dispatch nobody: every seat's zero still stands on "
            "this draft. Change the plan, or close the loop.")
    sizes = brief_bytes(briefs)
    previous = previous_brief_bytes(st)
    (dest / "briefs.json").write_text(json.dumps(briefs, ensure_ascii=False, indent=1), encoding="utf-8")
    # Snapshot of the surface as this round's seats read it: the next resumed
    # round diffs against it instead of re-reading the whole plan.
    snapshot_surface(Path(st["plan"]), dest)
    cmd = [sys.executable, str(DISPATCH), "--briefs", str(dest / "briefs.json"), "--dest", str(dest), "--cwd", st["cwd"]]
    cmd += a.dispatch_arg or []
    st["in_flight"] = {"round": n, "pid": os.getpid(), "started": now(), "dest": str(dest)}
    resumed = [b["seat"] for b in briefs if b.get("resume")]
    st["log"].append({"at": now(), "event": "dispatch", "round": n, "cmd": cmd,
                      "resumed": resumed, "brief_bytes": sizes,
                      **({"fresh_why": fresh_why} if fresh_why else {})})
    save_state(state_dir, st)
    print(f"round {n}: dispatching {len(briefs)} seats → {dest}", flush=True)
    print(f"round {n}: " + brief_size_line(sizes, previous), flush=True)
    for line in quiet_seat_lines(st, n, sizes, previous):
        print(line, flush=True)
    # Resume is silent when it works and silent when it does not, and the second
    # silence is the expensive one: name both halves here so a round that quietly
    # went cold is visible in the same place the dispatch is.
    rows = resume_plan(st, n, resume)
    cold = [f"{s} ({r})" for s, (sid, r) in sorted(rows.items())
            if not sid and s not in (carried or {}) and any(b["seat"] == s for b in briefs)]
    print(f"round {n}: resumed {', '.join(sorted(resumed)) or 'none'}"
          + (f" | cold {', '.join(cold)}" if cold else ""), flush=True)
    if carried:
        print(f"round {n}: carrying {', '.join(sorted(carried))} "
              "(plan unchanged since their last read)", flush=True)
    log = (dest / "dispatch.log").open("w", encoding="utf-8")
    rc = subprocess.call(cmd, stdout=log, stderr=subprocess.STDOUT, cwd=st["cwd"])
    log.close()
    st = load_state(state_dir)
    st["log"].append({"at": now(), "event": "dispatch-exit", "round": n, "rc": rc})
    _land(st, state_dir, dest, n, carried=carried)
    st = load_state(state_dir)
    line, converged = count_line(st)
    print(line)
    print(cost_line(st))
    surface = surface_line(st)
    if surface:
        print(surface)
    return 0 if converged else 1


def _round_snapshot(rnd: dict) -> str | None:
    """The surface as that round's seats read it, or None when not kept.

    The self-audit share asks whether a finding stands on text the previous
    round did not have. Reading the plan file alone answered that question
    about a fraction of what the seats were looking at: a finding quoting
    `checks/phase8.sh` counted as standing on new text every round, because
    the snapshot it was compared against never contained that file.
    """
    try:
        snap = Path(rnd["dest"]) / "plan.snapshot.md"
    except (KeyError, TypeError):
        return None
    if not snap.exists():
        return None
    return _joined([_read(path) for _, path in _snapshot_surface(snap)]) or None


def _line_count(text: str) -> int:
    return text.count("\n") + (0 if text.endswith("\n") or not text else 1)


def surface_line(st: dict) -> str | None:
    """Two numbers that say whether the loop is auditing the plan or its own repairs.

    Neither was measurable from inside the loop, and both decide whether its
    convergence condition is reachable. `count_line` reports the plan standing
    still; this reports the plan growing and the panel turning on the growth.

    Measured 2026-10-01 over the whole exsource-jev loop, 65 rounds: the plan
    went from 1049 lines to 2274, +117%, entirely from folds -- 587 folded
    against 16 refuted and 4 declined, so 96.7% of every finding was answered
    by making the document bigger. The per-phase cap, 200 lines at the time,
    held the entire
    way, which is why nothing objected: the cap bounds each phase's shape and
    says nothing about the surface a reviewer reads. Of the 171 findings the
    cold rounds 59 to 65 returned, 98 quote text that did not exist when the
    loop last converged at round 58, so the majority of the work at that point
    was the panel auditing what previous rounds had written.

    Nothing here gates. The share is reported, not thresholded, because the
    seven rounds measured run 53%, 41%, 67%, 57%, 30%, 50% and 44% against the
    round before them: a real signal with no stable cut, and inventing one
    would be a guard calibrated on nothing. What was missing was the number,
    not a rule -- the owner asked why the audit was looping on a loop whose own
    record had answered it, and no line anywhere printed either figure.
    """
    rounds = st.get("rounds") or []
    if not rounds:
        return None
    rnd = rounds[-1]
    cur = _round_snapshot(rnd)
    if cur is None:
        return None
    prev_rnd = rounds[-2] if len(rounds) > 1 else None
    prev = _round_snapshot(prev_rnd) if prev_rnd else None
    parts = [f"plan {_line_count(cur)} lines"]
    if prev is not None:
        parts.append(f"{_line_count(cur) - _line_count(prev):+d} since round {prev_rnd['n']}")
        quoting = [i for i in (rnd.get("items") or []) if i.get("text")]
        if quoting:
            own = sum(1 for i in quoting if i["text"] not in prev)
            parts.append(f"{own} of {len(quoting)} findings quote text round "
                         f"{prev_rnd['n']} did not have ({round(100 * own / len(quoting))}%)")
    return f"seats-rounds {st['slug']} round {rnd['n']}: " + " | ".join(parts)


def cmd_disposition(a) -> int:
    state_dir = resolve_state_dir(a.state)
    st = load_state(state_dir)
    ids = [i.strip() for i in a.ids.split(",") if i.strip()]
    if a.as_ not in DISPOSITIONS:
        raise SystemExit(f"--as must be one of {DISPOSITIONS}")
    if not a.note.strip():
        raise SystemExit("--note is required: say what changed (folded), what evidence kills it "
                         "(refuted), or which risk is being accepted (declined)")
    if a.as_ == "declined" and len(a.note.strip()) < 40:
        raise SystemExit(
            "a declined finding needs a note naming the risk being accepted and why the fix "
            "costs more than the risk -- this is the one disposition that closes a true finding "
            "without changing anything, and it is read back by the owner at final review and by "
            "the seat that raised it. Under 40 characters is a verdict, not a reason.")
    missing = set(ids) - {it["id"] for r in st["rounds"] for it in r["items"]}
    if missing:
        raise SystemExit(f"unknown finding ids: {sorted(missing)}")
    targets = [it for r in st["rounds"] for it in r["items"] if it["id"] in ids]
    # A finding the verifier refuted may not be folded on the quiet. `refuted`
    # means verify.py read the file, ran the search or fetched the URL and the
    # assertion was false against the tree at a recorded rev. Folding it writes
    # a change into the plan on the strength of a claim the machine disproved.
    # Measured 2026-10-01 over the exsource-jev record, n=66 rounds: 135 such
    # findings were folded, because the loop never read the ledger and nothing
    # here could tell. The override is a flag with a reason, not a default: the
    # verifier can be wrong about a true finding -- an out-of-date rev, a quote
    # the seat spelled loosely -- and when it is, the run says so in its own
    # command line.
    if a.as_ == "folded":
        refuted = [it for it in targets
                   if verdict_family(it.get("verdict")) == "refuted"]
        if refuted and not (a.despite_verdict or "").strip():
            lines = "\n".join(
                f"  {it['id']}: {it.get('verdict')} — {it.get('path')}:{it.get('line')}"
                for it in refuted)
            raise SystemExit(
                f"{len(refuted)} of these findings were refuted by the verifier, "
                f"which checked the assertion against the tree:\n{lines}\n"
                "Folding one changes the plan on a claim the machine disproved. "
                "Record it as refuted, or pass --despite-verdict with the reason "
                "the verdict is wrong about this finding.")
    # A fold onto a phase already at the cap has nowhere to put the repair
    # except inside a phase the cap says is full, so the fold is paid for by
    # compressing reasoning out and packing facts in. Measured 2026-10-01 on
    # _dev/plan/exsource-jev.md, n=10 phases: six sat at exactly 200 lines
    # while the per-phase cap was satisfied the whole way. Warned rather than
    # refused: moving detail to a Target is the fix, and that is a judgment
    # about this phase, not something the ledger can make.
    if a.as_ == "folded":
        at_cap = oversized_phases(Path(st["plan"]), cap=PHASE_BYTE_NEAR)
        if at_cap:
            names = ", ".join(f"{n} ({ln} bytes)" for n, ln in at_cap)
            print(f"warning: {len(at_cap)} phase(s) are within reach of the "
                  f"{PHASE_BYTE_CAP}-byte cap: {names}. A fold here is paid for by "
                  "packing the phase tighter; moving detail to a Target is the "
                  "move the cap is asking for.", file=sys.stderr)
    found = 0
    for it in targets:
        entry = {"as": a.as_, "note": a.note.strip(), "at": now()}
        if (a.despite_verdict or "").strip():
            entry["despite_verdict"] = a.despite_verdict.strip()
            entry["verdict_was"] = it.get("verdict")
        # Append-only: the previous disposition is kept rather than replaced, so
        # a re-disposition leaves a trail. `disposition` stays the current one,
        # which is what every reader already expects. Measured 2026-10-01: the
        # overwrite was silent, so a finding re-dispositioned after a session
        # changed its mind read as though it had only ever had one answer.
        if it.get("disposition"):
            it.setdefault("superseded", []).append(it["disposition"])
        it["disposition"] = entry
        found += 1
    st["log"].append({"at": now(), "event": "disposition", "ids": ids, "as": a.as_,
                      "despite_verdict": (a.despite_verdict or "").strip() or None})
    save_state(state_dir, st)
    print(f"recorded {found} × {a.as_}; still open: {len(open_ids(st))}")
    print(count_line(st)[0])
    return 0


def cmd_add_seat(a) -> int:
    """Add a seat to an open loop without touching its rounds. The new seat is
    counted from the next round; a round landed before it joined is not a hole for it."""
    state_dir = resolve_state_dir(a.state)
    st = load_state(state_dir)
    if a.seat in st["seats"]:
        raise SystemExit(f"seat {a.seat} already in the loop")
    st["seats"].append(a.seat)
    st["briefs"][a.seat] = Path(a.brief_file).read_text(encoding="utf-8")
    st["log"].append({"at": now(), "event": "add-seat", "seat": a.seat, "from_round": len(st["rounds"]) + 1})
    save_state(state_dir, st)
    print(f"added {a.seat}; seats now {st['seats']}")
    return 0


def cmd_count(a) -> int:
    st = load_state(resolve_state_dir(a.state))
    line, converged = count_line(st)
    print(line)
    print(cost_line(st))
    surface = surface_line(st)
    if surface:
        print(surface)
    return 0 if converged else 1


def cmd_status(a) -> int:
    state_dir = resolve_state_dir(a.state)
    st = load_state(state_dir)
    print(f"state: {state_dir}\nplan: {st['plan']}\nstatus: {st['status']}  seats: {st['seats']}")
    for r in st["rounds"]:
        s = summarize(r)
        print(f"  round {r['n']}: total {s['total']} holes {s['holes']} open {s['open']}  ({r['landed']})")
    if st["in_flight"]:
        print(f"  in flight: {st['in_flight']}")
    print(count_line(st)[0])
    print(cost_line(st))
    surface = surface_line(st)
    if surface:
        print(surface)
    return 0


def _set_status(a, status: str) -> int:
    state_dir = resolve_state_dir(a.state)
    st = load_state(state_dir)
    st["status"] = status
    st["log"].append({"at": now(), "event": status, "reason": getattr(a, "reason", "") or ""})
    save_state(state_dir, st)
    if status == "closed":
        reg = load_registry()
        reg.pop(str(state_dir), None)
        save_registry(reg)
    print(f"{status}: {state_dir}")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("open"); p.add_argument("--plan", required=True); p.add_argument("--seats", required=True)
    p.add_argument("--brief-file"); p.add_argument("--brief-file-for", action="append", metavar="SEAT=PATH")
    p.add_argument("--cwd", help="the tree under review, passed to every dispatch. "
                                 "Default: the plan's repository root, not the plan's own directory")
    p.add_argument("--force", action="store_true"); p.set_defaults(fn=cmd_open)
    p = sub.add_parser("run"); p.add_argument("--state"); p.add_argument("--dispatch-arg", action="append")
    p.add_argument("--resume", dest="resume", action="store_true", default=True, help="(default) continue each seat on a resumable runtime in its previous session; seats without a session id get the digest brief")
    p.add_argument("--fresh", dest="resume", action="store_false", help="fresh process for every seat: base brief + compacted history (the pre-2026-09-02 form). Requires --why: it re-reads the whole plan, which is the cost resume exists to remove")
    p.add_argument("--why", dest="fresh_why", help="the reason this round is a cold read; recorded in the ledger. Required with --fresh")
    p.add_argument("--compact-percent", type=int, default=35, help="percentage a resumed seat compacts itself at, for a runtime whose row names a compaction variable (35 = 175K of 500K, under a 200K cliff)")
    p.set_defaults(fn=cmd_run)
    p = sub.add_parser("land"); p.add_argument("--state"); p.add_argument("--dest", required=True); p.add_argument("--round", type=int); p.set_defaults(fn=cmd_land)
    p = sub.add_parser("disposition"); p.add_argument("--state"); p.add_argument("--ids", required=True)
    p.add_argument("--despite-verdict", default=None,
                   help="fold a finding the verifier refuted; the reason the verdict is wrong")
    p.add_argument("--as", dest="as_", required=True); p.add_argument("--note", required=True); p.set_defaults(fn=cmd_disposition)
    p = sub.add_parser("add-seat"); p.add_argument("--state"); p.add_argument("--seat", required=True); p.add_argument("--brief-file", required=True); p.set_defaults(fn=cmd_add_seat)
    p = sub.add_parser("count"); p.add_argument("--state"); p.set_defaults(fn=cmd_count)
    p = sub.add_parser("status"); p.add_argument("--state"); p.set_defaults(fn=cmd_status)
    for name in ("pause", "close"):
        p = sub.add_parser(name); p.add_argument("--state"); p.add_argument("--reason", required=True)
        p.set_defaults(fn=(lambda a, n=("paused" if name == "pause" else "closed"): _set_status(a, n)))
    p = sub.add_parser("resume"); p.add_argument("--state"); p.set_defaults(fn=lambda a: _set_status(a, "open"))
    a = ap.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
