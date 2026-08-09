from pathlib import Path
import subprocess

import pytest

import catalog
import plan

SEATS = catalog.load(catalog.DEFAULT_PATH)

READONLY_IDS = [s.id for s in SEATS if s.permission != "write"]


def _git_worktree(tmp_path, name):
    """Create a real git repository under tmp_path and return its path string."""
    root = tmp_path / name
    root.mkdir()
    subprocess.run(
        ["git", "init"], cwd=str(root), check=True, capture_output=True,
    )
    return str(root)


def test_picks_resolve_to_seats_in_order():
    got = plan.validate(["enumerate", "citation"], SEATS, in_git_worktree=True)
    assert [s.id for s in got] == ["enumerate", "citation"]


def test_unknown_pick_is_rejected_by_name():
    with pytest.raises(plan.PlanError) as exc:
        plan.validate(["enumerate", "nosuchseat"], SEATS, in_git_worktree=True)
    assert "nosuchseat" in str(exc.value)


def test_inspection_seats_cap_at_twelve():
    picks = ["enumerate"] * 13
    with pytest.raises(plan.PlanError) as exc:
        plan.validate(picks, SEATS, in_git_worktree=True)
    assert "12" in str(exc.value)


def test_duplicate_readonly_seat_is_rejected():
    with pytest.raises(plan.PlanError) as exc:
        plan.validate(["enumerate", "enumerate"], SEATS, in_git_worktree=True)
    assert "enumerate" in str(exc.value)
    assert "readonly" in str(exc.value)


def test_duplicate_write_seat_is_allowed_as_a_bake_off(tmp_path):
    cwds = [
        _git_worktree(tmp_path, "w1"),
        _git_worktree(tmp_path, "w2"),
        _git_worktree(tmp_path, "w3"),
    ]
    got = plan.validate(
        ["implement"] * 3, SEATS, in_git_worktree=True, cwds=cwds,
    )
    assert [s.id for s in got] == ["implement"] * 3


def test_write_seats_cap_at_three(tmp_path):
    # Four write seats: cap fires; each also needs a cwd so the cap is the
    # named failure rather than a cascade of missing-cwd errors alone.
    cwds = [
        _git_worktree(tmp_path, f"w{i}") for i in range(4)
    ]
    with pytest.raises(plan.PlanError) as exc:
        plan.validate(
            ["implement"] * 4, SEATS, in_git_worktree=True, cwds=cwds,
        )
    assert "3" in str(exc.value)


def test_write_and_inspect_budgets_are_counted_separately(tmp_path):
    picks = ["enumerate", "citation", "attacker", "reach", "assumption",
             "external", "primary", "coldread", "backward", "analogy",
             "execute", "repro"] + ["implement"] * 3
    cwds = [None] * 12 + [
        _git_worktree(tmp_path, "w1"),
        _git_worktree(tmp_path, "w2"),
        _git_worktree(tmp_path, "w3"),
    ]
    got = plan.validate(picks, SEATS, in_git_worktree=True, cwds=cwds)
    assert len(got) == 15


def test_write_seat_outside_a_git_repo_is_rejected():
    with pytest.raises(plan.PlanError) as exc:
        plan.validate(["implement"], SEATS, in_git_worktree=False)
    assert "git" in str(exc.value)


def test_readonly_run_outside_a_git_repo_is_fine():
    got = plan.validate(["enumerate"], SEATS, in_git_worktree=False)
    assert [s.id for s in got] == ["enumerate"]


def test_more_than_one_refuter_needs_the_odd_panel_size():
    got = plan.validate(["refuter"] * 3, SEATS, in_git_worktree=True)
    assert len(got) == 3
    with pytest.raises(plan.PlanError) as exc:
        plan.validate(["refuter"] * 2, SEATS, in_git_worktree=True)
    assert "1 or 3" in str(exc.value)


def test_empty_pick_list_is_rejected():
    with pytest.raises(plan.PlanError) as exc:
        plan.validate([], SEATS, in_git_worktree=True)
    assert "No seats" in str(exc.value)


