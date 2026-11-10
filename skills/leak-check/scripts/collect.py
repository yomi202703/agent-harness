#!/usr/bin/env python3
"""Collect failure records from the fleet into the hub, through the scanner.

This is the one step of the failures role that reads another repository, and
it runs only on the owner's word. Each repository files its own failures under
`docs/failures/` (`check_failure_records.py` is the form); this script copies
the committed ones into agent-harness's collection events, one new file each
under `docs/failures/events/` (docs/specs/local-main-pr-only.md item 2), after
`leak_scan.sh` has passed the exact bytes that will be written, so nothing
private crosses a repository boundary without the detectors having seen it.
Design: `_dev/plan/failures-design.md`; the role: `governance-failures.md`.

    collect.py collect --repos ~/Projects/TDF,~/Projects/ivy [--rescan]
    collect.py review  f-ah-20261005-012844 --became check=skills/codex-ops/scripts/remeasure.py
    collect.py reject  f-ah-20261005-013019 --reason "a fix in epistemic language"
    collect.py digest
    collect.py groups [--json]

What `collect` does, and the reasons that are not obvious from the code:

- Only committed records are read, as the HEAD blob and not the working tree,
  so what the scanner saw is what the hub stores and a record still being
  written is not copied half done.
- Reconciliation is a set difference on (repository, id, sha256), never a
  clock watermark. An older id can arrive later through a merge, a restored
  repository or a fleet member added today, and a watermark would skip it
  silently, which is the one failure this system must not have.
- The scanner runs over the serialised event fields, written to a scratch
  file, with the origin repository as working directory so its own denylist
  applies. A record that trips a detector is `withheld`: the hub gets the id,
  the repository and the detector's fingerprint lines, never the text. The
  scanner's own output is fingerprints only (masked values, file:line), which
  is why those lines may be stored.
- Every event carries the scanner revision and the denylist hash it passed
  under. A pass is not permanent clearance: `--rescan` re-runs every record
  whose latest verdict was reached under a different policy and appends the
  new verdict. Nothing is ever edited or removed from the log.
- Nothing is written into a repository being read. `git status` there is the
  same before and after, and the tests hold that.

`review` and `reject` append the two states the review session produces.
`became` is `check=<path>`, `policy=<unit>`, `env=<unit>` or `open`: what the
failure turned into, never a prose lesson (owner, 2026-10-05). `digest` prints
the review's worklist: unreviewed records by repository with their premises,
the `open` shapes, and the records whose `source` or `decision` is UNKNOWN.
`groups` reads agent-harness's own failure records at their current status
(`docs/failures/records/`, `status/`) and its links (`links/`) and
prints the candidate same-failure groups that hold a `recorded` record: records
already linked as the same failure, joined with records whose premise, as
digest presents it, has the same shape. A candidate is not a decision; the
worker started for the group decides which records are the same failure.
Review requires a current collected verdict displayed by digest and refuses a
second answer for the same record revision unless the earlier answer is `open`. Digest receipts are local state in
the hub's Git directory (or .leak-check/ for a standalone --hub directory).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
import tempfile
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILL = HERE.parent
HUB_DEFAULT = SKILL.parents[1]
sys.path.insert(0, str(HUB_DEFAULT / "scripts"))

import check_failure_records as form  # noqa: E402  # pyright: ignore[reportMissingImports]

SCANNER_DEFAULT = SKILL / "leak_scan.sh"
LOG_REL = Path("docs/failures") / form.LOG_NAME
FIELDS = form.RECORD_FIELDS_IN_EVENT

NEXT = {
    "withheld": "open the record in its own repository at the file:line the fingerprint names, "
                "redact or move the private value, file a new record (the old one is immutable), "
                "and run collect again; a withheld record is still cited by id",
    "scanner-error": "run `sh {scanner} doctor` in the repository named; the scanner could not read "
                     "or could not enumerate, and a blind pass is not a pass",
    "unknown": "the review starts with these: a record whose source or decision is UNKNOWN was "
               "filed without a search; search its provenance, then record the answer with review or reject",
    "invalid": "the record fails the form in its own repository; run "
               "`python3 scripts/check_failure_records.py --root <repo>` there",
}


def refuse(message: str, move: str) -> int:
    print(f"ERROR: {message}", file=sys.stderr)
    print(f"NEXT: {move}", file=sys.stderr)
    return 1


class Parser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        refuse(message, "run collect.py --help or collect.py <command> --help, correct the arguments, and retry")
        raise SystemExit(2)


def git(root: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(("git", "-C", str(root), *args), capture_output=True, text=True, check=False)


def now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def store(hub: Path) -> bool:
    """Whether the hub keeps its events one file each (local-main-pr-only item 2)."""
    return form.record_store(hub / "docs/failures")


def read_events(hub: Path) -> list[dict]:
    """The hub's collection events, in the order they were written."""
    if store(hub):
        return [json.loads(text) for _, text in form.worktree_files(hub / "docs/failures")(form.EVENTS_DIR)]
    return read_log(hub / LOG_REL)


