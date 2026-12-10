"""The bare check (docs/specs/bare-discussed.md): on the owner's
`/inv discussed`, a fresh agent that has not seen the discussion checks the
investigation's Spec. Nothing else starts one, it holds nothing back, and what
it finds reaches the agent as a `[review] ` message, to show to the owner.

`start`, in the Supervisor, records the check in `status.json` under RECORD
and runs `investigate.py bare` as a process of its own, which holds the check's
lock for as long as it lives; `run` is that process. It makes up to ATTEMPTS
attempts, each one turn of a fresh session on the choice of the role `bare` in
`harness/config/models.toml`.

The session gets the questions, the lists of the files given and the whole
Spec with its lines numbered, and nothing of the discussion. Its working
directory, outside every checkout, holds `repository`, a clone of the selected
main, and the Specs: `adopted`, the Specs adopted before the one checked,
`drafts`, those of the investigations that run beside it, and `linked`, those of
investigations of other repositories linked with it (docs/specs/bare-specs.md,
docs/specs/precondition-gate.md item 6). It reads, lists and searches these and
uses the web; it writes nothing and reads no other file.

Claude runs the chosen model and effort, named by `--model` and `--effort`, with
the owner's settings, MCP servers, instruction discovery and slash commands off
and the settings every Claude role carries. Its tools are Read, Grep, Glob,
WebSearch and WebFetch, of which only the web tools are allowed outright; under
`--permission-mode dontAsk` the reading tools reach only the working directory.
The session's transcript under ~/.claude/projects is removed when the attempt
ends. Codex runs the chosen model and effort at standard speed through the
shared client's read-cwd-web access: a permissions profile that reads the
working directory only and writes nothing, live web search, an isolated Codex
home and local image reads disabled.

A check stops, and its answer is not delivered, once the Spec differs from the
text it was given, when the adoption starts and when the investigation ends.
`harness/farm/row_material.py` stops one still running when the row ends, by
the process group `status.json` names as `bare_group`, and removes what
CLONES and CODEX_SCRATCH list.
"""
from __future__ import annotations

from contextlib import contextmanager
import fcntl
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import uuid

import investigate as I
import investigation_links as links
import investigation_states as states
import records

sys.path.append(str(I.HERDR_OPS))
import flags  # noqa: E402
import providers  # noqa: E402

# `status.json` records the running check under this key: {run, spec_sha256,
# started_at, and, once its process has begun, taken}.
RECORD = "bare_check"
# The kind of its kept messages. `review`, the kind of a review before
# docs/specs/review-rethink.md, is not sent.
KIND = "bare"
ATTEMPTS = 3
# Each attempt gets the whole of it.
TIMEOUT = 1800
# How often a running check looks whether it is still to go on.
LOOK_SECONDS = 1.0
SPECS = "docs/specs"
# The Spec as it stood when the check was started.
SPEC_COPY = "bare-spec.md"
# One line per Claude attempt's working directory; harness/farm/row_material.py reads it.
CLONES = "bare-clones.txt"
# One line per attempt's scratch directory; harness/farm/row_material.py reads it.
CODEX_SCRATCH = "bare-codex-scratch.txt"
GIT_VARIABLES = ("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE", "GIT_OBJECT_DIRECTORY")

TOOLS = ["Read", "Grep", "Glob", "WebSearch", "WebFetch"]
# The reading tools are left to `dontAsk`, which keeps them to the working directory.
ALLOWED_TOOLS = ["WebSearch", "WebFetch"]

FINDING = ("A finding answers a question under Questions with yes. Nothing else is a finding: a gap, an ambiguity or "
           "a disagreement within the current Spec is not one.")
QUESTIONS = (
    "Questions\n\n"
    "- Conflict: Does the work, built as written, break something of substance that the work of an adopted "
    "Spec does, which the current Spec does not set out to change?\n"
    "- Current: Does what the Spec says or takes as given about the implementation differ from the "
    "implementation as it stands now?\n"
    "- Outside: Does current official documentation or another outside source show a concern about, or an "
    "improvement to, what the Spec relies on or sets out?")

