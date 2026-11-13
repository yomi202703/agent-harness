#!/usr/bin/env python3
"""Start one live investigate agent in its own herdr tab, and run its bare check.

`start` runs in the main session after the owner's `/investigate NAME`: it
creates the branch `investigate/NAME` from the configured remote's main,
fetched now, in the worktree `investigate-NAME` beside the main checkout,
prepares `docs/specs/NAME.md` there, writes `_dev/explore/NAME/status.json`
and `brief.md` in the main checkout, and starts the investigate agent the
harness/workers way (`spawn.py` with that worktree as its working directory, then
the first `deliver.py`) (docs/specs/branch-lanes.md item 1). The owner then
talks to that agent in its tab; the agent edits the Spec in its worktree. The
owner's `/barecheck NAME`, typed in the main session or in the agent's tab,
runs `idle` (skills/barecheck); `idle` refuses unless the transcript it is
given holds a human `/barecheck NAME` no earlier `idle` used, so no check
starts on a message the owner did not mean as one. The owner's
`/investigate NAME yolo` starts a yolo investigation instead, whose
understanding holds a `## Goal` section and whose agent runs `idle` itself,
with no transcript, until a bare check finds nothing (docs/specs/yolomode.md).
`idle` starts `bare` in the background,
which checks the current Spec against the investigation branch's tree in fresh
clones, records the latest result in
`status.json` for `/adopt` (docs/specs/investigate-session.md), appends the
delivered findings to `bare-history.json`, publishes the report and delivers
the findings to the agent's tab. From the second completed run on, each
attempt resumes its own Claude session once to reconsider its findings
against that history (docs/specs/review-recheck.md).

`adopt` runs in the main session after the owner's `/adopt NAME`: it merges
the configured remote's main, fetched now, into `investigate/NAME`, admits the
investigation's Spec there with `todo_v3.py admit`, so the admission is
committed on that branch, closes the agent's tab and starts the controller
pass that opens the row's lane from that branch (docs/specs/branch-lanes.md
items 3 and 4); no records PR lands. Every investigation starts from an idea
row (`--idea-row ID`), and adopt admits the Spec into that row.

`tell --name NAME --text TEXT` delivers TEXT, prefixed `[main session] `, to
the investigation's agent, and `report --name NAME` prints the newest bare-check
summary published for it, or says none is published yet; both use the ledger
in `_dev/explore/NAME/status.json`. Only `adopt` closes the agent's tab
(docs/specs/skill-to-harness.md).
"""

from __future__ import annotations

import argparse
import hashlib
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parent))
import records  # noqa: E402


ROOT = Path(__file__).resolve().parents[1]
HERDR_OPS = ROOT / "harness/workers/scripts"
PROHIBITIONS = """Write and refine the Spec only by editing the prepared file {spec}, following
the Spec-writing rules at {rules}.
Put in the Spec only what the owner's words, a source you read or existing behaviour leads to.
Write no test case in the Spec: no Acceptance section, test runner, test file or
test name. A lane is judged by the repository's common check."""
ROLE = """You are the investigate agent of investigation {name}. You talk with the
owner, who talks to you in this tab, and write and keep refining {spec} in
this conversation. The Spec states only the finished behaviour, never the
conversation that led to it. You ask the owner every question only the owner can answer. {checks} A message that begins with `[bare check] ` lists findings on the
Spec: fix those the owner's words, a source you read or existing behaviour
settles, and ask the owner the rest. One that begins with `[main session] ` is the main
session's. Every other message is the owner's. Talk to the owner only about
the topic, never about these commands or messages."""
OWNER_CHECKS = """You do not aim to
finish; the owner decides when the investigation ends.
A bare check of the Spec starts only when the owner types `/barecheck {name}`,
in this tab or the main session; run it then, and never otherwise."""
# The yolo agent's own bare checks, in place of the owner's
# (docs/specs/yolomode.md items 2 to 4).
YOLO_CHECKS = """This is a yolo
investigation: write {spec} from the main session's understanding, the
repository and the records the failure left, and state the understanding's
`## Goal` as the Spec's completion condition. Run
`python3 {script} idle --name {name}` yourself, from this worktree, when you
judge the Spec ready and again after you have fixed findings; it needs no
`/barecheck {name}` from the owner. Stop when a bare check of the current Spec
finds nothing; the owner then types `/adopt {name}`."""
REPORT = """# investigation {name}

- Spec: {spec}
- Bare check: {state}, {count} findings, at {at}.
"""

BARE_ATTEMPTS = 3
CLAUDE_MODEL = "opus"
CLAUDE_TIMEOUT = 1800
# Settings are off in claude_result, so the bare check names its effort (owner, 2026-11-13).
CLAUDE_EFFORT = "xhigh"
BARE_BRIEF = """Read the Spec at {spec} and the repository. Look for exactly these four kinds:
- contradiction: statements of the Spec that disagree with each other;
- unworkable: places where the Spec, done as written, would not work, including
  statements false of the repository or of an outside tool;
- design-gap: a case the ordinary path always reaches that the Spec leaves open;
  a rare case, input or failure left open is not a gap;
- over-built: the Spec settles exceptional cases, special handling or
  implementation detail that the owner's words do not ask for, or splits by
  case where one general rule would do.
Check every fact about an outside tool (CLI, flags, output, service or library)
in its latest official documentation using WebSearch and WebFetch. Cite that
official page's http or https URL and the text relied on in the finding's sources.
Read only the Spec and repository; modify no file and run no commands.
Return only JSON: {"findings": []}, with one entry per finding:
{"kind": "contradiction|unworkable|design-gap|over-built", "finding": "text",
 "spec": {"path": "Spec path", "line": 1, "text": "literal passage"},
 "sources": [{"path": "repository-relative path", "line": 1, "text": "literal text"},
             {"url": "https://official.example/page", "quote": "text relied on"}]}.
Use one-based file line numbers. Return an empty findings list when none are found.
"""
BARE_RECONSIDER = """Each finding below was delivered to the investigate agent, who fixed it
or had the owner decide it, so the current Spec you have read is the result of
handling them. These are the findings of every earlier bare check of this
investigation, verbatim and grouped by run; each finding's Spec citations point
into the Spec as it was at that run.
{history}
With that understanding, decide for each finding of your first answer whether
to withdraw it, keep it or adjust it. Answer with the resulting findings list
in the same JSON form as your first answer: {"findings": []}.
"""
KINDS = ["contradiction", "unworkable", "design-gap", "over-built"]
WEB_URL = r"^https?://[^/\s]+"
FILE_SCHEMA = {"type": "object", "properties": {
    "path": {"type": "string"}, "line": {"type": "integer", "minimum": 1}, "text": {"type": "string"}},
    "required": ["path", "line", "text"], "additionalProperties": False}
