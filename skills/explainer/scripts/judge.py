"""Judgments by the light model, through the configured backend, cached beside the ledger.

A claim's judgment is keyed by a hash of the claim, the text at each locator (for a hypothesis, its `from` claims)
and the other claims it is compared with; a sentence's judgment by a hash of the sentence and the claims it rests
on. Only what changed is judged again; changing the backend or the model does not change a key. Neither a judgment
nor an excerpt is ever shown on a page.

explainer.json `judge.backend` chooses one of four backends, `api` when omitted:

- `api`: any endpoint speaking the Messages format (POST <base_url>/v1/messages with a forced tool), so a project
  brings its own provider and key: `model` (default claude-sonnet-5-5), `base_url`, the environment variable holding
  the key (`api_key_env`, default JUDGE_API_KEY), how the key is sent (`auth`: `x-api-key`, the default, or `bearer`
  as an Authorization header) and `max_tokens`.
- `opencode`, `codex`, `claude`: one headless prompt-only call per judgment through that agent's shared client
  (opencode-ops, codex-ops, claude-ops). The prompt is the system text followed by the judged input, the schema the
  verdict tool's `input_schema`. `model` is passed to `opencode` and `claude` when set, and left to the client
  when not; `codex` runs on the codex-ops model pin and reads no `model`. These backends read none of the `api`
  keys; a CLI's login is its client's concern.
"""
from __future__ import annotations

import html
import json
import os
import re
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from project import Project, ProjectError, digest, dump, write_atomic

CLAIM_TOOL = {
    "name": "verdict",
    "description": "Record whether the evidence supports the claim.",
    "input_schema": {
        "type": "object",
        "properties": {
            "verdict": {"enum": ["supports", "does_not_support", "contradicts"]},
            "contradicts": {"type": "string",
                            "description": "required when verdict is contradicts: the id of the claim this one contradicts"},
            "reason": {"type": "string", "description": "one short sentence"},
        },
        "required": ["verdict", "reason"],
    },
}
SENTENCE_TOOL = {
    "name": "verdict",
    "description": "Record whether the sentence states a fact its claims do not state.",
    "input_schema": {
        "type": "object",
        "properties": {
            "states_other_fact": {"type": "boolean"},
            "reason": {"type": "string", "description": "one short sentence"},
        },
        "required": ["states_other_fact", "reason"],
    },
}
FACT_PROMPT = """You check one claim of an explainer's claim ledger against its evidence.
Answer "supports" only when the evidence text states what the claim says. Answer "does_not_support" when it does not,
or when the text is missing or about something else. Answer "contradicts" with the id of a compared claim when the
claim and that compared claim cannot both be true. Compared claims are context, never evidence. When the claim has a
`short`, the form a figure shows, answer "supports" only when the short form also states nothing the claim does not."""
HYPOTHESIS_PROMPT = """You check one hypothesis of an explainer's claim ledger. It names the fact claims it was
inferred from. Answer "supports" when the hypothesis is a reasonable inference from those claims, "does_not_support"
when it is not, and "contradicts" with a claim id when it contradicts one of them. When the hypothesis has a `short`,
the form a figure shows, answer "supports" only when the short form also states nothing the hypothesis does not."""
SENTENCE_PROMPT = """You check one sentence of an explainer page against the claims it rests on. The sentence may
phrase, join or order the claims freely. Answer states_other_fact=true only when the sentence states a fact that
none of the claims states (a number, a date, a name, an event, a property or a cause they do not give)."""


# ---------- inputs and keys
def claim_input(project: Project, c: dict, claims: list[dict]) -> dict:
    by_id = {x["id"]: x for x in claims}
    if c["kind"] == "hypothesis":
        return {"hypothesis": own(c), "from": [brief(by_id[f]) for f in c["from"] if f in by_id]}
    about = set(c["about"])
    located = []
    for loc in c["evidence"]:
        text, why = project.located(loc)
        s = project.sources().get(loc["source"], {})
        if why is None and s.get("kind") == "url":
            text, why = page_text(project, s["url"], loc["heading"])
        located.append({"source": s.get("title") or s.get("label", loc["source"]),
                        "place": {k: v for k, v in loc.items() if k not in ("source", "excerpt")},
                        "text": text if why is None else f"(not readable: {why})"})
    compared = [brief(x) for x in claims if x["id"] != c["id"] and about & set(x["about"])]
    return {"claim": own(c), "evidence": located, "compared": compared}


def own(c: dict) -> dict:
    """The judged claim itself, with the short form a fact box shows when it has one."""
    return {**brief(c), **({"short": c["short"]} if "short" in c else {})}


def brief(c: dict) -> dict:
    return {"id": c["id"], "kind": c["kind"], "about": c["about"], "says": c["says"]}


class NoHeading(ProjectError):
    """The page was fetched and has no such heading: the locator names a place the source does not have."""


