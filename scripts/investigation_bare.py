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
import flags
import providers

RECORD = "bare_check"
ATTEMPTS = 3
TIMEOUT = 1800
LOOK_SECONDS = 1.0
SPECS = "docs/specs"
SPEC_COPY = "bare-spec.md"
PROCESSED = "processed"
PROCESSED_SOURCE = "data/processed"
FULLAUTO = "fullauto"
CLONES = "bare-clones.txt"
CODEX_SCRATCH = "bare-codex-scratch.txt"
GIT_VARIABLES = ("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE", "GIT_OBJECT_DIRECTORY")

TOOLS = ["Read", "Grep", "Glob", "WebSearch", "WebFetch"]
ALLOWED_TOOLS = ["WebSearch", "WebFetch"]

FINDING = ("A finding answers a question under Questions with yes. Nothing else is a finding: a gap, an ambiguity or "
           "a disagreement within the current Spec is not one.")
QUESTIONS = (
    "Questions\n\n"
    "- Conflict: Does the work, built as written, break something of substance that the work of an adopted "
    "Spec does, which the current Spec does not set out to change?\n"
    "- Data: Do the text copies in `processed` hold something that bears on the work the Spec sets out, "
    "which the Spec leaves out or states otherwise? A finding under Data names the file of `processed` it "
    "rests on.\n"
    "- Outside: Does current official documentation or another outside source show a concern about, or an "
    "improvement to, what the Spec relies on or sets out?")

FULLAUTO_LIMIT = ("a fullauto round's or an auto narrow investigation's Spec has its bare check run at most "
                  "{limit} times before the adoption, and no further once a check finds nothing, and {why}")


def fullauto_refusal(status: dict, narrow_limit: bool = False) -> str | None:
    import fullauto
    import investigation_tools as tools
    if not (tools.fullauto(status) or (narrow_limit and tools.narrow_auto(status))):
        return None
    runs = status.get("bare_runs", 0)
    if runs >= fullauto.BARE_LIMIT:
        return FULLAUTO_LIMIT.format(limit=fullauto.BARE_LIMIT, why=f"this one has had {runs}")
    if status.get("bare_clean"):
        return FULLAUTO_LIMIT.format(limit=fullauto.BARE_LIMIT, why="the last one found nothing")
    return None


AGAIN = "the owner's `/inv discussed` in this tab starts it again"
STOPPED = ("[review] The review was stopped because the Spec changed, so the owner's `/inv discussed` in this tab "
           "starts it again on the Spec as it then stands.")
RUNNING = ("a bare check of investigation {name} is running, and its findings come to you as a message that begins "
           "with `[review] `")
AUTO_STOPPED = ("[review] The review was stopped because the Spec changed, so `{do} {word}-discussed` starts it "
                "again on the Spec as it then stands.")
AUTO_FAILED = "[review] The review failed, so `{do} {word}-discussed` starts it again.\n{reasons}"
AUTO_CLEAN = "[review] The review found nothing, so start the adoption with `{do} {word}-adopt`."
AUTO_FOUND = ("[review] The review found {count}. No person takes part in this round: for each finding, change the "
              "Spec or leave it as it is. The Spec holds no word on a finding you left; write why you left it with "
              "`{do} {word}-left --finding TEXT --why TEXT`.\n{sentences}")


def auto_word(status: dict) -> str | None:
    import investigation_tools as tools
    held = tools.fullauto(status)
    if held and held.get("auto"):
        return "fullauto"
    return "narrow" if tools.narrow_auto(status) else None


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
    pass


class Unreadable(Exception):
    pass


class Stopped(BaseException):
    pass




def lock_file(directory: Path, run: str) -> Path:
    return directory / f"bare-{run}.lock"


def alive(directory: Path, check: dict) -> bool:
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
    try:
        return states.sha(states.spec_bytes(root, name, status)) != held["spec_sha256"]
    except (OSError, I.Refused):
        return True


def result_message(result: dict, auto: str | None = None, word: str | None = None) -> str:
    if "failed" in result:
        reasons = "".join(f"- {' '.join(str(reason).split())}\n" for reason in result["failed"])
        if auto:
            return AUTO_FAILED.format(do=auto, word=word, reasons=reasons).rstrip("\n")
        return f"[review] The review failed, so tell the owner that {AGAIN}.\n{reasons}".rstrip("\n")
    sentences = [" ".join(finding["finding"].split()) for finding in result["findings"]]
    if auto:
        if not sentences:
            return AUTO_CLEAN.format(do=auto, word=word)
        return AUTO_FOUND.format(do=auto, word=word,
                                 count=f"{len(sentences)} finding{'' if len(sentences) == 1 else 's'}",
                                 sentences="\n".join(f"- {sentence}" for sentence in sentences))
    if not sentences:
        return "[review] The review found nothing, so tell the owner."
    return (f"[review] The review found {len(sentences)} finding{'' if len(sentences) == 1 else 's'}, so show "
            f"{'it' if len(sentences) == 1 else 'them'} to the owner and change the Spec only on the owner's word.\n"
            + "\n".join(f"- {sentence}" for sentence in sentences))