WEB_SCHEMA = {"type": "object", "properties": {
    "url": {"type": "string", "pattern": WEB_URL},
    "quote": {"type": "string"}}, "required": ["url", "quote"], "additionalProperties": False}
BARE_SCHEMA = {"type": "object", "properties": {
    "findings": {"type": "array", "items": {"type": "object", "properties": {
        "kind": {"type": "string", "enum": KINDS},
        "finding": {"type": "string"}, "spec": FILE_SCHEMA,
        "sources": {"type": "array", "items": {"anyOf": [FILE_SCHEMA, WEB_SCHEMA]}}},
        "required": ["kind", "finding", "spec", "sources"], "additionalProperties": False}}},
    "required": ["findings"], "additionalProperties": False}


# One line per bare check's clone path; harness/farm/row_material.py reads it.
BARE_CLONES = "bare-clones.txt"


class Refused(ValueError):
    pass


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def component(name):
    if not isinstance(name, str) or not name or name in {".", ".."} or any(c in name for c in "/\\\0"):
        raise Refused("NAME must be one path component")
    return name


def run_path(root, name):
    path = root / "_dev/explore" / component(name)
    if not path.resolve().is_relative_to(root.resolve()):
        raise Refused("investigation path leaves the repository")
    return path


def bare_findings(answer):
    def citation(source, web=False):
        if isinstance(source, dict) and set(source) == {"path", "line", "text"}:
            return (isinstance(source["path"], str) and isinstance(source["text"], str)
                    and type(source["line"]) is int and source["line"] > 0)
        return (web and isinstance(source, dict) and set(source) == {"url", "quote"}
                and isinstance(source["quote"], str) and isinstance(source["url"], str)
                and re.match(WEB_URL, source["url"]) is not None)
    if not isinstance(answer, dict) or set(answer) != {"findings"} or not isinstance(answer["findings"], list):
        raise Refused("bare answer must contain only a findings list")
    for finding in answer["findings"]:
        if (not isinstance(finding, dict) or set(finding) != {"kind", "finding", "spec", "sources"}
                or finding["kind"] not in KINDS or not isinstance(finding["finding"], str)
                or not citation(finding["spec"]) or not isinstance(finding["sources"], list)
                or not all(citation(source, web=True) for source in finding["sources"])):
            raise Refused("invalid bare finding: kind, finding, a Spec file citation and"
                          " file or http/https web sources are required")
    return answer["findings"]


def newest_first(transcript, chunk=1 << 20):
    """The transcript's lines from the last one back. JSON Lines records end at
    "\n" only; a record may hold U+2028 (f-ah-20261025-181815)."""
    with open(transcript, "rb") as stream:
        position, rest = stream.seek(0, 2), b""
        while position > 0:
            step = min(chunk, position)
            position -= step
            stream.seek(position)
            lines = (stream.read(step) + rest).split(b"\n")
            rest = lines[0]
            for line in reversed(lines[1:]):
                yield line.decode("utf-8")
        yield rest.decode("utf-8")


def check_owner_words(transcript, words, command="investigate", until=None):
    """The human /COMMAND arguments in the transcript, in order; refuses
    any value of words that is not one of them. The read runs from the end
    and stops once every value of words is found, or else once until(found)
    holds, by default at the latest command, so only the newest part of a long
    transcript is read."""
    found, bare_command, plain_mention = [], False, False
    tag, slash = f"<command-name>/{command}</command-name>", f"/{command}"
    if until is None:
        until = (lambda found: all(word in found for word in words)) if words else bool
    for line in newest_first(transcript):
        if found and until(found):
            break
        if not line.strip():
            continue
        entry = json.loads(line)
        if not isinstance(entry, dict):
            continue
        origin, message = entry.get("origin"), entry.get("message")
        if (entry.get("type") != "user" or entry.get("isCompactSummary")
                or not isinstance(origin, dict) or origin.get("kind") != "human"
                or not isinstance(message, dict) or not isinstance(message.get("content"), str)):
            continue
        # Match one command's arguments, not a later command's tags.
        matches = re.finditer(re.escape(tag) +
                              r"(?:(?!<command-name>).)*?<command-args>(.*?)</command-args>",
                              message["content"], re.S)
        found[:0] = [match[1] for match in matches]
        # Only to explain a refusal; neither case admits anything.
        content = message["content"]
        if tag in content:
            bare_command = bare_command or "<command-args>" not in content
        elif slash in content:
            plain_mention = True
    if any(word not in found for word in words) or not found:
        if found:
            seen = "arguments recorded: " + "; ".join(repr(word) for word in sorted(set(found)))
        elif bare_command:
            seen = f"the human {slash} command here has no arguments"
        elif plain_mention:
            seen = (f"a human message mentions {slash} but was not recorded as a command;"
                    f" {slash} must start the message, with no leading space")
        else:
            seen = f"no human {slash} command in this transcript"
        raise Refused(f"each owner-words value must be a human {slash} command's verbatim arguments"
                      f" ({seen}); the owner types: {slash} WORDS")
    return found


