#!/usr/bin/env python3
from __future__ import annotations

import ast
import codecs
import io
import json
import re
import subprocess
import sys
import tokenize
import warnings
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_error_text import parser_calls, parser_names
from one_line_parser import OneLineParser


SHFMT_MINIMUM = (3, 15, 0)
DIALECTS = {"sh": "posix", "bash": "bash", "zsh": "zsh"}
SHELLS = {"posix": "sh", "bash": "bash", "zsh": "zsh"}
PARSER_METHODS = {"add_argument", "add_argument_group", "add_mutually_exclusive_group", "add_parser",
                  "add_subparsers"}
PROSE_KEYWORDS = {"description", "help"}
PARSER_TYPES = {"ArgumentParser", "_SubParsersAction", "_ArgumentGroup", "_MutuallyExclusiveGroup"}
FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)
SCOPES = (*FUNCTIONS, ast.Lambda, ast.ClassDef)
QUOTED_MARK = re.compile(r"['\"`]leak-ok['\"`]")
BLANK_TOKENS = {tokenize.NL, tokenize.NEWLINE, tokenize.COMMENT, tokenize.INDENT, tokenize.DEDENT}
FIELD_STRING_STARTS = {getattr(tokenize, name) for name in ("FSTRING_START", "TSTRING_START")
                       if hasattr(tokenize, name)}
FIELD_STRING_ENDS = {getattr(tokenize, name) for name in ("FSTRING_END", "TSTRING_END")
                     if hasattr(tokenize, name)}


class Refused(Exception):
    def __init__(self, reason: str, line: int | None = None):
        super().__init__(reason)
        self.line = line


class Edit:
    def __init__(self, start: int, end: int, new: bytes = b"", in_field: bool = False):
        self.start, self.end, self.new, self.in_field = start, end, new, in_field


def interpreter(first_line: bytes) -> str | None:
    if not first_line.startswith(b"#!"):
        return None
    words = first_line[2:].decode("utf-8", "replace").split()
    if words and Path(words[0]).name == "env":
        words = [word[2:] if word.startswith("-S") else word for word in words[1:]]
        words = [word for word in words if word and not word.startswith("-") and "=" not in word]
    if not words:
        return None
    name = Path(words[0]).name
    if re.fullmatch(r"python[0-9.]*", name):
        return "python"
    return name if name in DIALECTS else None


def covered_files(root: Path) -> dict[str, str]:
    listed = subprocess.run(["git", "-C", str(root), "ls-files", "-z"], check=True,
                            capture_output=True).stdout.decode("utf-8", "surrogateescape").split("\0")
    found = {}
    for path in filter(None, listed):
        full = root / path
        if path.startswith("_dev/") or full.is_symlink() or not full.is_file():
            continue
        with full.open("rb") as stream:
            kind = covered_kind(path, stream.readline(512))
        if kind:
            found[path] = kind
    return found


def covered_kind(path: str, first_line: bytes) -> str | None:
    named = interpreter(first_line)
    if path.endswith(".py") or named == "python":
        return "python"
    if path.endswith(".sh") or named:
        return DIALECTS.get(named, "bash")
    return None


def line_starts(data: bytes) -> list[int]:
    starts = [0]
    for line in data.splitlines(keepends=True):
        starts.append(starts[-1] + len(line))
    return starts


class Source:
    def __init__(self, data: bytes):
        try:
            encoding = tokenize.detect_encoding(io.BytesIO(data).readline)[0]
            name = codecs.lookup(encoding).name
        except (SyntaxError, LookupError, UnicodeDecodeError) as error:
            raise Refused(f"does not parse: {one_line(error)}") from None
        if name not in ("utf-8", "utf-8-sig"):
            raise Refused(f"is encoded as {encoding}, not UTF-8")
        self.data = data
        self.skipped = len(codecs.BOM_UTF8) if data.startswith(codecs.BOM_UTF8) else 0
        body = data[self.skipped:]
        self.lines = body.splitlines()
        self.starts = [start + self.skipped for start in line_starts(body)]
        self.tree = parse_python(data)
        self.text = "".join(line.decode("utf-8") + "\n" for line in self.lines)

    def at(self, row: int, column: int) -> int:
        return self.starts[row - 1] + column

    def at_character(self, row: int, column: int) -> int:
        if row > len(self.lines):
            return len(self.data)
        line = self.lines[row - 1]
        if line.isascii():
            return self.at(row, min(column, len(line)))
        return self.at(row, len(line.decode("utf-8")[:column].encode("utf-8")))

    def start_of(self, node: ast.AST) -> int:
        return self.at(node.lineno, node.col_offset)

    def end_of(self, node: ast.AST) -> int:
        return self.at(node.end_lineno, node.end_col_offset)


