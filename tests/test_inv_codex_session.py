from __future__ import annotations

import json

from inv_toolkit_support import FIRST, SECOND, ask, engine, investigation, repo, status_of


def test_a_codex_agent_whose_ledger_records_no_session_is_answered_by_its_codex_thread(engine, repo):
    root = repo.root
    engine.test_table.update({50: dict(pid=50, parent=1, start="runtime-5", name="codex"),
                              51: dict(pid=51, parent=50, start="shell-5", name="python"),
                              60: dict(pid=60, parent=1, start="runtime-6", name="codex"),
                              61: dict(pid=61, parent=60, start="shell-6", name="python")})
    ledgers = {}
    for name, row, thread in (("alpha", FIRST, "thread-alpha"), ("beta", SECOND, None)):
        ledger = investigation(root, name, row) / "herdr/ledger.json"
        data = json.loads(ledger.read_text())
        data["created"][0].update(kind="codex", agent_session=None)
        if thread:
            data["created"][0]["codex_thread"] = thread
        ledger.write_text(json.dumps(data))
        ledgers[name] = (ledger, ledger.read_text())
    engine.register(dict(runtime="codex", session_id="thread-alpha"), 50)
    engine.register(dict(runtime="codex", session_id="thread-other"), 60)

    other = ask(engine, root, "alpha", "narrow", pid=61)
    assert other["refused"] and "codex:thread-other is not the agent's session" in other["text"]
    unrecorded = ask(engine, root, "beta", "narrow", pid=51)
    assert unrecorded["refused"] and "is not recorded yet" in unrecorded["text"]
    assert not ask(engine, root, "alpha", "narrow", pid=51)["refused"]
    assert status_of(root, "alpha")["inv"]["narrow"] is True
    assert all(ledger.read_text() == text for ledger, text in ledgers.values())