def latest_command(transcript, command, name):
    """The uuid of the newest human `/COMMAND NAME` in the transcript; Refused
    when there is none. Only the owner's typing makes such an entry."""
    tag = f"<command-name>/{command}</command-name>"
    for line in newest_first(transcript):
        if not line.strip():
            continue
        entry = json.loads(line)
        if not isinstance(entry, dict):
            continue
        origin, message = entry.get("origin"), entry.get("message")
        if (entry.get("type") != "user" or entry.get("isCompactSummary")
                or not isinstance(origin, dict) or origin.get("kind") != "human"
                or not isinstance(message, dict) or not isinstance(message.get("content"), str)):
            continue
        content = message["content"]
        args = re.search(re.escape(tag) + r"(?:(?!<command-name>).)*?<command-args>(.*?)</command-args>",
                         content, re.S)
        if args and args[1].split()[:1] == [name] and entry.get("uuid"):
            return entry["uuid"]
    raise Refused(f"no human /{command} {name} in {transcript}; only the owner starts a bare check")


def write_json(path, value):
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def visible_files(root, tree=None):
    """Specs not yet committed in `tree` (the investigation's worktree), and
    each earlier investigation's owner words from the main checkout `root`,
    which the snapshot must show although HEAD lacks them."""
    files = {}
    tree = tree or root
    listed = subprocess.check_output(["git", "ls-files", "-z", "--others", "--modified",
                                      "--exclude-standard", "--", "docs/specs"], cwd=tree)
    for name in sorted({p.decode("utf-8") for p in listed.split(b"\0") if p}):
        file = tree / name
        if file.is_file() and not file.is_symlink():
            files[name] = file.read_bytes()
    explore = root / "_dev/explore"
    for directory in sorted(explore.iterdir()) if explore.is_dir() else ():
        if directory.is_symlink():
            continue
        owner_words = directory / "owner-words.md"
        if owner_words.is_file():
            files[f"_dev/owner-words/{directory.name}.md"] = owner_words.read_bytes()
    return files


def snapshot_commit(root, name, files, directory=None):
    """A commit of HEAD plus the visible files; every bare check has its own."""
    head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
    with tempfile.TemporaryDirectory(prefix="investigate-index-", dir=directory) as temporary:
        env = {**os.environ, "GIT_INDEX_FILE": str(Path(temporary) / "index")}
        subprocess.run(["git", "read-tree", head], cwd=root, env=env, check=True, capture_output=True)
        for path, data in files.items():
            blob = subprocess.run(["git", "hash-object", "-w", "--stdin"], cwd=root, input=data,
                                  check=True, capture_output=True).stdout.decode().strip()
            subprocess.run(["git", "update-index", "--add", "--cacheinfo", f"100644,{blob},{path}"],
                           cwd=root, env=env, check=True, capture_output=True)
        tree = subprocess.check_output(["git", "write-tree"], cwd=root, env=env, text=True).strip()
    commit = subprocess.check_output(["git", "commit-tree", tree, "-p", head, "-m",
                                      f"Investigation snapshot for {name}"], cwd=root, text=True).strip()
    return commit


def spec_path(root, name):
    path = root / "docs/specs" / f"{component(name)}.md"
    if not path.parent.resolve().is_relative_to(root.resolve()):
        raise Refused("the Spec path leaves the repository")
    return path


def current_spec(root, name):
    """The current Spec, or an empty prepared file when the working tree has none."""
    path = spec_path(root, name)
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise Refused("the investigation Spec must be a regular file")
    return path.read_bytes() if path.exists() else b""


def claude_result(text, clone, schema, tools, allowed, session=("--no-session-persistence",)):
    """One `claude -p` answer; `session` is `--no-session-persistence`, or
    `--session-id ID` to start a session and `--resume ID` to continue it."""
    result = subprocess.run([
        "claude", "-p", "--safe-mode", "--output-format", "json", "--json-schema", json.dumps(schema),
        "--model", CLAUDE_MODEL, "--effort", CLAUDE_EFFORT, "--tools", tools, "--allowedTools", *allowed,
        "--permission-mode", "dontAsk", "--setting-sources", "", "--strict-mcp-config",
        "--disable-slash-commands", *session],
        input=text, cwd=clone, capture_output=True, text=True, timeout=CLAUDE_TIMEOUT)
    if result.returncode:
        raise Refused(f"Claude exited {result.returncode}: {result.stderr[-500:]}")
    envelope = json.loads(result.stdout)
    if not isinstance(envelope, dict) or envelope.get("is_error"):
        raise Refused("Claude returned an error result")
    answer = envelope.get("structured_output")
    return answer if isinstance(answer, dict) else json.loads(envelope["result"])


def snapshot(root, commit, clone):
    # No ref names the snapshot commit, so fetch it by its id.
    subprocess.run(["git", "init", "--quiet", str(clone)], capture_output=True, check=True, timeout=120)
    subprocess.run(["git", "fetch", "--quiet", "--no-tags",
                    "--upload-pack", "git -c uploadpack.allowAnySHA1InWant=true upload-pack",
                    str(root), commit], cwd=clone, capture_output=True, check=True, timeout=120)
    subprocess.run(["git", "checkout", "--quiet", "--detach", commit],
                   cwd=clone, capture_output=True, check=True, timeout=120)
    return clone