def one_line(error: object) -> str:
    return " ".join(str(error).split())


def parse_python(data: bytes) -> ast.Module:
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            compile(data, "<source>", "exec", dont_inherit=True)
            return compile(data, "<source>", "exec", flags=ast.PyCF_ONLY_AST, dont_inherit=True)
    except (SyntaxError, ValueError, UnicodeDecodeError, RecursionError) as error:
        raise Refused(f"does not parse: {one_line(error)}", getattr(error, "lineno", None)) from None


class Module:
    def __init__(self, path: str, tree: ast.Module):
        self.path, self.tree = path, tree
        self.scope_of: dict[int, ast.AST] = {}
        self.outer: dict[ast.AST, ast.AST | None] = {tree: None}
        self.bound: dict[ast.AST, set[str]] = {tree: set()}
        self.functions: dict[ast.AST, dict[str, list]] = {tree: {}}
        self.imported: dict[str, tuple[str, str | None, int]] = {}
        self.declared: dict[ast.AST, set[str]] = {tree: set()}
        self._visit(tree, tree)

    def _visit(self, node: ast.AST, scope: ast.AST) -> None:
        for child in ast.iter_child_nodes(node):
            self.scope_of[id(child)] = scope
            if isinstance(child, FUNCTIONS):
                self.functions[scope].setdefault(child.name, []).append(child)
            if isinstance(child, (*FUNCTIONS, ast.ClassDef)):
                self.bound[scope].add(child.name)
            elif isinstance(child, ast.Name) and isinstance(child.ctx, ast.Store):
                self.bound[scope].add(child.id)
            elif isinstance(child, ast.arg):
                self.bound[scope].add(child.arg)
            elif isinstance(child, ast.Import):
                for alias in child.names:
                    name = alias.asname or alias.name.split(".")[0]
                    self.imported[name] = (alias.name if alias.asname else name, None, 0)
                    self.bound[scope].add(name)
            elif isinstance(child, ast.ImportFrom):
                for alias in child.names:
                    name = alias.asname or alias.name
                    self.imported[name] = (child.module or "", alias.name, child.level)
                    self.bound[scope].add(name)
            elif isinstance(child, (ast.Global, ast.Nonlocal)):
                self.declared[scope].update(child.names)
            if isinstance(child, SCOPES):
                self.outer[child] = scope
                self.bound[child] = set()
                self.functions[child] = {}
                self.declared[child] = set()
                self._visit(child, child)
            else:
                self._visit(child, scope)
        if node is scope:
            self.bound[node] -= self.declared[node]

    def holder(self, name: str, scope: ast.AST) -> ast.AST:
        current = scope
        while current is not None:
            if name in self.bound[current] and (current is scope or not isinstance(current, ast.ClassDef)):
                return current
            current = self.outer[current]
        return self.tree

    def enclosing_class(self, scope: ast.AST) -> ast.ClassDef | None:
        while scope is not None and not isinstance(scope, ast.ClassDef):
            scope = self.outer[scope]
        return scope

    def is_suppress(self, value: ast.AST) -> bool:
        if isinstance(value, ast.Attribute) and value.attr == "SUPPRESS" and isinstance(value.value, ast.Name):
            return self.imported.get(value.value.id, ("", None, 0))[0] == "argparse"
        return isinstance(value, ast.Name) and self.imported.get(value.id) == ("argparse", "SUPPRESS", 0)


