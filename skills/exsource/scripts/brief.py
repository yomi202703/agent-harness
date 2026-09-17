#!/usr/bin/env python3
"""Render a source brief from sources.json and templates/brief.md."""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
SOURCES_PATH = ROOT / "reference" / "sources.json"
CONTRACT_PATH = ROOT / "reference" / "output-contract.json"
TEMPLATE_PATH = ROOT / "templates" / "brief.md"
DATE_PLACEHOLDERS = (
    "since",
    "since_compact",
    "since_unix",
    "since_arxiv",
    "today",
    "today_arxiv",
    "now_unix",
    "days",
    "csdn_tm",
    "juejin_search_type",
)
OUTPUT_RULE = (
    "OUTPUT CONTRACT: the LAST thing in your reply must be exactly one JSON "
    "object, no code fence, no prose after it, matching this JSON Schema:"
)
# The ChatGPT app renders a bare URL as a link and its innerText then breaks
# the string across lines and inserts citation chips (measured on
# r-20260915-smoke-chatgpt: `"url": "\nhttps://…\n"`, `"why": "… \nReddit\n"`).
# A fenced block is rendered verbatim.
OUTPUT_RULE_CHATGPT = (
    "OUTPUT CONTRACT: the LAST thing in your reply must be exactly one JSON "
    "object inside a single ```json fenced code block, no prose after the "
    "block, no citation chips or links inside it (write every URL as plain "
    "text inside the JSON string), matching this JSON Schema:"
)
WINDOW_RULE = "Return no document published before {since}."
SECTION_RE = re.compile(r"^## [^\n]+\n\n(?=\n*(?:## |OUTPUT CONTRACT))", re.M)
SORT_REWRITE_RE = re.compile(r"&sort=\w+(?:&direction=-?1)?")


def rewrite_sort_operator(text: str, operator: str) -> str:
    return SORT_REWRITE_RE.sub(operator, text)


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def load_sources() -> list[dict[str, Any]]:
    data = load_json(SOURCES_PATH)
    if not isinstance(data, list):
        raise RuntimeError("sources.json is not an array")
    return data


def find_source(source_id: str) -> dict[str, Any] | None:
    for row in load_sources():
        if row.get("id") == source_id:
            return row
    return None


CRED_RE = re.compile(r"^[A-Z][A-Z0-9_]*_(API_KEY|TOKEN)$")


def credential_names() -> list[str]:
    """Names (never values) of credential env vars the worker will inherit.

    dispatch.py copies os.environ into the worker and adds GH_TOKEN from the gh
    keyring when the caller has none, so that name is listed when gh can supply it.
    """
    names = sorted(k for k in os.environ if CRED_RE.match(k) and not k.startswith("CLAUDE_"))
    if "GH_TOKEN" not in names and "GITHUB_TOKEN" not in names:
        try:
            import dispatch  # sibling module

            if dispatch.gh_token():
                names.append("GH_TOKEN")
        except Exception:  # noqa: BLE001 - brief must render without gh
            pass
    return names


def effective_bind(row: dict[str, Any]) -> str | None:
    send = row.get("send-shape") or {}
    if isinstance(send, dict) and send.get("bind") is not None:
        return send.get("bind")
    return row.get("bind")


def format_credentials() -> str:
    names = credential_names()
    if not names:
        return "none"
    return (
        "Environment variables holding credentials, names only. Use them as $NAME in "
        "commands and requests; never print or echo a value: " + ", ".join(names)
    )


def fill(template: str, slots: dict[str, str]) -> str:
    text = template
    for key, value in slots.items():
        text = text.replace("{{" + key + "}}", value)
    return text


def format_queries(send: dict[str, Any] | None, queries_path: Path | None) -> str:
    send = send or {}
    parts: list[str] = []
    template = send.get("template") or ""
    if template:
        parts.append(template)
    if queries_path is not None:
        data = load_json(queries_path)
        items = data.get("queries") if isinstance(data, dict) else None
        if isinstance(items, list):
            for item in items:
                if not isinstance(item, dict):
                    continue
                text = item.get("text") or ""
                lang = item.get("lang") or ""
                if lang:
                    parts.append(f"- {text} ({lang})")
                else:
                    parts.append(f"- {text}")
    return "\n".join(parts)