def now():
    return datetime.now(timezone.utc).isoformat()


def herdr_name(name):
    """NAME, when harness/workers spawn.py accepts it as the agent's name."""
    sys.path.insert(0, str(HERDR_OPS))
    try:
        from spawn import NAME_RE
    finally:
        sys.path.remove(str(HERDR_OPS))
    if not NAME_RE.match(name):
        raise Refused(f"NAME {name!r} must match harness/workers spawn.py's {NAME_RE.pattern}")
    return name


def agent_argv():
    """The investigate agent's Claude argv: every tool and permission open
    (owner, 2026-11-10); spec_guard and leak-check still refuse what they
    refuse."""
    return ["--model", CLAUDE_MODEL, "--permission-mode", "bypassPermissions"]


def failures_text(failures):
    """Each failure record the work started from: its id, premise and broke."""
    return "".join(f"\n- {f['id']}\n  premise: {f['premise']}\n  broke: {f['broke']}\n" for f in failures)


def row_failures(root, row):
    """The failure records an idea row's `failures` names, in its order, as
    the repository's main holds them (docs/specs/failure-merge.md)."""
    named = row.get("failures") or []
    if not named:
        return []
    import todo_v3
    try:
        on_main = {f["id"]: f for f in todo_v3.main_failures(root)}
    except todo_v3.V3Error as exc:
        raise Refused(str(exc)) from exc
    absent = [f for f in named if f not in on_main]
    if absent:
        raise Refused(f"{', '.join(absent)}: not a failure record on main")
    return [{k: on_main[f][k] for k in ("id", "premise", "broke")} for f in named]


def goal(understanding):
    """The text of the understanding's `## Goal` section, stripped."""
    section = re.search(r"(?ms)^## Goal[ \t]*\n(.*?)(?=^#{1,2} |\Z)", understanding)
    return section[1].strip() if section else ""


def brief_text(name, spec, understanding, failures=(), yolo=False):
    prohibitions = (PROHIBITIONS.replace("{spec}", spec)
                    .replace("{rules}", str(ROOT / "docs/specs/spec-writing.md")))
    checks = YOLO_CHECKS.replace("{script}", str(Path(__file__).resolve())) if yolo else OWNER_CHECKS
    role = ROLE.replace("{checks}", checks).replace("{name}", name).replace("{spec}", spec)
    started = ("\n\n# The failure records this work started from\n" + failures_text(failures).rstrip("\n")
               if failures else "")
    return ("# The main session's understanding\n\n" + understanding.rstrip("\n") + started
            + "\n\n# Your role\n\n" + role + "\n\n# Fixed prohibitions\n\n" + prohibitions + "\n")


def git(cwd, *args):
    """One git call's stdout; Refused on its failure."""
    result = subprocess.run(["git", *args], cwd=cwd, stdin=subprocess.DEVNULL,
                            capture_output=True, text=True)
    if result.returncode:
        raise Refused(f"git {' '.join(args)} exited {result.returncode}: {result.stderr.strip()[-500:]}")
    return result.stdout.strip()


def fetched_main(root):
    """The configured remote's main, fetched now: (remote-tracking ref, commit).

    Without `.agent-harness.json` the local main is main, as the controller
    reads it (docs/specs/main-sync.md item 6): TDF's Bitbucket holds only an
    export of it."""
    import repo_policy
    try:
        config = repo_policy.settings(root)
    except repo_policy.PolicyError as exc:
        raise Refused(str(exc)) from exc
    if not config:
        local = repo_policy.main_ref(root)
        return local, git(root, "rev-parse", "--verify", local + "^{commit}")
    remote, branch = config["remote"], config["main_branch"]
    tracking = f"refs/remotes/{remote}/{branch}"
    git(root, "fetch", "--quiet", "--no-tags", remote, f"+refs/heads/{branch}:{tracking}")
    return tracking, git(root, "rev-parse", "--verify", tracking + "^{commit}")


def worktree_of(status):
    """The investigation's worktree, which `start` recorded in status.json."""
    path = status.get("worktree")
    if not isinstance(path, str) or not path:
        raise Refused("status.json records no investigation worktree")
    return Path(os.path.expanduser(path))


def herdr_call(script, argv, cwd):
    """One harness/workers script's result object; Refused on its error envelope."""
    result = subprocess.run([sys.executable, str(HERDR_OPS / script), *argv], cwd=cwd,
                            stdin=subprocess.DEVNULL, capture_output=True, text=True)
    lines = [line for line in result.stdout.splitlines() if line.strip()]
    try:
        envelope = json.loads(lines[-1])
    except (IndexError, ValueError):
        envelope = {}
    if result.returncode or not isinstance(envelope.get("result"), dict):
        detail = envelope.get("error") or result.stderr.strip()[-500:]
        raise Refused(f"{script} exited {result.returncode}: {detail}")
    return envelope["result"]


def herdr_modules():
    """harness/workers' _common and _reports. Its directory stays on sys.path,
    after this tree's own, because _reports imports its siblings lazily."""
    if str(HERDR_OPS) not in sys.path:
        sys.path.append(str(HERDR_OPS))
    import _common
    import _reports
    import _worker_failure
    return _common, _reports, _worker_failure