def argparse_classes(trees: list[ast.AST], candidates: set[str]) -> set[str]:
    classes = [(node.name, {base.attr if isinstance(base, ast.Attribute) else getattr(base, "id", "")
                            for base in node.bases})
               for tree in trees for node in ast.walk(tree) if isinstance(node, ast.ClassDef)]
    found: set[str] = set()
    while True:
        more = {name for name, bases in classes if name in candidates and name not in found
                and any(base.endswith("ArgumentParser") or base in found for base in bases)}
        if not more:
            return found
        found |= more


class Parsers:
    def __init__(self, trees: dict[str, ast.Module]):
        self.modules = {path: Module(path, tree) for path, tree in trees.items()}
        names = parser_names(list(trees.values()))
        self.classes = argparse_classes(list(trees.values()), names)
        self.constructors = {
            id(node) for path, tree in trees.items() for node, _, called in parser_calls(path, tree, names)
            if any(name.endswith("ArgumentParser") or name in self.classes for name in called if name)}
        self.held: set[tuple] = set()
        self.flows: list[tuple] = []
        self.found: dict[tuple, list[Module]] = {}
        for module in self.modules.values():
            self._read(module)
        grown = True
        while grown:
            grown = False
            for module, keys, value, scope in self.flows:
                if not self.held.issuperset(keys) and self.is_parser(module, value, scope):
                    self.held.update(keys)
                    grown = True

    def _annotated(self, annotation: ast.AST | None) -> bool:
        if annotation is None:
            return False
        words = set(re.findall(r"\w+", ast.unparse(annotation)))
        return bool(words & (PARSER_TYPES | self.classes))

    def _keys(self, module: Module, target: ast.AST, scope: ast.AST) -> list[tuple]:
        if isinstance(target, (ast.Tuple, ast.List)):
            return [key for item in target.elts for key in self._keys(module, item, scope)]
        if isinstance(target, (ast.Starred, ast.Subscript)):
            return self._keys(module, target.value, scope)
        if isinstance(target, ast.Name):
            return [("name", id(module.holder(target.id, scope)), target.id)]
        if isinstance(target, ast.Attribute):
            base = target.value
            if isinstance(base, ast.Name) and base.id in ("self", "cls") and module.enclosing_class(scope):
                return [("member", id(module.enclosing_class(scope)), target.attr)]
            return [("attribute", *key, target.attr) for key in self._keys(module, base, scope)]
        return []

    def _flow(self, module: Module, target: ast.AST, value: ast.AST, scope: ast.AST) -> None:
        if (isinstance(target, (ast.Tuple, ast.List)) and isinstance(value, (ast.Tuple, ast.List))
                and len(target.elts) == len(value.elts)):
            for one, other in zip(target.elts, value.elts):
                self._flow(module, one, other, scope)
            return
        keys = self._keys(module, target, scope)
        if keys:
            self.flows.append((module, keys, value, scope))

    def _read(self, module: Module) -> None:
        for node in ast.walk(module.tree):
            scope = module.scope_of.get(id(node), module.tree)
            if isinstance(node, ast.Assign):
                for target in node.targets:
                    self._flow(module, target, node.value, scope)
            elif isinstance(node, ast.AnnAssign):
                if self._annotated(node.annotation):
                    self.held.update(self._keys(module, node.target, scope))
                if node.value is not None:
                    self._flow(module, node.target, node.value, scope)
            elif isinstance(node, ast.NamedExpr):
                self._flow(module, node.target, node.value, scope)
            elif isinstance(node, (ast.For, ast.AsyncFor, ast.comprehension)):
                self._flow(module, node.target, node.iter, scope)
            elif isinstance(node, ast.withitem) and node.optional_vars is not None:
                self._flow(module, node.optional_vars, node.context_expr, scope)
            elif isinstance(node, (ast.Return, ast.Yield)) and node.value is not None:
                if isinstance(scope, FUNCTIONS):
                    self.flows.append((module, [("returned", id(scope))], node.value, scope))
            elif isinstance(node, FUNCTIONS):
                self._read_function(module, node)
            elif isinstance(node, ast.Call):
                self._read_call(module, node, scope)

    def _read_function(self, module: Module, node: ast.AST) -> None:
        if self._annotated(node.returns):
            self.held.add(("returned", id(node)))
        given = node.args
        positional = given.posonlyargs + given.args
        for one in positional + given.kwonlyargs:
            if self._annotated(one.annotation):
                self.held.add(("name", id(node), one.arg))
        defaults = list(zip(positional[len(positional) - len(given.defaults):], given.defaults))
        defaults += [(one, value) for one, value in zip(given.kwonlyargs, given.kw_defaults) if value is not None]
        for one, value in defaults:
            self.flows.append((module, [("name", id(node), one.arg)], value, module.outer[node]))
        owner = module.outer[node]
        if isinstance(owner, ast.ClassDef) and owner.name in self.classes and positional:
            self.held.add(("name", id(node), positional[0].arg))

    def _read_call(self, module: Module, node: ast.Call, scope: ast.AST) -> None:
        if isinstance(node.func, ast.Attribute) and node.func.attr in ("append", "add", "insert", "extend"):
            keys = self._keys(module, node.func.value, scope)
            for value in node.args:
                self.flows.append((module, keys, value, scope))
        for owner, function, bound in self._callees(module, node, scope):
            positional = (function.args.posonlyargs + function.args.args)[bound:]
            for one, value in zip(positional, node.args):
                self.flows.append((module, [("name", id(function), one.arg)], value, scope))
            known = {one.arg for one in positional + function.args.kwonlyargs}
            for keyword in node.keywords:
                if keyword.arg in known:
                    self.flows.append((module, [("name", id(function), keyword.arg)], keyword.value, scope))

    def _files(self, module: Module, dotted: str, level: int) -> list[Module]:
        here = Path(module.path).parent
        key = (here, dotted, level)
        if key not in self.found:
            self.found[key] = self._find(here, dotted, level)
        return self.found[key]

    def _find(self, here: Path, dotted: str, level: int) -> list[Module]:
        parts = [part for part in dotted.split(".") if part]
        if level:
            base = here
            for _ in range(level - 1):
                base = base.parent
            wanted = base.joinpath(*parts)
            return [self.modules[path] for path in (f"{wanted}.py", str(wanted / "__init__.py"))
                    if path in self.modules]
        if not parts:
            return []
        suffix = "/".join(parts)
        found = [path for path in self.modules for end in (f"{suffix}.py", f"{suffix}/__init__.py")
                 if path == end or path.endswith("/" + end)]
        near = [path for path in found if Path(path).parent == here]
        return [self.modules[path] for path in near or found]

    def _callees(self, module: Module, node: ast.Call, scope: ast.AST) -> list[tuple]:
        func = node.func
        if isinstance(func, ast.Name):
            holder = module.holder(func.id, scope)
            if func.id in module.functions[holder]:
                return [(module, each, 0) for each in module.functions[holder][func.id]]
            source, name, level = module.imported.get(func.id, ("", None, 0))
            if name is None:
                return []
            return [(other, each, 0) for other in self._files(module, source, level)
                    for each in other.functions[other.tree].get(name, [])]
        if not (isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name)):
            return []
        base = func.value.id
        owner = module.enclosing_class(scope)
        if base in ("self", "cls") and owner:
            return [(module, each, 1) for each in module.functions[owner].get(func.attr, [])]
        if base not in module.imported:
            return []
        source, name, level = module.imported[base]
        dotted = source if name is None else f"{source}.{name}" if source else name
        return [(other, each, 0) for other in self._files(module, dotted, level)
                for each in other.functions[other.tree].get(func.attr, [])]

    def is_parser(self, module: Module, node: ast.AST, scope: ast.AST) -> bool:
        def holds(value):
            return value is not None and self.is_parser(module, value, scope)

        if isinstance(node, ast.Call):
            if id(node) in self.constructors:
                return True
            if isinstance(node.func, ast.Attribute):
                if node.func.attr in PARSER_METHODS | {"get", "pop", "values", "items"} and holds(node.func.value):
                    return True
                if node.func.attr == "setdefault" and (holds(node.func.value) or any(map(holds, node.args))):
                    return True
            if isinstance(node.func, ast.Name) and node.func.id in ("list", "tuple", "sorted", "zip", "enumerate"):
                return any(map(holds, node.args))
            return any(("returned", id(function)) in self.held
                       for _, function, _ in self._callees(module, node, scope))
        if isinstance(node, (ast.Name, ast.Attribute)):
            return any(key in self.held for key in self._keys(module, node, scope))
        if isinstance(node, (ast.Subscript, ast.Starred, ast.NamedExpr, ast.Await)):
            return holds(node.value)
        if isinstance(node, ast.IfExp):
            return holds(node.body) or holds(node.orelse)
        if isinstance(node, (ast.BoolOp, ast.Dict)):
            return any(map(holds, node.values))
        if isinstance(node, (ast.Tuple, ast.List, ast.Set)):
            return any(map(holds, node.elts))
        if isinstance(node, (ast.ListComp, ast.SetComp, ast.GeneratorExp)):
            return holds(node.elt)
        if isinstance(node, ast.DictComp):
            return holds(node.value)
        return False

    def prose_calls(self, path: str):
        module = self.modules[path]
        for node in ast.walk(module.tree):
            if not isinstance(node, ast.Call):
                continue
            scope = module.scope_of.get(id(node), module.tree)
            method = (node.func.attr if isinstance(node.func, ast.Attribute)
                      and node.func.attr in PARSER_METHODS
                      and self.is_parser(module, node.func.value, scope) else None)
            if method is None and id(node) not in self.constructors:
                continue
            place = 2 if id(node) in self.constructors else 1 if method == "add_argument_group" else None
            if (place is not None and len(node.args) > place
                    and not any(isinstance(each, ast.Starred) for each in node.args[:place + 1])):
                raise Refused("passes a parser description as a positional argument", node.args[place].lineno)
            removed = [keyword for keyword in node.keywords if keyword.arg in PROSE_KEYWORDS
                       and not (keyword.arg == "help" and module.is_suppress(keyword.value))]
            if removed:
                yield node, removed


