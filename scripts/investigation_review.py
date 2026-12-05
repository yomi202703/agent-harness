"""What one review of an investigation is given (docs/specs/bare-specs.md):
the adopted Specs and the drafts the reviewer's working directory holds, and
the prompt, which for a doubting review also asks to doubt the Spec's premises.

`investigate.py bare` sends it, and `state checking` compares its hash with the
one of the last completed review. Nothing here writes anything.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import subprocess
from typing import NamedTuple

import bare as barecheck
import investigate as I
import investigation_links as links
import investigation_states as states
import records

SPECS = "docs/specs"


class Given(NamedTuple):
    prompt: str
    files: dict  # {directory: [(file name, content)]}, in the order the prompt lists them.
    sha256: str  # Of the prompt and the files.
    aim: str | None  # The text under `## Aim` of a doubting review, else None.


def given(directory: Path, spec: str, content: bytes) -> Given:
    """What a review of CONTENT, the Spec of the investigation at DIRECTORY,
    started now would be given. Raises barecheck.Failed, naming what could not
    be read."""
    # The investigation's directory is `_dev/explore/NAME` of the main checkout.
    root, name = directory.parents[2], directory.name
    files = specs(root, name)
    text = content.decode("utf-8")
    doubting_reviews = [entry for entry in states.history(directory) if "aim" in entry]
    aim = section(text, "Aim")
    if doubting_reviews and doubting_reviews[-1]["aim"] == aim:
        aim = None
    earlier = [sentence for entry in doubting_reviews
               for sentence in states.sentences(entry.get("findings") or [])] if aim is not None else []
    prompt = barecheck.investigation_prompt(spec, text, I.SPEC_RULES, files,
                                            doubting=aim is not None, earlier=earlier)
    held = [[f"{place}/{each}", hashlib.sha256(data).hexdigest()]
            for place, entries in files.items() for each, data in entries]
    return Given(prompt, files, hashlib.sha256(json.dumps([prompt, held]).encode()).hexdigest(), aim)


def section(text: str, heading: str) -> str:
    """The text under `## HEADING`, stripped; "" when there is none."""
    from todo_v3 import header_positions

    headers = header_positions(text)
    for index, (found, _, body) in enumerate(headers):
        if found == heading:
            end = headers[index + 1][1] if index + 1 < len(headers) else len(text)
            return text[body:end].strip()
    return ""


def specs(root: Path, name: str) -> dict:
    """The Specs the review of investigation NAME reads (items 1 and 2):
    `adopted`, the one adopted last first, and `drafts`."""
    try:
        commit = I.selected_main(root)
        main = main_files(root, commit, SPECS, ".md")
        row_files = main_files(root, commit, records.ROWS, ".json")
    except (OSError, ValueError) as error:
        raise barecheck.Failed(f"the selected main cannot be read: {error}") from error
    rows = row_records(root, row_files)
    # Read here, so that a record of the repository that cannot be read fails
    # the attempt and does not leave out the investigation it is read for.
    try:
        records.lanes(root)
        records.current_rows(root)
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise barecheck.Failed(f"a row or lane record of the repository cannot be read: {error}") from error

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
            raise barecheck.Failed(f"a row or lane record of the repository cannot be read: {error}") from error
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            continue  # A file of its own cannot be read.

    def order(file_name):
        # A Spec no row record names was adopted before all others.
        at = adopted_at.get(f"{SPECS}/{file_name}")
        return at is not None, at or "", file_name

    return {"adopted": [(each, adopted[each]) for each in sorted(adopted, key=order, reverse=True)],
            "drafts": sorted(drafts.items())}


def main_files(root: Path, commit: str, directory: str, ending: str) -> dict[str, bytes]:
    """The files directly in DIRECTORY of COMMIT whose name ends with ENDING.
    Only git commands that harness/git-guard/git lists everywhere are used."""
    env = {k: v for k, v in os.environ.items()
           if k not in ("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE", "GIT_OBJECT_DIRECTORY")}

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
    """The row records of item 1 by file name: MAIN, those of the selected
    main, and those the main checkout keeps under records.STORE."""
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
        raise barecheck.Failed(f"the row record {what} cannot be read: {error}") from error
    return found