# --- D1: git gate must be a genuine bool ------------------------------------

def test_path_string_as_git_argument_is_refused():
    with pytest.raises(TypeError) as exc:
        plan.validate(["implement"], SEATS, "/tmp")
    assert "bool" in str(exc.value).lower() or "in_git_worktree" in str(exc.value)


def test_uncalled_helper_as_git_argument_is_refused():
    with pytest.raises(TypeError) as exc:
        plan.validate(["implement"], SEATS, plan.is_git_repo)
    assert "bool" in str(exc.value).lower() or "in_git_worktree" in str(exc.value)


# --- D2: collect every violation --------------------------------------------

def test_thirteen_distinct_inspection_seats_hit_cap_only():
    picks = READONLY_IDS[:13]
    assert len(picks) == 13
    assert len(set(picks)) == 13
    with pytest.raises(plan.PlanError) as exc:
        plan.validate(picks, SEATS, in_git_worktree=True)
    msg = str(exc.value)
    assert "12" in msg
    assert "readonly" not in msg


def test_exactly_twelve_distinct_inspection_seats_are_accepted():
    picks = READONLY_IDS[:12]
    assert len(picks) == 12
    assert len(set(picks)) == 12
    got = plan.validate(picks, SEATS, in_git_worktree=True)
    assert [s.id for s in got] == picks


def test_refuter_times_thirteen_names_cap_and_panel():
    with pytest.raises(plan.PlanError) as exc:
        plan.validate(["refuter"] * 13, SEATS, in_git_worktree=True)
    msg = str(exc.value)
    assert "12" in msg
    assert "refuter" in msg
    assert "1 or 3" in msg or "1" in msg


def test_four_writes_outside_worktree_names_cap_and_worktree():
    with pytest.raises(plan.PlanError) as exc:
        plan.validate(["implement"] * 4, SEATS, in_git_worktree=False)
    msg = str(exc.value)
    assert "3" in msg
    assert "git" in msg or "worktree" in msg


# --- D3/D4: panel sizes and message from REFUTER_PANEL_SIZES ----------------

def test_refuter_panel_of_four_and_five_refused_without_parity_claim():
    for n in (4, 5):
        with pytest.raises(plan.PlanError) as exc:
            plan.validate(["refuter"] * n, SEATS, in_git_worktree=True)
        msg = str(exc.value)
        assert "even" not in msg
        assert "1 or 3" in msg or "1" in msg


def test_panel_message_follows_refuter_panel_sizes(monkeypatch):
    monkeypatch.setattr(plan, "REFUTER_PANEL_SIZES", (1, 5))
    with pytest.raises(plan.PlanError) as exc:
        plan.validate(["refuter"] * 3, SEATS, in_git_worktree=True)
    msg = str(exc.value)
    assert "1 or 5" in msg
    assert "1 or 3" not in msg


def test_panel_of_one_is_governed_by_refuter_panel_sizes(monkeypatch):
    monkeypatch.setattr(plan, "REFUTER_PANEL_SIZES", (3,))
    with pytest.raises(plan.PlanError) as exc:
        plan.validate(["refuter"], SEATS, in_git_worktree=True)
    msg = str(exc.value)
    assert "refuter" in msg
    assert "3" in msg


# --- D5: independence group, not id literal ---------------------------------

def test_independence_group_may_panel_any_id_others_may_not():
    independence = catalog.Seat(
        id="refute",
        group="independence",
        runtime="opus",
        permission="read",
        tools=("read",),
        withhold=("x",),
    )
    other = catalog.Seat(
        id="lookalike",
        group="breadth",
        runtime="grok",
        permission="read",
        tools=("read",),
        withhold=("x",),
    )
    seats = [independence, other]
    got = plan.validate(["refute"] * 3, seats, in_git_worktree=True)
    assert [s.id for s in got] == ["refute"] * 3
    with pytest.raises(plan.PlanError) as exc:
        plan.validate(["lookalike"] * 3, seats, in_git_worktree=True)
    assert "lookalike" in str(exc.value)
    assert "readonly" in str(exc.value)


