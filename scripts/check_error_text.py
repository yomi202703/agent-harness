#!/usr/bin/env python3

from __future__ import annotations

import ast
import itertools
import json
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
WORD = "\x00"
MAX_SHAPES = 64
BREAK = re.compile(r"(?:[.!?;]|──|—)\s+\S")


def tracked_python(root: Path) -> list[str]:
    listed = subprocess.run(["git", "-C", str(root), "ls-files", "-z"], check=True,
                            capture_output=True).stdout.decode().split("\0")
    paths = []
    for path in filter(None, listed):
        parts = Path(path).parts
        if parts[0] == "_dev" or "tests" in parts[:-1]:
            continue
        full = root / path
        if full.is_symlink() or not full.is_file():
            continue
        if path.endswith(".py"):
            paths.append(path)
        elif "." not in Path(path).name:
            with full.open("rb") as stream:
                first = stream.readline(200)
            if first.startswith(b"#!") and b"python" in first:
                paths.append(path)
    return paths




def _product(parts: list[list[str]]) -> list[str]:
    out = [""]
    for alternatives in parts:
        out = [a + b for a, b in itertools.product(out, alternatives)][:MAX_SHAPES]
    return out


def shapes(node: ast.AST) -> list[str]:
    if isinstance(node, ast.Constant):
        return [node.value] if isinstance(node.value, str) else [WORD]
    if isinstance(node, ast.JoinedStr):
        return _product([shapes(value) if isinstance(value, ast.Constant) else [WORD] for value in node.values])
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        return _product([shapes(node.left), shapes(node.right)])
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Mod):
        return shapes(node.left)
    if isinstance(node, ast.IfExp):
        return (shapes(node.body) + shapes(node.orelse))[:MAX_SHAPES]
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
        owner = node.func.value
        if node.func.attr == "format" and isinstance(owner, (ast.Constant, ast.JoinedStr)):
            return shapes(owner)
        if node.func.attr == "join" and isinstance(owner, ast.Constant) and isinstance(owner.value, str):
            return [WORD + owner.value + WORD]
    return [WORD]


def _stderr(node: ast.AST) -> bool:
    return (isinstance(node, ast.Attribute) and node.attr == "stderr") or (
        isinstance(node, ast.Name) and node.id == "stderr")


def _exit(func: ast.AST) -> bool:
    return (isinstance(func, ast.Attribute) and func.attr == "exit" and isinstance(func.value, ast.Name)
            and func.value.id in {"sys", "_sys"}) or (isinstance(func, ast.Name) and func.id == "exit")


def error_texts(tree: ast.AST) -> list[tuple[int, list[str]]]:
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Raise) and isinstance(node.exc, ast.Call) and node.exc.args:
            found.append((node.lineno, shapes(node.exc.args[0])))
        elif isinstance(node, ast.Call) and _exit(node.func) and node.args:
            found.append((node.lineno, shapes(node.args[0])))
        elif (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "print"
              and any(k.arg == "file" and _stderr(k.value) for k in node.keywords)):
            sep = next((k.value for k in node.keywords if k.arg == "sep"), None)
            joiner = ([sep.value] if isinstance(sep, ast.Constant) and isinstance(sep.value, str)
                      else [" "] if sep is None else [WORD])
            parts: list[list[str]] = []
            for index, arg in enumerate(node.args):
                if index:
                    parts.append(joiner)
                parts.append([WORD] if isinstance(arg, ast.Starred) else shapes(arg))
            found.append((node.lineno, _product(parts) if parts else [""]))
    return [(line, texts) for line, texts in found if any(text.replace(WORD, "").strip() for text in texts)]


def breaks(text: str) -> str | None:
    if "\n" in text or "\r" in text:
        return "holds a line break"
    match = BREAK.search(re.sub(r"`[^`\n]*`", "`q`", text))
    if match:
        return f"goes on after {match.group(0).split()[0]!r}"
    return None


def text_failures(path: str, tree: ast.AST) -> tuple[int, list[str]]:
    texts = error_texts(tree)
    failures = []
    for line, held in texts:
        for shape in held:
            why = breaks(shape)
            if why:
                shown = shape.replace(WORD, "{}")
                failures.append(f"{path}:{line}: error text {why}: {shown[:200]!r}")
                break
    return len(texts), failures




