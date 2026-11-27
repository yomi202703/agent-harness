from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "scripts"))
import investigate


def test_failed_check_lists_ledger_and_investigation_failures(tmp_path, monkeypatch):
    """docs/specs/constrained-by.md: a failed bare check's record lists each
    failure. The ledger review answers after a failed attempt, then every
    investigation review attempt fails."""
    repo = tmp_path / "repo"
    directory = repo / "_dev/explore/example"
    directory.mkdir(parents=True)
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    monkeypatch.setattr(investigate, "selected_main", lambda root: "main")
    monkeypatch.setattr(investigate, "ledger_tree",
                        lambda root, commit: {"docs/decisions/units/d-ah-20260101-001.json": b"{}"})
    ledger_calls = []

    def ledger(work, prompt, timeout, *, runtime):
        ledger_calls.append(work)
        if len(ledger_calls) == 1:
            raise RuntimeError("ledger boom")
        return []

    def investigation(work, prompt, timeout, *, runtime):
        raise RuntimeError("investigation boom")

    monkeypatch.setattr(investigate.barecheck, "check_ledger", ledger)
    monkeypatch.setattr(investigate.barecheck, "check_investigation", investigation)
    record, findings = investigate.bare_check(repo, directory, "docs/specs/example.md", b"## Scope\n")
    assert record["state"] == "failed" and findings == []
    assert record["failed"] == ["ledger review attempt 1: ledger boom", *(
        f"investigation review attempt {n}: investigation boom" for n in range(1, investigate.BARE_ATTEMPTS + 1))]
    assert isinstance(record["attempts"], int)
    assert not (directory / "bare-findings.json").exists()
