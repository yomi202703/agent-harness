#!/usr/bin/env python3
"""Deterministic storage core for the personal-ops skill."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import socket
import sys
import tempfile
import unicodedata
from datetime import datetime, timedelta, timezone
from pathlib import Path
from secrets import token_hex
from typing import Any, Iterable


IDEA_STATES = ("active", "parked", "promoted", "dropped")
PROJECT_STATES = ("active", "waiting", "scheduled", "done", "dropped")
TASK_STATES = ("open", "waiting", "scheduled", "done", "dropped")
SECRET_PATTERNS = (
    (re.compile(r"\bsk-[A-Za-z0-9_-]{16,}\b"), "[REDACTED_OPENAI_KEY]"),
    (re.compile(r"\b(?:ghp|github_pat)_[A-Za-z0-9_]{16,}\b"), "[REDACTED_GITHUB_TOKEN]"),
    (re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{12,}\b"), "[REDACTED_SLACK_TOKEN]"),
    (re.compile(r"\bAKIA[A-Z0-9]{16}\b"), "[REDACTED_AWS_KEY]"),
    (re.compile(r"(?i)(api[_-]?key|token|secret|password)\s*[:=]\s*[^\s,;]{8,}"), r"\1=[REDACTED]"),
)


def now() -> datetime:
    return datetime.now().astimezone()


def iso_now() -> str:
    return now().isoformat(timespec="seconds")


def atomic_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
        os.replace(tmp, path)
    except Exception:
        try:
            os.unlink(tmp)
        except FileNotFoundError:
            pass
        raise


def atomic_json(path: Path, value: Any) -> None:
    atomic_text(path, json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def read_json(path: Path, default: Any = None) -> Any:
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def append_jsonl(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(value, ensure_ascii=False, separators=(",", ":")) + "\n")


def safe_slug(value: str, fallback: str = "item", limit: int = 48) -> str:
    value = unicodedata.normalize("NFKC", value).strip().lower()
    value = re.sub(r"[\\/:*?\"<>|\x00-\x1f]", "-", value)
    value = re.sub(r"\s+", "-", value)
    value = re.sub(r"[^\w.-]+", "-", value, flags=re.UNICODE)
    value = re.sub(r"[-_.]{2,}", "-", value).strip("-._")
    return (value[:limit] or fallback)


def safe_device(value: str | None = None) -> str:
    return safe_slug(value or os.environ.get("PERSONAL_OPS_DEVICE") or socket.gethostname(), "device", 32)


def new_id(prefix: str) -> str:
    return f"{prefix}-{now().strftime('%Y%m%d-%H%M%S')}-{token_hex(3)}"


def home_from(args: argparse.Namespace) -> Path:
    raw = getattr(args, "home", None) or os.environ.get("PERSONAL_OPS_HOME") or "~/personal-ops"
    return Path(raw).expanduser().resolve()


def init_home(root: Path) -> None:
    dirs = (
        "00-inbox/cursors",
        "00-inbox/pending/explicit",
        "00-inbox/pending/inferred",
        "00-inbox/pending/uncertain",
        "00-inbox/routed",
        "00-inbox/rejected",
        "10-ideas/active",
        "10-ideas/parked",
        "10-ideas/promoted",
        "10-ideas/dropped",
        "20-work/projects/active",
        "20-work/projects/waiting",
        "20-work/projects/scheduled",
        "20-work/projects/done",
        "20-work/projects/dropped",
        "20-work/standalone/open",
        "20-work/standalone/waiting",
        "20-work/standalone/scheduled",
        "20-work/standalone/done",
        "20-work/standalone/dropped",
        "30-reviews/daily",
        "30-reviews/weekly",
        "30-reviews/patterns",
        "40-investigations/active",
        "40-investigations/resolved",
        "40-investigations/parked",
        "90-system/decisions/_unrouted",
    )
    for item in dirs:
        (root / item).mkdir(parents=True, exist_ok=True)
    if not (root / "CLAUDE.md").exists():
        atomic_text(
            root / "CLAUDE.md",
            "# personal-ops read contract\n\n"
            "1. Read INDEX.md to locate a subject.\n"
            "2. Read one capsule's FRAME.md, STATUS.md, and NEXT.md.\n"
            "3. Read active decisions through decisions/INDEX.md.\n"
            "4. Do not scan history, routed ingress, old reviews, or raw transcripts unless auditing.\n"
            "5. Verify uncertain claims through source references.\n",
        )
    render_indexes(root)


def capsule_dirs(root: Path) -> Iterable[Path]:
    for base in (root / "10-ideas", root / "20-work/projects"):
        if not base.exists():
            continue
        for meta in base.rglob("meta.json"):
            yield meta.parent


def task_files(root: Path) -> Iterable[Path]:
    work = root / "20-work"
    if work.exists():
        yield from work.rglob("T-*.json")


def find_capsule(root: Path, entity_id: str) -> Path:
    matches = [path for path in capsule_dirs(root) if read_json(path / "meta.json", {}).get("id") == entity_id]
    if len(matches) != 1:
        raise SystemExit(f"expected one capsule for {entity_id}, found {len(matches)}")
    return matches[0]


def find_task(root: Path, task_id: str) -> Path:
    matches = [path for path in task_files(root) if read_json(path, {}).get("id") == task_id]
    if len(matches) != 1:
        raise SystemExit(f"expected one task for {task_id}, found {len(matches)}")
    return matches[0]


def source_index(path: Path, source: str) -> None:
    text = "# Sources\n\n"
    if source:
        text += f"- {source}\n"
    atomic_text(path / "sources" / "INDEX.md", text)


def common_capsule(path: Path, meta: dict[str, Any], frame: str, status: str, next_text: str) -> None:
    for folder in ("decisions", "sources", "links", "archive"):
        (path / folder).mkdir(parents=True, exist_ok=True)
    atomic_json(path / "meta.json", meta)
    atomic_text(path / "FRAME.md", frame.rstrip() + "\n")
    atomic_text(path / "STATUS.md", status.rstrip() + "\n")
    atomic_text(path / "NEXT.md", next_text.rstrip() + "\n")
    atomic_text(path / "decisions" / "INDEX.md", "# Decisions\n\n_No active decisions._\n")


def event(root: Path, kind: str, entity: str, payload: dict[str, Any] | None = None) -> None:
    stamp = now()
    device = safe_device()
    append_jsonl(
        root / "00-inbox" / "routed" / f"{stamp.date().isoformat()}.{device}.jsonl",
        {"at": stamp.isoformat(timespec="seconds"), "device": device, "kind": kind, "entity": entity, "payload": payload or {}},
    )


def idea_capture(args: argparse.Namespace) -> None:
    root = home_from(args)
    init_home(root)
    idea_id = new_id("I")
    slug = safe_slug(args.text, "idea")
    path = root / "10-ideas" / "active" / f"{idea_id}-{slug}"
    meta = {
        "id": idea_id,
        "kind": "idea",
        "state": "active",
        "title": args.title or args.text[:100],
        "created_at": iso_now(),
        "updated_at": iso_now(),
        "source": args.source or "",
    }
    frame = f"# Identity\n\n{args.text}\n\n# Why\n\n_Not shaped yet._\n\n# Scope\n\n_Not shaped yet._\n\n# Non-goals\n\n_Not shaped yet._\n"
    common_capsule(path, meta, frame, "# Current shape\n\nSeed captured; not yet a commitment.\n", "# Next\n\nExplore only when useful.\n")
    atomic_text(path / "QUESTIONS.md", "# Open questions\n\n_None yet._\n")
    atomic_text(path / "BRANCHES.md", "# Branches\n\n_None yet._\n")
    source_index(path, args.source or "")
    event(root, "idea.captured", idea_id, {"path": str(path.relative_to(root))})
    render_indexes(root)
    print(json.dumps({"id": idea_id, "path": str(path)}, ensure_ascii=False))


def idea_show(args: argparse.Namespace) -> None:
    root = home_from(args)
    path = find_capsule(root, args.id)
    for name in ("FRAME.md", "STATUS.md", "NEXT.md", "QUESTIONS.md", "BRANCHES.md"):
        file = path / name
        if file.exists():
            print(f"\n## {name}\n")
            print(file.read_text(encoding="utf-8").rstrip())


def idea_set(args: argparse.Namespace) -> None:
    root = home_from(args)
    path = find_capsule(root, args.id)
    meta = read_json(path / "meta.json")
    if meta.get("kind") != "idea":
        raise SystemExit(f"{args.id} is not an idea")
    writes = (("STATUS.md", args.status), ("NEXT.md", args.next), ("QUESTIONS.md", args.questions), ("BRANCHES.md", args.branches))
    changed = []
    for name, value in writes:
        if value is not None:
            heading = {"STATUS.md": "# Current shape", "NEXT.md": "# Next", "QUESTIONS.md": "# Open questions", "BRANCHES.md": "# Branches"}[name]
            atomic_text(path / name, f"{heading}\n\n{value.rstrip()}\n")
            changed.append(name)
    meta["updated_at"] = iso_now()
    atomic_json(path / "meta.json", meta)
    event(root, "idea.updated", args.id, {"files": changed})
    render_indexes(root)


def idea_move(args: argparse.Namespace) -> None:
    root = home_from(args)
    path = find_capsule(root, args.id)
    meta = read_json(path / "meta.json")
    if meta.get("kind") != "idea":
        raise SystemExit(f"{args.id} is not an idea")
    if args.state not in IDEA_STATES or args.state == "promoted":
        raise SystemExit("use idea promote for promoted state")
    dest = root / "10-ideas" / args.state / path.name
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest != path:
        shutil.move(str(path), str(dest))
    meta["state"] = args.state
    meta["updated_at"] = iso_now()
    atomic_json(dest / "meta.json", meta)
    event(root, f"idea.{args.state}", args.id)
    render_indexes(root)


def idea_promote(args: argparse.Namespace) -> None:
    root = home_from(args)
    idea = find_capsule(root, args.id)
    idea_meta = read_json(idea / "meta.json")
    if idea_meta.get("kind") != "idea" or idea_meta.get("state") != "active":
        raise SystemExit("only active ideas can be promoted")
    project_id = new_id("P")
    project = root / "20-work" / "projects" / "active" / f"{project_id}-{safe_slug(args.outcome, 'project')}"
    meta = {
        "id": project_id,
        "kind": "project",
        "state": "active",
        "title": args.outcome[:100],
        "outcome": args.outcome,
        "done_when": args.done_when,
        "next_action": args.next,
        "origin_idea": args.id,
        "created_at": iso_now(),
        "updated_at": iso_now(),
    }
    frame = f"# Identity\n\n{args.outcome}\n\n# Why\n\nPromoted from `{args.id}`.\n\n# Scope\n\n{args.outcome}\n\n# Non-goals\n\n_Not specified._\n\n# Done when\n\n{args.done_when}\n"
    common_capsule(project, meta, frame, "# Current state\n\nProject accepted; no execution evidence yet.\n", f"# Next\n\n{args.next}\n")
    for folder in ("tasks/open", "tasks/waiting", "tasks/scheduled", "tasks/done", "tasks/dropped", "evidence"):
        (project / folder).mkdir(parents=True, exist_ok=True)
    source_index(project, f"idea:{args.id}")
    idea_dest = root / "10-ideas" / "promoted" / idea.name
    shutil.move(str(idea), str(idea_dest))
    idea_meta.update({"state": "promoted", "project": project_id, "updated_at": iso_now()})
    atomic_json(idea_dest / "meta.json", idea_meta)
    atomic_json(idea_dest / "links" / "project.json", {"project": project_id, "path": str(project.relative_to(root))})
    event(root, "idea.promoted", args.id, {"project": project_id})
    render_indexes(root)
    print(json.dumps({"idea": args.id, "project": project_id, "path": str(project)}, ensure_ascii=False))


def task_base(root: Path, project_id: str | None) -> Path:
    if not project_id:
        return root / "20-work" / "standalone"
    project = find_capsule(root, project_id)
    if read_json(project / "meta.json", {}).get("kind") != "project":
        raise SystemExit(f"{project_id} is not a project")
    return project / "tasks"


def task_add(args: argparse.Namespace) -> None:
    root = home_from(args)
    init_home(root)
    if args.owner == "repo" and not args.external_ref:
        raise SystemExit("repo-owned tasks require --external-ref")
    task_id = new_id("T")
    data = {
        "id": task_id,
        "kind": "task",
        "state": "open",
        "owner": args.owner,
        "project": args.project,
        "action": args.action,
        "done_when": args.done_when or "",
        "external_ref": args.external_ref or "",
        "created_at": iso_now(),
        "updated_at": iso_now(),
    }
    path = task_base(root, args.project) / "open" / f"{task_id}.json"
    atomic_json(path, data)
    event(root, "task.added", task_id, {"owner": args.owner, "project": args.project})
    render_indexes(root)
    print(json.dumps({"id": task_id, "path": str(path)}, ensure_ascii=False))


def task_set(args: argparse.Namespace) -> None:
    root = home_from(args)
    path = find_task(root, args.id)
    data = read_json(path)
    if data.get("owner") == "repo":
        raise SystemExit("repo-owned tasks are read-only; use task observe")
    move_task(root, path, data, args.state, "task.state_changed")


def task_observe(args: argparse.Namespace) -> None:
    root = home_from(args)
    path = find_task(root, args.id)
    data = read_json(path)
    if data.get("owner") != "repo":
        raise SystemExit("task observe is only for repo-owned mirrors")
    move_task(root, path, data, args.state, "task.external_observed")


def move_task(root: Path, path: Path, data: dict[str, Any], state: str, event_kind: str) -> None:
    data["state"] = state
    data["updated_at"] = iso_now()
    dest = path.parent.parent / state / path.name
    dest.parent.mkdir(parents=True, exist_ok=True)
    atomic_json(dest, data)
    if dest != path:
        path.unlink()
    event(root, event_kind, data["id"], {"state": state})
    render_indexes(root)


def decision_root(root: Path, scope: str) -> Path:
    if scope == "system":
        return root / "90-system" / "decisions"
    return find_capsule(root, scope) / "decisions"


def target_path(base: Path, target: str) -> Path:
    parts = [safe_slug(part, "subject", 48) for part in target.split(".") if part.strip()]
    if not parts:
        raise SystemExit("decision target must not be empty")
    return base.joinpath(*parts)


def decision_set(args: argparse.Namespace) -> None:
    root = home_from(args)
    init_home(root)
    base = decision_root(root, args.scope)
    path = target_path(base, args.target)
    old = read_json(path / "current.json", {})
    decision_id = new_id("D")
    record = {
        "id": decision_id,
        "scope": args.scope,
        "target": args.target,
        "status": "active",
        "decision": args.decision,
        "why": args.why,
        "affects": args.affects or [],
        "reconsider_when": args.reconsider or "",
        "supersedes": old.get("id"),
        "updated_at": iso_now(),
    }
    history = path / "history" / f"{decision_id}.md"
    history_text = render_decision(record, heading=f"Decision {decision_id}")
    atomic_text(history, history_text)
    atomic_json(path / "current.json", record)
    atomic_text(path / "CURRENT.md", render_decision(record, heading="Current decision"))
    render_decision_index(base)
    event(root, "decision.set", decision_id, {"scope": args.scope, "target": args.target, "supersedes": old.get("id")})
    render_indexes(root)
    print(json.dumps({"id": decision_id, "target": args.target, "path": str(path)}, ensure_ascii=False))


def render_decision(record: dict[str, Any], heading: str) -> str:
    affects = ", ".join(record.get("affects") or []) or "none"
    supersedes = record.get("supersedes") or "none"
    reconsider = record.get("reconsider_when") or "Not specified."
    return (
        f"# {heading}\n\n"
        f"- id: `{record['id']}`\n"
        f"- target: `{record['target']}`\n"
        f"- status: `{record['status']}`\n"
        f"- updated: `{record['updated_at']}`\n"
        f"- supersedes: `{supersedes}`\n"
        f"- affects: {affects}\n\n"
        f"## Rule\n\n{record['decision']}\n\n"
        f"## Why\n\n{record['why']}\n\n"
        f"## Reconsider when\n\n{reconsider}\n"
    )


def render_decision_index(base: Path) -> None:
    rows = []
    if base.exists():
        for meta_path in base.rglob("current.json"):
            meta = read_json(meta_path, {})
            rows.append((meta.get("target", ""), meta.get("id", ""), meta.get("decision", ""), meta.get("updated_at", ""), meta_path.parent / "CURRENT.md"))
    rows.sort()
    lines = ["# Decisions", "", "| target | current | rule | updated |", "|---|---|---|---|"]
    for target, decision_id, rule, updated, current in rows:
        relative = current.relative_to(base)
        lines.append(f"| `{target}` | [{decision_id}]({relative.as_posix()}) | {rule.replace('|', '/')} | {updated} |")
    if not rows:
        lines.append("| - | - | No active decisions. | - |")
    atomic_text(base / "INDEX.md", "\n".join(lines) + "\n")


def decision_get(args: argparse.Namespace) -> None:
    root = home_from(args)
    path = target_path(decision_root(root, args.scope), args.target) / "CURRENT.md"
    if not path.exists():
        raise SystemExit(f"no current decision for {args.scope}:{args.target}")
    print(path.read_text(encoding="utf-8"), end="")


def link_grill(args: argparse.Namespace) -> None:
    root = home_from(args)
    capsule = find_capsule(root, args.id)
    repo = Path(args.repo).expanduser().resolve()
    artifact = args.artifact_path or resolve_grill_artifact(repo, args.topic)["selected"]
    link = {
        "type": "grill",
        "repo": str(repo),
        "topic": args.topic,
        "artifact_path": artifact,
        "state": args.state,
        "contract_version": 1,
        "linked_at": iso_now(),
        "read_only": True,
    }
    atomic_json(capsule / "links" / "grill.json", link)
    event(root, "grill.linked", args.id, link)
    render_indexes(root)


def file_fingerprint(path: Path) -> str | None:
    if not path.is_file():
        return None
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def resolve_grill_artifact(repo: Path, topic: str) -> dict[str, Any]:
    safe_topic = safe_slug(topic, "topic", 120)
    candidates = [
        Path("grill") / safe_topic / "PLAN.md",
        Path("plan") / f"{safe_topic}.md",
        Path("grill") / f"{safe_topic}.md",
    ]
    found = []
    for relative in candidates:
        absolute = repo / relative
        if absolute.is_file():
            found.append({"path": relative.as_posix(), "sha256": file_fingerprint(absolute), "size": absolute.stat().st_size})
    selected = found[0]["path"] if found else candidates[0].as_posix()
    return {"repo": str(repo), "topic": topic, "selected": selected, "found": found, "read_only": True}


def grill_probe(args: argparse.Namespace) -> None:
    repo = Path(args.repo).expanduser().resolve()
    print(json.dumps(resolve_grill_artifact(repo, args.topic), ensure_ascii=False, indent=2))


def redact(text: str) -> str:
    for pattern, replacement in SECRET_PATTERNS:
        text = pattern.sub(replacement, text)
    return text


def content_text(value: Any) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        chunks = []
        for item in value:
            if isinstance(item, dict) and item.get("type") == "text" and isinstance(item.get("text"), str):
                chunks.append(item["text"])
        return "\n".join(chunks)
    return ""


def extract_record(record: dict[str, Any], surface: str) -> tuple[str, str, str, str] | None:
    if "display" in record and "timestamp" in record:
        stamp = datetime.fromtimestamp(record["timestamp"] / 1000, tz=timezone.utc).astimezone().isoformat(timespec="seconds")
        return stamp, str(record.get("sessionId") or ""), str(record.get("project") or ""), str(record.get("display") or "")
    if record.get("type") != "user" or record.get("sourceToolAssistantUUID") or record.get("isSidechain") is True:
        return None
    raw_stamp = record.get("timestamp")
    if not raw_stamp:
        return None
    message = record.get("message") or {}
    text = content_text(message.get("content") if isinstance(message, dict) else message)
    if not text:
        return None
    return str(raw_stamp), str(record.get("sessionId") or ""), str(record.get("cwd") or ""), text


def scan_jsonl(args: argparse.Namespace) -> None:
    root = home_from(args)
    init_home(root)
    source = Path(args.path).expanduser().resolve()
    if not source.is_file():
        raise SystemExit(f"not a file: {source}")
    key = hashlib.sha256(str(source).encode()).hexdigest()[:20]
    cursor_path = root / "00-inbox" / "cursors" / f"{key}.json"
    cursor_exists = cursor_path.exists()
    cursor = read_json(cursor_path, {"offset": 0})
    offset = int(cursor.get("offset", 0))
    size = source.stat().st_size
    if not cursor_exists and args.start_at == "end":
        offset = size
    if size < offset:
        offset = 0
    device = safe_device(args.device)
    count = 0
    with source.open("rb") as handle:
        handle.seek(offset)
        while True:
            line_start = handle.tell()
            line = handle.readline()
            if not line:
                break
            if not line.endswith(b"\n"):
                handle.seek(line_start)
                break
            try:
                record = json.loads(line)
            except (json.JSONDecodeError, UnicodeDecodeError):
                continue
            extracted = extract_record(record, args.surface)
            if not extracted:
                continue
            stamp, session, cwd, text = extracted
            text_hash = hashlib.sha256(text.encode("utf-8", errors="replace")).hexdigest()
            excerpt = "" if args.text_mode == "none" else redact(text)[: args.max_chars]
            try:
                day = datetime.fromisoformat(stamp.replace("Z", "+00:00")).astimezone().date().isoformat()
            except ValueError:
                day = now().date().isoformat()
            shard = root / "00-inbox" / "pending" / "inferred" / f"{day}.{device}.jsonl"
            append_jsonl(
                shard,
                {
                    "at": stamp,
                    "device": device,
                    "surface": args.surface,
                    "session": session,
                    "cwd": cwd,
                    "text": excerpt,
                    "text_sha256": text_hash,
                    "source": str(source),
                    "byte_offset": line_start,
                },
            )
            count += 1
        new_offset = handle.tell()
    atomic_json(cursor_path, {"source": str(source), "offset": new_offset, "size": size, "updated_at": iso_now(), "surface": args.surface, "device": device})
    print(json.dumps({"source": str(source), "from": offset, "to": new_offset, "events": count}, ensure_ascii=False))


def review_prepare(args: argparse.Namespace) -> None:
    root = home_from(args)
    init_home(root)
    date = args.date or now().date().isoformat()
    review = root / "30-reviews" / "daily" / date[:4] / date[5:7] / date[8:10]
    review.mkdir(parents=True, exist_ok=True)
    templates = {
        "SUMMARY.md": f"# {date}\n\n## Outcomes\n\n## Decisions\n\n## Projects changed\n\n## Friction\n",
        "HARVEST.md": "# Candidate ideas\n\n## Explicit\n\n## Inferred\n\n## Uncertain\n",
        "HANDOFF.md": "# Open loops\n\n## Next entry points\n",
    }
    for name, text in templates.items():
        if not (review / name).exists():
            atomic_text(review / name, text)
    shards = sorted((root / "00-inbox" / "pending").rglob(f"{date}.*.jsonl"))
    atomic_json(review / "SOURCES.json", {"date": date, "shards": [str(path.relative_to(root)) for path in shards], "prepared_at": iso_now()})
    print(json.dumps({"review": str(review), "shards": len(shards)}, ensure_ascii=False))


def investigation_dirs(root: Path) -> Iterable[Path]:
    base = root / "40-investigations"
    if base.exists():
        for meta in base.rglob("meta.json"):
            yield meta.parent


def find_investigation(root: Path, investigation_id: str) -> Path:
    matches = [path for path in investigation_dirs(root) if read_json(path / "meta.json", {}).get("id") == investigation_id]
    if len(matches) != 1:
        raise SystemExit(f"expected one investigation for {investigation_id}, found {len(matches)}")
    return matches[0]


def investigation_create(args: argparse.Namespace) -> None:
    root = home_from(args)
    init_home(root)
    investigation_id = new_id("Q")
    created = now()
    expires = created + timedelta(days=args.days)
    path = root / "40-investigations" / "active" / f"{investigation_id}-{safe_slug(args.question, 'question')}"
    path.mkdir(parents=True, exist_ok=True)
    meta = {
        "id": investigation_id,
        "kind": "investigation",
        "state": "active",
        "question": args.question,
        "created_at": created.isoformat(timespec="seconds"),
        "updated_at": created.isoformat(timespec="seconds"),
        "expires_at": expires.isoformat(timespec="seconds"),
        "source": args.source or "",
    }
    hypotheses = args.hypothesis or []
    atomic_json(path / "meta.json", meta)
    atomic_text(
        path / "FRAME.md",
        f"# Question\n\n{args.question}\n\n# Why now\n\n{args.why or '_Not specified._'}\n\n"
        "# Boundary\n\nThis investigation may produce evidence and proposed experiments. It does not create tasks automatically.\n",
    )
    atomic_text(path / "STATUS.md", "# Current state\n\nCollecting baseline evidence; no causal conclusion yet.\n")
    atomic_text(
        path / "HYPOTHESES.md",
        "# Competing hypotheses\n\n" + ("\n".join(f"- H{index}: {value}" for index, value in enumerate(hypotheses, 1)) or "_None yet._") + "\n",
    )
    atomic_text(
        path / "EXPERIMENT.md",
        f"# Experiment\n\n- Baseline window: {args.days} days\n- Expires: {expires.isoformat(timespec='seconds')}\n"
        "- Intervention: _Choose only after baseline evidence._\n- Outcome measures: _Not yet fixed._\n- Confounders: _Not yet recorded._\n",
    )
    atomic_text(path / "EVIDENCE.md", "# Evidence links\n\n_None yet._\n")
    source_index(path, args.source or "")
    event(root, "investigation.created", investigation_id, {"expires_at": meta["expires_at"]})
    render_indexes(root)
    print(json.dumps({"id": investigation_id, "path": str(path), "expires_at": meta["expires_at"]}, ensure_ascii=False))


def investigation_show(args: argparse.Namespace) -> None:
    root = home_from(args)
    path = find_investigation(root, args.id)
    for name in ("FRAME.md", "STATUS.md", "HYPOTHESES.md", "EXPERIMENT.md", "EVIDENCE.md"):
        print(f"\n## {name}\n")
        print((path / name).read_text(encoding="utf-8").rstrip())


def render_indexes(root: Path) -> None:
    entities = []
    for path in capsule_dirs(root):
        meta = read_json(path / "meta.json", {})
        entities.append((meta.get("id", ""), meta.get("kind", ""), meta.get("state", ""), meta.get("title", ""), meta.get("updated_at", ""), path))
        render_decision_index(path / "decisions")
    entities.sort(key=lambda row: row[4], reverse=True)
    lines = ["# personal-ops index", "", "| id | kind | state | subject | updated |", "|---|---|---|---|---|"]
    for entity_id, kind, state, title, updated, path in entities:
        rel = (path / "STATUS.md").relative_to(root)
        lines.append(f"| [{entity_id}]({rel.as_posix()}) | {kind} | {state} | {str(title).replace('|', '/')} | {updated} |")
    if not entities:
        lines.append("| - | - | - | No ideas or projects. | - |")
    atomic_text(root / "INDEX.md", "\n".join(lines) + "\n")

    tasks = [read_json(path, {}) for path in task_files(root)]
    for state in TASK_STATES:
        selected = sorted((task for task in tasks if task.get("state") == state), key=lambda item: item.get("updated_at", ""), reverse=True)
        view = [f"# {state.title()} tasks", "", "| id | owner | project | action |", "|---|---|---|---|"]
        for task in selected:
            view.append(f"| `{task['id']}` | {task['owner']} | {task.get('project') or '-'} | {task['action'].replace('|', '/')} |")
        if not selected:
            view.append("| - | - | - | None. |")
        atomic_text(root / "20-work" / f"{state.upper()}.md", "\n".join(view) + "\n")
    render_decision_index(root / "90-system" / "decisions")
    investigations = []
    for path in investigation_dirs(root):
        meta = read_json(path / "meta.json", {})
        investigations.append((meta.get("id", ""), meta.get("state", ""), meta.get("question", ""), meta.get("expires_at", ""), path))
    investigations.sort(key=lambda row: row[3])
    investigation_lines = ["# Investigations", "", "| id | state | question | expires |", "|---|---|---|---|"]
    for investigation_id, state, question, expires, path in investigations:
        rel = (path / "STATUS.md").relative_to(root)
        investigation_lines.append(f"| [{investigation_id}]({rel.as_posix()}) | {state} | {str(question).replace('|', '/')} | {expires} |")
    if not investigations:
        investigation_lines.append("| - | - | None. | - |")
    atomic_text(root / "40-investigations" / "INDEX.md", "\n".join(investigation_lines) + "\n")
    active_ideas = sum(1 for row in entities if row[1] == "idea" and row[2] == "active")
    active_projects = sum(1 for row in entities if row[1] == "project" and row[2] == "active")
    pending = sum(1 for _ in (root / "00-inbox" / "pending").rglob("*.jsonl"))
    atomic_text(root / "STATUS.md", f"# Operational status\n\n- Active ideas: {active_ideas}\n- Active projects: {active_projects}\n- Pending ingress shards: {pending}\n- Index rebuilt: {iso_now()}\n")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--home", help="personal-ops data root")
    sub = parser.add_subparsers(dest="command", required=True)

    init = sub.add_parser("init")
    init.set_defaults(func=lambda args: (init_home(home_from(args)), print(str(home_from(args)))))
    index = sub.add_parser("index")
    index.set_defaults(func=lambda args: (init_home(home_from(args)), render_indexes(home_from(args))))

    idea = sub.add_parser("idea")
    idea_sub = idea.add_subparsers(dest="idea_command", required=True)
    capture = idea_sub.add_parser("capture")
    capture.add_argument("text")
    capture.add_argument("--title")
    capture.add_argument("--source")
    capture.set_defaults(func=idea_capture)
    show = idea_sub.add_parser("show")
    show.add_argument("id")
    show.set_defaults(func=idea_show)
    set_idea = idea_sub.add_parser("set")
    set_idea.add_argument("id")
    set_idea.add_argument("--status")
    set_idea.add_argument("--next")
    set_idea.add_argument("--questions")
    set_idea.add_argument("--branches")
    set_idea.set_defaults(func=idea_set)
    move = idea_sub.add_parser("move")
    move.add_argument("id")
    move.add_argument("state", choices=("active", "parked", "dropped"))
    move.set_defaults(func=idea_move)
    promote = idea_sub.add_parser("promote")
    promote.add_argument("id")
    promote.add_argument("--outcome", required=True)
    promote.add_argument("--done-when", required=True)
    promote.add_argument("--next", required=True)
    promote.set_defaults(func=idea_promote)

    task = sub.add_parser("task")
    task_sub = task.add_subparsers(dest="task_command", required=True)
    add = task_sub.add_parser("add")
    add.add_argument("--action", required=True)
    add.add_argument("--done-when")
    add.add_argument("--project")
    add.add_argument("--owner", choices=("personal", "repo"), default="personal")
    add.add_argument("--external-ref")
    add.set_defaults(func=task_add)
    set_task = task_sub.add_parser("set")
    set_task.add_argument("id")
    set_task.add_argument("state", choices=TASK_STATES)
    set_task.set_defaults(func=task_set)
    observe = task_sub.add_parser("observe")
    observe.add_argument("id")
    observe.add_argument("state", choices=TASK_STATES)
    observe.set_defaults(func=task_observe)

    decision = sub.add_parser("decision")
    decision_sub = decision.add_subparsers(dest="decision_command", required=True)
    set_decision = decision_sub.add_parser("set")
    set_decision.add_argument("--scope", default="system")
    set_decision.add_argument("--target", required=True)
    set_decision.add_argument("--decision", required=True)
    set_decision.add_argument("--why", required=True)
    set_decision.add_argument("--affects", action="append")
    set_decision.add_argument("--reconsider")
    set_decision.set_defaults(func=decision_set)
    get_decision = decision_sub.add_parser("get")
    get_decision.add_argument("--scope", default="system")
    get_decision.add_argument("--target", required=True)
    get_decision.set_defaults(func=decision_get)

    link = sub.add_parser("link-grill")
    link.add_argument("id")
    link.add_argument("--repo", required=True)
    link.add_argument("--topic", required=True)
    link.add_argument("--artifact-path")
    link.add_argument("--state", choices=("open", "settled", "planned"), default="open")
    link.set_defaults(func=link_grill)

    probe = sub.add_parser("grill-probe")
    probe.add_argument("--repo", required=True)
    probe.add_argument("--topic", required=True)
    probe.set_defaults(func=grill_probe)

    scan = sub.add_parser("scan-jsonl")
    scan.add_argument("path")
    scan.add_argument("--surface", required=True)
    scan.add_argument("--device")
    scan.add_argument("--text-mode", choices=("excerpt", "none"), default="excerpt")
    scan.add_argument("--max-chars", type=int, default=4000)
    scan.add_argument("--start-at", choices=("beginning", "end"), default="end", help="first-scan position; end avoids implicit historical backfill")
    scan.set_defaults(func=scan_jsonl)

    review = sub.add_parser("review-prepare")
    review.add_argument("date", nargs="?")
    review.set_defaults(func=review_prepare)

    investigation = sub.add_parser("investigation")
    investigation_sub = investigation.add_subparsers(dest="investigation_command", required=True)
    create_investigation = investigation_sub.add_parser("create")
    create_investigation.add_argument("--question", required=True)
    create_investigation.add_argument("--hypothesis", action="append")
    create_investigation.add_argument("--why")
    create_investigation.add_argument("--source")
    create_investigation.add_argument("--days", type=int, default=7)
    create_investigation.set_defaults(func=investigation_create)
    show_investigation = investigation_sub.add_parser("show")
    show_investigation.add_argument("id")
    show_investigation.set_defaults(func=investigation_show)
    return parser


def main() -> None:
    args = build_parser().parse_args()
    result = args.func(args)
    if isinstance(result, tuple):
        return


if __name__ == "__main__":
    main()