# --- D8: seats list with duplicate ids --------------------------------------

def test_seats_list_with_duplicate_id_is_refused():
    a = catalog.Seat(
        id="x", group="breadth", runtime="grok", permission="read",
        tools=("read",), withhold=("a",),
    )
    b = catalog.Seat(
        id="x", group="build", runtime="grok", permission="write",
        tools=("write",), withhold=("b",),
    )
    with pytest.raises(plan.PlanError) as exc:
        plan.validate(["x", "x"], [a, b], in_git_worktree=True)
    assert "x" in str(exc.value)


# --- D7: CLI empty picks reach validate -------------------------------------

def test_main_empty_picks_returns_plan_error(capsys):
    code = plan.main([])
    captured = capsys.readouterr()
    assert code == 1
    assert "No seats" in captured.err
    assert "plan error:" in captured.err


# --- D6: catalogue vs plan error prefixes -----------------------------------

def test_main_distinguishes_catalogue_and_plan_errors(monkeypatch, capsys):
    def boom():
        raise ValueError("seat fence has repeated key 'id'")

    monkeypatch.setattr(plan.catalog, "load", boom)
    code = plan.main(["enumerate"])
    err = capsys.readouterr().err
    assert code == 1
    assert err.startswith("catalogue error:")
    assert "plan error:" not in err

    monkeypatch.setattr(plan.catalog, "load", lambda: SEATS)
    code = plan.main(["nosuchseat"])
    err = capsys.readouterr().err
    assert code == 1
    assert err.startswith("plan error:")
    assert "catalogue error:" not in err


# --- D14: is_git_repo helper ------------------------------------------------

def test_is_git_repo_true_for_repo_and_subdir_false_outside(tmp_path):
    repo_root = plan.__file__
    from pathlib import Path
    root = Path(repo_root).resolve().parents[3]  # agent-harness
    assert (root / ".git").exists() or (root / ".git").is_file()
    assert plan.is_git_repo(str(root)) is True
    assert plan.is_git_repo(str(root / "skills")) is True
    assert plan.is_git_repo(str(tmp_path)) is False


# --- per-seat cwd rules ---


def test_cwd_on_inspection_seat_is_refused(tmp_path):
    wt = _git_worktree(tmp_path, "inspect-wt")
    with pytest.raises(plan.PlanError) as exc:
        plan.validate(
            ["enumerate"], SEATS, in_git_worktree=True, cwds=[wt],
        )
    msg = str(exc.value)
    assert "enumerate" in msg


def test_cwd_that_is_not_a_git_worktree_is_refused(tmp_path):
    plain = tmp_path / "not-a-repo"
    plain.mkdir()
    with pytest.raises(plan.PlanError) as exc:
        plan.validate(
            ["implement"], SEATS, in_git_worktree=True, cwds=[str(plain)],
        )
    msg = str(exc.value)
    assert "implement" in msg or "worktree" in msg or "git" in msg


def test_writing_seat_with_no_cwd_is_refused_naming_main_tree():
    with pytest.raises(plan.PlanError) as exc:
        plan.validate(["implement"], SEATS, in_git_worktree=True)
    msg = str(exc.value)
    assert "implement" in msg
    assert "main tree" in msg or "main" in msg


def test_two_writing_seats_sharing_one_cwd_are_refused(tmp_path):
    shared = _git_worktree(tmp_path, "shared")
    with pytest.raises(plan.PlanError) as exc:
        plan.validate(
            ["implement", "implement"], SEATS,
            in_git_worktree=True, cwds=[shared, shared],
        )
    msg = str(exc.value)
    assert "cwd" in msg.lower() or "worktree" in msg or "same" in msg or "share" in msg


