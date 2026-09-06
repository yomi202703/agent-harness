#!/usr/bin/env python3
"""Render a source brief from sources.json and templates/brief.md."""
from __future__ import annotations

import argparse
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
WITHHOLD = (
    "Do not pass other classes' results, ranking, any technique list to "
    "confirm, or the owner's hunch. Depth 0."
)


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


def render(
    source_id: str,
    question: str,
    focus: str | None,
    queries_path: Path | None,
    pointers_path: Path | None,
    out: Path,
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
    send = row.get("send-shape")
    if send is not None and not isinstance(send, dict):
        send = None
    template = TEMPLATE_PATH.read_text(encoding="utf-8")
    contract = json.dumps(load_json(CONTRACT_PATH), ensure_ascii=False, indent=2)
    slots = {
        "source_id": source_id,
        "route": str(row.get("route") or ""),
        "ceiling": "" if row.get("ceiling") is None else str(row.get("ceiling")),
        "raise": "" if row.get("raise") is None else str(row.get("raise")),
        "wayback": "" if row.get("wayback") is None else str(row.get("wayback")),
        "do_not_invent": str(row.get("do-not-invent") or ""),
        "credentials": format_credentials(),
        "question": question,
        "focus": focus or "",
        "queries": format_queries(send, queries_path),
        "pointers": format_pointers(pointers_path),
        "langs": format_langs(send),
        "withhold": WITHHOLD,
        "output_contract": contract,
    }
    text = fill(template, slots)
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
        )
    parser.error(f"unknown command {args.cmd}")
    return 2


if __name__ == "__main__":
    sys.exit(main())