def bind_session(ledger_path, attempt_id, rebind=True):
    """Keep the ledger entry of the investigation's agent on that agent's Claude
    session (docs/specs/deliver-pane.md items 1 to 4).

    While the entry records no `agent_session` and its recorded pane holds the
    agent it launched, the entry learns that agent's session. When it records
    one and its recorded pane no longer holds it, the entry is rebound, as
    round.py recover_reboot rebinds a restored session, to the one live herdr
    agent holding that session; with none or several, nothing changes and the
    delivery that follows stops as before."""
    C, P, F = herdr_modules()
    entries = [e for e in (C.load_ledger(ledger_path) or {}).get("created", [])
               if e.get("attempt_id") == attempt_id]
    if len(entries) != 1:
        return
    entry = entries[0]
    try:
        if not entry.get("agent_session"):
            if not entry.get("pane_id"):
                return
            call = C.run_herdr(["agent", "get", entry["pane_id"]], 30)
            if call.get("exit") == 0:
                P.remember_session(ledger_path, entry, (call.get("json", {}).get("result") or {}).get("agent"))
            if not entry.get("agent_session"):
                return
        if not rebind:
            return
        inventory = C.run_herdr(["agent", "list"], 30)
    except C.HerdrCallError:
        return
    agents = (inventory.get("json", {}).get("result") or {}).get("agents")
    if inventory.get("exit") != 0 or not isinstance(agents, list):
        return
    session = entry["agent_session"]
    holders = [agent for agent in agents if isinstance(agent, dict) and P.session_identity(agent) == session
               and agent.get("pane_id") and agent.get("tab_id")
               and agent.get("agent_status") not in F.DEAD_STATUSES]
    if any(agent["pane_id"] == entry.get("pane_id") and agent["tab_id"] == entry.get("tab_id")
           for agent in holders) or len(holders) != 1:
        return
    agent = holders[0]
    import _run_state as R
    with R.lock(R.run_dir(ledger_path) / "ledger.lock"):
        saved = C.load_ledger(ledger_path)
        matches = [e for e in saved["created"] if e.get("attempt_id") == attempt_id]
        if len(matches) != 1 or matches[0].get("agent_session") != session:
            return
        matches[0].update(pane_id=agent["pane_id"], tab_id=agent["tab_id"],
                          workspace_id=agent.get("workspace_id"), boot_id=P.current_boot_id(),
                          agent_session=session, restored_session=session)
        saved["workspace"] = agent.get("workspace_id")
        C.write_ledger(ledger_path, saved)


def start(args, root):
    if os.environ.get("HERDR_ENV") != "1":
        raise Refused("start must run inside a herdr pane (HERDR_ENV=1), as the harness/workers scripts do")
    # NAME is the first word of the owner's own latest /investigate arguments
    # (d-ah-20261020-133142), and `yolo` after it makes the investigation yolo
    # (docs/specs/yolomode.md item 1).
    words = check_owner_words(args.transcript, [])[-1].split()
    name = herdr_name(component(words[0] if words else ""))
    yolo = words[1:2] == ["yolo"]
    directory = run_path(root, name)
    if directory.exists() or directory.is_symlink():
        raise Refused("investigation NAME already exists")
    # FILE is outside _dev/explore/NAME/, which does not exist yet.
    understanding = args.understanding.read_text(encoding="utf-8")
    if yolo and not goal(understanding):
        raise Refused("the understanding of a yolo investigation needs a nonempty `## Goal` section:"
                      " the work's completion condition as an observable result")
    rows = records.current_rows(root)
    idea = next((row for row in rows if row.get("id") == args.idea_row and row.get("status") == "idea"), None)
    if idea is None:
        raise Refused(f"{args.idea_row} is not an idea row")
    failures = row_failures(root, idea)
    # The investigation's own branch and worktree, from the remote's main as
    # fetched now, beside the main checkout as the farm's lanes are
    # (docs/specs/branch-lanes.md item 1).
    tracking, _ = fetched_main(root)
    branch, worktree = f"investigate/{name}", root.parent / f"investigate-{name}"
    git(root, "worktree", "add", "--quiet", "--no-track", "-b", branch, str(worktree), tracking)
    # An existing Spec is refined under its own name (d-ah-20261105-124214).
    current_spec(worktree, name)
    spec, path = f"docs/specs/{name}.md", spec_path(worktree, name)
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"")
    # deliver.py writes the start brief beside the report, in a private directory.
    directory.mkdir(parents=True, mode=0o700)
    (directory / "herdr").mkdir(mode=0o700)
    ledger, report = directory / "herdr/ledger.json", directory / "report.md"
    status = {"state": "running", "spec": spec, "started_at": now(), "idea_row": args.idea_row,
              "branch": branch, "worktree": str(worktree), **({"yolo": True} if yolo else {})}
    write_json(directory / "status.json", status)
    herdr = {"ledger": str(ledger), "report": str(report)}
    try:
        spawned = herdr_call("spawn.py", [
            "--name", name, "--created-file", str(ledger), "--report", str(report),
            "--cwd", str(worktree), "--", *agent_argv()], root)
        herdr.update(tab_id=spawned.get("tab_id"), pane_id=spawned.get("pane_id"),
                     attempt_id=spawned["attempt_id"])
        # spec_guard lets the agent's pane edit the Spec once status.json names
        # it, so record it before the launch.
        status["herdr"] = herdr
        write_json(directory / "status.json", status)
        brief = directory / "brief.md"
        brief.write_text(brief_text(name, spec, understanding, failures, yolo), encoding="utf-8")
        herdr_call("deliver.py", ["--target", name, "--created-file", str(ledger),
                                  "--text-file", str(brief)], root)
        bind_session(str(ledger), herdr["attempt_id"], rebind=False)
    except Refused as exc:
        write_json(directory / "status.json", {**status, "state": "failed", "failed": str(exc),
                                               "herdr": herdr})
        raise
    return {"directory": str(directory), "name": name, "branch": branch, "worktree": str(worktree), **herdr}