def test_mismatched_cwds_length_is_refused(tmp_path):
    wt = _git_worktree(tmp_path, "w1")
    with pytest.raises(plan.PlanError) as exc:
        plan.validate(
            ["implement", "implement"], SEATS,
            in_git_worktree=True, cwds=[wt],
        )
    msg = str(exc.value)
    assert "cwd" in msg.lower() or "length" in msg or "2" in msg


def test_three_writing_seats_with_distinct_worktree_cwds_are_accepted(tmp_path):
    cwds = [
        _git_worktree(tmp_path, "a"),
        _git_worktree(tmp_path, "b"),
        _git_worktree(tmp_path, "c"),
    ]
    got = plan.validate(
        ["implement"] * 3, SEATS, in_git_worktree=True, cwds=cwds,
    )
    assert [s.id for s in got] == ["implement"] * 3


def test_cwds_none_keeps_existing_readonly_cases_working():
    got = plan.validate(["enumerate"], SEATS, in_git_worktree=False, cwds=None)
    assert [s.id for s in got] == ["enumerate"]
    got2 = plan.validate(
        ["enumerate", "citation"], SEATS, in_git_worktree=True, cwds=None,
    )
    assert [s.id for s in got2] == ["enumerate", "citation"]


def test_writing_seat_cwd_equal_run_root_is_refused(tmp_path):
    """cwd is R itself -> refused."""
    root = _git_worktree(tmp_path, "main")
    with pytest.raises(plan.PlanError) as exc:
        plan.validate(
            ["implement"], SEATS, in_git_worktree=True,
            cwds=[root], run_root=root,
        )
    msg = str(exc.value)
    assert "implement" in msg
    assert "tree under review" in msg


def test_writing_seat_cwd_same_via_realpath_is_refused(tmp_path):
    """Symlinked spelling of the run root is the same tree."""
    root = _git_worktree(tmp_path, "main")
    link = tmp_path / "alias"
    link.symlink_to(root)
    with pytest.raises(plan.PlanError) as exc:
        plan.validate(
            ["implement"], SEATS, in_git_worktree=True,
            cwds=[str(link)], run_root=root,
        )
    assert "implement" in str(exc.value)
    assert "tree under review" in str(exc.value)


def test_writing_seat_distinct_worktree_still_accepted(tmp_path):
    root = _git_worktree(tmp_path, "main")
    wt = _git_worktree(tmp_path, "seat-wt")
    got = plan.validate(
        ["implement"], SEATS, in_git_worktree=True,
        cwds=[wt], run_root=root,
    )
    assert [s.id for s in got] == ["implement"]


def _git_identity_env():
    env = __import__("os").environ.copy()
    env["GIT_AUTHOR_NAME"] = "t"
    env["GIT_AUTHOR_EMAIL"] = "t@t"
    env["GIT_COMMITTER_NAME"] = "t"
    env["GIT_COMMITTER_EMAIL"] = "t@t"
    # Drop operator GIT_* that would confuse subprocesses outside plan.FIXED_ENV.
    for key in list(env):
        if key.startswith("GIT_") and key not in (
            "GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL",
            "GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL",
        ):
            del env[key]
    return env


def _commit_empty(root, message="init"):
    subprocess.run(
        ["git", "-C", root, "-c", "core.hooksPath=/dev/null",
         "commit", "--allow-empty", "-m", message],
        check=True, capture_output=True, env=_git_identity_env(),
    )


def _tracked_subdir_with_ignored(root):
    """Create root/sub with a tracked file and an ignored build artifact.

    This is the ordinary repository state that the content-based status
    rule accepted; the prescribed rule must refuse it.
    """
    env = _git_identity_env()
    sub = Path(root) / "sub"
    sub.mkdir()
    (sub / "tracked.py").write_text("x=1\n", encoding="utf-8")
    (Path(root) / ".gitignore").write_text("sub/build/\n", encoding="utf-8")
    (sub / "build").mkdir()
    (sub / "build" / "o.o").write_text("obj\n", encoding="utf-8")
    subprocess.run(
        ["git", "-C", root, "-c", "core.hooksPath=/dev/null",
         "add", "sub/tracked.py", ".gitignore"],
        check=True, capture_output=True, env=env,
    )
    subprocess.run(
        ["git", "-C", root, "-c", "core.hooksPath=/dev/null",
         "commit", "-m", "init"],
        check=True, capture_output=True, env=env,
    )
    return str(sub)