def marked(comment: str) -> bool:
    return "leak-ok" in QUOTED_MARK.sub("", comment)


def refuse_mark(data: bytes, start: int, comment: bytes) -> None:
    before = data[:start]
    line_start = max(before.rfind(b"\n"), before.rfind(b"\r")) + 1
    if before[line_start:].strip() and marked(comment.decode("utf-8", "replace")):
        raise Refused("holds a leak-ok mark in a comment after code", len(before.splitlines()))


def python_tokens(source: Source) -> list[tuple]:
    tokens, depth = [], 0
    for token in tokenize.generate_tokens(io.StringIO(source.text).readline):
        if token.type in FIELD_STRING_STARTS:
            depth += 1
        elif token.type in FIELD_STRING_ENDS:
            depth -= 1
        tokens.append((token.type, token.string, source.at_character(*token.start),
                       source.at_character(*token.end), token.start[0], depth > 0))
    return tokens


def python_comments(source: Source, tokens: list[tuple]):
    for token in tokens:
        kind, string, start, _, row, _ = token
        if kind == tokenize.COMMENT and not (row == 1 and start == source.skipped and string.startswith("#!")):
            yield token


def comment_edits(source: Source, tokens: list[tuple]) -> list[Edit]:
    edits = []
    for _, string, start, _, _, in_field in python_comments(source, tokens):
        end = start + len(string.rstrip("\r\n").encode("utf-8"))
        refuse_mark(source.data, start, source.data[start:end])
        edits.append(Edit(start, end, in_field=in_field))
    return edits


