"""The input trim matches JavaScript, including differences from Python."""
import json
import os
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import ask  # noqa: E402


def test_trim_set_matches_javascript_for_every_bmp_character(capsys):
    # Independent oracle: do not derive expected text from ask.JS_TRIM.
    # All ECMAScript WhiteSpace/LineTerminator characters are in the BMP.
    node = shutil.which("node")
    assert node
    done = subprocess.run([node, "-e", """
        const removed = [];
        for (let n = 0; n <= 0xffff; n++) {
            if (String.fromCharCode(n).trim() === '') removed.push(n);
        }
        process.stdout.write(JSON.stringify(removed));
    """], capture_output=True, text=True, check=True)
    expected = set(json.loads(done.stdout))
    assert {ord(ch) for ch in ask.JS_TRIM} == expected
    text = ''.join(chr(n) for n in sorted(expected))
    assert ask.trim_prompt(text + "literal\n  text" + text) == "literal\n  text"
    assert capsys.readouterr().err == (
        f"chatgpt-app: trimmed {len(text)} leading and {len(text)} trailing "
        "whitespace characters\n")


def test_python_only_whitespace_and_interior_bom_are_preserved(capsys):
    text = "\x1c\x1d\x1e\x1f\u0085\u180e\u200b\U0001f600 x\ufeff y\u0085"
    assert ask.trim_prompt(text) == text
    assert capsys.readouterr().err == ""