def _imports(tree: ast.AST) -> tuple[dict[str, str], dict[str, tuple[str, str]], set[str]]:
    modules, names, classes = {}, {}, set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                modules[alias.asname or alias.name.split(".")[0]] = alias.name if alias.asname else (
                    alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
            for alias in node.names:
                names[alias.asname or alias.name] = (node.module, alias.name)
        elif isinstance(node, ast.ClassDef):
            classes.add(node.name)
    return modules, names, classes


def _resolve(expr: ast.AST, path: str, imports) -> tuple[str, str] | None:
    modules, names, classes = imports
    if isinstance(expr, ast.Name):
        if expr.id in classes:
            return f"file:{path}", expr.id
        return names.get(expr.id)
    if isinstance(expr, ast.Attribute) and isinstance(expr.value, ast.Name) and expr.value.id in modules:
        return modules[expr.value.id], expr.attr
    return None


SETTINGS = ("suggest_on_error", "color")


def parser_names(trees: list[ast.AST]) -> set[str]:
    classes = [(node.name, {base.attr if isinstance(base, ast.Attribute) else getattr(base, "id", "")
                            for base in node.bases})
               for tree in trees for node in ast.walk(tree) if isinstance(node, ast.ClassDef)]
    names: set[str] = set()
    grown = True
    while grown:
        grown = False
        for name, bases in classes:
            if name not in names and any(base.endswith("Parser") or base in names for base in bases):
                names.add(name)
                grown = True
    return names


def _scope(scope: ast.AST):
    stack = list(ast.iter_child_nodes(scope))
    while stack:
        node = stack.pop()
        yield node
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef)):
            stack.extend(ast.iter_child_nodes(node))