def docstring_nodes(tree: ast.Module):
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, *FUNCTIONS)) and node.body and is_string(node.body[0]):
            yield node


def docstring_edits(source: Source, tokens: list[tuple]) -> list[Edit]:
    edits = []
    for node in docstring_nodes(source.tree):
        start, end = source.start_of(node.body[0]), source.end_of(node.body[0])
        alone = len(node.body) == 1 and not isinstance(node, ast.Module)
        if alone or (len(node.body) > 1 and is_string(node.body[1])):
            edits.append(Edit(start, end, b"pass"))
            continue
        following = next((token for token in tokens if token[2] >= end and token[0] != tokenize.COMMENT), None)
        if following and following[1] == ";":
            end = skip_spaces(source.data, following[3])
        edits.append(Edit(start, end))
    return edits


def is_string(statement: ast.stmt) -> bool:
    return (isinstance(statement, ast.Expr) and isinstance(statement.value, ast.Constant)
            and isinstance(statement.value.value, str))


def skip_spaces(data: bytes, at: int) -> int:
    while data[at:at + 1] in (b" ", b"\t"):
        at += 1
    return at


def keyword_edits(source: Source, tokens: list[tuple], call: ast.Call, removed: list) -> list[Edit]:
    items = sorted([*call.args, *call.keywords], key=source.start_of)
    code = [token for token in tokens if token[0] not in BLANK_TOKENS
            and source.end_of(call.func) <= token[2] < source.end_of(call)]
    commas = []
    for one, other in zip(items, items[1:]):
        commas.append(next(token for token in code if token[1] == ","
                           and source.end_of(one) <= token[2] < source.start_of(other)))
    trailing = next((token for token in code if token[1] == "," and token[2] >= source.end_of(items[-1])), None)
    gone = [item in removed for item in items]
    edits, first = [], 0
    while first < len(items):
        if not gone[first]:
            first += 1
            continue
        last = first
        while last + 1 < len(items) and gone[last + 1]:
            last += 1
        start, end = source.start_of(items[first]), source.end_of(items[last])
        if last + 1 < len(items):
            end = skip_spaces(source.data, commas[last][3])
        elif trailing:
            end = trailing[3]
            own_line = not source.data[source.starts[items[first].lineno - 1]:start].strip()
            closes_later = b"\n" in source.data[end:source.end_of(call)]
            if first and not (own_line and closes_later):
                start = commas[first - 1][2]
        elif first:
            start = commas[first - 1][2]
        edits.append(Edit(start, end))
        first = last + 1
    return edits