def forget_session(session_id):
    """Remove the transcript a bare attempt's session left under ~/.claude/projects,
    as harness/workers outside_check.py forget_opus_session does."""
    projects = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude") / "projects"
    for transcript in projects.glob(f"*/{session_id}.jsonl"):
        transcript.unlink(missing_ok=True)
        shutil.rmtree(transcript.with_suffix(""), ignore_errors=True)
        try:
            transcript.parent.rmdir()
        except OSError:
            pass


def reconsider_text(history):
    """The second turn's message: every earlier run's findings, grouped by run."""
    runs = "".join(f"\nRun {entry['run']}:\n" + json.dumps(entry["findings"], ensure_ascii=False, indent=1) + "\n"
                   for entry in history)
    return BARE_RECONSIDER.replace("{history}", runs)


def bare_check(directory, root, spec, commit, content, owner_words="", history=(), failures=()):
    """Today's bare check of the given Spec content; (record, findings). With
    an earlier run's findings in `history`, the attempt's session reconsiders
    its first answer against them in a second turn."""
    text = BARE_BRIEF.replace("{spec}", spec)
    if owner_words:
        # The Spec holds no conversation, so the over-built judgment reads the
        # owner's words from the idea row the investigation started from.
        text += "\nThe owner's words this work started from, verbatim:\n" + owner_words + "\n"
    if failures:
        # The failures the idea row gathered (docs/specs/failure-merge.md).
        text += "\nThe failure records this work started from:\n" + failures_text(failures)
    for stale in ["bare-findings.json", *(f"bare-{n}.json" for n in range(1, BARE_ATTEMPTS + 1))]:
        (directory / stale).unlink(missing_ok=True)
    (directory / "bare-brief.md").write_text(text, encoding="utf-8")
    failures = []
    for attempt in range(1, BARE_ATTEMPTS + 1):
        try:
            with tempfile.TemporaryDirectory(prefix=f"bare-{attempt}-", dir=directory) as temporary:
                clone = snapshot(root, commit, Path(temporary) / "claude")
                # Claude Code keeps a project directory and a temporary tree
                # named after this clone's path after the clone is gone; this
                # record ties them to the investigation, and so to its row
                # (docs/specs/work-placement.md item 2).
                with open(directory / BARE_CLONES, "a", encoding="utf-8") as clones:
                    clones.write(str(clone.resolve()) + "\n")
                path = clone / spec
                path.parent.mkdir(parents=True, exist_ok=True)
                if path.is_symlink():
                    path.unlink()
                path.write_bytes(content)
                # The checked Spec is the bare clone's clean baseline.
                subprocess.run(["git", "add", "--", spec], cwd=clone, check=True, capture_output=True)
                subprocess.run(["git", "-c", "user.name=investigate", "-c",
                                "user.email=investigate@example.invalid", "-c", "core.hooksPath=/dev/null",
                                "-c", "commit.gpgSign=false",
                                "commit", "--quiet", "--allow-empty", "-m", "Spec for bare check"],
                               cwd=clone, check=True, capture_output=True)
                session = str(uuid.uuid4())
                try:
                    answer = claude_result(text, clone, BARE_SCHEMA, "Read,Glob,WebSearch,WebFetch",
                                           ["Read", "Glob", "WebSearch", "WebFetch"], ("--session-id", session))
                    write_json(directory / f"bare-{attempt}.json", answer)
                    findings = bare_findings(answer)
                    if history:
                        answer = claude_result(reconsider_text(history), clone, BARE_SCHEMA,
                                               "Read,Glob,WebSearch,WebFetch",
                                               ["Read", "Glob", "WebSearch", "WebFetch"], ("--resume", session))
                        write_json(directory / f"bare-{attempt}.json", answer)
                        findings = bare_findings(answer)
                finally:
                    forget_session(session)
                if subprocess.check_output(["git", "status", "--porcelain", "--untracked-files=all"],
                                           cwd=clone):
                    raise Refused("the bare check must modify no file")
                write_json(directory / "bare-findings.json", findings)
                return {"state": "completed", "findings": len(findings), "attempts": attempt}, findings
        except Exception as exc:
            failures.append(str(exc))
    return {"state": "failed", "failed": failures, "attempts": BARE_ATTEMPTS}, []


def idle(args, root):
    """The owner's /barecheck NAME, or a yolo investigation's agent: start the
    bare check of the current Spec in the background."""
    directory = run_path(root, args.name)
    status = read_json(directory / "status.json")
    if not status.get("yolo"):
        # Each owner's /barecheck starts at most one check: an agent cannot type a
        # human command, and one it finds already used starts nothing.
        if args.transcript is None:
            raise Refused(f"idle of investigation {args.name} requires --transcript holding the"
                          f" owner's /barecheck {args.name}")
        command = latest_command(args.transcript, "barecheck", args.name)
        if command in status.get("barecheck_commands", []):
            raise Refused(f"the newest /barecheck {args.name} in {args.transcript} was already run;"
                          f" only the owner's next /barecheck {args.name} starts a check")
        status["barecheck_commands"] = [*status.get("barecheck_commands", []), command]
        write_json(directory / "status.json", status)
    checked = status.get("bare") or {}
    content = current_spec(worktree_of(status), args.name)
    if (checked.get("state") == "completed"
            and checked.get("spec_sha256") == hashlib.sha256(content).hexdigest()):
        # The bare check already read this Spec; another run would only redraw its findings.
        return {"state": "unchanged"}
    if status.get("state") == "checking" and alive(status.get("bare_pid")):
        # One check at a time: a second would deliver its findings out of
        # order with the first's, on different versions of the Spec.
        return {"state": "running"}
    status.update(state="checking", idle_at=now())
    write_json(directory / "status.json", status)
    with open(directory / "bare.log", "ab") as log:
        process = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "bare", "--name", args.name],
                                   cwd=root, stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                                   start_new_session=True)
    status["bare_pid"] = process.pid
    write_json(directory / "status.json", status)
    return {"state": "checking"}