AGAIN = "the owner's `/inv discussed` in this tab starts it again"
STOPPED = ("[review] The review was stopped because the Spec changed.\n"
           f"{AGAIN[0].upper()}{AGAIN[1:]} on the Spec as it then stands.")
EARLIER = "This review read an earlier version of the Spec; it has changed since."
RUNNING = ("a bare check of investigation {name} is running, and its findings come to you as a message that begins "
           "with `[review] `")


def _object(**properties):
    return {"type": "object", "additionalProperties": False, "required": list(properties),
            "properties": properties}


def _line(description):
    return {"type": "integer", "minimum": 1, "description": description}


SCHEMA = _object(
    findings={"type": "array", "items": _object(
        finding={"type": "string", "description": "one sentence stating the finding"},
        line=_line("the number of the line of the Spec where the finding applies or, for something "
                   "missing, where it belongs"))},
    checked={"type": "array", "description": "each statement of the Spec about an outside tool or service",
             "items": _object(
                 line=_line("the number of the line of the Spec holding the statement"),
                 url={"type": ["string", "null"], "description": "the address of the official page it was "
                                                                 "checked against, or null when none was found"})})


class Failed(Exception):
    """An attempt that did not complete: what it is given cannot be read, no
    process, a timeout, an exit or an error result."""


class Unreadable(Exception):
    """A session that completed with no answer in the answer form."""


class Stopped(BaseException):
    """The check is to go no further. No attempt takes it for its own failure."""


# ------------------------------------------------------------ the check's life


def lock_file(directory: Path, run: str) -> Path:
    return directory / f"bare-{run}.lock"


def alive(directory: Path, check: dict) -> bool:
    """Whether the process of the check lives: it holds the check's lock from
    before it starts until it ends."""
    try:
        with lock_file(directory, check["run"]).open("rb") as stream:
            try:
                fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                return True
    except FileNotFoundError:
        pass
    return False


def changed(root: Path, name: str, status: dict, held: dict) -> bool:
    """Whether the Spec differs from the text `held`, a check or its message,
    records as read."""
    try:
        return states.sha(states.spec_bytes(root, name, status)) != held["spec_sha256"]
    except (OSError, I.Refused):
        return True  # No longer a file a check could read.


def result_message(result: dict) -> str:
    """The `[review] ` message of what a check came to: {findings} or {failed}."""
    if "failed" in result:
        reasons = "".join(f"- {' '.join(str(reason).split())}\n" for reason in result["failed"])
        return f"[review] The review failed.\n{reasons}Tell the owner; {AGAIN}."
    sentences = [" ".join(finding["finding"].split()) for finding in result["findings"]]
    if not sentences:
        return "[review] The review found nothing.\nTell the owner."
    return (f"[review] The review found {len(sentences)} finding{'' if len(sentences) == 1 else 's'}.\n"
            + "".join(f"- {sentence}\n" for sentence in sentences)
            + "Show these findings to the owner, and change the Spec only on the owner's word.")


def settle(root: Path, name: str, directory: Path, status: dict, result: dict | None = None) -> bool:
    """End the recorded check when there is cause, keeping the message that
    tells of it: the Spec has changed (or `result` is {stopped}), `result` is
    what the check came to, or its process is gone without one. The caller holds
    the investigation's lock and writes the status. False when no check is
    recorded or it goes on."""
    check = status.get(RECORD)
    if not check:
        return False
    fields = {}
    if (result or {}).get("stopped") or changed(root, name, status, check):
        text = STOPPED
    else:
        if result is None:
            if alive(directory, check):
                return False
            result = {"failed": ["the check's process is gone without a result"]}
        if "failed" not in result:
            fields = {"spec_sha256": check["spec_sha256"]}
        text = result_message(result)
    del status[RECORD]
    lock_file(directory, check["run"]).unlink(missing_ok=True)
    states.add_message(directory, status, KIND, text, **fields)
    return True


