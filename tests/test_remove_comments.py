import ast
import io
import stat
import subprocess
import sys
import tokenize
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/remove_comments.py"
MARK = "leak" + "-ok"


def repository(root, files):
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    for name, content in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content if isinstance(content, bytes) else content.encode())
    subprocess.run(["git", "-C", str(root), "add", "-A"], check=True)


def remove(root, *options):
    return subprocess.run([sys.executable, str(SCRIPT), "--root", str(root), *options],
                          capture_output=True, text=True)


def comments(data):
    return [token.string for token in tokenize.tokenize(io.BytesIO(data).readline)
            if token.type == tokenize.COMMENT and not (token.start == (1, 0) and token.string.startswith("#!"))]


def docstrings(data):
    kinds = (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
    return [ast.get_docstring(node) for node in ast.walk(ast.parse(data))
            if isinstance(node, kinds) and ast.get_docstring(node) is not None]


PYTHON = {
    "continued.py": "total = 1 \\\n    # after a continuation\nother = 2\n",
    "field.py": 'value = f"""{\n    1  # inside a field\n    # alone inside a field\n}"""\n',
    "second.py": 'def f():\n    """doc"""\n    "kept string"\n    return 1\n',
    "one_line.py": 'class A:\n    def f(self): """doc"""\n\nclass B: """doc"""\n',
    "wide.py": ('def é(): """ドキュメント"""; return "é"\n'
                'import argparse\n'
                'p = argparse.ArgumentParser(prog="é", description="説明")\n'
                'p.add_argument("--é", metavar="é", help="ヘルプ")\n'),
    "parser.py": ('#!/usr/bin/env python3\n'
                  '"""Module."""\n'
                  'import argparse\n'
                  'from argparse import ArgumentParser\n'
                  'parser = ArgumentParser(\n'
                  '    description=__doc__,\n'
                  ')\n'
                  'parser.add_argument("--hidden", help=argparse.SUPPRESS)\n'
                  'commands = parser.add_subparsers(title="t", description="d", help="h")\n'
                  'one = commands.add_parser("one", help="h")\n'
                  'one.add_argument("--x",  # trailing\n'
                  '                 help="h")\n'
                  'one.add_argument(help="h", dest="y")\n'),
}


def test_every_comment_docstring_and_parser_text_goes_and_the_file_still_parses(tmp_path):
    repository(tmp_path, PYTHON)
    (tmp_path / "parser.py").chmod(0o755)
    modes = {name: stat.S_IMODE((tmp_path / name).stat().st_mode) for name in PYTHON}
    done = remove(tmp_path)
    assert done.returncode == 0, done.stderr
    assert sorted(done.stdout.split()) == sorted(PYTHON)
    for name in PYTHON:
        data = (tmp_path / name).read_bytes()
        compile(data, name, "exec")
        assert comments(data) == [], name
        assert [text for text in docstrings(data) if text != "kept string"] == [], name
        assert stat.S_IMODE((tmp_path / name).stat().st_mode) == modes[name]
    assert (tmp_path / "continued.py").read_text() == "total = 1 \\\n\nother = 2\n"
    assert (tmp_path / "field.py").read_text() == 'value = f"""{\n    1  \n\n}"""\n'
    assert (tmp_path / "second.py").read_text() == 'def f():\n    pass\n    "kept string"\n    return 1\n'
    assert (tmp_path / "one_line.py").read_text() == "class A:\n    def f(self): pass\n\nclass B: pass\n"
    assert (tmp_path / "wide.py").read_text() == ('def é(): return "é"\n'
                                                  'import argparse\n'
                                                  'p = argparse.ArgumentParser(prog="é")\n'
                                                  'p.add_argument("--é", metavar="é")\n')
    assert (tmp_path / "parser.py").read_text() == ('#!/usr/bin/env python3\n'
                                                    'import argparse\n'
                                                    'from argparse import ArgumentParser\n'
                                                    'parser = ArgumentParser(\n'
                                                    ')\n'
                                                    'parser.add_argument("--hidden", help=argparse.SUPPRESS)\n'
                                                    'commands = parser.add_subparsers(title="t")\n'
                                                    'one = commands.add_parser("one")\n'
                                                    'one.add_argument("--x")\n'
                                                    'one.add_argument(dest="y")\n')
    again = remove(tmp_path)
    assert (again.returncode, again.stdout) == (0, "")


def test_a_parser_is_followed_through_functions_and_files_and_other_calls_keep_their_text(tmp_path):
    repository(tmp_path, {
        "tool/cli.py": ('def register(commands):\n'
                        '    added = commands.add_parser("a", help="gone")\n'
                        '    added.add_argument("--x", help="gone")\n'),
        "main.py": ('from one import Parser\n'
                    'from tool import cli as tool_cli\n'
                    'def build():\n'
                    '    parser = Parser(description="gone")\n'
                    '    subs = parser.add_subparsers()\n'
                    '    tool_cli.register(subs)\n'
                    '    def command(name):\n'
                    '        return subs.add_parser(name)\n'
                    '    command("b").add_argument("--y", help="gone")\n'
                    '    group = command("c").add_mutually_exclusive_group()\n'
                    '    group.add_argument("--z", help="gone")\n'
                    '    return dict(description="stays", help="stays")\n'
                    'registry.add_argument("n", help="stays")\n'),
        "one.py": 'import argparse\nclass Parser(argparse.ArgumentParser):\n    pass\n',
    })
    done = remove(tmp_path)
    assert done.returncode == 0, done.stderr
    assert "gone" not in (tmp_path / "main.py").read_text() + (tmp_path / "tool/cli.py").read_text()
    assert (tmp_path / "main.py").read_text().count("stays") == 3


def test_a_file_that_cannot_be_rewritten_safely_is_named_left_alone_and_fails_the_run(tmp_path):
    refused = {
        "latin.py": "# -*- coding: latin-1 -*-\nx = '\xe9'\n".encode("latin-1"),
        "positional.py": b"import argparse\n# c\np = argparse.ArgumentParser('p', None, 'description')\n",
        "group.py": b"import argparse\np = argparse.ArgumentParser()\np.add_argument_group('t', 'description')\n",
        "broken.py": b"# c\ndef (:\n",
        "broken.sh": b"#!/bin/sh\n# c\nif then\n",
        "marked.py": f"x = 1\ny = 2  # {MARK}\n".encode(),
        "marked.sh": f"#!/bin/sh\necho a  # {MARK}\n".encode(),
    }
    rewritten = {
        "alone.py": f"# {MARK}\nx = 1\n".encode(),
        "mention.py": f"x = 1  # `{MARK}`\n".encode(),
    }
    repository(tmp_path, {**refused, **rewritten})
    done = remove(tmp_path)
    assert done.returncode == 1
    assert sorted(done.stdout.split()) == sorted(rewritten)
    for name, content in refused.items():
        assert (tmp_path / name).read_bytes() == content, name
        assert name in done.stderr
    assert "positional.py:3 " in done.stderr
    assert "marked.py:2 " in done.stderr and "marked.sh:2 " in done.stderr
    assert (tmp_path / "alone.py").read_bytes() == b"x = 1\n"


def test_shell_comments_go_and_a_hash_that_is_not_a_comment_stays(tmp_path):
    script = ('#!/usr/bin/env bash\n'
              '# gone\n'
              'name=abc  # gone\n'
              'echo "# kept" \'# kept\' $# ${#name}\n'
              'cat <<EOF\n'
              '# kept\n'
              'EOF\n'
              'echo a \\\n'
              '# gone\n'
              'echo b\\  # gone\n')
    repository(tmp_path, {"run.sh": script, "tool": "#!/bin/sh\n# gone\n:\n",
                          "skip/left.sh": "# left\n", "_dev/left.sh": "# left\n"})
    done = remove(tmp_path, "--skip", "skip")
    assert done.returncode == 0, done.stderr
    assert sorted(done.stdout.split()) == ["run.sh", "tool"]
    assert (tmp_path / "run.sh").read_text() == ('#!/usr/bin/env bash\n'
                                                 'name=abc\n'
                                                 'echo "# kept" \'# kept\' $# ${#name}\n'
                                                 'cat <<EOF\n'
                                                 '# kept\n'
                                                 'EOF\n'
                                                 'echo a \\\n'
                                                 '\n'
                                                 'echo b\\ \n')
    assert (tmp_path / "tool").read_text() == "#!/bin/sh\n:\n"
    assert (tmp_path / "skip/left.sh").read_text() == (tmp_path / "_dev/left.sh").read_text() == "# left\n"