def append_event(hub: Path, event: dict) -> None:
    """One new event file in the store; else one line appended to the log."""
    if store(hub):
        form.write_store(hub / "docs/failures", form.EVENTS_DIR, event)
    else:
        append(hub / LOG_REL, event)


def read_log(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    events = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        if raw.strip():
            events.append(json.loads(raw))
    return events


def append(path: Path, event: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(event, ensure_ascii=False, sort_keys=True) + "\n"
    with open(path, "a", encoding="utf-8") as stream:
        stream.write(line)


def locator(path: Path) -> str:
    """The repository as the log names it: `~/...` under the owner's home, the
    absolute path elsewhere. The scanner reads the whole appended line, and an
    absolute home path in the `repo` key is a HOMEPATH hit on every event
    (f-ah-20261005-015947)."""
    home = Path.home()
    try:
        return "~/" + path.relative_to(home).as_posix()
    except ValueError:
        return str(path)


def scanner_revision(scanner: Path) -> str:
    """The scanner's last commit in the hub, else the sha256 of its bytes."""
    done = git(scanner.parent, "log", "-1", "--format=%h", "--", scanner.name)
    rev = done.stdout.strip() if done.returncode == 0 else ""
    return rev or hashlib.sha256(scanner.read_bytes()).hexdigest()[:12]


def denylist_hash(repo: Path, scanner: Path) -> str:
    """One hash over every denylist the scanner would load for `repo`, in the
    scanner's own order (global, git common dir, repo root); `none` when there
    is none. Which files, and in which order, is the scanner's contract."""
    candidates = [scanner.parent / ".leak-denylist"]
    common = git(repo, "rev-parse", "--git-common-dir")
    if common.returncode == 0 and common.stdout.strip():
        candidates.append((repo / common.stdout.strip()).resolve() / "leak-denylist")
    candidates.append(repo / ".leak-denylist")
    digest = hashlib.sha256()
    found = False
    for path in candidates:
        if path.is_file():
            found = True
            digest.update(path.name.encode() + b"\0" + path.read_bytes() + b"\0")
    return digest.hexdigest()[:12] if found else "none"


def failure_directory(repo: Path) -> str | None:
    """The first failure directory HEAD holds, else None."""
    for rel in form.FAILURE_DIRS:
        if git(repo, "cat-file", "-e", f"HEAD:{rel}").returncode == 0:
            return rel
    return None


def record_storage(repo: Path, directory: str | None) -> bool:
    """Whether HEAD keeps its failure records one file each."""
    return directory is not None and git(
        repo, "cat-file", "-e", f"HEAD:{directory}/{form.RECORDS_DIR}").returncode == 0


def structured_storage(repo: Path) -> bool:
    """Whether HEAD keeps its failure records as JSON: one file each, or the one JSON file."""
    directory = failure_directory(repo)
    return directory is not None and (record_storage(repo, directory) or git(
        repo, "cat-file", "-e", f"HEAD:{directory}/{form.JSON_NAME}").returncode == 0)


def committed_records(repo: Path) -> tuple[dict[str, tuple[bytes, dict[str, str] | None]], list[str]]:
    """`{id: (blob bytes, fields)}` for every valid failure record in HEAD, and
    one message per record or line left out as invalid, so one bad repository
    is reported as the markdown path reports it instead of ending the run.
    A JSON record's fields are its own values, never reparsed from markdown,
    which would fold blank lines and indentation; a markdown record's fields
    are None until its blob is parsed."""
    directory = failure_directory(repo)
    if directory is None:
        return {}, []
    structured = git(repo, "show", f"HEAD:{directory}/{form.JSON_NAME}")
    if record_storage(repo, directory):
        rel = f"{directory}/{form.RECORDS_DIR}"
        records, links, _, issues = form.read_store(form.git_files(repo, "HEAD", directory))
        invalid = [issue.format() for issue in issues]
        ids = [r.get("id") for r in records]
        group_of = form.groups(ids, links)
    elif structured.returncode == 0:
        rel = f"{directory}/{form.JSON_NAME}"
        records, issues = form.parse_json(structured.stdout, Path(rel))
        invalid = [issue.format() for issue in issues]
        ids = [r.get("id") for r in records]
        links = git(repo, "show", f"HEAD:{directory}/{form.RELATIONS_NAME}")
        group_of = form.groups([i for i in ids if isinstance(i, str)], form.parse_links(
            links.stdout, Path(directory) / form.RELATIONS_NAME, ids)[0] if links.returncode == 0 else [])
    if record_storage(repo, directory) or structured.returncode == 0:
        out = {}
        for record in records:
            record_id = record.get("id")
            if ids.count(record_id) > 1:
                continue
            problems = form.record_shape(record, group_of.get(record_id), earlier_stop=True)
            if problems:
                invalid.append(f"{rel} id {record_id!r}: " + "; ".join(problems))
                continue
            fields = {k: record[k] for k in FIELDS}
            # The collection identity predates storage. Reuse the original
            # markdown bytes when history has them and all six fields agree.
            old_path = f"{directory}/{record_id}.md"
            revision = git(repo, "log", "-1", "--format=%H", "--diff-filter=AM", "HEAD", "--", old_path)
            if revision.returncode == 0 and revision.stdout.strip():
                old = git(repo, "show", f"{revision.stdout.strip()}:{old_path}")
                parsed, problems = form.parse_record(Path(record_id + ".md"), old.stdout)
                if old.returncode == 0 and not problems and all(parsed.fields.get(k) == record.get(k) for k in form.FIELDS):
                    out[record_id] = old.stdout.encode("utf-8"), fields
                    continue
            lines = [f"# {record_id}", ""]
            for key in form.FIELDS:
                value = record[key].replace("\n", "\n  ")
                lines.append(f"- {key}: {value}")
            out[record_id] = ("\n".join(lines) + "\n").encode("utf-8"), fields
        return out, invalid
    listing = git(repo, "ls-tree", "-r", "--name-only", "-z", f"HEAD:{directory}")
    out: dict[str, tuple[bytes, dict[str, str] | None]] = {}
    for name in listing.stdout.split("\0"):
        if not name.endswith(".md") or name in form.SKIP_NAMES or "/" in name:
            continue
        blob = subprocess.run(("git", "-C", str(repo), "show", f"HEAD:{directory}/{name}"),
                              capture_output=True, check=False)
        if blob.returncode == 0:
            out[name[:-3]] = blob.stdout, None
    return out, []


def parse_blob(record_id: str, blob: bytes, scratch: Path,
               known: dict[str, str] | None = None) -> tuple[dict[str, str] | None, list[str]]:
    if known is not None:
        return known, []
    path = scratch / f"{record_id}.md"
    path.write_bytes(blob)
    record, issues = form.parse_record(path)
    issues.extend(form.check_record(record))
    if issues:
        return None, [issue.message for issue in issues]
    return {name: record.fields[name] for name in FIELDS}, []


def scan(scanner: Path, repo: Path, record_id: str, event: dict, scratch: Path) -> tuple[int, list[str]]:
    """Run the scanner over the line that would be appended, the whole event and
    not only its fields: every key reaches the log, so every key is scanned
    (f-ah-20261005-015947). Returns the exit code and the fingerprint lines
    with the scratch path replaced by the id."""
    payload = scratch / f"{record_id}.json"
    payload.write_text(json.dumps(event, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")
    listing = scratch / f"{record_id}.list"
    listing.write_text(str(payload) + "\n", encoding="utf-8")
    done = subprocess.run(("sh", str(scanner), "--files-from", str(listing)),
                          cwd=repo, capture_output=True, text=True, check=False)
    lines = []
    for line in (done.stdout + done.stderr).splitlines():
        if str(payload) in line or (line.startswith("[") and "]" in line and not line.startswith(("[SCAN-SET]", "[DENY-INSTRUMENT]", "[STALE-"))):
            lines.append(line.replace(str(payload), record_id).strip())
    return done.returncode, lines


def latest_verdicts(events: list[dict]) -> dict[tuple[str, str, str], dict]:
    """The last collected/withheld event per (repo, id, sha256)."""
    out: dict[tuple[str, str, str], dict] = {}
    for event in events:
        if event["state"] in ("collected", "withheld"):
            out[(event["repo"], event["id"], event["sha256"])] = event
    return out


def current_records(events: list[dict]) -> dict[tuple[str, str], dict]:
    """Latest verdict per origin/id; a newer withheld verdict supersedes clearance."""
    return {(e["repo"], e["id"]): e for e in events if e["state"] in ("collected", "withheld")}


def record_key(event: dict) -> tuple[str, str, str]:
    return event["repo"], event["id"], event["sha256"]


def digest_token(event: dict) -> str:
    return hashlib.sha256(json.dumps(event, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def digest_receipt(hub: Path) -> Path:
    # A standalone hub nested inside another checkout must not write that
    # checkout's Git state merely because Git discovers its ancestor.
    top = git(hub, "rev-parse", "--show-toplevel")
    local = hub / ".leak-check"
    if top.returncode == 0 and Path(top.stdout.strip()).resolve() == hub:
        done = git(hub, "rev-parse", "--absolute-git-dir")
        if done.returncode:
            raise OSError("cannot resolve hub Git directory")
        local = Path(done.stdout.strip())
    return local / "leak-check-digest.json"


def unknown_provenance(event: dict) -> bool:
    fields = event["fields"]
    return fields["source"].startswith(form.UNKNOWN) or fields["decision"] == form.UNKNOWN


def collect(args: argparse.Namespace) -> int:
    hub = Path(args.hub).expanduser().resolve()
    scanner = Path(args.scanner).expanduser().resolve()
    repos = [Path(r).expanduser().resolve() for r in args.repos.split(",") if r.strip()]
    events = read_events(hub)
    verdicts = latest_verdicts(events)
    scanner_rev = scanner_revision(scanner)
    counts: dict[str, Counter] = defaultdict(Counter)
    withheld: list[str] = []
    unknown: list[str] = []
    invalid: list[str] = []
    errors: list[str] = []

    with tempfile.TemporaryDirectory(prefix="collect-") as tmp:
        scratch = Path(tmp)
        for repo in repos:
            label = locator(repo)
            if git(repo, "rev-parse", "--show-toplevel").returncode != 0:
                errors.append(f"{label}: not a git repository")
                continue
            policy = denylist_hash(repo, scanner)
            migrated = structured_storage(repo)
            records, unreadable = committed_records(repo)
            for problem in unreadable:
                invalid.append(f"{label}/{problem}")
                counts[label]["invalid"] += 1
            for record_id, (blob, known) in sorted(records.items()):
                sha = hashlib.sha256(blob).hexdigest()
                key = (label, record_id, sha)
                previous = verdicts.get(key)
                if previous is None and migrated:
                    # Only a change of storage keeps an identity across bytes:
                    # a shallow origin may no longer hold the markdown blob,
                    # and cleared immutable fields still identify the record.
                    # A markdown repository reconciles by sha256 alone.
                    fields, problems = parse_blob(record_id, blob, scratch, known)
                    # A withheld verdict carries no fields, so the latest
                    # verdict on any byte revision collected with these fields
                    # decides, a later withheld one included.
                    if fields is not None:
                        shas = {e["sha256"] for e in events if e["repo"] == label and e["id"] == record_id
                                and e["state"] == "collected" and e["fields"] == fields}
                        previous = next((e for e in reversed(events) if e["repo"] == label and
                                         e["id"] == record_id and e["state"] in ("collected", "withheld")
                                         and e["sha256"] in shas), None)
                if previous is not None:
                    same_policy = previous["scanner"] == scanner_rev and previous["denylist"] == policy
                    if same_policy or not args.rescan:
                        counts[label]["unchanged"] += 1
                        continue
                fields, problems = parse_blob(record_id, blob, scratch, known)
                if fields is None:
                    invalid.append(f"{label}/{record_id}: " + "; ".join(problems))
                    counts[label]["invalid"] += 1
                    continue
                base = dict(repo=label, id=record_id, at=now(), sha256=sha,
                            scanner=scanner_rev, denylist=policy)
                event = dict(base, state="collected", fields=fields)
                code, fingerprint = scan(scanner, repo, record_id, event, scratch)
                if code == 0:
                    append_event(hub, event)
                    counts[label]["collected"] += 1
                elif code == 1:
                    append_event(hub, dict(base, state="withheld", fingerprint=fingerprint))
                    counts[label]["withheld"] += 1
                    withheld.append(f"{record_id} ({label}): " + " | ".join(fingerprint))
                else:
                    errors.append(f"{label}/{record_id}: scanner exit {code}: " + " | ".join(fingerprint))
                    counts[label]["error"] += 1

    # Unanswered UNKNOWN provenance survives an unchanged collect. A withheld
    # record is immutable and is answered by a new record, so it is reported
    # only by the run that withheld it.
    labels = {locator(repo) for repo in repos}
    answers = {record_key(e) for e in events if e["state"] in ("reviewed", "rejected")}
    for event in current_records(read_events(hub)).values():
        if event["repo"] in labels and event["state"] == "collected" \
                and record_key(event) not in answers and unknown_provenance(event):
            unknown.append(event["id"])

    for repo in repos:
        label = locator(repo)
        tally = counts[label]
        summary = ", ".join(f"{state} {n}" for state, n in sorted(tally.items())) or "nothing committed"
        print(f"{label}: {summary}")
    for line in withheld:
        print(f"ERROR: withheld: {line}")
    for line in invalid:
        print(f"ERROR: invalid: {line}")
    for line in errors:
        print(f"ERROR: {line}")
    if unknown:
        print("unknown source or decision: " + ", ".join(unknown))
    if errors:
        print("NEXT: " + NEXT["scanner-error"].format(scanner=scanner))
    if withheld:
        print("NEXT: " + NEXT["withheld"])
    if invalid:
        print("NEXT: " + NEXT["invalid"])
    if unknown:
        print("NEXT: " + NEXT["unknown"])
    return 2 if errors else 1 if withheld or invalid else 0


def _find_collected(events: list[dict], record_id: str, repo: str | None) -> dict | None:
    hits = [e for e in current_records(events).values() if e["state"] == "collected" and e["id"] == record_id
            and (repo is None or e["repo"] == repo)]
    if not hits:
        return None
    if len({e["repo"] for e in hits}) > 1:
        raise ValueError(f"{record_id} was collected from more than one repository; pass --repo")
    return hits[-1]


def review(args: argparse.Namespace, state: str) -> int:
    hub = Path(args.hub).expanduser().resolve()
    log = hub / "docs/failures" / (form.EVENTS_DIR if store(hub) else form.LOG_NAME)
    events = read_events(hub)
    wanted = locator(Path(args.repo).expanduser().resolve()) if args.repo else None
    try:
        collected = _find_collected(events, args.id, wanted)
    except ValueError as exc:
        return refuse(str(exc), "pass --repo <origin-repository> to select the record and retry")
    if collected is None:
        return refuse(f"{args.id} has no collected event with current clearance in {log}",
                      "collect it first; resolve any withheld verdict in its origin, then run digest")
    event = dict(repo=collected["repo"], id=args.id, state=state, at=now(),
                 sha256=collected["sha256"], scanner=collected["scanner"], denylist=collected["denylist"])
    if state == "reviewed":
        if not form.BECAME_RE.fullmatch(args.became):
            return refuse("became is not check=<path>, policy=<unit>, env=<unit> or open",
                          "choose the failure's outcome using review --help and retry --became")
        event["became"] = args.became
    else:
        if len(args.reason.strip()) < 20:
            return refuse("a rejection requires a reason of at least 20 characters",
                          "explain why this is not a failure in --reason and retry reject")
        event["reason"] = args.reason.strip()
    # `open` is the hub's queue, so only an open answer may be answered again.
    prior = [e for e in events if record_key(e) == record_key(collected) and e["state"] in ("reviewed", "rejected")]
    if prior and prior[-1].get("became") != "open":
        return refuse(f"{args.id} already has a final review answer for this revision",
                      "run digest for pending and open records; collect a new immutable origin record if the premise changed")
    receipt = digest_receipt(hub)
    tokens = json.loads(receipt.read_text(encoding="utf-8")) if receipt.is_file() else []
    if digest_token(collected) not in tokens:
        return refuse(f"{args.id} has not appeared in a digest under its current verdict",
                      "run collect.py --hub <hub> digest, interpret the premise and search UNKNOWN provenance, then retry")
    append_event(hub, event)
    print(f"{state}: {args.id}")
    return 0


def digest(args: argparse.Namespace) -> int:
    hub = Path(args.hub).expanduser().resolve()
    events = read_events(hub)
    current = current_records(events)
    collected = {record_key(e): e for e in current.values() if e["state"] == "collected"}
    answered = {record_key(e): e for e in events
                if e["state"] in ("reviewed", "rejected") and record_key(e) in collected}
    became: Counter = Counter()
    open_ids: list[str] = []
    open_records: list[dict] = []
    for key, event in answered.items():
        if event["state"] == "reviewed":
            kind = event["became"].split("=", 1)[0]
            became[kind] += 1
            if kind == "open":
                open_ids.append(event["id"])
                open_records.append(collected[key])
        else:
            became["rejected"] += 1
    pending = [e for k, e in collected.items() if k not in answered]
    print("# Failures digest\n")
    print(f"collected {len(collected)}, answered {len(answered)}, pending {len(pending)}, open {len(open_ids)}\n")
    if became:
        print("## What reviewed failures became\n")
        for kind, n in sorted(became.items()):
            print(f"- {kind}: {n}")
        print()
    if open_ids:
        print("## Open shapes (seen, no check yet)\n")
        for record_id in open_ids:
            print(f"- {record_id}")
        print()
    print("## Pending review\n")
    by_repo: dict[str, list[dict]] = defaultdict(list)
    for event in pending:
        by_repo[event["repo"]].append(event)
    for repo, items in sorted(by_repo.items()):
        print(f"### {repo}\n")
        for event in items:
            f = event["fields"]
            flags = []
            if f["source"].startswith(form.UNKNOWN):
                flags.append("source UNKNOWN")
            if f["decision"] == form.UNKNOWN:
                flags.append("decision UNKNOWN")
            tail = f" ({', '.join(flags)})" if flags else ""
            print(f"- {event['id']}{tail}: {f['premise']}")
            print(f"  broke: {f['broke']}")
        print()
    if any(unknown_provenance(e) for e in pending):
        print("NEXT: " + NEXT["unknown"])
    if pending:
        print("NEXT: interpret each pending premise and record its outcome with review or reject")
    receipt = digest_receipt(hub)
    receipt.parent.mkdir(parents=True, exist_ok=True)
    receipt.write_text(json.dumps([digest_token(e) for e in pending + open_records]) + "\n", encoding="utf-8")
    return 0


# Words that carry no shape: a premise's shape is what is left of it.
SHAPE_STOPWORDS = frozenset(
    "the a an and or of to in is are be by for on at as it its that this with from not no was were "
    "has have had so but when which than then into only one any each also every does do can".split())
# Two premises whose shapes share this much of their words are candidates.
SHAPE_OVERLAP = 0.4


def premise_shape(premise: str) -> frozenset[str]:
    """The premise's words, with quoted spans (commands, paths, ids) as one
    placeholder, so two premises about different lanes or files still match."""
    text = re.sub(r"`[^`]*`", " code ", premise.lower())
    return frozenset(w for w in re.findall(r"[a-z][a-z_-]{2,}", text) if w not in SHAPE_STOPWORDS)


def candidate_groups(records: list[dict], links: list[dict]) -> list[list[str]]:
    """Groups that hold a recorded record, each as its sorted ids, ordered by
    their first id. Linked records stay together; records of any status join
    by premise shape, so a recorded failure meets an enforced one it repeats."""
    ids = [r["id"] for r in records]
    shapes = {r["id"]: premise_shape(r["premise"]) for r in records}
    edges = list(links)
    for i, a in enumerate(ids):
        for b in ids[i + 1:]:
            if shapes[a] and shapes[b] and \
                    len(shapes[a] & shapes[b]) / len(shapes[a] | shapes[b]) >= SHAPE_OVERLAP:
                edges.append(dict(subject=a, object=b))
    status = {r["id"]: r.get("status") for r in records}
    found = {g for g in form.groups(ids, edges).values() if any(status[i] == "recorded" for i in g)}
    return sorted((sorted(g) for g in found), key=lambda g: g[0])


def hub_records(hub: Path) -> tuple[list[dict], list[dict]]:
    """agent-harness's own failure records, each at its current status, and
    same-failure links, as tracked: read from HEAD, since a worker lane is cut
    from it."""
    directory = Path("docs/failures")
    if record_storage(hub, directory.as_posix()):
        records, links, _, issues = form.read_store(form.git_files(hub, "HEAD", directory.as_posix()))
        if issues:
            raise ValueError("; ".join(i.format() for i in issues))
        for record in records:
            if record.get("status") not in ("recorded", "enforced"):
                raise ValueError(f"{record['id']}: a failure's current status is recorded or enforced")
        return records, links
    path = directory / form.JSON_NAME
    shown = git(hub, "show", f"HEAD:{path}")
    if shown.returncode:
        return [], []
    records, issues = form.parse_json(shown.stdout, path)
    if issues:
        raise ValueError("; ".join(i.format() for i in issues))
    for number, record in enumerate(records, 1):
        if any(not isinstance(record.get(k), str) or not record[k] for k in form.FIELDS) \
                or record.get("status") not in ("recorded", "enforced"):
            raise ValueError(f"{path}:{number}: a failure record needs its six original fields "
                             "as non-empty strings and status recorded or enforced")
    links = git(hub, "show", f"HEAD:{directory / form.RELATIONS_NAME}")
    if links.returncode:
        return records, []
    return records, form.parse_links(links.stdout, directory / form.RELATIONS_NAME,
                                     [r["id"] for r in records])[0]


def groups_command(args: argparse.Namespace) -> int:
    hub = Path(args.hub).expanduser().resolve()
    records, links = hub_records(hub)
    found = candidate_groups(records, links)
    if args.json:
        for group in found:
            print(json.dumps(group))
        return 0
    by_id = {r["id"]: r for r in records}
    print("# Candidate same-failure groups\n")
    print(f"groups {len(found)}, recorded {sum(r['status'] == 'recorded' for r in records)}\n")
    for group in found:
        print(f"## {group[0]}\n")
        for record_id in group:
            record = by_id[record_id]
            print(f"- {record_id} ({record['status']}): {record['premise']}")
            print(f"  broke: {record['broke']}")
        print()
    return 0


def gate(args: argparse.Namespace) -> int:
    """Phase 1 of the design ends when enough records exist across enough
    repositories for the form to have been shaped by real cases. Counted from
    the committed records, like `collect`, so a record still being written is
    not counted."""
    repos = [Path(r).expanduser().resolve() for r in args.repos.split(",") if r.strip()]
    counts = {locator(repo): len(committed_records(repo)[0]) for repo in repos}
    total = sum(counts.values())
    with_records = sum(1 for n in counts.values() if n)
    for repo, n in counts.items():
        print(f"{repo}: {n}")
    print(f"records {total} (gate {args.min_records}), repositories {with_records} (gate {args.min_repos})")
    if total >= args.min_records and with_records >= args.min_repos:
        print("FAILURES-GATE-OK")
        return 0
    print("NEXT: file the next contradicted premise you meet with `new_decision.py failure`; "
          "the form is settled only against real records")
    return 1


def main(argv: list[str] | None = None) -> int:
    parser = Parser(description="Collect, digest, then review or reject each current record revision once.")
    parser.add_argument("--hub", default=str(HUB_DEFAULT), help="the agent-harness checkout holding the log")
    sub = parser.add_subparsers(dest="command", required=True)
    c = sub.add_parser("collect", help="copy committed records from the fleet through the scanner")
    c.add_argument("--repos", required=True, help="comma-separated repository paths")
    c.add_argument("--scanner", default=str(SCANNER_DEFAULT))
    c.add_argument("--rescan", action="store_true", help="re-run verdicts reached under another scanner or denylist")
    r = sub.add_parser("review", help="record what a collected failure became")
    r.add_argument("id")
    r.add_argument("--became", required=True,
                   help="check=<path> (guard red on the failure), policy=<unit> (always-loaded policy change), "
                        "env=<unit> (environment change), or open (unresolved)")
    r.add_argument("--repo", default=None, help="origin repository, required when the id is ambiguous")
    j = sub.add_parser("reject", help="record that a collected record is not a failure")
    j.add_argument("id")
    j.add_argument("--reason", required=True, help="why this is not a failure, at least 20 characters")
    j.add_argument("--repo", default=None, help="origin repository, required when the id is ambiguous")
    sub.add_parser("digest", help="the review's worklist, as markdown")
    gr = sub.add_parser("groups", help="candidate same-failure groups holding a recorded record")
    gr.add_argument("--json", action="store_true", help="one JSON array of ids per line")
    g = sub.add_parser("gate", help="whether the fleet holds enough committed records for phase 1 to end")
    g.add_argument("--repos", required=True)
    g.add_argument("--min-records", type=int, default=10)
    g.add_argument("--min-repos", type=int, default=3)
    args = parser.parse_args(argv)
    try:
        if args.command == "gate":
            return gate(args)
        if args.command == "groups":
            return groups_command(args)
        if args.command == "collect":
            return collect(args)
        if args.command == "review":
            return review(args, "reviewed")
        if args.command == "reject":
            return review(args, "rejected")
        return digest(args)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        refuse(f"cannot complete {args.command}: {type(exc).__name__}",
               "check the hub log, scanner and repository access, repair the input, then run digest and retry")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