def spawn(root: Path, name: str, directory: Path, run_id: str, lock: int) -> int:
    """Run `investigate.py bare` in a session of its own, holding `lock`; its
    process id, which is its process group's."""
    with open(directory / "bare.log", "ab") as log:
        process = subprocess.Popen([sys.executable, str(states.SCRIPT), "bare", "--name", name, "--run", run_id],
                                   cwd=root, stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                                   start_new_session=True, pass_fds=(lock,))
    # Reaped when it ends: a zombie would keep its process group standing.
    threading.Thread(target=process.wait, daemon=True).start()
    return process.pid


def start(root: Path, name: str, directory: Path, status: dict) -> None:
    """Start one bare check of the Spec as it stands, for the owner's
    `/inv discussed`, and return without waiting for it. The caller holds the
    investigation's lock; the status is written here. Refused while one runs."""
    # One whose Spec has changed, or whose process is gone, runs no more.
    if settle(root, name, directory, status):
        I.write_json(directory / "status.json", status)
    if status.get(RECORD):
        raise I.Refused(RUNNING.format(name=name))
    content = states.spec_bytes(root, name, status)
    (directory / SPEC_COPY).write_bytes(content)
    run_id = uuid.uuid4().hex
    with lock_file(directory, run_id).open("w") as lock:
        # Held before the check is recorded, and inherited by its process.
        fcntl.flock(lock, fcntl.LOCK_EX)
        status[RECORD] = {"run": run_id, "spec_sha256": states.sha(content), "started_at": I.now()}
        status.pop("bare_group", None)
        I.write_json(directory / "status.json", status)
        try:
            group = spawn(root, name, directory, run_id, lock.fileno())
        except OSError as error:
            del status[RECORD]
            I.write_json(directory / "status.json", status)
            lock_file(directory, run_id).unlink(missing_ok=True)
            raise I.Refused(f"the bare check could not be started: {error}") from error
    status["bare_group"] = group
    I.write_json(directory / "status.json", status)
    # The watcher sends the message, and tells of a check whose process is gone.
    states.ask_to_send(root, name)


def wanted(root: Path, name: str, directory: Path, run_id: str) -> bool:
    """Whether the check is still to go on: the investigation is not ending,
    still records it, and its Spec is the text it was given. Read without the
    investigation's lock, which the interrupted code may hold."""
    if (directory / I.investigation_lock.ENDING).exists():
        return False
    try:
        status = I.read_json(directory / "status.json")
    except FileNotFoundError:
        return False
    except (OSError, ValueError):
        return True
    check = status.get(RECORD) or {}
    return check.get("run") == run_id and not changed(root, name, status, check)


@contextmanager
def stopping(root: Path, name: str, directory: Path, run_id: str):
    """Raise Stopped in the block once the check is not to go on. An attempt's
    session is killed as the exception passes the call that waits for it."""
    def look(*_):
        if not wanted(root, name, directory, run_id):
            signal.setitimer(signal.ITIMER_REAL, 0)
            raise Stopped

    before = signal.signal(signal.SIGALRM, look)
    signal.setitimer(signal.ITIMER_REAL, LOOK_SECONDS, LOOK_SECONDS)
    try:
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, before)


def finish(root: Path, name: str, directory: Path, run_id: str, result: dict) -> None:
    """Keep the message of the check's end, unless the adoption has started or
    the investigation has ended, which deliver nothing of it."""
    with I.accepting(directory):
        status = I.read_json(directory / "status.json")
        if status.get("bare_group") == os.getpid():
            del status["bare_group"]
        told = False
        if (status.get(RECORD) or {}).get("run") == run_id:
            if states.current(root, name, status) == "discussing":
                told = settle(root, name, directory, status, result)
            else:
                del status[RECORD]
                lock_file(directory, run_id).unlink(missing_ok=True)
        I.write_json(directory / "status.json", status)
    if told:
        states.ask_to_send(root, name)