def page_text(project: Project, url: str, heading: str) -> tuple[str | None, str | None]:
    """A web page's text at a heading, fetched once per project read, so its key follows the page's current text."""
    return fetched(project, url, heading)[:2]


def page_lacks(project: Project, url: str, heading: str) -> str | None:
    """Why the locator's place does not exist, when the page was fetched and lacks the heading; None otherwise."""
    _, why, missing = fetched(project, url, heading)
    return why if missing else None


def fetched(project: Project, url: str, heading: str) -> tuple[str | None, str | None, bool]:
    memo = project.__dict__.setdefault("_pages", {})
    if (url, heading) not in memo:
        try:
            memo[url, heading] = fetch_url(url, heading), None, False
        except ProjectError as exc:
            memo[url, heading] = None, str(exc), isinstance(exc, NoHeading)
    return memo[url, heading]


def fetch_url(url: str, heading: str) -> str:
    """The text of a web page from a heading to the next heading of the same or a higher level; nothing is kept."""
    req = urllib.request.Request(url, headers={"User-Agent": "explainer-judge"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            page = r.read().decode(r.headers.get_content_charset() or "utf-8", errors="replace")
    except (OSError, ValueError) as exc:
        raise ProjectError(f"{url}: cannot fetch: {exc}") from exc
    page = re.sub(r"(?is)<(script|style)\b.*?</\1>", "", page)
    page = re.sub(r"(?i)<h([1-6])\b[^>]*>", lambda m: f"\n{'#' * int(m.group(1))} ", page)
    page = re.sub(r"(?i)</h[1-6]\s*>", "\n", page)
    text = html.unescape(re.sub(r"<[^>]+>", " ", page))
    lines = [re.sub(r"[ \t]+", " ", x).strip() for x in text.splitlines()]
    lines = [x for x in lines if x]
    from project import heading_text
    found, why = heading_text(lines, heading, url)
    if found is None:
        raise NoHeading(why)
    return found


# ---------- the backends
def call(project: Project, system: str, content: str, tool: dict) -> dict:
    """One verdict from the configured backend: the tool's input, a field answered null read as absent."""
    cfg = project.judge_config()
    if cfg["backend"] == "api":
        return call_api(cfg, system, content, tool)
    return call_cli(cfg, system, content, tool)


def call_cli(cfg: dict, system: str, content: str, tool: dict) -> dict:
    """A prompt-only call through the backend's shared client; its refusal or failure is a ProjectError naming its
    ERROR and its NEXT on one line."""
    backend = cfg["backend"]
    if backend == "codex":
        import codex_client as client
        error, kwargs = client.CodexOpsError, {}
    elif backend == "opencode":
        import opencode_client as client
        error, kwargs = client.OpencodeOpsError, {"model": cfg.get("model")}
    else:
        import claude_client as client
        error, kwargs = client.ClaudeOpsError, {"model": cfg.get("model")}
    try:
        answer = client.prompt_only(f"{system}\n\n{content}", tool["input_schema"], **kwargs)
    except error as exc:
        raise ProjectError(" ".join(exc.report().split("\n"))) from exc
    return {k: v for k, v in answer.items() if v is not None}


def call_api(cfg: dict, system: str, content: str, tool: dict) -> dict:
    key = os.environ.get(cfg["api_key_env"])
    if not key:
        raise ProjectError(f"judgment needs the judge API key in ${cfg['api_key_env']}")
    auth = {"x-api-key": key} if cfg["auth"] == "x-api-key" else {"authorization": f"Bearer {key}"}
    base = cfg["base_url"].rstrip("/")
    body = {"model": cfg["model"], "max_tokens": cfg["max_tokens"], "system": system, "tools": [tool],
            "tool_choice": {"type": "tool", "name": tool["name"]}, "messages": [{"role": "user", "content": content}]}
    req = urllib.request.Request(f"{base}/v1/messages", data=json.dumps(body).encode(), method="POST",
                                 headers={**auth, "anthropic-version": "2023-06-01",
                                          "content-type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            reply = json.loads(r.read())
    except OSError as exc:
        raise ProjectError(f"judge API call failed: {exc}") from exc
    use = next((b for b in reply.get("content", ()) if b.get("type") == "tool_use"), None)
    if use is None:
        raise ProjectError(f"judge API reply has no verdict: {str(reply)[:300]}")
    return use["input"]


# ---------- caches
def read_cache(path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def claim_state(project: Project, claims: list[dict]) -> dict[str, tuple[str, dict]]:
    """For every claim: its current key and its input, a web page's current text included."""
    out = {}
    for c in claims:
        inp = claim_input(project, c, claims)
        out[c["id"]] = (digest(inp), inp)
    return out


def claim_errors(project: Project, claims: list[dict]) -> list[str]:
    cache = read_cache(project.judged)
    errs = []
    for cid, (key, _) in claim_state(project, claims).items():
        j = cache.get(cid)
        if j is None:
            errs.append(f"claim {cid}: not judged; run explainer.py judge")
        elif j["key"] != key:
            errs.append(f"claim {cid}: judgment is stale (the claim, its evidence or the compared claims changed); run explainer.py judge")
        elif j["verdict"] == "contradicts":
            errs.append(f"claims {cid} and {j.get('contradicts', '?')} contradict each other: {j['reason']} "
                        f"(change or remove one; no rule chooses which stays)")
        elif j["verdict"] != "supports":
            errs.append(f"claim {cid}: {'its from claims do not support it' if j['kind'] == 'hypothesis' else 'its evidence does not support it'}: {j['reason']}")
    return errs


def judge_claims(project: Project, claims: list[dict], *, log=print) -> tuple[int, list[str]]:
    """Judge every claim whose key changed; return how many were judged and each claim that could not be.

    Every verdict received is cached even when another claim fails, so a failure costs only its own call."""
    with project.lock():
        cache = read_cache(project.judged)
    state = claim_state(project, claims)
    todo = [(c, *state[c["id"]]) for c in claims if cache.get(c["id"], {}).get("key") != state[c["id"]][0]]

    def one(item):
        c, key, inp = item
        try:
            for loc in c.get("evidence", ()):
                if project.sources()[loc["source"]]["kind"] == "url":
                    _, why = page_text(project, project.sources()[loc["source"]]["url"], loc["heading"])
                    if why:
                        raise ProjectError(why)
            system = FACT_PROMPT if c["kind"] == "fact" else HYPOTHESIS_PROMPT
            v = call(project, system, json.dumps(inp, ensure_ascii=False, indent=1), CLAIM_TOOL)
        except ProjectError as exc:
            return c["id"], None, f"claim {c['id']}: not judged: {exc}"
        other = {x["id"] for x in inp.get("compared", inp.get("from", ()))}
        if v["verdict"] == "contradicts" and v.get("contradicts") not in other:
            return c["id"], None, (f"claim {c['id']}: the model reported a contradiction without naming one of the "
                                   f"claims it was given ({v.get('contradicts')!r}); not recorded, run judge again")
        return c["id"], {"key": key, "kind": c["kind"], "verdict": v["verdict"], "contradicts": v.get("contradicts", ""),
                         "reason": v.get("reason", "")}, None

    with ThreadPoolExecutor(max_workers=4) as ex:
        results = list(ex.map(one, todo))
    with project.lock():
        cache = read_cache(project.judged)
        live = {c["id"] for c in claims}
        cache = {k: v for k, v in cache.items() if k in live}
        for cid, j, _ in results:
            if j is None:
                continue
            cache[cid] = j
            log(f"judged {cid}: {j['verdict']}{' ' + j['contradicts'] if j['contradicts'] else ''}")
        write_atomic(project.judged, dump(cache))
    return sum(1 for _, j, _ in results if j), [why for _, _, why in results if why]


def sentence_key(sentence: str, claims: list[dict]) -> str:
    return digest({"sentence": sentence, "claims": [brief(c) for c in claims]})


def judge_sentences(project: Project, units: list[tuple[str, str, list[dict]]], *, log=print) -> dict[str, dict]:
    """Judge (where, sentence, claims) units not yet cached; return {key: verdict} for every unit."""
    with project.lock():
        cache = read_cache(project.sentences_judged)
    keyed = [(sentence_key(s, cs), w, s, cs) for w, s, cs in units]
    todo = {k: (w, s, cs) for k, w, s, cs in keyed if "judge" not in cache.get(k, {})}

    def one(item):
        k, (w, s, cs) = item
        content = json.dumps({"sentence": s, "claims": [brief(c) for c in cs]}, ensure_ascii=False, indent=1)
        try:
            v = call(project, SENTENCE_PROMPT, content, SENTENCE_TOOL)
        except ProjectError as exc:
            return k, w, None, f"{w}: not judged: {exc}"
        return k, w, {"ok": not v["states_other_fact"], "reason": v.get("reason", "")}, None

    with ThreadPoolExecutor(max_workers=4) as ex:
        results = list(ex.map(one, todo.items()))
    done = [(k, w, v) for k, w, v, _ in results if v is not None]
    for k, w, v in done:
        cache.setdefault(k, {})["judge"] = v
        log(f"judged {w}: {'ok' if v['ok'] else 'states a fact its claims do not: ' + v['reason']}")
    project.keep_sentences({k: {"judge": v} for k, _, v in done})
    failed = [why for *_, why in results if why]
    if failed:
        raise ProjectError("; ".join(failed))
    return {k: cache.get(k, {}).get("judge") for k, *_ in keyed}