def rewrite_python(path: str, source: Source, parsers: Parsers) -> bytes:
    tokens = python_tokens(source)
    edits = comment_edits(source, tokens) + docstring_edits(source, tokens)
    for call, removed in parsers.prose_calls(path):
        edits += keyword_edits(source, tokens, call, removed)
    if not edits:
        return source.data
    new = apply(source.data, edits)
    parse_python(new)
    return new


def shell_tree(data: bytes, dialect: str) -> dict:
    done = subprocess.run(["shfmt", "--to-json", "-ln", dialect], input=data, capture_output=True)
    if done.returncode:
        raise Refused(f"does not parse: {one_line(done.stderr.decode('utf-8', 'replace'))}")
    return json.loads(done.stdout)


def check_shell(data: bytes, dialect: str) -> dict:
    tree = shell_tree(data, dialect)
    done = subprocess.run([SHELLS[dialect], "-n"], input=data, capture_output=True)
    if done.returncode:
        raise Refused(f"does not parse: {one_line(done.stderr.decode('utf-8', 'replace'))}")
    return tree


def shell_comments(node: object):
    if isinstance(node, dict):
        if isinstance(node.get("Hash"), dict):
            yield node["Hash"].get("Offset", 0), node["End"]["Offset"]
        for value in node.values():
            yield from shell_comments(value)
    elif isinstance(node, list):
        for value in node:
            yield from shell_comments(value)


def shell_comment_texts(data: bytes, tree: dict):
    for start, end in sorted(set(shell_comments(tree))):
        if start == 0 and data.startswith(b"#!"):
            continue
        comment = data[start:end].rstrip(b"\r\n")
        if not comment.startswith(b"#"):
            raise Refused("holds a comment shfmt places where no `#` stands", len(data[:start].splitlines()) + 1)
        yield start, comment


def rewrite_shell(data: bytes, dialect: str) -> bytes:
    edits = []
    for start, comment in shell_comment_texts(data, check_shell(data, dialect)):
        refuse_mark(data, start, comment)
        edits.append(Edit(start, start + len(comment)))
    if not edits:
        return data
    new = apply(data, edits)
    check_shell(new, dialect)
    return new