def run(args, root: Path) -> dict:
    """`investigate.py bare --name NAME --run ID`, which only `start` runs: the
    check `status.json` records under ID, once."""
    name = I.component(args.name)
    directory = I.run_path(root, name)
    with I.accepting(directory):
        status = I.read_json(directory / "status.json")
        check = status.get(RECORD) or {}
        if check.get("run") != args.run or check.get("taken"):
            raise I.Refused("a bare check is started only by the owner's `/inv discussed` in the tab of the "
                            "investigation's agent")
        check["taken"] = os.getpid()
        I.write_json(directory / "status.json", status)
    try:
        try:
            with stopping(root, name, directory, args.run):
                result = attempts(root, name, directory, status)
        except Stopped:
            result = {"stopped": True}
        finish(root, name, directory, args.run, result)
    except (I.InvestigationEnding, FileNotFoundError):
        result = {"stopped": True}  # Nobody is told of an ended investigation.
    end_group()
    return {"name": name, **{key: result[key] for key in ("stopped", "failed", "findings") if key in result}}


def end_group() -> None:
    """End whatever the session left running in this process's group, when the
    process leads one of its own, as `spawn` starts it."""
    if os.getpgrp() == os.getpid():
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
        os.killpg(0, signal.SIGTERM)


# ------------------------------------------------------------ the attempts


@contextmanager
def scratch(directory: Path):
    """A directory outside every checkout, so that no skill, instruction or git
    status of one reaches the session; registered before it is made."""
    parent = Path(tempfile.gettempdir()).resolve()
    if any((ancestor / ".git").exists() for ancestor in (parent, *parent.parents)):
        # Codex discovers checkout skills even with project instructions disabled.
        parent = Path("/tmp").resolve()
    path = parent / f"investigate-bare-{uuid.uuid4().hex}"
    with I.accepting(directory):
        with (directory / CODEX_SCRATCH).open("a", encoding="utf-8") as listed:
            listed.write(f"{path}\n")
        path.mkdir(mode=0o700)
    try:
        yield path
    finally:
        shutil.rmtree(path)


def attempts(root: Path, name: str, directory: Path, status: dict) -> dict:
    """Up to ATTEMPTS attempts: the answer of the first that gives one, or
    {failed: reasons}. Every attempt that gets as far as the session gives it
    the same prompt, files and commit."""
    try:
        choice = providers.committed_choice("bare", I.ROOT)
        providers.require_offered("bare", choice)
    except providers.ChoiceRefused as error:
        return {"failed": [str(error)]}
    with I.accepting(directory):
        # row_material.py reads whose process group this check is while it runs.
        latest = I.read_json(directory / "status.json")
        I.write_json(directory / "status.json", {**latest, "bare_provider": choice["provider"]})
    content = (directory / SPEC_COPY).read_bytes()
    given, failed = None, []
    for attempt in range(1, ATTEMPTS + 1):
        try:
            if given is None:
                given = gather(root, name, status, content)
                (directory / "bare-brief.md").write_text(given[0], encoding="utf-8")
            prompt, files, commit = given
            with scratch(directory) as temporary:
                work = temporary / choice["provider"]
                work.mkdir()
                # Claude Code keeps a project directory and a temporary tree
                # named after this working directory after it is gone; this
                # record ties them to the investigation, and so to its row.
                if choice["provider"] == "claude":
                    with open(directory / CLONES, "a", encoding="utf-8") as clones:
                        clones.write(f"{work.resolve()}\n")
                write_specs(work, files)
                clone_main(root, commit, work / "repository")
                answer = SESSIONS[choice["provider"]](work, prompt, TIMEOUT, choice=choice)
                I.write_json(directory / "bare-answer.json", answer)
                return answer
        except I.InvestigationEnding:
            raise
        except Exception as error:
            failed.append(f"attempt {attempt}: {error}")
    return {"failed": failed}


# ------------------------------------------------------------ what it is given


def gather(root: Path, name: str, status: dict, content: bytes) -> tuple[str, dict, str]:
    """(the prompt, the files of the Spec directories, the commit of the
    selected main) of a check of `content`, the Spec of investigation `name`."""
    try:
        commit = I.selected_main(root)
    except (OSError, ValueError) as error:
        raise Failed(f"the selected main cannot be read: {error}") from error
    stands = {}
    files = specs(root, name, commit, stands)
    # With the Constraints a Spec takes, as the admission reads it.
    base = root if status.get("draft") else I.worktree_of(status)
    text = I.render_spec(content.decode("utf-8"), base, f"docs/specs/{name}.md", older=not status.get("draft"))
    return prompt_text(status["spec"], text, files, stands), files, commit


