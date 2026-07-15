#!/usr/bin/env python3
"""Local-only HTTP collector for user-authored ChatGPT prompts."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo


MAX_BODY = 64 * 1024
JST = ZoneInfo("Asia/Tokyo")
SECRET_PATTERNS = [
    re.compile(r"(?i)\b(api[_-]?key|token|secret|password)\s*[:=]\s*[^\s,;]+"),
    re.compile(r"\b(?:sk|ghp|github_pat)_[A-Za-z0-9_-]{10,}\b"),
]


def redact(value: str) -> str:
    for pattern in SECRET_PATTERNS:
        value = pattern.sub(lambda match: f"{match.group(1)}=[REDACTED]" if match.lastindex else "[REDACTED]", value)
    return value


def safe_text(value: Any, limit: int) -> str:
    if not isinstance(value, str):
        return ""
    return redact(value.replace("\x00", "").strip())[:limit]


def capture_id(payload: dict[str, Any]) -> str:
    stable = "\n".join(
        [
            safe_text(payload.get("conversation"), 500),
            safe_text(payload.get("message_id"), 500),
            safe_text(payload.get("text"), 32000),
        ]
    )
    return "chatgpt:" + hashlib.sha256(stable.encode("utf-8")).hexdigest()[:24]


def normalize(payload: dict[str, Any], device: str) -> dict[str, Any]:
    text = safe_text(payload.get("text"), 32000)
    if not text:
        raise ValueError("empty prompt")
    at = safe_text(payload.get("at"), 80) or datetime.now(JST).isoformat(timespec="milliseconds")
    try:
        parsed = datetime.fromisoformat(at.replace("Z", "+00:00"))
        at = parsed.astimezone(JST).isoformat(timespec="milliseconds")
    except ValueError:
        at = datetime.now(JST).isoformat(timespec="milliseconds")
    return {
        "schema": "self-model-prompt/v1",
        "id": capture_id(payload),
        "at": at,
        "device": safe_text(device, 100) or "unknown-device",
        "surface": "chatgpt",
        "session": safe_text(payload.get("conversation"), 500),
        "message_id": safe_text(payload.get("message_id"), 500),
        "title": safe_text(payload.get("title"), 500),
        "text": text,
        "text_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
    }


def append_capture(root: Path, event: dict[str, Any]) -> bool:
    day = event["at"][:10]
    path = root / "raw" / "chatgpt" / f"{day}.{event['device']}.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        with path.open(encoding="utf-8") as handle:
            if any(json.loads(line).get("id") == event["id"] for line in handle if line.strip()):
                return False
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(event, ensure_ascii=False, separators=(",", ":")) + "\n")
    os.chmod(path, 0o600)
    return True


def make_handler(root: Path, token: str, device: str):
    class Handler(BaseHTTPRequestHandler):
        server_version = "SelfModelCollector/1"

        def log_message(self, _format: str, *_args: Any) -> None:
            return

        def reply(self, status: int, body: dict[str, Any]) -> None:
            encoded = json.dumps(body, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(encoded)))
            self.end_headers()
            self.wfile.write(encoded)

        def do_GET(self) -> None:  # noqa: N802
            if self.path == "/health":
                self.reply(200, {"ok": True})
            else:
                self.reply(404, {"error": "not found"})

        def do_POST(self) -> None:  # noqa: N802
            if self.path != "/capture":
                self.reply(404, {"error": "not found"})
                return
            if self.headers.get("Authorization") != f"Bearer {token}":
                self.reply(401, {"error": "unauthorized"})
                return
            try:
                length = int(self.headers.get("Content-Length") or "0")
                if length <= 0 or length > MAX_BODY:
                    raise ValueError("invalid body size")
                payload = json.loads(self.rfile.read(length))
                if not isinstance(payload, dict):
                    raise ValueError("body must be an object")
                event = normalize(payload, device)
                written = append_capture(root, event)
                self.reply(200, {"ok": True, "written": written, "id": event["id"]})
            except (ValueError, json.JSONDecodeError) as exc:
                self.reply(400, {"error": str(exc)})

    return Handler


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default="~/.local/share/personal-ops-self-model")
    parser.add_argument("--token-file", default="~/.config/personal-ops-self-model/chatgpt-token")
    parser.add_argument("--device", default=os.environ.get("PERSONAL_OPS_DEVICE", "unknown-device"))
    parser.add_argument("--port", type=int, default=17836)
    args = parser.parse_args()
    token_path = Path(args.token_file).expanduser()
    token = token_path.read_text(encoding="utf-8").strip()
    if len(token) < 32:
        raise SystemExit("collector token is missing or too short")
    server = ThreadingHTTPServer(("127.0.0.1", args.port), make_handler(Path(args.root).expanduser(), token, args.device))
    server.serve_forever()


if __name__ == "__main__":
    main()
