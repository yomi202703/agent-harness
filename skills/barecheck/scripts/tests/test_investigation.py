import json
import os
from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[4]
sys.path[:0] = [str(ROOT / part) for part in ("scripts", "harness/workers/scripts", "harness/farm")]
import codex_client
import investigate
import row_material


def test_row_cleanup_removes_interrupted_codex_review(tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    investigation = repo / "_dev/explore/example"
    investigation.mkdir(parents=True)
    (investigation / "status.json").write_text('{"idea_row": "test-row"}')
    scratch = tmp_path / "external"
    scratch.mkdir()
    observed = tmp_path / "review-paths.json"

    subprocess.run(
        [
            sys.executable,
            "-c",
            """
import json
import os
from pathlib import Path
import sys

sys.path[:0] = ["scripts", "harness/workers/scripts"]
import codex_client
import investigate

def interrupted(argv, *, cwd, env, timeout, input):
    transcript = Path(env["CODEX_HOME"]) / "session.jsonl"
    transcript.write_bytes(input)
    Path(sys.argv[2]).write_text(json.dumps([cwd, str(transcript)]))
    os._exit(0)  # The stopped review cannot run its context managers' cleanup.

codex_client.check_version = lambda bin: None
codex_client._subprocess_runner = interrupted
investigate.bare_check(Path(sys.argv[1]), "docs/specs/example.md", b"## Scope\\n", runtime="codex")
""",
            str(investigation),
            str(observed),
        ],
        cwd=ROOT,
        env=dict(os.environ, TMPDIR=str(scratch)),
        check=True,
        timeout=30,
    )
    work, transcript = map(Path, json.loads(observed.read_text()))
    assert work.is_dir()
    assert transcript.is_file()

    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    cleanup = row_material.Removal(repo, "test-row")
    monkeypatch.setattr(cleanup, "held", lambda path: None)
    cleanup.investigation_material(investigation)

    assert not investigation.exists()
    assert not work.exists(), "row cleanup left the Codex working directory"
    assert not transcript.exists()


def test_codex_review_omits_checkout_skills_with_project_tmpdir(tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    skill = repo / ".agents/skills/test-skill"
    skill.mkdir(parents=True)
    marker = "SYNTHETIC_PROJECT_SKILL_MARKER"
    (skill / "SKILL.md").write_text(
        f"---\nname: test-skill\ndescription: {marker}\n---\nTest.\n"
    )
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    local_tmp = repo / "tmp"
    local_tmp.mkdir()
    monkeypatch.setattr(investigate.tempfile, "tempdir", str(local_tmp))
    owner = tmp_path / "owner-codex"
    owner.mkdir()
    monkeypatch.setenv("CODEX_HOME", str(owner))
    investigation = repo / "_dev/explore/example"
    investigation.mkdir(parents=True)

    def review(argv, *, cwd, env, timeout, input):
        prompt = subprocess.check_output(
            [argv[0], "-c", "project_doc_max_bytes=0", "--disable", "plugins",
             "--disable", "apps", "debug", "prompt-input", input.decode()],
            cwd=cwd, env=env, text=True, timeout=30,
        )
        assert marker not in prompt, "Codex added a checkout skill to the prompt"
        Path(argv[argv.index("-o") + 1]).write_text('{"findings": []}')
        events = [{"type": "thread.started", "thread_id": "test-review"}, {"type": "turn.completed"}]
        return 0, "\n".join(map(json.dumps, events)), ""

    monkeypatch.setattr(codex_client, "_subprocess_runner", review)
    record, _ = investigate.bare_check(
        investigation, "docs/specs/example.md", b"## Scope\n", runtime="codex"
    )
    assert record["state"] == "completed", record