def prompt_text(spec: str, text: str, files: dict, stands: dict) -> str:
    """What the session is sent: what its working directory holds, the
    questions, the lists of `files` (`{directory: [(name, content)]}`, each in
    the order it is listed) and the whole Spec `text`, its lines numbered from 1.
    `stands` (`{name: landed | in a lane | draft}`) says where each file of
    `linked` stands."""
    def listed(directory):
        return "".join(f"- {directory}/{name}\n" for name, _ in files[directory]) or "(none)\n"

    linked = ""
    if files.get("linked"):
        linked = ("\n# The files of `linked`\n\n"
                  + "".join(f"- linked/{name} ({stands[name]})\n" for name, _ in files["linked"])
                  + "\nThese are the Specs of investigations of other repositories that are linked with the "
                    "investigation of the current Spec. Each says what its own repository does, and each stands as "
                    "the list above gives it: landed, in a lane or a draft. None of them is ordered with the Specs "
                    "of `adopted`.\n")
    directories = "`adopted`, `drafts` and `linked`" if files.get("linked") else "`adopted` and `drafts`"
    return ("Review the current Spec supplied at the end of this prompt. Your working directory holds `repository`, "
            "a clone of the main branch of the repository the Spec is for, which is the implementation as it stands "
            f"now, and other Specs of the same system in {directories}. List, search and read them.\n\n"
            "The adopted Specs together say what the system does. Where two of them differ, the one listed first "
            "holds, and the current Spec is later than all of them. A draft can still change.\n\n"
            "Use the web to find what current official documentation and other outside sources say about the "
            "tools, services and practices the Spec relies on.\n\n"
            f"{FINDING}\n\n{QUESTIONS}\n"
            "\n# The files of `adopted`, the one adopted last first\n\n" + listed("adopted")
            + "\n# The files of `drafts`\n\n" + listed("drafts") + linked
            + f"\n# The current Spec at {spec}\n\nEach line below begins with its number and a tab; the "
            "numbers are not part of the Spec.\n\n"
            + "".join(f"{number}\t{line}\n" for number, line in enumerate(text.splitlines(), 1)))


def write_specs(work: Path, files: dict) -> None:
    """Write `files`, as `prompt_text` takes them, into the session's working
    directory: each directory, also when it holds none."""
    for directory, entries in files.items():
        place = work / directory
        place.mkdir()
        for name, content in entries:
            with (place / name).open("xb") as stream:
                stream.write(content)


def clone_main(root: Path, commit: str, destination: Path) -> None:
    """A clone of the repository at `root` with `commit` checked out."""
    env = {k: v for k, v in os.environ.items() if k not in GIT_VARIABLES}

    def git(*args):
        done = subprocess.run(["git", "-c", "core.hooksPath=/dev/null", *args], env=env, capture_output=True,
                              check=False)
        if done.returncode:
            raise Failed(f"the clone of the selected main cannot be made: git exited {done.returncode}: "
                         f"{done.stderr.decode(errors='replace').strip()[-500:]}")
        return done.stdout

    git("clone", "--quiet", "--no-checkout", str(root), str(destination))
    git("-C", str(destination), "checkout", "--quiet", "--detach", commit)
    listing = git("-C", str(destination), "ls-files", "-s", "-z").split(b"\0")
    close_links(destination, [destination / os.fsdecode(entry.split(b"\t", 1)[1])
                              for entry in listing if entry.startswith(b"120000 ")])


def close_links(destination: Path, links_of_it: list[Path]) -> None:
    """A symlink leading out of the clone becomes a file holding its target's
    text, so nothing in the clone leads to another file of the disk."""
    inside = os.path.realpath(destination)
    # All judged before any is replaced, since one link may lead through another.
    leaving = [(path, os.readlink(path)) for path in links_of_it if path.is_symlink()
               and not Path(os.path.realpath(path)).is_relative_to(inside)]
    for path, target in leaving:
        path.unlink()
        path.write_bytes(os.fsencode(target))


