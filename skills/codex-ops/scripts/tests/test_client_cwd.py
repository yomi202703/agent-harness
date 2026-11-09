"""Guard for failure f-ah-20261005-013019: a relative cwd must name one directory.

The client starts the codex process in cwd and also passes cwd through -C;
codex resolves -C against its own process directory. The run must therefore
land in the caller's directory whether cwd is given relative or absolute.
"""
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import client  # noqa: E402

MARKER = ("protected f-ah-20261005-013019: read docs/failures/failures.jsonl "
          "id f-ah-20261005-013019 for the reason")


class _Started(Exception):
    pass


def test_a_relative_cwd_reaches_codex_as_the_same_directory(tmp_path, monkeypatch):
    (tmp_path / "toolprobe").mkdir()
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(client, "check_version", lambda *a, **k: client.TESTED_VERSION)
    seen = {}

    def runner(argv, *, cwd, env, timeout, input):
        seen["argv"], seen["cwd"] = argv, cwd
        raise _Started

    with pytest.raises(_Started):
        client.run_exec("say ok", access=client.READ_ONLY, cwd="toolprobe", runner=runner)

    argv = seen["argv"]
    assert "-C" in argv, argv
    # What codex does with -C: resolve it against the directory it was started in.
    target = Path(os.path.join(seen["cwd"], argv[argv.index("-C") + 1]))
    assert target.resolve() == (tmp_path / "toolprobe").resolve(), (seen["cwd"], argv)
    print(MARKER)