def settle(root: Path, name: str, directory: Path, status: dict, result: dict | None = None) -> bool:
    check = status.get(RECORD)
    if not check:
        return False
    word = auto_word(status)
    auto = states.do(name) if word else None
    if (result or {}).get("stopped") or changed(root, name, status, check):
        text = AUTO_STOPPED.format(do=auto, word=word) if auto else STOPPED
    else:
        if result is None:
            if alive(directory, check):
                return False
            result = {"failed": ["the check's process is gone without a result"]}
        text = result_message(result, auto, word)
        if "findings" in result:
            status["bare_clean"] = not result["findings"]
    del status[RECORD]
    lock_file(directory, check["run"]).unlink(missing_ok=True)
    import board_service
    board_service.system_text(root, name, kind="review", body=text)
    return True


def spawn(root: Path, name: str, directory: Path, run_id: str, lock: int) -> int:
    with open(directory / "bare.log", "ab") as log:
        process = subprocess.Popen([sys.executable, str(states.SCRIPT), "bare", "--name", name, "--run", run_id],
                                   cwd=root, stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                                   start_new_session=True, pass_fds=(lock,))
    threading.Thread(target=process.wait, daemon=True).start()
    return process.pid


def start(root: Path, name: str, directory: Path, status: dict, narrow_limit: bool = False) -> None:
    if settle(root, name, directory, status):
        I.write_json(directory / "status.json", status)
    if status.get(RECORD):
        raise I.Refused(RUNNING.format(name=name))
    refusal = fullauto_refusal(status, narrow_limit)
    if refusal:
        raise I.Refused(refusal)
    content = states.spec_bytes(root, name, status)
    (directory / SPEC_COPY).write_bytes(content)
    run_id = uuid.uuid4().hex
    with lock_file(directory, run_id).open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        status[RECORD] = {"run": run_id, "spec_sha256": states.sha(content), "started_at": I.now()}
        status["bare_runs"] = status.get("bare_runs", 0) + 1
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
    states.ask_to_send(root, name)


def wanted(root: Path, name: str, directory: Path, run_id: str) -> bool:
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
        result = {"stopped": True}
    end_group()
    return {"name": name, **{key: result[key] for key in ("stopped", "failed", "findings") if key in result}}


def end_group() -> None:
    if os.getpgrp() == os.getpid():
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
        os.killpg(0, signal.SIGTERM)




@contextmanager
def scratch(directory: Path):
    parent = Path(tempfile.gettempdir()).resolve()
    if any((ancestor / ".git").exists() for ancestor in (parent, *parent.parents)):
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
    try:
        choice = providers.committed_choice("bare", I.ROOT)
        providers.require_offered("bare", choice)
    except providers.ChoiceRefused as error:
        return {"failed": [str(error)]}
    with I.accepting(directory):
        latest = I.read_json(directory / "status.json")
        I.write_json(directory / "status.json", {**latest, "bare_provider": choice["provider"]})
    content = (directory / SPEC_COPY).read_bytes()
    given, failed = None, []
    for attempt in range(1, ATTEMPTS + 1):
        try:
            if given is None:
                given = gather(root, name, status, content)
            with scratch(directory) as temporary:
                work = temporary / choice["provider"]
                work.mkdir()
                if choice["provider"] == "claude":
                    with open(directory / CLONES, "a", encoding="utf-8") as clones:
                        clones.write(f"{work.resolve()}\n")
                write_specs(work, given[1])
                made = copy_processed(records.main_checkout(root), work / PROCESSED)
                recorded = copy_fullauto(records.main_checkout(root), work / FULLAUTO, status)
                prompt = prompt_text(*given[0], processed=made, fullauto=recorded)
                (directory / "bare-brief.md").write_text(prompt, encoding="utf-8")
                answer = SESSIONS[choice["provider"]](work, prompt, TIMEOUT, choice=choice)
                I.write_json(directory / "bare-answer.json", answer)
                return answer
        except I.InvestigationEnding:
            raise
        except Exception as error:
            failed.append(f"attempt {attempt}: {error}")
    return {"failed": failed}




def gather(root: Path, name: str, status: dict, content: bytes) -> tuple[tuple[str, str, dict, dict], dict]:
    try:
        commit = I.selected_main(root)
    except (OSError, ValueError) as error:
        raise Failed(f"the selected main cannot be read: {error}") from error
    stands = {}
    files = specs(root, name, commit, stands)
    base = root if status.get("draft") else I.worktree_of(status)
    text = I.render_spec(content.decode("utf-8"), base, f"docs/specs/{name}.md", older=not status.get("draft"))
    return (status["spec"], text, files, stands), files