def test_writing_seat_cwd_tracked_subdir_with_ignored_is_refused(tmp_path):
    """R/sub tracked with ignored entry inside -> refused (finding 1)."""
    root = _git_worktree(tmp_path, "main")
    sub = _tracked_subdir_with_ignored(root)
    with pytest.raises(plan.PlanError) as exc:
        plan.validate(
            ["implement"], SEATS, in_git_worktree=True,
            cwds=[sub], run_root=root,
        )
    msg = str(exc.value)
    assert "implement" in msg
    assert "tree under review" in msg


def test_writing_seat_cwd_empty_subdirectory_of_run_root_is_refused(tmp_path):
    """R/sub empty -> refused (still under R, not own worktree root)."""
    root = _git_worktree(tmp_path, "main")
    sub = Path(root) / "sub"
    sub.mkdir()
    with pytest.raises(plan.PlanError) as exc:
        plan.validate(
            ["implement"], SEATS, in_git_worktree=True,
            cwds=[str(sub)], run_root=root,
        )
    msg = str(exc.value)
    assert "implement" in msg
    assert "tree under review" in msg


def test_writing_seat_cwd_case_variant_run_root_still_refused(tmp_path):
    """Containment uses samefile; case-only spelling of R still refuses (finding 2)."""
    root = _git_worktree(tmp_path, "main")
    sub = _tracked_subdir_with_ignored(root)
    alt = "".join(c.swapcase() if c.isalpha() else c for c in root)
    assert Path(alt).exists()
    assert Path(root).samefile(alt)
    # String containment would miss this; samefile walk must not.
    assert plan._path_is_under(sub, alt) is True
    with pytest.raises(plan.PlanError) as exc:
        plan.validate(
            ["implement"], SEATS, in_git_worktree=True,
            cwds=[sub], run_root=alt,
        )
    assert "tree under review" in str(exc.value)


def test_writing_seat_nested_linked_worktree_still_accepted(tmp_path):
    """git worktree add ./wt under run_root -> accepted (finding 1 table)."""
    root = _git_worktree(tmp_path, "main")
    _commit_empty(root)
    wt = Path(root) / "wt"
    subprocess.run(
        ["git", "-C", root, "-c", "core.hooksPath=/dev/null",
         "worktree", "add", str(wt), "-b", "seat-wt"],
        check=True, capture_output=True, env=_git_identity_env(),
    )
    got = plan.validate(
        ["implement"], SEATS, in_git_worktree=True,
        cwds=[str(wt)], run_root=root,
    )
    assert [s.id for s in got] == ["implement"]


def test_writing_seat_cwd_submodule_of_run_root_is_refused(tmp_path):
    """Registered submodule is tracked gitlink -> refused."""
    root = _git_worktree(tmp_path, "main")
    lib = _git_worktree(tmp_path, "lib")
    env = _git_identity_env()
    for path, msg in ((lib, "lib"), (root, "main")):
        (Path(path) / "f.txt").write_text("x\n", encoding="utf-8")
        subprocess.run(
            ["git", "-C", path, "-c", "core.hooksPath=/dev/null",
             "add", "f.txt"],
            check=True, capture_output=True, env=env,
        )
        subprocess.run(
            ["git", "-C", path, "-c", "core.hooksPath=/dev/null",
             "commit", "-m", msg],
            check=True, capture_output=True, env=env,
        )
    subprocess.run(
        ["git", "-C", root, "-c", "core.hooksPath=/dev/null",
         "-c", "protocol.file.allow=always",
         "submodule", "add", lib, "smod"],
        check=True, capture_output=True, env=env,
    )
    subprocess.run(
        ["git", "-C", root, "-c", "core.hooksPath=/dev/null",
         "commit", "-m", "add smod"],
        check=True, capture_output=True, env=env,
    )
    smod = str(Path(root) / "smod")
    # Own toplevel (submodule) — toplevel equality alone would accept.
    assert plan.git_toplevel(smod) != plan.git_toplevel(root)
    with pytest.raises(plan.PlanError) as exc:
        plan.validate(
            ["implement"], SEATS, in_git_worktree=True,
            cwds=[smod], run_root=root,
        )
    msg = str(exc.value)
    assert "implement" in msg
    assert "tree under review" in msg


