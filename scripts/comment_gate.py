#!/usr/bin/env python3
from __future__ import annotations

import ast
import subprocess
import sys
import tokenize
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import remove_comments as finders
import repo_policy
from check_error_text import parser_calls, parser_names
from one_line_parser import OneLineParser

BLOB_MODES = {"100644", "100755"}
PROGRAM = "comment-gate"


class Unjudgeable(Exception):
    pass


def git(root: Path, *args: str, data: bytes | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(root), *args], input=data, capture_output=True)


def failure(done: subprocess.CompletedProcess) -> str:
    return " ".join(done.stderr.decode("utf-8", "replace").split()) or f"exit status {done.returncode}"


def default_base(root: Path) -> str:
    try:
        ref = repo_policy.selected_main_ref(repo_policy.settings(root, required=True))
    except repo_policy.PolicyError as error:
        raise Unjudgeable(str(error)) from None
    done = git(root, "merge-base", "HEAD", ref)
    if done.returncode or not done.stdout.strip():
        raise Unjudgeable(f"no merge base of HEAD and {ref}: {failure(done)}")
    return done.stdout.decode().strip()


def resolve(root: Path, rev: str) -> str:
    done = git(root, "rev-parse", "--verify", "--quiet", f"{rev}^{{commit}}")
    if done.returncode or not done.stdout.strip():
        raise Unjudgeable(f"{rev} is not a commit of {root}")
    return done.stdout.decode().strip()


def read_blobs(root: Path, shas: list[str]) -> dict[str, bytes]:
    if not shas:
        return {}
    done = git(root, "cat-file", "--batch", data="".join(f"{sha}\n" for sha in shas).encode())
    if done.returncode:
        raise Unjudgeable(f"git cat-file: {failure(done)}")
    blobs, out, at = {}, done.stdout, 0
    for sha in shas:
        end = out.index(b"\n", at)
        size = int(out[at:end].split()[2])
        blobs[sha] = out[end + 1:end + 1 + size]
        at = end + 2 + size
    return blobs


def files_at(root: Path, rev: str) -> dict[str, tuple[str, bytes]]:
    done = git(root, "ls-tree", "-r", "-z", rev)
    if done.returncode:
        raise Unjudgeable(f"git ls-tree {rev}: {failure(done)}")
    entries = {}
    for line in filter(None, done.stdout.decode("utf-8", "surrogateescape").split("\0")):
        head, path = line.split("\t", 1)
        mode, _, sha = head.split(" ")
        if mode in BLOB_MODES and not path.startswith("_dev/"):
            entries[path] = sha
    blobs = read_blobs(root, sorted(set(entries.values())))
    found = {}
    for path, sha in entries.items():
        kind = finders.covered_kind(path, blobs[sha][:512].split(b"\n", 1)[0])
        if kind:
            found[path] = (kind, blobs[sha])
    return found


def files_now(root: Path) -> dict[str, tuple[str, bytes]]:
    return {path: (kind, (root / path).read_bytes()) for path, kind in finders.covered_files(root).items()}


def names_prose(path: str, tree: ast.Module, names) -> bool:
    return (any(isinstance(node, ast.Call)
                and (any(keyword.arg in finders.PROSE_KEYWORDS for keyword in node.keywords)
                     or (isinstance(node.func, ast.Attribute) and node.func.attr in finders.PARSER_METHODS))
                for node in ast.walk(tree))
            or next(parser_calls(path, tree, names()), None) is not None)


def python_items(path: str, source: finders.Source, parsers, names) -> list[tuple]:
    try:
        tokens = finders.python_tokens(source)
    except (tokenize.TokenError, SyntaxError) as error:
        raise finders.Refused(f"does not parse: {finders.one_line(error)}") from None
    items = [("comment", string.rstrip("\r\n"), row) for _, string, _, _, row, _ in
             finders.python_comments(source, tokens)]
    for node in finders.docstring_nodes(source.tree):
        items.append(("docstring", node.body[0].value.value, node.body[0].lineno))
    for _, keywords in (parsers().prose_calls(path) if names_prose(path, source.tree, names) else ()):
        for keyword in keywords:
            value = keyword.value
            text = value.value if isinstance(value, ast.Constant) and isinstance(value.value, str) \
                else ast.unparse(value)
            items.append((keyword.arg, text, keyword.lineno))
    return items


def shell_items(data: bytes, dialect: str) -> list[tuple]:
    tree = finders.shell_tree(data, dialect)
    return [("comment", comment.decode("utf-8", "replace"), data[:start].count(b"\n") + 1)
            for start, comment in finders.shell_comment_texts(data, tree)]


def read_items(files: dict[str, tuple[str, bytes]], judged: set[str]) -> tuple[dict, dict]:
    items, problems = {}, {}
    sources = {}
    for path, (kind, data) in files.items():
        if kind == "python":
            try:
                sources[path] = finders.Source(data)
            except finders.Refused as why:
                if path in judged:
                    problems[path] = why
    wanted = [path for path in judged if path in files]
    built, classes = [], []

    def parsers() -> finders.Parsers:
        if not built:
            built.append(finders.Parsers({name: source.tree for name, source in sources.items()}))
        return built[0]

    def names() -> set[str]:
        if not classes:
            classes.append(parser_names([source.tree for source in sources.values()]))
        return classes[0]

    for path in sorted(wanted):
        kind, data = files[path]
        if path in problems:
            continue
        try:
            if kind == "python":
                items[path] = python_items(path, sources[path], parsers, names)
            else:
                items[path] = shell_items(data, kind)
        except finders.Refused as why:
            problems[path] = why
    return items, problems


def judge(root: Path, base: str, skips: list[str]) -> int:
    before, after = files_at(root, base), files_now(root)
    judged = {path for path in before.keys() | after.keys() if not finders.skipped(path, skips)
              and (before.get(path, (None, None))[1] != after.get(path, (None, None))[1])}
    if any(files[path][0] != "python" for files in (before, after) for path in judged if path in files):
        problem = finders.shfmt_problem()
        if problem:
            raise Unjudgeable(problem)
    old, _ = read_items(before, judged)
    new, problems = read_items(after, judged)
    held = Counter((kind, text) for found in old.values() for kind, text, _ in found)
    now = Counter((kind, text) for found in new.values() for kind, text, _ in found)
    failed = False
    for path in sorted(problems):
        why = problems[path]
        where = path if why.line is None else f"{path}:{why.line}"
        print(f"{PROGRAM}: {where} cannot be judged because it {why}", file=sys.stderr)
        failed = True
    for path in sorted(new):
        for kind, text, line in sorted(new[path], key=lambda item: (item[2], item[0])):
            if now[(kind, text)] > held[(kind, text)]:
                print(f"{path}:{line}: {kind}")
                failed = True
    return 1 if failed else 0


def main(argv: list[str] | None = None) -> int:
    parser = OneLineParser()
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--base")
    parser.add_argument("--skip", action="append", default=[], metavar="PATH")
    args = parser.parse_args(argv)
    root = args.root.resolve()
    try:
        skips = [Path(skip).as_posix() if not Path(skip).is_absolute()
                 else Path(skip).resolve().relative_to(root).as_posix() for skip in args.skip]
    except ValueError as error:
        print(f"{PROGRAM}: {error}", file=sys.stderr)
        return 1
    try:
        base = resolve(root, args.base) if args.base else default_base(root)
        return judge(root, base, skips)
    except Unjudgeable as why:
        print(f"{PROGRAM}: {why}", file=sys.stderr)
        return 1
    except (OSError, subprocess.CalledProcessError) as why:
        print(f"{PROGRAM}: {finders.one_line(why)}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
