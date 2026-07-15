from __future__ import annotations

import json
import logging
import os
import re
from pathlib import Path
from typing import Any, Literal

import httpx

logger = logging.getLogger(__name__)

Kind = Literal["search", "list", "summarize", "classify", "briefing"]

_SYSTEM_BY_KIND: dict[str, str] = {
    "search": (
        "You are a code search assistant. Given a query and file contents, "
        "find matching locations and return them as JSON. "
        'Output JSON: {"matches": [{"file": str, "line": int, "snippet": str, "why": str}]}.'
    ),
    "list": (
        "You are an enumeration assistant. Given inputs, exhaustively list items "
        "matching the request. "
        'Output JSON: {"items": [{"name": str, "context": str}]}.'
    ),
    "summarize": (
        "You are a summarization assistant. Produce a concise structured summary. "
        'Output JSON: {"summary": str, "key_points": [str], "open_questions": [str]}.'
    ),
    "classify": (
        "You are a classification assistant. Assign a label and confidence. "
        'Output JSON: {"label": str, "confidence": float, "rationale": str}.'
    ),
    "briefing": (
        "You synthesize a project briefing from supplied EVIDENCE. "
        "Every factual sentence in `narrative` and every claim in "
        "`next_step_direction.rationale` MUST cite at least one evidence ID "
        "in brackets like [D3] or [D3,C1]. Never invent file paths, commit "
        "hashes, symbols, or features that are not in EVIDENCE. "
        "Use the exact JSON schema provided in the TASK section."
    ),
}


# Providers that require system to be merged into user and do NOT accept
# response_format / system role. Gemma, Ollama (sometimes), legacy llama.
_MERGE_SYSTEM_PROVIDERS = {"gemma", "ollama"}


def _read_input(item: str | Path, *, max_bytes: int = 200_000) -> str:
    p = Path(item) if not isinstance(item, Path) else item
    if not p.exists():
        return f"<missing: {p}>"
    if p.is_dir():
        names = sorted([str(x.relative_to(p)) for x in p.iterdir()])[:200]
        return f"<dir {p}>\n" + "\n".join(names)
    try:
        data = p.read_bytes()
    except OSError as e:
        return f"<unreadable {p}: {e}>"
    if len(data) > max_bytes:
        data = data[:max_bytes] + b"\n<truncated>"
    return f"<file {p}>\n" + data.decode("utf-8", errors="replace")


def _build_user_prompt(task: str, inputs: list[str | Path]) -> str:
    parts = [f"TASK: {task}", ""]
    for i, item in enumerate(inputs[:20]):
        p = Path(str(item))
        if p.exists():
            parts.append(f"--- INPUT {i+1} ---")
            parts.append(_read_input(p))
        else:
            parts.append(f"--- INPUT {i+1} (literal) ---")
            parts.append(str(item))
    return "\n".join(parts)


_CODE_FENCE_RE = re.compile(r"^```(?:json)?\s*\n?|\n?```\s*$", re.IGNORECASE)


def _strip_code_fence(text: str) -> str:
    s = text.strip()
    if s.startswith("```"):
        s = _CODE_FENCE_RE.sub("", s)
    return s.strip()


def _try_parse_json(text: str) -> Any | None:
    s = _strip_code_fence(text)
    if not s:
        return None
    try:
        return json.loads(s)
    except json.JSONDecodeError:
        pass
    # Fallback: find outermost {...}
    start = s.find("{")
    end = s.rfind("}")
    if start != -1 and end != -1 and end > start:
        try:
            return json.loads(s[start: end + 1])
        except json.JSONDecodeError:
            return None
    return None


def _merge_system_into_user(system: str, user: str) -> str:
    parts = [system.strip(), "---", user.strip(), ""]
    parts.append("Return ONLY a valid JSON value. No prose, no code fences, no preamble.")
    parts.append("Begin your response with { or [ and nothing else.")
    return "\n\n".join(parts)


async def gemma_subagent(
    task: str,
    *,
    kind: Kind,
    inputs: list[str | Path] | None = None,
    temperature: float = 0.0,
    max_tokens: int = 2048,
) -> dict[str, Any]:
    """Call the worker LLM. Provider-aware: merges system into user for gemma/ollama,
    uses OpenAI Chat Completions response_format for others.

    Returns: {"status": "ok"|"error", "data": <parsed JSON>, "raw": str, "error": str|None}
    """
    base_url = os.environ.get("WORKER_LLM_BASE_URL", "").strip().strip('"').strip("'")
    api_key = os.environ.get("WORKER_LLM_API_KEY", "").strip().strip('"').strip("'")
    model = os.environ.get("WORKER_LLM_MODEL", "").strip().strip('"').strip("'")
    provider = os.environ.get("WORKER_LLM_PROVIDER", "openai").strip().strip('"').strip("'").lower()
    if not (base_url and api_key and model):
        return {
            "status": "error",
            "data": None,
            "raw": "",
            "error": "WORKER_LLM_BASE_URL / WORKER_LLM_API_KEY / WORKER_LLM_MODEL not set",
        }

    system = _SYSTEM_BY_KIND.get(kind, _SYSTEM_BY_KIND["summarize"])
    user = _build_user_prompt(task, inputs or [])

    if provider in _MERGE_SYSTEM_PROVIDERS:
        messages = [{"role": "user", "content": _merge_system_into_user(system, user)}]
        use_response_format = False
    else:
        messages = [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ]
        use_response_format = True

    url = base_url.rstrip("/") + "/chat/completions"
    payload: dict[str, Any] = {
        "model": model,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    if use_response_format:
        payload["response_format"] = {"type": "json_object"}
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}

    # Default 180s — JSON-structured extraction of large docs can easily exceed
    # gemma's quick-summary latency by 5-10x because every token is generated.
    timeout_s = float(os.environ.get("IMPROVER_LLM_TIMEOUT", "180"))
    try:
        async with httpx.AsyncClient(timeout=timeout_s) as client:
            resp = await client.post(url, json=payload, headers=headers)
            resp.raise_for_status()
            body = resp.json()
    except httpx.TimeoutException as e:
        msg = f"gemma timeout after {timeout_s}s ({type(e).__name__})"
        logger.warning("gemma_subagent: %s", msg)
        return {"status": "error", "data": None, "raw": "", "error": msg}
    except httpx.HTTPStatusError as e:
        body_text = e.response.text[:500] if e.response is not None else ""
        code = e.response.status_code if e.response else "?"
        logger.warning("gemma_subagent HTTP %s: %s", code, body_text)
        return {"status": "error", "data": None, "raw": body_text, "error": f"HTTP {code}: {body_text[:200]}"}
    except Exception as e:
        msg = f"{type(e).__name__}: {e}" if str(e) else type(e).__name__
        logger.warning("gemma_subagent error: %s", msg)
        return {"status": "error", "data": None, "raw": "", "error": msg}

    try:
        text = body["choices"][0]["message"]["content"] or ""
    except (KeyError, IndexError) as e:
        return {"status": "error", "data": None, "raw": json.dumps(body)[:1000], "error": f"unexpected response shape: {e}"}

    data = _try_parse_json(text)
    if data is None:
        return {"status": "error", "data": None, "raw": text, "error": "non-JSON response"}

    return {"status": "ok", "data": data, "raw": text, "error": None}