def merged(edits: list[Edit]) -> list[Edit]:
    found: list[Edit] = []
    for edit in sorted(edits, key=lambda each: (each.start, -each.end)):
        if found and edit.start < found[-1].end:
            last = found[-1]
            last.end = max(last.end, edit.end)
            last.in_field = last.in_field or edit.in_field
        else:
            found.append(Edit(edit.start, edit.end, edit.new, edit.in_field))
    return found


def continues(line: bytes) -> bool:
    return (len(line) - len(line.rstrip(b"\\"))) % 2 == 1


def apply(data: bytes, edits: list[Edit]) -> bytes:
    pieces, points, done, length = [], [], 0, 0
    for edit in merged(edits):
        kept = data[done:edit.start]
        pieces += [kept, edit.new]
        length += len(kept)
        points.append((length, length + len(edit.new), edit.in_field))
        length += len(edit.new)
        done = edit.end
    pieces.append(data[done:])
    text = b"".join(pieces)
    out, offset, before, index = [], 0, b"", 0
    for line in text.splitlines(keepends=True):
        content = line.rstrip(b"\r\n")
        ending = line[len(content):]
        bom = codecs.BOM_UTF8 if offset == 0 and content.startswith(codecs.BOM_UTF8) else b""
        here = []
        while index < len(points) and points[index][0] <= offset + len(content):
            here.append(points[index])
            index += 1
        if here:
            in_field = any(point[2] for point in here)
            cut = here[-1][1] - offset
            if not content[len(bom):].strip():
                if not (continues(before) or in_field):
                    out.append(bom)
                    offset += len(line)
                    continue
                content = bom
            elif not in_field and not content[cut:].strip():
                shorter = content[:cut].rstrip()
                if continues(shorter) and len(shorter) < len(content):
                    shorter = content[:len(shorter) + 1]
                content = shorter
        out.append(content + ending)
        before = content
        offset += len(line)
    return b"".join(out)


def shfmt_problem() -> str | None:
    try:
        done = subprocess.run(["shfmt", "--version"], capture_output=True, text=True)
    except FileNotFoundError:
        return "shfmt is not on PATH, so install shfmt 3.15.0 or newer"
    found = re.search(r"(\d+)\.(\d+)\.(\d+)", done.stdout)
    if done.returncode or not found or tuple(map(int, found.groups())) < SHFMT_MINIMUM:
        return f"shfmt on PATH is `{one_line(done.stdout) or 'unreadable'}`, older than 3.15.0"
    return None


def skipped(path: str, skips: list[str]) -> bool:
    return any(skip == "." or path == skip or path.startswith(skip + "/") for skip in skips)


def run(root: Path, skips: list[str]) -> int:
    kinds = covered_files(root)
    sources, refused = {}, {}
    for path, kind in kinds.items():
        if kind == "python":
            try:
                sources[path] = Source((root / path).read_bytes())
            except Refused as why:
                refused[path] = why
    parsers = Parsers({path: source.tree for path, source in sources.items()})
    failed = False
    for path, kind in kinds.items():
        if skipped(path, skips):
            continue
        try:
            if path in refused:
                raise refused[path]
            old = (root / path).read_bytes()
            new = rewrite_python(path, sources[path], parsers) if kind == "python" else rewrite_shell(old, kind)
        except Refused as why:
            where = path if why.line is None else f"{path}:{why.line}"
            print(f"remove-comments: {where} is not changed because it {why}", file=sys.stderr)
            failed = True
            continue
        if new != old:
            (root / path).write_bytes(new)
            print(path)
    return 1 if failed else 0


def main(argv: list[str] | None = None) -> int:
    parser = OneLineParser()
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--skip", action="append", default=[], metavar="PATH")
    args = parser.parse_args(argv)
    problem = shfmt_problem()
    if problem:
        print(f"remove-comments: {problem}", file=sys.stderr)
        return 1
    root = args.root.resolve()
    skips = [Path(skip).as_posix() if not Path(skip).is_absolute()
             else Path(skip).resolve().relative_to(root).as_posix() for skip in args.skip]
    return run(root, skips)


if __name__ == "__main__":
    raise SystemExit(main())
