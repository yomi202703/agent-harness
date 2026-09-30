#!/usr/bin/env python3
"""Every Python body in the checks harness, resolved for undefined globals.

    python3 _dev/plan/exsource-jev/checks/namecheck.py

Prints the count of bodies checked and each undefined name, exit 1 if any.


py_compile was not enough: a heredoc that reads os.environ without importing os
compiles clean and dies at runtime, which is exactly the defect this pass exists
to catch. Walks each body's AST, collects every binding it makes at any scope,
and reports Name loads that are neither bound nor a builtin.
"""
import ast, builtins, pathlib, re, sys

BUILTINS = set(dir(builtins))


def bindings(tree):
    out = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            for a in n.names:
                out.add((a.asname or a.name).split(".")[0])
        elif isinstance(n, ast.ImportFrom):
            for a in n.names:
                out.add(a.asname or a.name)
        elif isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef,
                            ast.Lambda)):
            if not isinstance(n, ast.Lambda):
                out.add(n.name)
            if not isinstance(n, ast.ClassDef):
                a = n.args
                for arg in (a.posonlyargs + a.args + a.kwonlyargs
                            + ([a.vararg] if a.vararg else [])
                            + ([a.kwarg] if a.kwarg else [])):
                    out.add(arg.arg)
        elif isinstance(n, ast.Name) and isinstance(n.ctx, (ast.Store, ast.Del)):
            out.add(n.id)
        elif isinstance(n, ast.ExceptHandler) and n.name:
            out.add(n.name)
        elif isinstance(n, ast.Global):
            out.update(n.names)
    return out


def undefined(src, label):
    try:
        tree = ast.parse(src)
    except SyntaxError as exc:
        return [f"{label}: SyntaxError {exc.msg} line {exc.lineno}"]
    bound = bindings(tree) | BUILTINS | {"__file__", "__name__"}
    seen, bad = set(), []
    for n in ast.walk(tree):
        if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load):
            if n.id not in bound and n.id not in seen:
                seen.add(n.id)
                bad.append(f"{label}: undefined name {n.id!r} (first at line {n.lineno})")
    return bad


def heredocs(text):
    """Quote-delimited heredoc bodies, by a line scan (a regex mismatched here)."""
    lines = text.splitlines()
    i = 0
    while i < len(lines):
        m = re.search(r"<<'(\w+)'", lines[i])
        if m:
            tag, body, i = m.group(1), [], i + 1
            while i < len(lines) and lines[i].strip() != tag:
                body.append(lines[i])
                i += 1
            yield tag, "\n".join(body)
        i += 1


root = pathlib.Path("_dev/plan/exsource-jev/checks")
bad, n = [], 0
for f in sorted(root.rglob("*.py")):
    n += 1
    bad += undefined(f.read_text(), str(f.relative_to(root)))
for f in sorted(root.rglob("*.sh")):
    for tag, body in heredocs(f.read_text()):
        if not re.search(r"^\s*(import|from)\s", body, re.M):
            continue
        n += 1
        bad += undefined(body, f"{f.relative_to(root)}:{tag}")
print(f"  {n} python bodies checked")
for b in bad:
    print("  " + b)
sys.exit(1 if bad else 0)