def format_pointers(path: Path | None) -> str:
    if path is None:
        return ""
    data = load_json(path)
    if not isinstance(data, list):
        raise RuntimeError("pointers file is not an array")
    lines: list[str] = []
    for item in data:
        if not isinstance(item, dict):
            continue
        url = item.get("url")
        from_post = item.get("from-post")
        why = item.get("why")
        lines.append(f"- url: {url}; from-post: {from_post}; why: {why}")
    return "\n".join(lines)


def format_langs(send: dict[str, Any] | None) -> str:
    langs = list((send or {}).get("langs") or [])
    if not langs:
        langs = ["en"]
    return ", ".join(str(x) for x in langs)


def utc_now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def parse_since_arg(text: str | None) -> str | None:
    if text is None:
        return None
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
        return None
    try:
        parsed = dt.date.fromisoformat(text)
    except ValueError:
        return None
    if parsed.isoformat() != text:
        return None
    return text


def window_map(since: str, now: dt.datetime | None = None) -> dict[str, object]:
    now = now or utc_now()
    now = now.astimezone(dt.timezone.utc)
    today = now.date()
    since_d = dt.date.fromisoformat(since)
    since_dt = dt.datetime(
        since_d.year, since_d.month, since_d.day, tzinfo=dt.timezone.utc
    )
    days = (today - since_d).days
    if days < 1:
        days = 1
    if days <= 1:
        csdn_tm = 1
        juejin = 1
    elif days <= 7:
        csdn_tm = 7
        juejin = 2
    elif days <= 30:
        csdn_tm = 30
        juejin = 3
    elif days <= 90:
        csdn_tm = 0
        juejin = 3
    else:
        csdn_tm = 0
        juejin = 0
    since_compact = since_d.strftime("%Y%m%d")
    today_compact = today.strftime("%Y%m%d")
    return {
        "since": since,
        "since_compact": since_compact,
        "since_unix": int(since_dt.timestamp()),
        "since_arxiv": since_compact + "0000",
        "today": today.isoformat(),
        "today_arxiv": today_compact + "2359",
        "now_unix": int(now.timestamp()),
        "days": days,
        "csdn_tm": csdn_tm,
        "juejin_search_type": juejin,
    }


def slim_contract(row: dict[str, Any]) -> dict[str, Any]:
    """The schema a worker sees: required keys only (d-ah-20260917-001).

    The file keeps the optional keys so an older payload still validates;
    the brief shows only what this row must return. api-probe keeps api,
    partner rows keep class (they grade by the terminal class).
    """
    schema = load_json(CONTRACT_PATH)
    for meta in ("$schema", "$id", "title"):
        schema.pop(meta, None)
    top_keep = {"source", "docs", "tools_count", "tools_list", "skip-reason"}
    schema["properties"] = {
        k: v for k, v in schema["properties"].items() if k in top_keep
    }
    schema["properties"]["skip-reason"]["description"] = (
        "Only when you did not search at all: why."
    )
    doc = schema["properties"]["docs"]["items"]
    required = list(doc["required"])
    if row.get("id") == "api-probe":
        required.append("api")
    if row.get("status") == "partner":
        required.append("class")
    doc["required"] = required
    doc["properties"] = {k: v for k, v in doc["properties"].items() if k in required}
    return schema


def format_date_window(
    row: dict[str, Any],
    since: str | None,
    now: dt.datetime | None = None,
) -> str:
    if not since:
        return ""
    date = row.get("date") if isinstance(row.get("date"), dict) else {}
    operator = date.get("operator") if isinstance(date, dict) else None
    result_field = date.get("result-field") if isinstance(date, dict) else None
    values = window_map(since, now)
    if isinstance(operator, str) and operator:
        op_text = operator.format_map(values)
        head = f"since {since}: {op_text}"
    else:
        field = (
            result_field
            if isinstance(result_field, str) and result_field
            else "the page date"
        )
        head = (
            f"since {since}: no query-side operator on this source; "
            f"apply the window on {field} after fetch"
        )
    rf = "null" if result_field is None else str(result_field)
    return "\n".join(
        [
            head,
            f"result-field: {rf}",
            WINDOW_RULE.format(since=since),
        ]
    )