def alive(pid):
    """Whether the process PID still runs."""
    if not pid:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def notify(directory, root, name, status, findings):
    """Publish the report for the main session and deliver the findings to the
    agent's tab."""
    herdr = status["herdr"]
    record = status["bare"]
    report = Path(herdr["report"])
    Path(f"{report}.tmp").write_text(REPORT.replace("{name}", name).replace("{spec}", status["spec"])
                                     .replace("{state}", record["state"])
                                     .replace("{count}", str(len(findings)))
                                     .replace("{at}", now()), encoding="utf-8")
    # publish_report.py prints nothing; its exit code is the result.
    subprocess.run([sys.executable, str(HERDR_OPS / "publish_report.py"), "--report", str(report),
                    "--attempt-id", herdr["attempt_id"]], cwd=root, stdin=subprocess.DEVNULL,
                   capture_output=True, check=True)
    if record["state"] == "failed":
        body = "the bare check failed: " + json.dumps(record["failed"], ensure_ascii=False)
    else:
        body = f"{len(findings)} findings:\n" + json.dumps(findings, ensure_ascii=False, indent=1)
    if hashlib.sha256(current_spec(worktree_of(status), name)).hexdigest() != record.get("spec_sha256"):
        # The Spec (in the investigation's worktree, item 2 of
        # docs/specs/branch-lanes.md) was edited while the check ran; say so rather than let a
        # file time stand for which version was read.
        body += f"\nThis check read an earlier version of {status['spec']}; it has changed since, "
        if status.get("yolo"):
            body += (f"so `/adopt {name}` refuses until a check of the current Spec completes;"
                     f" run `python3 {Path(__file__).resolve()} idle --name {name}` again yourself.")
        else:
            body += f"so `/adopt {name}` refuses until the owner's next `/barecheck {name}` completes."
    message = directory / "bare-message.md"
    message.write_text("[bare check] " + body + "\n", encoding="utf-8")
    env = {**os.environ, "HERDR_ENV": "1"}
    bind_session(herdr["ledger"], herdr["attempt_id"])
    result = subprocess.run([sys.executable, str(HERDR_OPS / "deliver.py"), "--target", name,
                             "--created-file", herdr["ledger"], "--text-file", str(message)],
                            cwd=root, stdin=subprocess.DEVNULL, capture_output=True, text=True, env=env)
    if result.returncode:
        raise Refused(f"deliver.py exited {result.returncode}: {result.stdout[-500:]}{result.stderr[-500:]}")


def bare(args, root):
    """The bare check of the current Spec, started by `idle`; the latest run's
    result is what /adopt reads."""
    directory = run_path(root, args.name)
    status = read_json(directory / "status.json")
    spec = status["spec"]
    # The Spec against the investigation branch's tree at the time of the
    # check (docs/specs/branch-lanes.md item 2).
    tree = worktree_of(status)
    content = current_spec(tree, args.name)
    files = visible_files(root, tree)
    files[spec] = content
    commit = snapshot_commit(tree, args.name, files, directory)
    rows = records.current_rows(root)
    idea = next((row for row in rows if row.get("id") == status.get("idea_row")), {})
    # Every completed run's delivered findings; the second turn reconsiders against them.
    history_path = directory / "bare-history.json"
    history = read_json(history_path) if history_path.exists() else []
    record, findings = bare_check(directory, tree, spec, commit, content, idea.get("owner_words", ""),
                                  history, row_failures(root, idea))
    record["spec_sha256"] = hashlib.sha256(content).hexdigest()
    if record["state"] == "completed":
        write_json(history_path, [*history, {"run": len(history) + 1, "findings": findings}])
    status = read_json(directory / "status.json")
    status["bare"] = record
    status["state"] = "completed" if record["state"] == "completed" else "idle"
    write_json(directory / "status.json", status)
    if "herdr" in status:
        notify(directory, root, args.name, status, findings)
    return {"bare": status["bare"], "findings": findings}


def tell(args, root):
    """Deliver the main session's TEXT to the investigation's agent, prefixed
    `[main session] ` as the agent's role names it."""
    status = read_json(run_path(root, args.name) / "status.json")
    herdr = status.get("herdr") or {}
    if not herdr.get("ledger"):
        raise Refused(f"investigation {args.name} records no agent ledger")
    env = {**os.environ, "HERDR_ENV": "1"}
    if herdr.get("attempt_id"):
        bind_session(herdr["ledger"], herdr["attempt_id"])
    result = subprocess.run([sys.executable, str(HERDR_OPS / "deliver.py"), "--target", args.name,
                             "--created-file", herdr["ledger"], "--text", "[main session] " + args.text],
                            cwd=root, stdin=subprocess.DEVNULL, capture_output=True, text=True, env=env)
    if result.returncode:
        raise Refused(f"deliver.py exited {result.returncode}: {result.stdout[-500:]}{result.stderr[-500:]}")
    return {"name": args.name, "delivered": True}


def report(args, root):
    """The newest summary `notify` published after a bare check, read from the
    published file; no workers script runs, so nothing waits or is sealed."""
    status = read_json(run_path(root, args.name) / "status.json")
    path = (status.get("herdr") or {}).get("report")
    if not path or not Path(path).is_file():
        return {"name": args.name, "report": None, "note": "no bare-check summary is published yet"}
    return {"name": args.name, "report": Path(path).read_text(encoding="utf-8")}