def section(text: str, heading: str) -> str:
    """The text under `## HEADING`, stripped; "" when there is none."""
    from todo_v3 import header_positions

    headers = header_positions(text)
    for index, (found, _, body) in enumerate(headers):
        if found == heading:
            end = headers[index + 1][1] if index + 1 < len(headers) else len(text)
            return text[body:end].strip()
    return ""


def specs(root: Path, name: str, commit: str, linked_stands: dict) -> dict:
    """The Specs the check of investigation NAME reads (docs/specs/bare-specs.md
    items 1 and 2): `adopted`, the one adopted last first, `drafts` and, when
    there is a Spec to put in it, `linked` (docs/specs/precondition-gate.md item
    6). Where each file of `linked` stands is put in LINKED_STANDS, by file
    name."""
    try:
        main = main_files(root, commit, SPECS, ".md")
        row_files = main_files(root, commit, records.ROWS, ".json")
    except (OSError, ValueError) as error:
        raise Failed(f"the selected main cannot be read: {error}") from error
    rows = row_records(root, row_files)
    # Read here, so that a record of the repository that cannot be read fails
    # the attempt and does not leave out the investigation it is read for.
    try:
        records.lanes(root)
        records.current_rows(root)
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise Failed(f"a row or lane record of the repository cannot be read: {error}") from error

    # The name of the first row record that names each Spec: the order of adoption.
    adopted_at, having, state = {}, {}, {}
    for file_name, record in sorted(rows.items()):
        if isinstance(record.get("spec"), str):
            adopted_at.setdefault(record["spec"], file_name)
            having.setdefault(record["spec"], set()).add(record["id"])
    for file_name in sorted(rows, key=lambda each: Path(each).stem):
        state[rows[file_name]["id"]] = rows[file_name].get("status")

    adopted = {file_name: data for file_name, data in main.items()
               if not (held := having.get(f"{SPECS}/{file_name}")) or any(state[row] != "dropped" for row in held)}
    drafts = {}
    for other in links.names(root):
        if other == name:
            continue
        file_name = f"{other}.md"
        try:
            stands, path = links.standing(root, other)
            if stands == "draft":
                data = states.spec_bytes(root, other, links.status_of(root, other))
                if section(data.decode("utf-8"), "Scope"):
                    drafts[file_name] = data
            elif stands == "in a lane" and file_name not in main:
                if path.is_symlink() or not path.is_file():
                    raise ValueError(f"{path} is no regular file")
                data, worktree = path.read_bytes(), path.parents[2]
                spec = f"{SPECS}/{file_name}"
                named = [each.name for each in json_files(worktree / records.ROWS)
                         if row_record(each.read_bytes()).get("spec") == spec]
                adopted[file_name] = data
                if named:
                    adopted_at[spec] = min([*named, *filter(None, [adopted_at.get(spec)])])
        except records.RecordError as error:
            raise Failed(f"a row or lane record of the repository cannot be read: {error}") from error
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            continue  # A file of its own cannot be read.

    def order(file_name):
        # A Spec no row record names was adopted before all others.
        at = adopted_at.get(f"{SPECS}/{file_name}")
        return at is not None, at or "", file_name

    given = {"adopted": [(each, adopted[each]) for each in sorted(adopted, key=order, reverse=True)],
             "drafts": sorted(drafts.items())}
    if linked := linked_specs(root, name, linked_stands):
        given["linked"] = linked
    return given