def _assigned(tree: ast.AST) -> dict[int, list]:
    found: dict[int, list] = {}
    for scope in ast.walk(tree):
        if not isinstance(scope, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        binds, sets = [], []
        for node in _scope(scope):
            if isinstance(node, (ast.Assign, ast.AnnAssign)):
                targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                for target in targets:
                    if isinstance(target, ast.Name):
                        binds.append((node.lineno, target.id, node.value))
                    elif (isinstance(target, ast.Attribute) and target.attr in SETTINGS
                          and isinstance(target.value, ast.Name)):
                        sets.append((node.lineno, target.value.id, target.attr, node.value))
        for line, name, value in binds:
            if not isinstance(value, ast.Call):
                continue
            until = min((other for other, again, _ in binds if again == name and other > line), default=None)
            found[id(value)] = [(attr, held) for at, who, attr, held in sorted(sets, key=lambda each: each[0])
                                if who == name and at > line and (until is None or at < until)]
    return found


def _last_name(callee: ast.AST) -> str:
    return callee.attr if isinstance(callee, ast.Attribute) else callee.id if isinstance(callee, ast.Name) else ""


def parser_calls(path: str, tree: ast.AST, names: set[str] = frozenset()):
    imports = _imports(tree)
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        last = _last_name(node.func)
        target = _resolve(node.func, path, imports) if last else None
        named = {last, target[1] if target else ""}
        if (any(name.endswith("Parser") or name in names for name in named if name)
                and (target is not None or last.endswith("ArgumentParser"))):
            yield node, target, named


def parser_sites(path: str, tree: ast.AST, names: set[str] = frozenset()) -> list[tuple]:
    imports = _imports(tree)
    assigned = _assigned(tree)
    subparsers = any(isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                     and node.func.attr == "add_subparsers" for node in ast.walk(tree))
    sites = []
    for node, target, _ in parser_calls(path, tree, names):
        given = [(k.arg, k.value) for k in node.keywords if k.arg in SETTINGS]
        kwargs, later, unread = {}, [], []
        for attr, value in given + assigned.get(id(node), []):
            if not (isinstance(value, ast.Constant) and isinstance(value.value, bool)):
                unread.append(attr)
            elif (attr, value) in given:
                kwargs[attr] = value.value
            else:
                later.append([attr, value.value])
        settings = json.dumps({"kwargs": kwargs, "set": later, "sub": subparsers, "unread": unread},
                              sort_keys=True)
        sites.append((node.lineno, f"parser {ast.unparse(node.func)}", target, settings))
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and _last_name(node.func) == "add_subparsers":
            given = next((k.value for k in node.keywords if k.arg == "parser_class"), None)
            if given is not None:
                settings = json.dumps({"kwargs": {}, "set": [], "sub": True, "unread": []}, sort_keys=True)
                sites.append((node.lineno, f"subparsers of {ast.unparse(given)}",
                              _resolve(given, path, imports), settings))
    return sites


PROBE = r'''
import argparse, contextlib, importlib, importlib.util, io, json, sys
from pathlib import Path

root, path, module, attribute, settings = sys.argv[1:6]
settings = json.loads(settings)
here = (Path(root) / path).parent
sys.path[:0] = [str(here), str(Path(root) / "scripts"), str(Path(root))]
if module.startswith("file:"):
    spec = importlib.util.spec_from_file_location("_error_text_probe", Path(root) / module[5:])
    loaded = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = loaded
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        spec.loader.exec_module(loaded)
else:
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        loaded = importlib.import_module(module)
cls = getattr(loaded, attribute)
if not (isinstance(cls, type) and issubclass(cls, argparse.ArgumentParser)):
    print("ERROR-TEXT-PROBE " + json.dumps({"parser": [], "subparser": []}))
    raise SystemExit(0)
knows = hasattr(argparse.ArgumentParser(), "suggest_on_error") and hasattr(argparse.ArgumentParser(), "color")


def judge(parser):
    wrong = []
    if knows and parser.suggest_on_error is not True:
        wrong.append("suggest_on_error is not true")
    if knows and parser.color is not False:
        wrong.append("color is not false")
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            parser.error("error-text probe message")
        except SystemExit as stop:
            code = stop.code
        else:
            code = None
    err, out = err.getvalue(), out.getvalue()
    if code in (None, 0):
        wrong.append("a wrong command line does not end the run with an error")
    if err.count("\n") != 1 or not err.endswith("\n"):
        wrong.append(f"a wrong command line prints {err.count(chr(10))} lines on stderr, not one")
    if "error-text probe message" not in err or Path(parser.prog).stem.split()[0] not in err:
        wrong.append("the stderr line does not hold the program's name and the message")
    if parser.format_usage().strip() in err + out:
        wrong.append("a wrong command line prints usage text")
    if out.count("\n") > 1:
        wrong.append("a wrong command line prints more than one line on stdout")
    return wrong


main = cls(prog="error-text-probe", **(settings["kwargs"] if knows else {}))
for name, value in settings["set"]:
    setattr(main, name, value)
found = {"parser": judge(main), "subparser": []}
if not settings["sub"]:
    print("ERROR-TEXT-PROBE " + json.dumps(found))
    raise SystemExit(0)
try:
    sub = main.add_subparsers(dest="error_text_probe").add_parser("sub")
except Exception as error:
    found["subparser"] = [f"no subparser can be made: {type(error).__name__}"]
else:
    found["subparser"] = judge(sub)
print("ERROR-TEXT-PROBE " + json.dumps(found))
'''


def probe(root: Path, key: tuple[str, str, str, str]) -> list[str]:
    path, module, attribute, settings = key
    done = subprocess.run([sys.executable, "-I", "-c", PROBE, str(root), path, module, attribute, settings],
                          cwd=root, capture_output=True, text=True, timeout=120, stdin=subprocess.DEVNULL)
    marked = [line for line in done.stdout.splitlines() if line.startswith("ERROR-TEXT-PROBE ")]
    if not marked:
        last = (done.stderr.strip().splitlines() or ["no output"])[-1]
        return [f"its class cannot be built by itself: {last}"]
    found = json.loads(marked[-1].split(" ", 1)[1])
    return [f"{which}: {wrong}" for which in ("parser", "subparser") for wrong in found[which]]


def parser_failures(root: Path, sites: list[tuple], jobs: int) -> list[str]:
    def key(path, target, settings):
        where = path if target[0].startswith("file:") else str(Path(path).parent / "_")
        return (where, *target, settings)

    keys = sorted({key(path, target, settings) for path, _, _, target, settings in sites if target is not None})
    with ThreadPoolExecutor(max_workers=jobs) as pool:
        verdicts = dict(zip(keys, pool.map(lambda each: probe(root, each), keys)))
    failures = []
    for path, line, what, target, settings in sites:
        if target is None:
            failures.append(f"{path}:{line}: {what} names a class this check cannot follow through the "
                            "file's imports, so it cannot be read as built")
            continue
        unread = json.loads(settings)["unread"]
        if unread:
            failures.append(f"{path}:{line}: {what} is given {' and '.join(unread)} as a value this check "
                            "cannot read, so give it as True or False")
            continue
        if verdicts[key(path, target, settings)]:
            failures.append(f"{path}:{line}: {what} breaks docs/specs/error-text.md item 7, as its "
                            + ", its ".join(verdicts[key(path, target, settings)]))
    return failures


def check(root: Path, jobs: int = 8) -> tuple[int, int, list[str]]:
    texts, failures, trees = 0, [], {}
    for path in tracked_python(root):
        try:
            trees[path] = ast.parse((root / path).read_text(encoding="utf-8"), filename=path)
        except (SyntaxError, UnicodeDecodeError) as error:
            failures.append(f"{path}:{getattr(error, 'lineno', 0) or 0}: cannot be read as Python: {error}")
            continue
        count, found = text_failures(path, trees[path])
        texts += count
        failures += found
    names = parser_names(list(trees.values()))
    sites = [(path, *site) for path, tree in trees.items() for site in parser_sites(path, tree, names)]
    failures += parser_failures(root, sites, jobs)
    return texts, len(sites), failures


def main(argv: list[str] | None = None) -> int:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from one_line_parser import OneLineParser
    parser = OneLineParser()
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--jobs", type=int, default=8)
    args = parser.parse_args(argv)
    texts, sites, failures = check(args.root.resolve(), max(1, args.jobs))
    for failure in failures:
        print(failure)
    if failures:
        print(f"error-text: {len(failures)} failure(s)", file=sys.stderr)
        return 1
    print(f"error-text: {texts} error texts and {sites} parsers hold docs/specs/error-text.md")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