def unfinished_dependencies(tree, idea_row):
    """The idea row's dependencies not done in `tree`'s state records."""
    rows = {row.get("id"): row for row in records.current_rows(tree)}
    idea = rows.get(idea_row) or {}
    return [d for d in idea.get("depends_on") or [] if (rows.get(d) or {}).get("status") != "done"]


def farm_controller():
    farm = str(ROOT / "harness/farm")
    if farm not in sys.path:
        sys.path.insert(0, farm)
    import controller
    return controller


def start_lane_pass(root, row, worktree):
    """A registered controller pass, started as controller.py `detach` starts
    one, whose request names the admitted row and the worktree its lane opens
    from (docs/specs/branch-lanes.md item 4)."""
    controller = farm_controller()
    controller.detach(controller.main_root(root), "run", "--adopted-row", row,
                      "--adopted-worktree", str(worktree))


def adopt(args, root):
    """Admit the investigation the owner's latest /adopt names on its own
    branch, close its agent's tab, then start the pass that opens the row's
    lane from that branch."""
    if os.environ.get("HERDR_ENV") != "1":
        raise Refused("adopt must run inside a herdr pane (HERDR_ENV=1), as the harness/workers scripts do")
    name = component(check_owner_words(args.transcript, [], command="adopt")[-1].split()[0])
    # Asked before anything is done, so no admitted row is left that no pass
    # opens (docs/specs/farm-any-repo.md item 4).
    controller = farm_controller()
    refusal = controller.start_refusal(controller.main_root(root))
    if refusal:
        raise Refused(f"no controller pass would start: {refusal}; /adopt {name} again once that is fixed")
    status = read_json(run_path(root, name) / "status.json")
    spec, worktree = status["spec"], worktree_of(status)
    content = current_spec(worktree, name)
    # Only the Spec the bare check read is adopted; an edit after it waits for
    # the next bare check, which `idle` starts.
    if hashlib.sha256(content).hexdigest() != (status.get("bare") or {}).get("spec_sha256"):
        raise Refused(f"{spec} differs from the Spec the bare check read; run "
                      f"`/barecheck {name}` and adopt after it completes")
    # The branch takes main's current rows and their states before the
    # admission is committed on it (docs/specs/branch-lanes.md item 3).
    tracking, _ = fetched_main(root)
    git(worktree, "merge", "--quiet", "--no-edit", tracking)
    if status.get("idea_row"):
        unfinished = unfinished_dependencies(worktree, status["idea_row"])
        if unfinished:
            raise Refused(f"{status['idea_row']} depends on rows not done on main: {', '.join(unfinished)};"
                          f" /adopt {name} again once they are done")
    idea_row = ["--row", status["idea_row"]] if status.get("idea_row") else []
    result = subprocess.run([sys.executable, str(ROOT / "scripts/todo_v3.py"), "admit", "--root", str(worktree),
                             "--investigation", name, "--transcript", str(args.transcript), "--no-trigger",
                             *idea_row],
                            cwd=worktree, stdin=subprocess.DEVNULL, capture_output=True, text=True)
    if result.returncode:
        raise Refused(f"todo_v3.py admit exited {result.returncode}: "
                      f"{(result.stdout + result.stderr).strip()[-500:]}")
    row = json.loads(result.stdout.strip().splitlines()[-1])
    ledger = status.get("herdr", {}).get("ledger")
    closed = herdr_call("cleanup.py", ["--created-file", ledger], root)["closed"] if ledger else []
    # The tab is closed first; only then does the lane's pass start.
    start_lane_pass(root, row["id"], worktree)
    return {"name": name, "row": row["id"], "closed": closed}


def main(argv=None):
    parser = argparse.ArgumentParser(add_help=False)
    subs = parser.add_subparsers(dest="mode", required=True)
    p = subs.add_parser("start", add_help=False)
    p.add_argument("--understanding", type=Path, required=True)
    p.add_argument("--transcript", type=Path, required=True)
    p.add_argument("--idea-row", metavar="ID", required=True)
    p = subs.add_parser("adopt", add_help=False)
    p.add_argument("--transcript", type=Path, required=True)
    p = subs.add_parser("tell", add_help=False)
    p.add_argument("--name", required=True)
    p.add_argument("--text", required=True)
    p = subs.add_parser("report", add_help=False)
    p.add_argument("--name", required=True)
    for mode in ("idle", "bare"):
        p = subs.add_parser(mode, add_help=False)
        p.add_argument("--name", required=True)
        if mode == "idle":
            # Required unless the investigation is yolo (docs/specs/yolomode.md item 3).
            p.add_argument("--transcript", type=Path)
    args = parser.parse_args(argv)
    try:
        # The investigation's records live in the main checkout, which `idle`
        # and `bare` find from the investigation's worktree too
        # (docs/specs/branch-lanes.md item 2).
        root = records.main_checkout(Path.cwd().resolve()).resolve()
        if args.mode == "start":
            result, failed = start(args, root), False
        elif args.mode == "adopt":
            result, failed = adopt(args, root), False
        elif args.mode == "idle":
            result, failed = idle(args, root), False
        elif args.mode == "tell":
            result, failed = tell(args, root), False
        elif args.mode == "report":
            result, failed = report(args, root), False
        else:
            result = bare(args, root)
            failed = result["bare"]["state"] == "failed"
        print(json.dumps(result, ensure_ascii=False))
        return int(failed)
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
        print(f"ERROR investigation refused: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
