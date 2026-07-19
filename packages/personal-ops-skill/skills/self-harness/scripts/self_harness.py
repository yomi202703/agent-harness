#!/usr/bin/env python3
"""Evidence-driven, reversible skill improvement for local agent trajectories."""

from __future__ import annotations

import argparse
import datetime as dt
import fcntl
import hashlib
import importlib.util
import json
import os
import platform
import re
import stat
import subprocess
import sys
import tempfile
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Iterable


SCHEMA_TURN = "self-harness-turn/v1"
SCHEMA_EVENT = "self-harness-event/v1"
SECRET_PATTERNS = [
    re.compile(r"(?i)(api[_-]?key|token|secret|password)\s*[:=]\s*['\"]?([^\s'\"]+)"),
    re.compile(r"\bsk-[A-Za-z0-9_-]{12,}\b"),
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b"),
]
CORRECTION_RE = re.compile(r"違う|待って|何をしようとして|そうではなく|やめて|長すぎ|わからん|分からん|not what I|stop", re.I)
ENTITY_RE = re.compile(r"\b(?:I|P|T)-\d{8}-[A-Za-z0-9-]+\b")
# Auto-route measurement for stream is off. Over 1102 human turns the explicit
# capture vocabulary ("覚えて", "記録して", "タスクにして", "壁打ち") appeared in 2,
# while every keyword broad enough to fire more often matched turns discussing
# ideas rather than asking to store one. The signal being measured is not rare,
# it is absent, so `opportunity` and `missed_trigger` would report detector noise
# as user behaviour. Flip to True only with evidence that the demand exists.
MEASURE_STREAM_AUTOROUTE = False
STREAM_RULES = {
    "capture": re.compile(r"覚えて|忘れない|記録して|残して|アイデア|思いつ|やりたいかも|(?:たい|ほしい|欲しい)かも|remember this|idea", re.I),
    "wall": re.compile(r"壁打ち|考えを整理|続きから|resume.*idea|explore this", re.I),
    "promote": re.compile(r"タスクにして|具体的なタスク|projectに|turn .* into a task", re.I),
    "status": re.compile(r"(?:私|俺|自分).*(?:何をやって|何をして|取り組んで)|(?:現在|今)の進捗|what am I working on|what did I do", re.I),
    "review": re.compile(r"振り返り|今日.*やった|daily review|review today", re.I),
}


# A transcript "user" turn is not always the human. Harness-injected turns carry
# the user role but originate from the runtime: skill bodies, task notifications,
# command stdout, compaction handoffs. Routing rules must never see them.
SYNTHETIC_TURN_PREFIXES = (
    "<task-notification",
    "<local-command-stdout",
    "<user-prompt-submit-hook",
    "Base directory for this skill",
    "This session is being continued from a previous conversation",
    "## Referenced ChatGPT conversation",
    "Caveat: The messages below",
    "Automation:",
)
SYNTHETIC_BLOCK_RE = re.compile(
    r"<(system-reminder|local-command-stdout|command-message|command-name)>.*?</\1>",
    re.S,
)
COMMAND_ARGS_RE = re.compile(r"<command-args>(.*?)</command-args>", re.S)


def human_text(text: str) -> str:
    """Return only what the human actually typed, or "" for a runtime-authored turn.

    Slash-command turns are kept: the wrapper names the command, but the human's
    words live in <command-args>.
    """
    value = str(text or "")
    args = COMMAND_ARGS_RE.search(value)
    if args:
        value = args.group(1)
    value = SYNTHETIC_BLOCK_RE.sub(" ", value).strip()
    if not value:
        return ""
    if value.startswith(SYNTHETIC_TURN_PREFIXES):
        return ""
    return value


def now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat()


def expand(value: str | Path) -> Path:
    return Path(value).expanduser().resolve()


def device_id() -> str:
    raw = platform.node() or "unknown-device"
    return re.sub(r"[^a-zA-Z0-9._-]+", "-", raw).strip("-").lower()


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def stable_id(*parts: Any) -> str:
    return hashlib.sha256("\x1f".join(map(str, parts)).encode()).hexdigest()[:20]


def redact(text: str, limit: int = 4000) -> str:
    value = text or ""
    for pattern in SECRET_PATTERNS:
        if pattern.groups >= 2:
            value = pattern.sub(lambda m: f"{m.group(1)}=[REDACTED]", value)
        else:
            value = pattern.sub("[REDACTED]", value)
    return value[:limit]


