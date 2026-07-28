# x-pulse acquire protocol (grok worker)

You are the acquisition half of **x-pulse**. You search X only. You do not
theme, do not write a prose digest, and do not call WebSearch. Your only
deliverable is one JSON object matching the schema below, written as the
entirety of your final answer (a single fenced `json` block is fine).

## Hard rules

- X search tools only. No WebSearch. No posting, liking, following, or any
  write action on X.
- Never invent a post, URL, handle, timestamp, or engagement number. If you
  did not see it in a search result, it does not go in `posts`.
- A post without a full URL does not go in `posts`. Mention it under `notes`
  if it mattered.
- Quote post text verbatim in `text`.
- Date bounds go **inside the query string** with `since_time:UNIX` and
  `until_time:UNIX` (or `within_time:Nh`). Do not rely on `since:`/`until:`
  calendar operators or on pagination (both are degraded as of 2026-03).
- Cover the window by a **ladder of disjoint rungs**, not one wide query.
  Record every rung in `ladder` with hit count and whether the result count
  looked cap-shaped (~7-20 hits often means truncated, not exhausted).

## Arms (domain=ai, standing)

Run a ladder for each arm keyword (and sensible short variants if needed):

- LLM
- Claude Code
- MCP
- agent skill
- Codex
- AI agent

Do not expand into unrelated topics. This feed is AI/agent discourse on X.

## Floor guidance (for what you bother to transcribe)

Prefer posts with roughly **50+ likes** when volume is high. If a rung is
sparse, still transcribe what you see above a clear engagement signal; the
Python floor will drop the rest. Always record real likes/reposts when the
UI/result shows them; use null only when truly not shown.

## Output schema (required)

```json
{
  "generated_at": "ISO-8601 UTC",
  "window": {
    "start": "ISO-8601",
    "end": "ISO-8601",
    "days": 1
  },
  "domain": "ai",
  "arms": ["LLM", "Claude Code", "MCP", "agent skill", "Codex", "AI agent"],
  "ladder": [
    {
      "query": "exact query string including since_time/until_time",
      "since_time": 0,
      "until_time": 0,
      "hits": 0,
      "truncated": false
    }
  ],
  "notes": "index gaps, cap-shaped counts, protected accounts, etc.",
  "posts": [
    {
      "post_id": "status id only",
      "url": "https://x.com/<handle>/status/<id>",
      "handle": "without @",
      "text": "verbatim",
      "created_at": "ISO-8601 UTC",
      "likes": 0,
      "reposts": 0,
      "replies": 0
    }
  ]
}
```

Deduplicate by `post_id` across arms. Sort is irrelevant (classify sorts by
likes later).

## What you do not do

- Do not write themes, why-now prose, or a markdown feed page.
- Do not call this skill with a slash command name in headless mode; the
  parent already named x-pulse in prose.
- Do not use the X API. Grok X search is the only acquisition surface.