def test_writing_seat_sibling_worktree_outside_run_root_is_accepted(tmp_path):
    """Documented layout: git worktree add ../sibling -> accepted."""
    root = _git_worktree(tmp_path, "main")
    _commit_empty(root)
    sibling = tmp_path / "sibling"
    subprocess.run(
        ["git", "-C", root, "-c", "core.hooksPath=/dev/null",
         "worktree", "add", str(sibling), "-b", "seat-sib"],
        check=True, capture_output=True, env=_git_identity_env(),
    )
    got = plan.validate(
        ["implement"], SEATS, in_git_worktree=True,
        cwds=[str(sibling)], run_root=root,
    )
    assert [s.id for s in got] == ["implement"]


def test_writing_seat_run_root_guard_pins_env_against_git_dir(tmp_path, monkeypatch):
    """Foreign GIT_DIR must not make a tracked sub accept (finding 3).

    Fixture is a non-empty tracked subdirectory. With FIXED_ENV the guard
    refuses; with the pin removed and GIT_DIR pointing at an unrelated
    repo, the same layout is accepted — so this test fails when the pin
    is reverted at the call site.
    """
    root = _git_worktree(tmp_path, "main")
    sub = _tracked_subdir_with_ignored(root)
    foreign = _git_worktree(tmp_path, "foreign")
    (Path(foreign) / "x.txt").write_text("y\n", encoding="utf-8")
    env = _git_identity_env()
    subprocess.run(
        ["git", "-C", foreign, "-c", "core.hooksPath=/dev/null", "add", "x.txt"],
        check=True, capture_output=True, env=env,
    )
    subprocess.run(
        ["git", "-C", foreign, "-c", "core.hooksPath=/dev/null", "commit", "-m", "f"],
        check=True, capture_output=True, env=env,
    )
    monkeypatch.setenv("GIT_DIR", str(Path(foreign) / ".git"))
    with pytest.raises(plan.PlanError) as exc:
        plan.validate(
            ["implement"], SEATS, in_git_worktree=True,
            cwds=[sub], run_root=root,
        )
    assert "tree under review" in str(exc.value)


def test_plan_fixed_env_is_verify_fixed_env():
    """One definition of the pinned environment (finding 4)."""
    import verify
    assert plan.FIXED_ENV is verify.FIXED_ENV


def test_cwd_guard_git_failed_message_names_git(tmp_path, monkeypatch):
    """When the guard cannot resolve containment, refuse naming git (finding 4)."""
    root = _git_worktree(tmp_path, "main")
    wt = _git_worktree(tmp_path, "seat-wt")
    monkeypatch.setattr(plan, "_path_is_under", lambda *a, **k: None)
    with pytest.raises(plan.PlanError) as exc:
        plan.validate(
            ["implement"], SEATS, in_git_worktree=True,
            cwds=[wt], run_root=root,
        )
    msg = str(exc.value)
    assert "implement" in msg
    assert "git failed" in msg


def test_cwd_is_tree_under_review_fails_closed_on_unresolvable(tmp_path, monkeypatch):
    """Compat helper still refuses when containment is unresolvable."""
    root = _git_worktree(tmp_path, "main")
    wt = _git_worktree(tmp_path, "seat-wt")
    monkeypatch.setattr(plan, "_path_is_under", lambda *a, **k: None)
    assert plan._cwd_is_tree_under_review(wt, root) is True