def linked_specs(root: Path, name: str, stands: dict) -> list:
    """The Spec of each investigation of another repository linked with NAME:
    when it stands as landed, as the selected main of its repository holds it;
    in a lane, as its lane's worktree holds it; as a draft, when its `## Scope`
    holds text. Its file name is the last component of its repository's root as
    `os.path.realpath` resolves it, `--` and its own file name. Where each
    stands is put in STANDS, by that file name."""
    try:
        found = [other for other, _ in links.partners(root, name) if isinstance(other, links.Foreign)]
    except links.LinksError as error:
        raise Failed(f"the links of the investigation cannot be read: {error}") from error
    linked = {}
    for other in found:
        try:
            where, other_name = links.place(root, other)
            stands_as, path = links.standing(where, other_name)
            file_name = f"{Path(os.path.realpath(where)).name}--{other_name}.md"
            if stands_as == "landed":
                data = main_files(where, I.selected_main(where), SPECS, ".md")[f"{other_name}.md"]
            elif stands_as == "in a lane":
                if path.is_symlink() or not path.is_file():
                    raise ValueError(f"{path} is no regular file")
                data = path.read_bytes()
            elif stands_as == "draft":
                data = states.spec_bytes(where, other_name, links.status_of(where, other_name))
                if not section(data.decode("utf-8"), "Scope"):
                    continue
            else:
                continue
            linked[file_name] = data
            stands[file_name] = stands_as
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            continue  # A file of its own cannot be read.
    return sorted(linked.items())


def main_files(root: Path, commit: str, directory: str, ending: str) -> dict[str, bytes]:
    """The files directly in DIRECTORY of COMMIT whose name ends with ENDING."""
    env = {k: v for k, v in os.environ.items() if k not in GIT_VARIABLES}

    def git(*args, input=None):
        done = subprocess.run(["git", "-C", str(root), *args], env=env, input=input, capture_output=True,
                              check=False)
        if done.returncode:
            raise ValueError(f"git {args[0]} {directory}/ exited {done.returncode}: "
                             f"{done.stderr.decode(errors='replace').strip()[-500:]}")
        return done.stdout

    found = []
    for entry in git("ls-tree", "-z", commit, "--", f"{directory}/").split(b"\0"):
        if not entry:
            continue
        meta, path = entry.split(b"\t", 1)
        mode, kind, blob = meta.split()
        file_name = os.fsdecode(path).rsplit("/", 1)[1]
        if kind != b"blob" or not file_name.endswith(ending):
            continue
        if mode == b"120000":
            raise ValueError(f"{directory}/{file_name} is a symlink")
        found.append((file_name, blob))
    output = git("cat-file", "--batch", input=b"".join(blob + b"\n" for _, blob in found)) if found else b""
    files, offset = {}, 0
    for file_name, _ in found:
        end = output.find(b"\n", offset)
        header = output[offset:end].split()
        if len(header) != 3:
            raise ValueError(f"{directory}/{file_name} is not in the object store")
        size = int(header[2])
        files[file_name] = output[end + 1:end + 1 + size]
        offset = end + size + 2
    return files


def json_files(directory: Path) -> list[Path]:
    try:
        found = os.listdir(directory)
    except FileNotFoundError:
        return []
    return [directory / each for each in sorted(found) if each.endswith(".json")]


def row_record(data: bytes) -> dict:
    record = json.loads(data.decode("utf-8"))
    if not isinstance(record, dict) or not isinstance(record.get("id"), str):
        raise ValueError("not a row record")
    return record


def row_records(root: Path, main: dict[str, bytes]) -> dict[str, dict]:
    """The row records by file name: MAIN, those of the selected main, and those
    the main checkout keeps under records.STORE."""
    what = f"{records.ROWS}/ of the selected main"
    try:
        found = {}
        for file_name, data in main.items():
            what = f"{records.ROWS}/{file_name} of the selected main"
            found[file_name] = row_record(data)
        what = str(root / records.STORE / records.ROWS)
        for path in json_files(root / records.STORE / records.ROWS):
            what = str(path)
            if path.name not in found:
                found[path.name] = row_record(path.read_bytes())
    except (OSError, ValueError) as error:
        raise Failed(f"the row record {what} cannot be read: {error}") from error
    return found


# ------------------------------------------------------------ the session


