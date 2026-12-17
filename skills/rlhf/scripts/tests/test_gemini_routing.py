import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import agent


def test_a_gemini_fetch_with_an_option_after_the_id_goes_to_the_gemini_driver(monkeypatch):
    taken = []
    monkeypatch.setattr(agent.gemini, "main", lambda argv: taken.append(("gemini", argv)) or 0)
    monkeypatch.setattr(agent.ask, "run", lambda: taken.append(("chatgpt", sys.argv[1:])) or 10)
    argv = ["fetch", "c_0123456789abcdef", "--timeout", "60"]
    assert agent.main(argv) == 0
    assert taken == [("gemini", argv)]
