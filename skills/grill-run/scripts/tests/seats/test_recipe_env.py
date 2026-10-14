import pytest

import envmanifest
import recipe
from conftest import b64


def stim(**kw):
    s = {"executable": "python3", "argv": ["scripts/check_lines.py", "docs/notes.txt"]}
    s.update(kw)
    return s


TREE = {"scripts/check_lines.py", "docs/notes.txt", "run.sh"}


def test_a_plain_stimulus_is_accepted():
    recipe.validate_stimulus(stim(), TREE)
    recipe.validate_stimulus(stim(executable="run.sh", argv=[]), TREE)


def test_oracle_in_stimulus_is_its_own_status():
    with pytest.raises(recipe.RecipeError) as e:
        recipe.validate_stimulus(stim(expected_exit=0), TREE)
    assert e.value.status == recipe.ORACLE_IN_STIMULUS
    with pytest.raises(recipe.RecipeError) as e:
        recipe.validate_stimulus(stim(note="the check should_pass here"), TREE)
    assert e.value.status == recipe.ORACLE_IN_STIMULUS


def test_malformed_names_every_problem():
    with pytest.raises(recipe.RecipeError) as e:
        recipe.validate_stimulus(stim(argv="x", cwd="../up", seed="1", repeat_request=99), TREE)
    msg = str(e.value)
    assert e.value.status == recipe.MALFORMED
    for word in ("argv", "cwd", "seed", "repeat_request"):
        assert word in msg


def test_executable_must_be_an_interpreter_or_a_tree_path():
    with pytest.raises(recipe.RecipeError) as e:
        recipe.validate_stimulus(stim(executable="scripts/missing.py", argv=[]), TREE)
    assert "not a path of the tree" in str(e.value)
    with pytest.raises(recipe.RecipeError) as e:
        recipe.validate_stimulus(stim(argv=["scripts/missing.py"]), TREE)
    assert "script" in str(e.value)
    with pytest.raises(recipe.RecipeError):
        recipe.validate_stimulus(stim(executable="/bin/sh", argv=["-c", "x"]), TREE)


def test_state_verbs_are_checked():
    errs = recipe.state_errors([{"verb": "write", "path": "a", "content_b64": "!!"},
                                {"verb": "symlink", "path": "d/l", "target": "../../out"},
                                {"verb": "stage", "paths": []},
                                {"verb": "nuke", "path": "x"}])
    text = " ".join(errs)
    assert "base64" in text and "leaves the copy" in text and "paths" in text and "verb" in text


def test_envelope_repetition():
    env = {"SEATS_ENV_MANIFEST": "env-v1"}
    e = recipe.resolve_envelope(stim(), object_id="x", copy_profile="git-v1", env=env, oracle_kind="hang")
    assert e["repetition"] == {"n": 1, "k": 1}
    e = recipe.resolve_envelope(stim(repeat_request=5), object_id="x", copy_profile="git-v1", env=env,
                                oracle_kind="hang")
    assert e["repetition"] == {"n": 5, "k": 4}
    e = recipe.resolve_envelope(stim(repeat_request=5, seed=3), object_id="x", copy_profile="git-v1", env=env,
                                oracle_kind="hang")
    assert e["repetition"] == {"n": 1, "k": 1}, "a seeded stimulus is deterministic by its own account"


def test_apply_state_writes_deletes_links_and_stages(repo):
    state = [{"verb": "write", "path": "new/f.txt", "content_b64": b64("hi")},
             {"verb": "delete", "path": "README.md"},
             {"verb": "symlink", "path": "l2", "target": "docs/notes.txt"},
             {"verb": "chmod_exec", "path": "new/f.txt"},
             {"verb": "stage", "paths": ["new/f.txt"]}]
    digest = recipe.apply_state(repo, state, git=True)
    assert len(digest) == 64
    assert (repo / "new" / "f.txt").read_text() == "hi"
    assert not (repo / "README.md").exists()
    assert (repo / "l2").is_symlink()
    import subprocess
    staged = subprocess.run(["git", "-C", str(repo), "diff", "--cached", "--name-only"], capture_output=True,
                            text=True).stdout
    assert "new/f.txt" in staged
    with pytest.raises(recipe.RecipeError):
        recipe.apply_state(repo, [{"verb": "stage", "paths": ["x"]}], git=False)


def test_env_manifest_forbids_families_and_digests_canonically(tmp_path):
    assert envmanifest.forbidden("LD_PRELOAD") and envmanifest.forbidden("DYLD_INSERT_LIBRARIES")
    assert envmanifest.forbidden("PYTHONPATH") and envmanifest.forbidden("GIT_DIR")
    assert not envmanifest.forbidden("MY_FLAG")
    copy = tmp_path / "copy"
    copy.mkdir()
    a = envmanifest.build(tmp_path / "s1", copy=copy)
    b = envmanifest.build(tmp_path / "s2", copy=copy)
    assert a["HOME"] != b["HOME"]
    assert envmanifest.digest(a) == envmanifest.digest(b)
    assert envmanifest.digest(envmanifest.build(tmp_path / "s3", copy=copy, extra={"X": "1"})) != envmanifest.digest(a)
    with pytest.raises(envmanifest.EnvError):
        envmanifest.build(tmp_path / "s4", copy=copy, extra={"LD_PRELOAD": "x"})
    with pytest.raises(envmanifest.EnvError):
        envmanifest.build(tmp_path / "s5", copy=copy, toolchain=(str(copy / "bin"),))