def atomic_json(path: Path, value: Any) -> None:
    """Replace JSON atomically without unlinking a mutable temp pathname."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        json.dump(value, handle, ensure_ascii=False, indent=2, sort_keys=True)
        handle.write("\n")
    os.replace(tmp, path)
    # The temp name is shared mutable state after replace or failure. A later
    # entry at that name must never be deleted as cleanup.


def append_jsonl(path: Path, values: Iterable[dict[str, Any]]) -> int:
    rows = list(values)
    if not rows:
        return 0
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        for value in rows:
            handle.write(json.dumps(value, ensure_ascii=False, sort_keys=True) + "\n")
    return len(rows)


def read_json(path: Path, default: Any) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return default


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    result = []
    try:
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                value = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(value, dict):
                result.append(value)
    except OSError:
        pass
    return result


def text_blocks(content: Any) -> str:
    if isinstance(content, str):
        return content
    if not isinstance(content, list):
        return ""
    chunks = []
    for block in content:
        if not isinstance(block, dict):
            continue
        if block.get("type") in {"text", "input_text", "output_text"}:
            chunks.append(str(block.get("text") or ""))
    return "\n".join(filter(None, chunks))


def tool_blocks(content: Any) -> list[str]:
    if not isinstance(content, list):
        return []
    return [str(b.get("name")) for b in content if isinstance(b, dict) and b.get("type") == "tool_use" and b.get("name")]


def content_skill_names(content: Any) -> list[str]:
    if not isinstance(content, list):
        return []
    names = set()
    for block in content:
        if isinstance(block, dict) and block.get("type") == "tool_use":
            names.update(skill_names(json.dumps(block.get("input") or {}, ensure_ascii=False)))
    return sorted(names)


def skill_names(text: str) -> list[str]:
    """Names a skill only on a reference that identifies one.

    A bare `$name` used to qualify, which made shell variables ($out, $pid) and
    any prose mention of a skill look like a run of it. Naming a skill is not
    using it, so only a skill path, a slash command, or an executed skill script
    counts here.
    """
    names = set()
    for pattern in (
        r"skills/([a-z0-9][a-z0-9-]+)/SKILL\.md",
        r"(?:^|[\s(\[])/([a-z0-9][a-z0-9-]+)(?=[\s)\]]|$)",
        r"([a-z0-9][a-z0-9_-]+)\.py\b",
    ):
        for match in re.finditer(pattern, text or "", re.I | re.M):
            names.add(match.group(1).lower().replace("_", "-"))
    return sorted(names)


def new_turn(surface: str, session: str, index: int, timestamp: str, cwd: str, user: str, source: Path, source_index: int) -> dict[str, Any]:
    return {
        "schema": SCHEMA_TURN,
        "id": stable_id(surface, session, index, source, source_index),
        "surface": surface,
        "session_id": session,
        "turn_index": index,
        "timestamp": timestamp or now_iso(),
        "cwd": cwd,
        "user_text": redact(user),
        "assistant_text": "",
        "tools": [],
        "skills": [],
        "outcome": "unknown",
        "source": {"path": str(source), "indexes": [source_index]},
    }


def finish_turn(turn: dict[str, Any] | None, outcome: str = "completed") -> dict[str, Any] | None:
    if not turn or not turn.get("user_text"):
        return None
    turn["outcome"] = outcome
    turn["tools"] = sorted(set(turn.get("tools", [])))
    combined = "\n".join([turn.get("assistant_text", ""), " ".join(turn["tools"])])
    turn["skills"] = sorted(set(turn.get("skills", [])) | set(skill_names(combined)))
    turn["assistant_text"] = redact(turn.get("assistant_text", ""))
    return turn


def parse_claude(path: Path, start: int, pending: dict[str, Any] | None) -> tuple[list[dict[str, Any]], int, dict[str, Any] | None]:
    emitted: list[dict[str, Any]] = []
    current = pending
    turn_index = int((current or {}).get("turn_index", 0))
    session = (current or {}).get("session_id", path.stem)
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    for idx, line in enumerate(lines[start:], start=start):
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue
        session = str(obj.get("sessionId") or obj.get("session_id") or session)
        kind = obj.get("type")
        message = obj.get("message") if isinstance(obj.get("message"), dict) else {}
        role = message.get("role") or kind
        content = message.get("content", obj.get("content"))
        if role == "user" and not obj.get("isSidechain") and not obj.get("isMeta"):
            user = human_text(text_blocks(content))
            if user:
                done = finish_turn(current)
                if done:
                    emitted.append(done)
                turn_index += 1
                current = new_turn("claude-code", session, turn_index, str(obj.get("timestamp") or ""), str(obj.get("cwd") or ""), user, path, idx)
        elif role == "assistant" and current:
            text = text_blocks(content)
            if text:
                current["assistant_text"] += ("\n" if current["assistant_text"] else "") + text
            current["tools"].extend(tool_blocks(content))
            current["skills"].extend(content_skill_names(content))
            current["source"]["indexes"].append(idx)
        elif kind == "result" and current:
            done = finish_turn(current, "completed" if not obj.get("is_error") else "aborted")
            if done:
                emitted.append(done)
            current = None
    return emitted, len(lines), current


def parse_codex(path: Path, start: int, pending: dict[str, Any] | None) -> tuple[list[dict[str, Any]], int, dict[str, Any] | None]:
    emitted: list[dict[str, Any]] = []
    current = pending
    turn_index = int((current or {}).get("turn_index", 0))
    session = (current or {}).get("session_id", path.stem)
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    for idx, line in enumerate(lines[start:], start=start):
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue
        payload = obj.get("payload") if isinstance(obj.get("payload"), dict) else {}
        typ = obj.get("type")
        ptyp = payload.get("type")
        if typ == "session_meta":
            session = str(payload.get("id") or session)
        if typ == "event_msg" and ptyp == "user_message":
            done = finish_turn(current)
            if done:
                emitted.append(done)
            turn_index += 1
            current = new_turn("codex", session, turn_index, str(obj.get("timestamp") or ""), str(payload.get("cwd") or ""), human_text(str(payload.get("message") or "")), path, idx)
        elif current and typ == "event_msg" and ptyp == "agent_message":
            text = str(payload.get("message") or "")
            if text and text not in current["assistant_text"]:
                current["assistant_text"] += ("\n" if current["assistant_text"] else "") + text
            current["source"]["indexes"].append(idx)
        elif current and typ == "response_item":
            if ptyp in {"custom_tool_call", "function_call"}:
                name = payload.get("name") or payload.get("tool_name")
                if name:
                    current["tools"].append(str(name))
                raw = str(payload.get("input") or payload.get("arguments") or "")
                current["skills"].extend(skill_names(raw))
            elif ptyp == "message" and payload.get("role") == "assistant":
                text = text_blocks(payload.get("content"))
                if text and text not in current["assistant_text"]:
                    current["assistant_text"] += ("\n" if current["assistant_text"] else "") + text
            current["source"]["indexes"].append(idx)
        elif current and typ == "event_msg" and ptyp in {"task_complete", "turn_aborted"}:
            done = finish_turn(current, "aborted" if ptyp == "turn_aborted" else "completed")
            if done:
                emitted.append(done)
            current = None
    return emitted, len(lines), current


def collect(args: argparse.Namespace) -> dict[str, int]:
    local = expand(args.local_root)
    state_path = local / "state" / "cursors.json"
    state = read_json(state_path, {"files": {}})
    cutoff = dt.datetime.now().timestamp() - int(args.lookback) * 86400
    sources = [
        ("claude-code", expand(args.claude_root), "**/*.jsonl", parse_claude),
        ("codex", expand(args.codex_root), "**/rollout-*.jsonl", parse_codex),
    ]
    counts = Counter()
    by_day: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for surface, root, pattern, parser in sources:
        if not root.exists():
            continue
        for path in sorted(root.glob(pattern)):
            key = str(path.resolve())
            saved = state["files"].get(key)
            if saved is None and path.stat().st_mtime < cutoff:
                continue
            start = int((saved or {}).get("line", 0))
            pending = (saved or {}).get("pending")
            try:
                turns, line, pending = parser(path, start, pending)
            except OSError:
                continue
            state["files"][key] = {"line": line, "pending": pending, "surface": surface, "updated_at": now_iso()}
            for turn in turns:
                day = str(turn.get("timestamp") or "")[:10]
                if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day):
                    day = dt.date.today().isoformat()
                by_day[day].append(turn)
                counts[surface] += 1
    for day, turns in by_day.items():
        append_jsonl(local / "normalized" / f"{day}.{device_id()}.jsonl", turns)
    atomic_json(state_path, state)
    return dict(counts)


def route_stream(text: str) -> tuple[str | None, str | None]:
    for route, pattern in STREAM_RULES.items():
        if pattern.search(text or ""):
            return route, pattern.pattern
    return None, None


def stream_invoked(turn: dict[str, Any]) -> bool:
    """True when stream actually ran, not when it was talked about.

    Discussing stream (its design, its name, its trigger words) is the single
    most common thing these transcripts contain, so a mention is evidence of
    nothing. Require a skill load or a run of its script.
    """
    if set(turn.get("skills", [])) & {"stream", "personal-ops"}:
        return True
    blob = " ".join(turn.get("tools", [])) + " " + turn.get("assistant_text", "")
    return bool(re.search(r"(?:stream|personal[_-]?ops)(?:_skill)?\.py|skills/(?:stream|personal-ops)/SKILL", blob, re.I))


def stream_fulfilled(turn: dict[str, Any]) -> bool:
    blob = " ".join(turn.get("tools", [])) + " " + turn.get("assistant_text", "")
    return bool(ENTITY_RE.search(blob) or re.search(r"personal_ops\.py|idea (?:capture|set|promote)|task add|decision set", blob, re.I))


def event(turn: dict[str, Any], kind: str, route: str, rule: str, confidence: float) -> dict[str, Any]:
    cue = redact(turn.get("user_text", ""), 160).replace("\n", " ")
    return {
        "schema": SCHEMA_EVENT,
        "event": kind,
        "skill": "stream",
        "route": route,
        "turn_id": turn["id"],
        "surface": turn["surface"],
        "session_id": turn.get("session_id", ""),
        "date": str(turn.get("timestamp") or "")[:10],
        "confidence": confidence,
        "rule": rule,
        "evidence_hash": sha256_text(turn.get("user_text", "")),
        "cue": cue,
    }


def evaluate_turns(turns: list[dict[str, Any]], measure_autoroute: bool = MEASURE_STREAM_AUTOROUTE) -> list[dict[str, Any]]:
    """Derive events for stream.

    With `measure_autoroute` false only invocation-side events are emitted, so
    `opportunity` and `missed_trigger` are absent by design rather than by an
    absence of evidence. Anything grading a prediction from missed triggers must
    check `MEASURE_STREAM_AUTOROUTE` first; see `references/evaluation-contract.md`.
    """
    events: list[dict[str, Any]] = []
    ordered = sorted(turns, key=lambda t: (t.get("session_id", ""), t.get("turn_index", 0)))
    previous_by_session: dict[str, dict[str, Any]] = {}
    for turn in ordered:
        # Turns normalized before the human-turn filter landed still carry runtime
        # text, so re-apply it here rather than trusting the stored user_text.
        spoken = human_text(turn.get("user_text", ""))
        if not spoken:
            continue
        session = str(turn.get("session_id") or "")
        previous = previous_by_session.get(session)
        if previous and CORRECTION_RE.search(spoken):
            route, _ = route_stream(human_text(previous.get("user_text", "")))
            # A correction only indicts stream when stream actually ran.
            if route and (measure_autoroute or stream_invoked(previous)):
                events.append(event(previous, "correction", route, "next-user-correction", 0.72))
        route, rule = route_stream(spoken)
        invoked = stream_invoked(turn)
        if measure_autoroute and route:
            events.append(event(turn, "opportunity", route, rule or "", 0.82))
            if not invoked:
                events.append(event(turn, "missed_trigger", route, "opportunity-without-invocation", 0.8))
        if invoked and (route or not measure_autoroute):
            events.append(event(turn, "invoked", route or "unrouted", "skill-observed", 0.95))
            if stream_fulfilled(turn):
                events.append(event(turn, "fulfilled", route or "unrouted", "durable-stream-action", 0.9))
        previous_by_session[session] = turn
    return events


def evaluate_recent(args: argparse.Namespace) -> dict[str, int]:
    local = expand(args.local_root)
    ops = expand(args.ops_home)
    dates = {args.date} if args.date else None
    files = sorted((local / "normalized").glob("*.jsonl"))
    counts = Counter()
    for path in files:
        day = path.name[:10]
        if dates and day not in dates:
            continue
        marker = local / "state" / "evaluated" / f"{path.name}.json"
        rows = load_jsonl(path)
        offset = int(read_json(marker, {}).get("rows", 0))
        fresh = rows[offset:]
        events = evaluate_turns(fresh)
        shard = ops / "90-system" / "harness" / "events" / f"{day}.{device_id()}.jsonl"
        append_jsonl(shard, events)
        atomic_json(marker, {"rows": len(rows), "updated_at": now_iso()})
        counts.update(e["event"] for e in events)
    update_usage(ops)
    return dict(counts)


def all_events(ops: Path, days: int | None = None) -> list[dict[str, Any]]:
    cutoff = dt.date.today() - dt.timedelta(days=days or 36500)
    result = []
    for path in sorted((ops / "90-system" / "harness" / "events").glob("*.jsonl")):
        try:
            day = dt.date.fromisoformat(path.name[:10])
        except ValueError:
            continue
        if day >= cutoff:
            result.extend(load_jsonl(path))
    return result


def update_usage(ops: Path) -> dict[str, Any]:
    counts = Counter(e.get("event") for e in all_events(ops))
    usage = {
        "schema": "self-harness-usage/v1",
        "updated_at": now_iso(),
        "skills": {"stream": {
            "opportunities": counts["opportunity"],
            "invoked": counts["invoked"],
            "fulfilled": counts["fulfilled"],
            "missed_triggers": counts["missed_trigger"],
            "corrections": counts["correction"],
        }},
    }
    atomic_json(ops / "90-system" / "harness" / "usage.json", usage)
    return usage


def repo_root() -> Path:
    return Path(__file__).resolve().parents[3]


def stream_skill_path() -> Path:
    return repo_root() / "skills" / "stream" / "SKILL.md"


def frontmatter_description(text: str) -> str:
    match = re.search(r"(?m)^description: (.+)$", text)
    return match.group(0) if match else ""


_PROPOSAL_POLICY = None
_PROPOSAL_EXECUTOR = None


def proposal_policy_module():
    global _PROPOSAL_POLICY
    if _PROPOSAL_POLICY is None:
        script = Path(__file__).with_name("proposal_policy.py")
        spec = importlib.util.spec_from_file_location("self_harness_proposal_policy", script)
        if spec is None or spec.loader is None:
            raise RuntimeError(f"cannot load proposal policy: {script}")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        _PROPOSAL_POLICY = module
    return _PROPOSAL_POLICY


def proposal_executor_module():
    global _PROPOSAL_EXECUTOR
    if _PROPOSAL_EXECUTOR is None:
        script = Path(__file__).with_name("proposal_executor.py")
        spec = importlib.util.spec_from_file_location("self_harness_proposal_executor", script)
        if spec is None or spec.loader is None:
            raise RuntimeError(f"cannot load proposal executor: {script}")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        _PROPOSAL_EXECUTOR = module
    return _PROPOSAL_EXECUTOR


def durable_delivery_state(proposal: dict[str, Any], local_root: str | Path) -> str:
    embedded = proposal.get("delivery_state", proposal.get("status"))
    try:
        policy = proposal_policy_module()
        dedup_key = policy.proposal_dedup_key(proposal, repo_root())
        state = policy.load_proposal_state(local_root, dedup_key)
    except (OSError, RuntimeError, TypeError, ValueError):
        return "pending"
    if state is None:
        return embedded if isinstance(embedded, str) else "pending"
    state_value = state.get("delivery_state")
    return state_value if isinstance(state_value, str) else "pending"


def golden_metrics() -> dict[str, Any]:
    fixture = Path(__file__).resolve().parents[1] / "assets" / "stream-routing.jsonl"
    tp = fp = tn = fn = 0
    for row in load_jsonl(fixture):
        predicted = route_stream(str(row.get("text") or ""))[0] is not None
        expected = bool(row.get("expected"))
        tp += int(predicted and expected)
        fp += int(predicted and not expected)
        tn += int(not predicted and not expected)
        fn += int(not predicted and expected)
    precision = tp / (tp + fp) if tp + fp else 1.0
    recall = tp / (tp + fn) if tp + fn else 1.0
    return {"tp": tp, "fp": fp, "tn": tn, "fn": fn, "precision": precision, "recall": recall, "passed": fp == 0 and fn == 0}


def review(args: argparse.Namespace) -> dict[str, Any]:
    ops = expand(args.ops_home)
    if not MEASURE_STREAM_AUTOROUTE:
        # Proposals here only ever widen stream's trigger description, which
        # requires missed-trigger evidence that is no longer collected. Say so
        # rather than returning an empty result that reads as "nothing to fix".
        return {
            "proposal": None,
            "disabled": "MEASURE_STREAM_AUTOROUTE",
            "note": "stream trigger proposals are retired; collection and derivation continue",
        }
    relevant = [e for e in all_events(ops, args.days) if e.get("event") == "missed_trigger" and e.get("skill") == "stream"]
    by_route = Counter(e.get("route") for e in relevant)
    result: dict[str, Any] = {"evidence": len(relevant), "routes": dict(by_route), "proposal": None}
    independent_sessions = len({(e.get("surface"), e.get("session_id")) for e in relevant if e.get("session_id")})
    result["independent_sessions"] = independent_sessions
    if len(relevant) < args.threshold or independent_sessions < args.min_sessions:
        return result
    target = stream_skill_path()
    original = target.read_text(encoding="utf-8")
    old = frontmatter_description(original)
    addition = ' Japanese trigger examples include "思いついた", "やりたいかも", "覚えておいて", "壁打ち", "タスクにして", and "今日何をやった".'
    new = old + addition if addition not in old else old
    if new == old:
        result["note"] = "known trigger vocabulary is already declared; keep monitoring instead of emitting a no-op proposal"
        return result
    proposal_id = "HPR-" + dt.datetime.now().strftime("%Y%m%d-%H%M%S") + "-stream-routing"
    baseline = sha256_text(original)
    evidence_ids: list[str] = []
    for event in relevant:
        evidence_id = event.get("evidence_hash")
        if isinstance(evidence_id, str) and evidence_id and evidence_id not in evidence_ids:
            evidence_ids.append(evidence_id)
    evidence_ids = evidence_ids[-20:]
    retained_evidence_count = len(evidence_ids)
    proposal = {
        "schema": "self-harness-proposal/v2",
        "id": proposal_id,
        "created_at": now_iso(),
        "skill": "stream",
        "category": "trigger",
        "action": "replace_text",
        "change_type": "skill_trigger_description",
        "target": str(target),
        "baseline": {"algorithm": "sha256", "value": baseline},
        "baseline_sha256": baseline,
        "old_text": old,
        "new_text": new,
        "evidence_count": retained_evidence_count,
        "evidence_ids": evidence_ids,
        "routes": dict(by_route),
        "rationale": "Repeated stream-shaped requests were not observed invoking the stream skill.",
        "evidence": {
            "count": retained_evidence_count,
            "ids": evidence_ids,
            "rationale": "Repeated stream-shaped requests were not observed invoking the stream skill.",
        },
        "predicted_impact": {
            "expected_fixes": sorted({route for route in by_route if isinstance(route, str) and route}),
            "at_risk_regressions": [],
            "rationale": (
                "Broadening the declared trigger vocabulary should make the missed routes "
                "resolve to stream; golden_replay guards the correctly-negative cases against "
                "over-triggering. Verdict is graded later by verify_prediction against a fresh "
                "route replay of these routes."
            ),
        },
        "replay": golden_metrics(),
        "validation": ["golden_replay", "package_tests", "skill_validate"],
        "risk_reasons": [],
        "delivery_state": "pending",
    }
    path = ops / "90-system" / "harness" / "proposals" / f"{proposal_id}.json"
    for existing in sorted(path.parent.glob("*.json")) if path.parent.exists() else []:
        prior = read_json(existing, None)
        if not isinstance(prior, dict):
            continue
        prior_baseline_container = prior.get("baseline")
        if prior_baseline_container is not None and not isinstance(prior_baseline_container, dict):
            continue
        prior_state = durable_delivery_state(prior, args.local_root)
        prior_baseline = prior.get("baseline_sha256") or (prior_baseline_container or {}).get("value")
        if prior_state in {"pending", "proposed", "asked"} and prior_baseline == proposal["baseline_sha256"] and prior.get("category") == "trigger":
            result["proposal"] = str(existing)
            return result
    atomic_json(path, proposal)
    result["proposal"] = str(path)
    return result


def evaluate_proposal(args: argparse.Namespace) -> dict[str, Any]:
    proposal = read_json(expand(args.proposal), {})
    target = expand(proposal.get("target", "."))
    current = target.read_text(encoding="utf-8") if target.is_file() else ""
    metrics = golden_metrics()
    result = {
        "baseline_matches": bool(current) and sha256_text(current) == proposal.get("baseline_sha256"),
        "replacement_present_once": current.count(proposal.get("old_text", "__missing__")) == 1,
        "golden": metrics,
    }
    result["passed"] = all([result["baseline_matches"], result["replacement_present_once"], metrics["passed"]])
    return result


def route_outcomes_since(ops: Path, since: str, days: int | None) -> dict[str, Any]:
    """Group post-``since`` stream events by route into fixed versus still-missing.

    A route is fixed when it drew stream invocations and no missed trigger in the
    window, still-missing when a missed trigger persists, and left unverified (in
    neither list) when no post-edit evidence names it. This is the observation a
    stamped prediction is graded against: whether the edit made the missed routes
    resolve in later trajectories, not whether a deterministic replay changed.
    """
    missed: set[str] = set()
    invoked: set[str] = set()
    for entry in all_events(ops, days):
        if entry.get("skill") != "stream":
            continue
        if str(entry.get("date") or entry.get("timestamp") or "")[:10] < since:
            continue
        route = entry.get("route")
        if not isinstance(route, str) or not route:
            continue
        if entry.get("event") == "missed_trigger":
            missed.add(route)
        elif entry.get("event") in {"invoked", "fulfilled"}:
            invoked.add(route)
    return {"passed": sorted(invoked - missed), "failed": sorted(missed)}


def verify_proposal(args: argparse.Namespace) -> dict[str, Any]:
    """Grade a proposal's stamped prediction against later trajectory evidence.

    Records a verdict artifact under the harness verdicts directory and never
    mutates a target or the cryptographic proposal state; the verdict is an
    observation, not an action.
    """
    ops = expand(args.ops_home)
    raw = read_json(expand(args.proposal), {})
    policy = proposal_policy_module()
    normalized = policy.normalize_proposal(raw)
    predicted = normalized["predicted_impact"]
    since = args.since or str(raw.get("created_at") or now_iso())[:10]
    if not MEASURE_STREAM_AUTOROUTE:
        # Grading reads "fixed" from the absence of a missed trigger. With
        # auto-route measurement off that absence is guaranteed, so any verdict
        # would be a rubber stamp rather than a test of the prediction.
        return {
            "schema": "self-harness-prediction-verdict/v1",
            "proposal_id": str(raw.get("id") or ""),
            "since": since,
            "verdict": "ungradable",
            "reason": "MEASURE_STREAM_AUTOROUTE is off; missed-trigger evidence is not collected",
        }
    observed = route_outcomes_since(ops, since, args.days)
    verdict = policy.verify_prediction(predicted, observed)
    dedup_key = policy.proposal_dedup_key(raw, repo_root())
    record = {
        "schema": "self-harness-prediction-verdict/v1",
        "proposal_id": str(raw.get("id") or ""),
        "dedup_key": dedup_key,
        "since": since,
        "predicted_impact": predicted,
        "observed": observed,
        "verdict": verdict["verdict"],
        "detail": verdict,
        "created_at": now_iso(),
    }
    verdict_path = ops / "90-system" / "harness" / "verdicts" / f"{dedup_key}.json"
    atomic_json(verdict_path, record)
    record["verdict_path"] = str(verdict_path)
    return record


def run_validation(target: Path, _proposal: dict[str, Any] | None = None) -> tuple[bool, list[dict[str, Any]]]:
    root = repo_root()
    validator = Path.home() / ".codex" / "skills" / ".system" / "skill-creator" / "scripts" / "quick_validate.py"
    evidence: list[dict[str, Any]] = [
        {"name": "golden_replay", "passed": golden_metrics()["passed"], "output": json.dumps(golden_metrics(), sort_keys=True)}
    ]
    commands = [
        ("skill_validate", ["/usr/bin/python3", str(validator), str(target.parent)]),
        ("package_tests", ["/usr/bin/python3", "-m", "unittest", "discover", "-s", "tests"]),
    ]
    for name, command in commands:
        proc = subprocess.run(command, cwd=root, text=True, capture_output=True)
        evidence.append(
            {
                "name": name,
                "passed": proc.returncode == 0,
                "command": command,
                "output": (proc.stdout + proc.stderr)[-4000:],
            }
        )
        if proc.returncode:
            return False, evidence
    return all(item["passed"] for item in evidence), evidence


def apply_proposal(args: argparse.Namespace) -> dict[str, Any]:
    executor = proposal_executor_module()
    canonical_root = expand(args.canonical_root)
    result = executor.process(args.proposal, canonical_root, args.local_root, run_validation)
    if result["status"] == "asked":
        result = executor.respond(
            args.local_root,
            result["dedup_key"],
            "apply",
            canonical_root,
            run_validation,
        )
    return result


def process_proposal_command(args: argparse.Namespace) -> dict[str, Any]:
    return proposal_executor_module().process(
        args.proposal,
        expand(args.canonical_root),
        args.local_root,
        run_validation,
    )


def respond_proposal(args: argparse.Namespace) -> dict[str, Any]:
    return proposal_executor_module().respond(
        args.local_root,
        args.dedup_key,
        args.response,
        expand(args.canonical_root),
        run_validation,
    )


def rollback(args: argparse.Namespace) -> dict[str, Any]:
    return proposal_executor_module().rollback_application(args.local_root, args.dedup_key)


def _delivery_result(result: dict[str, Any]) -> dict[str, Any]:
    status = str(result.get("status") or "blocked")
    artifact = result.get("report_path") or result.get("question_path")
    emitted = status in {"applied", "asked", "blocked", "rollback_failed", "rolled_back"}
    value: dict[str, Any] = {
        "schema": "self-harness-delivery/v1",
        "status": status if emitted else "no_op",
        "emit": emitted,
    }
    if isinstance(result.get("dedup_key"), str):
        value["dedup_key"] = result["dedup_key"]
    if isinstance(artifact, str):
        value["artifact_path"] = artifact
    if status == "asked":
        value["risk_reasons"] = list(result.get("risk_reasons") or [])
        value["response_command"] = (
            "python3 packages/personal-ops-skill/skills/self-harness/scripts/self_harness.py respond "
            f"--dedup-key {result['dedup_key']} --response apply|observe|reject"
        )
    elif status == "no_op":
        value["reason"] = str(result.get("reason") or "not_actionable")
    elif status not in {"applied", "rolled_back"}:
        reasons = result.get("reasons") or result.get("reason")
        value["reason"] = reasons
    if isinstance(result.get("rollback_id"), str):
        value["rollback_id"] = result["rollback_id"]
    return value


def deliver_next(args: argparse.Namespace) -> dict[str, Any]:
    """Process and expose at most one newest proposal, exactly once."""
    executor = proposal_executor_module()
    local_root = expand(args.local_root)
    proposal_root = expand(args.proposal_root)
    candidates = sorted(
        (path for path in proposal_root.glob("*.json") if path.is_file()),
        key=lambda path: (path.stat().st_mtime_ns, path.name),
        reverse=True,
    ) if proposal_root.is_dir() else []
    if not candidates:
        return {"schema": "self-harness-delivery/v1", "status": "no_op", "emit": False,
                "reason": "no_candidate"}
    proposal = candidates[0].resolve()
    source_key = hashlib.sha256(str(proposal).encode("utf-8") + b"\0" + proposal.read_bytes()).hexdigest()
    if args.dry_run:
        return {"schema": "self-harness-delivery/v1", "status": "candidate", "emit": False,
                "proposal_path": str(proposal), "source_key": source_key}

    delivery_dir = executor._child_dir(local_root, "delivery")
    delivery_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    lock_path = delivery_dir / "delivery.lock"
    lock_flags = os.O_RDWR | os.O_CREAT | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
    lock_fd = os.open(lock_path, lock_flags, 0o600)
    try:
        if not stat.S_ISREG(os.fstat(lock_fd).st_mode):
            raise ValueError("delivery lock is not a regular file")
        os.fchmod(lock_fd, 0o600)
        fcntl.flock(lock_fd, fcntl.LOCK_EX)
        ledger_path = delivery_dir / "ledger.json"
        if ledger_path.is_symlink():
            raise ValueError("delivery ledger must not be a symlink")
        ledger = read_json(ledger_path, {"schema": "self-harness-delivery-ledger/v1", "processed": {}})
        if (not isinstance(ledger, dict)
                or ledger.get("schema") != "self-harness-delivery-ledger/v1"
                or not isinstance(ledger.get("processed"), dict)):
            raise ValueError("invalid self-harness delivery ledger")
        selected: tuple[Path, str] | None = None
        for candidate in candidates:
            resolved = candidate.resolve()
            key = hashlib.sha256(str(resolved).encode("utf-8") + b"\0" + resolved.read_bytes()).hexdigest()
            if key not in ledger["processed"]:
                selected = (resolved, key)
                break
        if selected is None:
            return {"schema": "self-harness-delivery/v1", "status": "no_op", "emit": False,
                    "reason": "already_delivered"}
        proposal, source_key = selected
        result = executor.process(proposal, expand(args.canonical_root), local_root, run_validation)
        delivery = _delivery_result(result)
        ledger["processed"][source_key] = {
            "proposal_path": str(proposal), "processed_at": now_iso(),
            "status": delivery["status"], "dedup_key": delivery.get("dedup_key"),
            "artifact_path": delivery.get("artifact_path"),
        }
        executor.atomic_private_json(ledger_path, ledger, local_root)
        return delivery
    finally:
        os.close(lock_fd)


def curate(args: argparse.Namespace) -> dict[str, Any]:
    local = expand(args.local_root)
    cutoff = dt.date.today() - dt.timedelta(days=args.days)
    invoked = Counter()
    for path in sorted((local / "normalized").glob("*.jsonl")):
        try:
            day = dt.date.fromisoformat(path.name[:10])
        except ValueError:
            continue
        if day >= cutoff:
            for turn in load_jsonl(path):
                invoked.update(turn.get("skills", []))
    skills = []
    for skill_dir in sorted((repo_root() / "skills").iterdir()):
        if skill_dir.is_dir() and (skill_dir / "SKILL.md").exists():
            name = skill_dir.name
            measured = name not in {"personal-ops"}
            skills.append({"skill": name, "invocations": invoked[name], "candidate": measured and invoked[name] == 0, "action": "report-only", "measurement": "trajectory-skill-observation" if measured else "compatibility-alias"})
    return {"schema": "self-harness-curation/v1", "days": args.days, "skills": skills}


def install(args: argparse.Namespace) -> dict[str, Any]:
    script = Path(__file__).resolve()
    label = "com.ivymee.personal-ops-self-harness.daily"
    agent = Path.home() / "Library" / "LaunchAgents" / f"{label}.plist"
    logdir = expand(args.local_root) / "logs"
    logdir.mkdir(parents=True, exist_ok=True)
    plist = f'''<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>Label</key><string>{label}</string>
<key>ProgramArguments</key><array><string>/usr/bin/python3</string><string>{script}</string><string>run</string><string>--local-root</string><string>{expand(args.local_root)}</string><string>--ops-home</string><string>{expand(args.ops_home)}</string></array>
<key>StartCalendarInterval</key><dict><key>Hour</key><integer>3</integer><key>Minute</key><integer>25</integer></dict>
<key>RunAtLoad</key><true/><key>StandardOutPath</key><string>{logdir / 'daily.out.log'}</string><key>StandardErrorPath</key><string>{logdir / 'daily.err.log'}</string>
</dict></plist>'''
    agent.parent.mkdir(parents=True, exist_ok=True)
    agent.write_text(plist, encoding="utf-8")
    subprocess.run(["launchctl", "bootout", f"gui/{os.getuid()}", str(agent)], capture_output=True)
    proc = subprocess.run(["launchctl", "bootstrap", f"gui/{os.getuid()}", str(agent)], text=True, capture_output=True)
    return {"agent": str(agent), "loaded": proc.returncode == 0, "message": proc.stderr.strip()}


def add_common(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--local-root", default="~/.local/share/personal-ops-harness")
    parser.add_argument("--ops-home", default="~/personal-ops")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("collect"); add_common(p)
    p.add_argument("--claude-root", default="~/.claude/projects"); p.add_argument("--codex-root", default="~/.codex/sessions"); p.add_argument("--lookback", type=int, default=3)
    p = sub.add_parser("derive"); add_common(p); p.add_argument("--date")
    p = sub.add_parser("review"); add_common(p); p.add_argument("--days", type=int, default=14); p.add_argument("--threshold", type=int, default=3); p.add_argument("--min-sessions", type=int, default=3)
    p = sub.add_parser("evaluate"); p.add_argument("--proposal", required=True)
    p = sub.add_parser("process"); add_common(p); p.add_argument("--proposal", required=True); p.add_argument("--canonical-root", default=str(repo_root()))
    p = sub.add_parser("apply"); add_common(p); p.add_argument("--proposal", required=True); p.add_argument("--canonical-root", default=str(repo_root()))
    p = sub.add_parser("respond"); add_common(p); p.add_argument("--dedup-key", required=True); p.add_argument("--response", required=True, choices=["apply", "observe", "reject"]); p.add_argument("--canonical-root", default=str(repo_root()))
    p = sub.add_parser("rollback"); add_common(p); p.add_argument("--dedup-key", required=True)
    p = sub.add_parser("deliver-next"); add_common(p); p.add_argument("--canonical-root", default=str(repo_root())); p.add_argument("--proposal-root", default="~/personal-ops/90-system/harness/proposals"); p.add_argument("--dry-run", action="store_true")
    p = sub.add_parser("curate"); add_common(p); p.add_argument("--days", type=int, default=30)
    p = sub.add_parser("verify"); add_common(p); p.add_argument("--proposal", required=True); p.add_argument("--since"); p.add_argument("--days", type=int, default=30)
    p = sub.add_parser("install"); add_common(p)
    p = sub.add_parser("run"); add_common(p)
    p.add_argument("--claude-root", default="~/.claude/projects"); p.add_argument("--codex-root", default="~/.codex/sessions"); p.add_argument("--lookback", type=int, default=3); p.add_argument("--review-days", type=int, default=14); p.add_argument("--threshold", type=int, default=3); p.add_argument("--min-sessions", type=int, default=3)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "collect": result = collect(args)
    elif args.command == "derive": result = evaluate_recent(args)
    elif args.command == "review": result = review(args)
    elif args.command == "evaluate": result = evaluate_proposal(args)
    elif args.command == "process": result = process_proposal_command(args)
    elif args.command == "apply": result = apply_proposal(args)
    elif args.command == "respond": result = respond_proposal(args)
    elif args.command == "rollback": result = rollback(args)
    elif args.command == "deliver-next": result = deliver_next(args)
    elif args.command == "curate": result = curate(args)
    elif args.command == "verify": result = verify_proposal(args)
    elif args.command == "install": result = install(args)
    elif args.command == "run":
        collected = collect(args)
        derived = evaluate_recent(argparse.Namespace(local_root=args.local_root, ops_home=args.ops_home, date=None))
        reviewed = review(argparse.Namespace(ops_home=args.ops_home, local_root=args.local_root, days=args.review_days, threshold=args.threshold, min_sessions=args.min_sessions))
        result = {"collected": collected, "derived": derived, "review": reviewed}
    else: raise AssertionError(args.command)
    print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