def claude_argv(session: str, choice: dict) -> list:
    # Settings are off, so the owner's effortLevel does not reach this call; it
    # names its model and effort. --safe-mode keeps CLAUDE.md, skills, plugins,
    # hooks and MCP servers from loading
    # (https://code.claude.com/docs/en/cli-reference). `--setting-sources ""`
    # loads no settings file, so the settings every Claude role carries come by
    # --settings.
    return ["claude", "-p", *providers.CLAUDE_ISOLATING, "--output-format", "json",
            "--json-schema", json.dumps(SCHEMA, separators=(",", ":")),
            "--model", choice["model"], "--effort", choice["effort"],
            "--tools", ",".join(TOOLS), "--allowedTools", *ALLOWED_TOOLS,
            "--permission-mode", "dontAsk", "--settings", json.dumps(flags.claude_role_settings()),
            "--session-id", session]


def answer_of(answer) -> dict:
    """The answer, or Unreadable when it is not the answer form."""
    def line(value):
        return type(value) is int and value > 0

    if (not isinstance(answer, dict) or set(answer) != {"findings", "checked"}
            or not all(isinstance(answer[key], list) for key in answer)):
        raise Unreadable("the answer must hold only a findings list and a checked list")
    for finding in answer["findings"]:
        if (not isinstance(finding, dict) or set(finding) != {"finding", "line"}
                or not isinstance(finding["finding"], str) or not finding["finding"].strip()
                or not line(finding["line"])):
            raise Unreadable("a finding lacks its sentence or its line")
    for entry in answer["checked"]:
        if (not isinstance(entry, dict) or set(entry) != {"line", "url"} or not line(entry["line"])
                or not (entry["url"] is None or isinstance(entry["url"], str) and entry["url"].strip())):
            raise Unreadable("a checked entry lacks its line or its url")
    return answer


def claude_session(work: Path, prompt: str, timeout: float, *, choice: dict) -> dict:
    """One `claude -p` turn; its answer."""
    session = str(uuid.uuid4())
    # The tree may sit inside another repository; git stops at it.
    env = {**os.environ, "GIT_CEILING_DIRECTORIES": str(Path(work).resolve().parent)}
    try:
        try:
            result = subprocess.run(claude_argv(session, choice), input=prompt, cwd=work, env=env,
                                    capture_output=True, text=True, timeout=timeout, check=False)
        except subprocess.TimeoutExpired:
            raise Failed(f"Claude gave no answer within {timeout:.0f}s") from None
        except OSError as error:
            raise Failed(f"Claude could not start: {error}") from None
        if result.returncode:
            raise Failed(f"Claude exited {result.returncode}: "
                         f"{result.stderr.strip()[-500:] or providers.claude_error(result.stdout)}")
        try:
            data = json.loads(result.stdout)
        except ValueError:
            raise Unreadable("Claude printed no JSON result") from None
        if isinstance(data, list):
            data = next((d for d in reversed(data) if isinstance(d, dict) and d.get("type") == "result"), None)
        if not isinstance(data, dict):
            raise Unreadable("Claude printed no result object")
        if data.get("is_error"):
            raise Failed("Claude returned an error result")
        if data.get("session_id") != session:
            raise Failed("Claude did not confirm the requested session id")
        answer = data.get("structured_output")
        if not isinstance(answer, dict):
            try:
                answer = json.loads(data["result"])
            except (KeyError, TypeError, ValueError):
                raise Unreadable("Claude's result carries no JSON object") from None
        return answer_of(answer)
    finally:
        providers.forget_claude_session(session)


def codex_session(work: Path, prompt: str, timeout: float, *, choice: dict) -> dict:
    """One `codex exec` turn; its answer."""
    cx = providers.cx
    try:
        done = cx.run_exec(prompt, access=cx.READ_CWD_WEB, cwd=work, schema=SCHEMA, resume=None, timeout=timeout,
                           load_user_config=False, scratch_dir=Path(work).parent, choice=choice)
    except cx.CodexOpsError as error:
        raise Failed(f"Codex {error}, so {error.next}") from error
    except OSError as error:
        raise Failed(f"Codex could not start: {error}") from error
    if not done.thread_id:
        raise Failed("Codex did not confirm the bare check's thread")
    return answer_of(done.payload)


# How each provider of the provider table runs the session.
SESSIONS = {"claude": claude_session, "codex": codex_session}