def prompt_text(spec: str, text: str, files: dict, stands: dict, *, processed: bool, fullauto: bool = False) -> str:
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
    if processed:
        held = ("Your working directory holds `processed`, a copy of the repository's `data/processed/`: text "
                "copies of material exchanged with people, one directory per date of the exchange, and other Specs "
                f"of the same system in {directories}. List, search and read them.\n\n")
    else:
        held = ("The repository holds no `data/processed/`. Your working directory holds other Specs of the same "
                f"system in {directories}. List, search and read them.\n\n")
    if fullauto:
        held += (f"Your working directory also holds `{FULLAUTO}`, a copy of the record of the score loop this Spec "
                 "belongs to: one text file for each experiment of the earlier rounds, with the candidate, the "
                 "commit, the reward's value and whether it was kept or closed, and the notes. A Spec of a later "
                 "round must cite these results in its Preconditions and, while the goal is unmet, hold at least "
                 "one candidate not closed before. List, search and read them.\n\n")
    return ("Review the current Spec supplied at the end of this prompt. " + held +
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
    for directory, entries in files.items():
        place = work / directory
        place.mkdir()
        for name, content in entries:
            with (place / name).open("xb") as stream:
                stream.write(content)


def copy_processed(main: Path, destination: Path) -> bool:
    source = main / PROCESSED_SOURCE
    if not source.is_dir():
        return False
    try:
        copy_tree(source, destination)
    except OSError as error:
        raise Failed(f"the copy of {PROCESSED_SOURCE}/ cannot be made: {error}") from error
    return True


def copy_fullauto(main: Path, destination: Path, status: dict) -> bool:
    import investigation_tools as tools
    held = tools.fullauto(status)
    if not held or not held.get("folder"):
        return False
    source = main / "docs/fullauto" / held["folder"]
    if not source.is_dir():
        return False
    try:
        copy_tree(source, destination)
    except OSError as error:
        raise Failed(f"the copy of docs/fullauto/{held['folder']}/ cannot be made: {error}") from error
    return True


def copy_tree(source: Path, destination: Path) -> None:
    destination.mkdir()
    with os.scandir(source) as entries:
        for entry in sorted(entries, key=lambda each: each.name):
            if entry.is_dir(follow_symlinks=False):
                copy_tree(Path(entry.path), destination / entry.name)
            elif entry.is_file(follow_symlinks=False):
                shutil.copyfile(entry.path, destination / entry.name, follow_symlinks=False)


def section(text: str, heading: str) -> str:
    from todo_v3 import header_positions

    headers = header_positions(text)
    for index, (found, _, body) in enumerate(headers):
        if found == heading:
            end = headers[index + 1][1] if index + 1 < len(headers) else len(text)
            return text[body:end].strip()
    return ""


def specs(root: Path, name: str, commit: str, linked_stands: dict) -> dict:
    try:
        main = main_files(root, commit, SPECS, ".md")
        row_files = main_files(root, commit, records.ROWS, ".json")
    except (OSError, ValueError) as error:
        raise Failed(f"the selected main cannot be read: {error}") from error
    rows = row_records(root, row_files)
    try:
        records.lanes(root)
        records.current_rows(root)
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise Failed(f"a row or lane record of the repository cannot be read: {error}") from error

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
            continue

    def order(file_name):
        at = adopted_at.get(f"{SPECS}/{file_name}")
        return at is not None, at or "", file_name

    given = {"adopted": [(each, adopted[each]) for each in sorted(adopted, key=order, reverse=True)],
             "drafts": sorted(drafts.items())}
    if linked := linked_specs(root, name, linked_stands):
        given["linked"] = linked
    return given


def linked_specs(root: Path, name: str, stands: dict) -> list:
    try:
        found = [other for other in links.partners(root, name) if isinstance(other, links.Foreign)]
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
            continue
    return sorted(linked.items())


def main_files(root: Path, commit: str, directory: str, ending: str) -> dict[str, bytes]:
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




def claude_argv(session: str, choice: dict) -> list:
    return ["claude", "-p", *providers.CLAUDE_ISOLATING, "--output-format", "json",
            "--json-schema", json.dumps(SCHEMA, separators=(",", ":")),
            "--model", choice["model"], "--effort", choice["effort"],
            "--tools", ",".join(TOOLS), "--allowedTools", *ALLOWED_TOOLS,
            "--permission-mode", "dontAsk", "--settings", json.dumps(flags.claude_role_settings()),
            "--session-id", session]


def answer_of(answer) -> dict:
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
    session = str(uuid.uuid4())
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


SESSIONS = {"claude": claude_session, "codex": codex_session}