def format_grade(row: dict[str, Any], route: str) -> str:
    lines = [
        f"{key}: {row.get(key)}" for key in ("ceiling", "raise") if row.get(key)
    ]
    wayback = row.get("wayback")
    if wayback is not None and "ayback" not in route:
        lines.append(f"wayback: {wayback}")
    return "\n".join(lines)


def drop_empty_sections(text: str) -> str:
    """Remove a `## Heading` whose body is empty (Focus, Pointers, Date window)."""
    return re.sub(r"\n{3,}", "\n\n", SECTION_RE.sub("", text))


def render(
    source_id: str,
    question: str,
    focus: str | None,
    queries_path: Path | None,
    pointers_path: Path | None,
    out: Path,
    since: str | None = None,
) -> int:
    row = find_source(source_id)
    if row is None:
        print(f"SOURCE-UNKNOWN {source_id}", file=sys.stderr)
        return 2
    if row.get("status") == "stub":
        print("STUB", file=sys.stderr)
        return 3
    if row.get("status") == "partner" and pointers_path is None:
        print("POINTERS-REQUIRED", file=sys.stderr)
        return 2
    if since is not None:
        parsed = parse_since_arg(since)
        if parsed is None:
            print(f"SINCE-INVALID {since}", file=sys.stderr)
            return 2
        since = parsed
    send = row.get("send-shape")
    if send is not None and not isinstance(send, dict):
        send = None
    route = str(row.get("route") or "")
    if since:
        date = row.get("date") if isinstance(row.get("date"), dict) else {}
        operator = date.get("operator") if isinstance(date, dict) else None
        if isinstance(operator, str) and operator.startswith("&sort="):
            route = rewrite_sort_operator(route, operator)
            if isinstance(send, dict) and send.get("template"):
                send = dict(send)
                send["template"] = rewrite_sort_operator(
                    str(send.get("template") or ""), operator
                )
    template = TEMPLATE_PATH.read_text(encoding="utf-8")
    contract = json.dumps(slim_contract(row), ensure_ascii=False, indent=2)
    slots = {
        "source_id": source_id,
        "route": route,
        "grade": format_grade(row, route),
        "do_not_invent": str(row.get("do-not-invent") or ""),
        "credentials": (
            "none. This prompt leaves the machine: no credential names, no shell."
            if effective_bind(row) == "chatgpt"
            else format_credentials()
        ),
        "question": question,
        "focus": focus or "",
        "date_window": format_date_window(row, since),
        "queries": format_queries(send, queries_path),
        "pointers": format_pointers(pointers_path),
        "langs": format_langs(send),
        "output_contract": contract,
        "output_rule": (
            OUTPUT_RULE_CHATGPT if effective_bind(row) == "chatgpt" else OUTPUT_RULE
        ),
    }
    text = drop_empty_sections(fill(template, slots))
    if str(out) == "/dev/null":
        return 0
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_name(out.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(out)
    return 0


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="brief.py")
    sub = parser.add_subparsers(dest="cmd", required=True)
    render_p = sub.add_parser("render")
    render_p.add_argument("--source", required=True)
    render_p.add_argument("--question", required=True)
    render_p.add_argument("--focus", default=None)
    render_p.add_argument("--queries", default=None)
    render_p.add_argument("--pointers", default=None)
    render_p.add_argument("--since", default=None)
    render_p.add_argument("--out", required=True)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    if args.cmd == "render":
        queries = Path(args.queries) if args.queries else None
        pointers = Path(args.pointers) if args.pointers else None
        return render(
            args.source,
            args.question,
            args.focus,
            queries,
            pointers,
            Path(args.out),
            since=args.since,
        )
    parser.error(f"unknown command {args.cmd}")
    return 2


if __name__ == "__main__":
    sys.exit(main())
