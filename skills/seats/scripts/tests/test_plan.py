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
    # Panel half of the name: sizes must be named, not a tautology on "1".
    assert "1 or 3" in msg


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
        # "1 or 3" is the full panel-size claim; do not weaken to "1" in msg
        # ("1 or 3" already contains "1", so the disjunct was dead).
        assert "1 or 3" in msg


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
    """Build the repo under test rather than asserting on the ambient checkout.

    This used to walk `plan.__file__` up three parents and assert that
    directory carried a `.git`, which made the test a statement about where the
    skill happens to be installed. A copy of the tree outside a repository
    failed here while `is_git_repo` itself was correct -- measured 2026-09-12,
    running the suite from a scratchpad copy.
    """
    import subprocess

    repo = tmp_path / "repo"
    (repo / "sub").mkdir(parents=True)
    subprocess.run(["git", "init", "-q", str(repo)], check=True,
                   capture_output=True)
    assert plan.is_git_repo(str(repo)) is True
    assert plan.is_git_repo(str(repo / "sub")) is True

    outside = tmp_path / "outside"
    outside.mkdir()
    assert plan.is_git_repo(str(outside)) is False


def test_is_git_repo_surrogate_path_does_not_raise():
    """A lone surrogate in the path must not raise UnicodeDecodeError.

    text=True decodes stderr strictly; git echoes the path in
    ``fatal: cannot change to '…'``. Bytes mode returns False/None instead
    of taking the whole validate/dispatch run down.
    """
    path = "/tmp/nope\udcff"
    try:
        result = plan.is_git_repo(path)
    except UnicodeDecodeError:
        pytest.fail("is_git_repo raised UnicodeDecodeError on surrogate path")
    assert result in (False, None)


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
    """cwd is R itself -> refused (table row 1)."""
    root = _git_worktree(tmp_path, "main")
    assert plan._cwd_guard_verdict(root, root) == plan._GUARD_UNDER_REVIEW
    with pytest.raises(plan.PlanError) as exc:
        plan.validate(
            ["implement"], SEATS, in_git_worktree=True,
            cwds=[root], run_root=root,
        )
    msg = str(exc.value)
    assert "implement" in msg
    assert "cut a worktree" in msg
    assert "git failed" not in msg


def test_writing_seat_cwd_same_via_realpath_is_refused(tmp_path):
    """Symlinked spelling of the run root is the same worktree."""
    root = _git_worktree(tmp_path, "main")
    link = tmp_path / "alias"
    link.symlink_to(root)
    assert plan._cwd_guard_verdict(str(link), root) == plan._GUARD_UNDER_REVIEW
    with pytest.raises(plan.PlanError) as exc:
        plan.validate(
            ["implement"], SEATS, in_git_worktree=True,
            cwds=[str(link)], run_root=root,
        )
    assert "implement" in str(exc.value)
    assert "cut a worktree" in str(exc.value)
    assert "git failed" not in str(exc.value)


def test_writing_seat_distinct_worktree_still_accepted(tmp_path):
    root = _git_worktree(tmp_path, "main")
    wt = _git_worktree(tmp_path, "seat-wt")
    assert plan._cwd_guard_verdict(wt, root) == plan._GUARD_ACCEPT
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
    """Create root/sub with a tracked file and an ignored build artifact."""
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


def _case_variant(path):
    """Return a case-swapped spelling of path that still exists on disk.

    Skips when the filesystem is case-sensitive: a case-only variant is
    not the same inode there, so the fixture cannot exercise the path.
    """
    # Probe: create a temp dir and check whether the swapped spelling resolves.
    probe_parent = Path(path).resolve().parent
    probe = probe_parent / "_CaseProbe_Seats_"
    try:
        probe.mkdir(exist_ok=True)
        alt_probe = probe_parent / "_cASEpROBE_sEATS_"
        case_insensitive = alt_probe.exists() and probe.samefile(alt_probe)
    finally:
        try:
            probe.rmdir()
        except OSError:
            pass
    if not case_insensitive:
        pytest.skip("filesystem is case-sensitive; case-variant path N/A")
    alt = "".join(c.swapcase() if c.isalpha() else c for c in path)
    assert Path(alt).exists(), f"case variant missing: {alt}"
    assert Path(path).samefile(alt)
    return alt


def _linked_worktree(root, rel_or_abs, branch):
    """git worktree add; return path string."""
    dest = Path(rel_or_abs) if Path(rel_or_abs).is_absolute() else Path(root) / rel_or_abs
    subprocess.run(
        ["git", "-C", root, "-c", "core.hooksPath=/dev/null",
         "worktree", "add", str(dest), "-b", branch],
        check=True, capture_output=True, env=_git_identity_env(),
    )
    return str(dest)


def test_writing_seat_cwd_tracked_subdir_with_ignored_is_refused(tmp_path):
    """R/sub tracked with ignored entry inside -> refuse (table row 2)."""
    root = _git_worktree(tmp_path, "main")
    sub = _tracked_subdir_with_ignored(root)
    assert plan._cwd_guard_verdict(sub, root) == plan._GUARD_UNDER_REVIEW
    with pytest.raises(plan.PlanError) as exc:
        plan.validate(
            ["implement"], SEATS, in_git_worktree=True,
            cwds=[sub], run_root=root,
        )
    msg = str(exc.value)
    assert "implement" in msg
    assert "cut a worktree" in msg
    assert "git failed" not in msg


def test_writing_seat_cwd_empty_subdirectory_of_run_root_is_refused(tmp_path):
    """R/empty -> refuse (table row 3)."""
    root = _git_worktree(tmp_path, "main")
    sub = Path(root) / "empty"
    sub.mkdir()
    assert plan._cwd_guard_verdict(str(sub), root) == plan._GUARD_UNDER_REVIEW
    with pytest.raises(plan.PlanError) as exc:
        plan.validate(
            ["implement"], SEATS, in_git_worktree=True,
            cwds=[str(sub)], run_root=root,
        )
    msg = str(exc.value)
    assert "implement" in msg
    assert "cut a worktree" in msg
    assert "git failed" not in msg


def test_writing_seat_cwd_gitdir_file_sharing_superproject_is_refused(tmp_path):
    """R/alt with .git file gitdir: ../.git -> refuse (table row 4 / finding 2)."""
    root = _git_worktree(tmp_path, "main")
    _commit_empty(root)
    alt = Path(root) / "alt"
    alt.mkdir()
    (alt / ".git").write_text("gitdir: ../.git\n", encoding="utf-8")
    assert plan._cwd_guard_verdict(str(alt), root) == plan._GUARD_UNDER_REVIEW
    with pytest.raises(plan.PlanError) as exc:
        plan.validate(
            ["implement"], SEATS, in_git_worktree=True,
            cwds=[str(alt)], run_root=root,
        )
    msg = str(exc.value)
    assert "cut a worktree" in msg
    assert "git failed" not in msg


def test_writing_seat_cwd_submodule_of_run_root_is_refused(tmp_path):
    """Registered submodule is tracked gitlink -> refuse (table row 5)."""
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
    assert plan.git_toplevel(smod) != plan.git_toplevel(root)
    assert plan._cwd_guard_verdict(smod, root) == plan._GUARD_UNDER_REVIEW
    with pytest.raises(plan.PlanError) as exc:
        plan.validate(
            ["implement"], SEATS, in_git_worktree=True,
            cwds=[smod], run_root=root,
        )
    msg = str(exc.value)
    assert "implement" in msg
    assert "cut a worktree" in msg
    assert "git failed" not in msg


def test_writing_seat_cwd_worktree_inside_git_dir_is_refused(tmp_path):
    """R/.git/wtx/w linked worktree -> refuse (table row 6 / finding 7)."""
    root = _git_worktree(tmp_path, "main")
    _commit_empty(root)
    wtx = Path(root) / ".git" / "wtx" / "w"
    wtx.parent.mkdir(parents=True)
    subprocess.run(
        ["git", "-C", root, "-c", "core.hooksPath=/dev/null",
         "worktree", "add", str(wtx), "-b", "inside-git"],
        check=True, capture_output=True, env=_git_identity_env(),
    )
    assert plan._cwd_guard_verdict(str(wtx), root) == plan._GUARD_UNDER_REVIEW
    with pytest.raises(plan.PlanError) as exc:
        plan.validate(
            ["implement"], SEATS, in_git_worktree=True,
            cwds=[str(wtx)], run_root=root,
        )
    msg = str(exc.value)
    assert "cut a worktree" in msg
    assert "git failed" not in msg


def test_writing_seat_nested_linked_worktree_still_accepted(tmp_path):
    """git worktree add ./wt under run_root -> accept (table row 7)."""
    root = _git_worktree(tmp_path, "main")
    _commit_empty(root)
    wt = _linked_worktree(root, "wt", "seat-wt")
    assert plan._cwd_guard_verdict(wt, root) == plan._GUARD_ACCEPT
    got = plan.validate(
        ["implement"], SEATS, in_git_worktree=True,
        cwds=[wt], run_root=root,
    )
    assert [s.id for s in got] == ["implement"]


def test_writing_seat_sibling_worktree_outside_run_root_is_accepted(tmp_path):
    """git worktree add ../sibling -> accept (table row 8)."""
    root = _git_worktree(tmp_path, "main")
    _commit_empty(root)
    sibling = tmp_path / "sibling"
    _linked_worktree(root, str(sibling), "seat-sib")
    assert plan._cwd_guard_verdict(str(sibling), root) == plan._GUARD_ACCEPT
    got = plan.validate(
        ["implement"], SEATS, in_git_worktree=True,
        cwds=[str(sibling)], run_root=root,
    )
    assert [s.id for s in got] == ["implement"]


def test_writing_seat_cwd_repo_root_when_run_root_is_subdir_is_refused(tmp_path):
    """cwd=R, run_root=R/sub -> refuse (table row 9 / finding 1)."""
    root = _git_worktree(tmp_path, "main")
    sub = Path(root) / "sub"
    sub.mkdir()
    assert plan._cwd_guard_verdict(root, str(sub)) == plan._GUARD_UNDER_REVIEW
    with pytest.raises(plan.PlanError) as exc:
        plan.validate(
            ["implement"], SEATS, in_git_worktree=True,
            cwds=[root], run_root=str(sub),
        )
    msg = str(exc.value)
    assert "cut a worktree" in msg
    assert "git failed" not in msg


def test_writing_seat_cwd_sibling_of_run_root_subdir_is_refused(tmp_path):
    """cwd=R/other, run_root=R/sub -> refuse (table row 10 / finding 1)."""
    root = _git_worktree(tmp_path, "main")
    sub = Path(root) / "sub"
    other = Path(root) / "other"
    sub.mkdir()
    other.mkdir()
    assert plan._cwd_guard_verdict(str(other), str(sub)) == plan._GUARD_UNDER_REVIEW
    with pytest.raises(plan.PlanError) as exc:
        plan.validate(
            ["implement"], SEATS, in_git_worktree=True,
            cwds=[str(other)], run_root=str(sub),
        )
    msg = str(exc.value)
    assert "cut a worktree" in msg
    assert "git failed" not in msg


def test_writing_seat_linked_worktree_when_run_root_is_subdir_is_accepted(tmp_path):
    """cwd=R/wt, run_root=R/sub -> accept (table row 11)."""
    root = _git_worktree(tmp_path, "main")
    _commit_empty(root)
    sub = Path(root) / "sub"
    sub.mkdir()
    wt = _linked_worktree(root, "wt", "seat-wt-sub")
    assert plan._cwd_guard_verdict(wt, str(sub)) == plan._GUARD_ACCEPT
    got = plan.validate(
        ["implement"], SEATS, in_git_worktree=True,
        cwds=[wt], run_root=str(sub),
    )
    assert [s.id for s in got] == ["implement"]


def test_writing_seat_cwd_case_variant_run_root_still_refused(tmp_path):
    """R/sub with case-variant run_root spelling -> refuse (table row 12 / finding 3)."""
    root = _git_worktree(tmp_path, "main")
    sub = _tracked_subdir_with_ignored(root)
    alt = _case_variant(root)
    assert plan._rel_under(sub, alt) is not None
    assert plan._cwd_guard_verdict(sub, alt) == plan._GUARD_UNDER_REVIEW
    with pytest.raises(plan.PlanError) as exc:
        plan.validate(
            ["implement"], SEATS, in_git_worktree=True,
            cwds=[sub], run_root=alt,
        )
    msg = str(exc.value)
    assert "cut a worktree" in msg
    assert "git failed" not in msg


def test_writing_seat_linked_worktree_case_variant_run_root_accepted(tmp_path):
    """R/wt with case-variant run_root -> accept (table row 13 / finding 3)."""
    root = _git_worktree(tmp_path, "main")
    _commit_empty(root)
    wt = _linked_worktree(root, "wt", "seat-wt-case")
    alt = _case_variant(root)
    assert plan._cwd_guard_verdict(wt, alt) == plan._GUARD_ACCEPT
    got = plan.validate(
        ["implement"], SEATS, in_git_worktree=True,
        cwds=[wt], run_root=alt,
    )
    assert [s.id for s in got] == ["implement"]


def test_writing_seat_case_variant_linked_worktree_accepted(tmp_path):
    """case-variant R/wt with run_root R -> accept (table row 14 / finding 3)."""
    root = _git_worktree(tmp_path, "main")
    _commit_empty(root)
    wt = _linked_worktree(root, "wt", "seat-wt-case2")
    alt_wt = _case_variant(wt)
    assert plan._cwd_guard_verdict(alt_wt, root) == plan._GUARD_ACCEPT
    got = plan.validate(
        ["implement"], SEATS, in_git_worktree=True,
        cwds=[alt_wt], run_root=root,
    )
    assert [s.id for s in got] == ["implement"]


def test_writing_seat_run_root_guard_pins_env_against_git_dir(tmp_path, monkeypatch):
    """Foreign GIT_DIR must not make a same-worktree cwd accept.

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
    assert plan._cwd_guard_verdict(sub, root) == plan._GUARD_UNDER_REVIEW
    with pytest.raises(plan.PlanError) as exc:
        plan.validate(
            ["implement"], SEATS, in_git_worktree=True,
            cwds=[sub], run_root=root,
        )
    msg = str(exc.value)
    assert "cut a worktree" in msg
    assert "git failed" not in msg


def test_plan_fixed_env_is_verify_fixed_env():
    """One definition of the pinned environment."""
    import verify
    assert plan.FIXED_ENV is verify.FIXED_ENV


def test_cwd_guard_git_failed_message_names_git(tmp_path, monkeypatch):
    """When git cannot classify the worktree, refuse naming git."""
    root = _git_worktree(tmp_path, "main")
    wt = _git_worktree(tmp_path, "seat-wt")
    monkeypatch.setattr(plan, "git_absolute_git_dir", lambda *a, **k: None)
    assert plan._cwd_guard_verdict(wt, root) == plan._GUARD_GIT_FAILED
    with pytest.raises(plan.PlanError) as exc:
        plan.validate(
            ["implement"], SEATS, in_git_worktree=True,
            cwds=[wt], run_root=root,
        )
    msg = str(exc.value)
    assert "implement" in msg
    assert "git failed" in msg
    assert "cut a worktree" not in msg
    # Finding 3: git-failed text must not share the under-review phrase.
    assert "tree under review" not in msg


def test_cwd_guard_fails_closed_on_unresolvable(tmp_path, monkeypatch):
    """Shipped guard refuses when a path will not resolve (finding 6)."""
    root = _git_worktree(tmp_path, "main")
    wt = _git_worktree(tmp_path, "seat-wt")
    monkeypatch.setattr(plan, "_path_resolves", lambda p: False)
    assert plan._cwd_guard_verdict(wt, root) == plan._GUARD_GIT_FAILED
    with pytest.raises(plan.PlanError) as exc:
        plan.validate(
            ["implement"], SEATS, in_git_worktree=True,
            cwds=[wt], run_root=root,
        )
    assert "git failed" in str(exc.value)


def test_main_git_failure_on_run_root_names_git(monkeypatch, capsys, tmp_path):
    """plan.main must not collapse is_git_repo None into 'not a git repo' (finding 5)."""
    monkeypatch.setattr(plan, "is_git_repo", lambda path=".": None)
    monkeypatch.setattr(plan.catalog, "load", lambda: SEATS)
    code = plan.main(["implement"])
    err = capsys.readouterr().err
    assert code == 1
    assert "git failed" in err
    assert "Writing seats may only be chosen in a git repo" not in err


def test_dispatch_git_failure_on_run_root_names_git(monkeypatch, capsys, tmp_path):
    """dispatch.main must not collapse is_git_repo None into layout message (finding 5)."""
    import dispatch
    import json

    briefs = tmp_path / "briefs.json"
    briefs.write_text(
        json.dumps([{
            "seat": "implement",
            "brief": "b",
            "cwd": str(tmp_path / "wt"),
        }]),
        encoding="utf-8",
    )
    dest = tmp_path / "dest"
    dest.mkdir()
    monkeypatch.setattr(plan, "is_git_repo", lambda path=".": None)
    monkeypatch.setattr(dispatch.catalog, "load", lambda: SEATS)
    code = dispatch.main(
        ["--briefs", str(briefs), "--dest", str(dest), "--cwd", str(tmp_path)]
    )
    err = capsys.readouterr().err
    assert code == 1
    assert "git failed" in err
    assert "Writing seats may only be chosen in a git repo" not in err


def test_writing_seat_cwd_case_variant_submodule_is_refused(tmp_path):
    """Case-variant spelling of a submodule cwd is under_review (finding 1/4).

    Rule step 4 must use toplevel(cwd), never the raw cwd string, so
    git's case-sensitive index still sees the tracked gitlink.
    """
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
    alt = _case_variant(smod)
    # Canonical toplevel matches despite operator spelling.
    assert plan.git_toplevel(alt) == plan.git_toplevel(smod)
    assert plan._cwd_guard_verdict(alt, root) == plan._GUARD_UNDER_REVIEW
    with pytest.raises(plan.PlanError) as exc:
        plan.validate(
            ["implement"], SEATS, in_git_worktree=True,
            cwds=[alt], run_root=root,
        )
    msg = str(exc.value)
    assert "cut a worktree" in msg
    assert "git failed" not in msg


def test_writing_seat_cwd_inside_submodule_is_refused(tmp_path):
    """R/smod/deep resolves to submodule toplevel and is refused."""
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
    deep = Path(root) / "smod" / "deep"
    deep.mkdir()
    assert plan._cwd_guard_verdict(str(deep), root) == plan._GUARD_UNDER_REVIEW


def test_writing_seat_main_tree_when_run_root_is_linked_worktree_refused(tmp_path):
    """cwd=R (main), run_root=R/wt -> under_review (finding 2).

    The main tree encloses the linked worktree run root.
    """
    root = _git_worktree(tmp_path, "main")
    _commit_empty(root)
    wt = _linked_worktree(root, "wt", "seat-enclose")
    assert plan._cwd_guard_verdict(root, wt) == plan._GUARD_UNDER_REVIEW
    with pytest.raises(plan.PlanError) as exc:
        plan.validate(
            ["implement"], SEATS, in_git_worktree=True,
            cwds=[root], run_root=wt,
        )
    msg = str(exc.value)
    assert "cut a worktree" in msg
    assert "git failed" not in msg


def test_writing_seat_core_worktree_foreign_repo_refused(tmp_path):
    """Separate repo with core.worktree=run_root is under_review (finding 5).

    Same working tree, two git dirs: step 2 samefile(Cc, T).
    """
    root = _git_worktree(tmp_path, "root")
    _commit_empty(root)
    (Path(root) / "tracked.txt").write_text("t\n", encoding="utf-8")
    env = _git_identity_env()
    subprocess.run(
        ["git", "-C", root, "-c", "core.hooksPath=/dev/null",
         "add", "tracked.txt"],
        check=True, capture_output=True, env=env,
    )
    subprocess.run(
        ["git", "-C", root, "-c", "core.hooksPath=/dev/null",
         "commit", "-m", "t"],
        check=True, capture_output=True, env=env,
    )
    fake = tmp_path / "fake"
    fake.mkdir()
    # Non-bare repo with core.worktree pointing at root.
    fake_repo = fake / "repo"
    fake_repo.mkdir()
    subprocess.run(
        ["git", "init"], cwd=str(fake_repo), check=True, capture_output=True,
    )
    subprocess.run(
        ["git", "-C", str(fake_repo), "config", "core.worktree", root],
        check=True, capture_output=True,
    )
    # Fixture precondition: git must share the toplevel. Fail loud if not.
    top_fake = plan.git_toplevel(str(fake_repo))
    top_root = plan.git_toplevel(root)
    assert top_fake is not None and top_root is not None, (
        f"git did not resolve core.worktree toplevel: "
        f"fake={top_fake!r} root={top_root!r}"
    )
    assert Path(top_fake).samefile(top_root), (
        f"core.worktree layout not sharing toplevel: "
        f"{top_fake!r} vs {top_root!r}"
    )
    assert plan._cwd_guard_verdict(str(fake_repo), root) == plan._GUARD_UNDER_REVIEW


def test_path_resolves_missing_and_nul():
    """_path_resolves fails closed on missing paths and NUL (finding 6)."""
    assert plan._path_resolves("/no/such/path/at/all") is False
    assert plan._path_resolves("bad\x00path") is False
    # Existing path still true.
    assert plan._path_resolves(".") is True


def test_git_common_dir_absolute_without_path_format(tmp_path, monkeypatch):
    """git_common_dir avoids --path-format and joins a relative answer."""
    root = _git_worktree(tmp_path, "main")
    calls = []
    real = plan._git_rev_parse

    def spy(path, *rev_args):
        calls.append(rev_args)
        return real(path, *rev_args)

    monkeypatch.setattr(plan, "_git_rev_parse", spy)
    common = plan.git_common_dir(root)
    assert common is not None
    assert Path(common).is_absolute()
    assert Path(common).samefile(Path(root) / ".git")
    assert calls, "git_common_dir must call _git_rev_parse"
    for rev_args in calls:
        assert not any(
            a.startswith("--path-format") for a in rev_args
        ), rev_args

    # Relative answer must be joined against path before realpath.
    def relative_stub(path, *rev_args):
        assert not any(a.startswith("--path-format") for a in rev_args)
        return ".git"

    monkeypatch.setattr(plan, "_git_rev_parse", relative_stub)
    joined = plan.git_common_dir(root)
    assert joined is not None
    assert Path(joined).is_absolute()
    assert Path(joined).samefile(Path(root) / ".git")


def _add_submodule(parent, source, name):
    """Add source as submodule name under parent and commit."""
    env = _git_identity_env()
    subprocess.run(
        ["git", "-C", parent, "-c", "core.hooksPath=/dev/null",
         "-c", "protocol.file.allow=always",
         "submodule", "add", source, name],
        check=True, capture_output=True, env=env,
    )
    subprocess.run(
        ["git", "-C", parent, "-c", "core.hooksPath=/dev/null",
         "commit", "-m", f"add {name}"],
        check=True, capture_output=True, env=env,
    )


def _repo_with_file(tmp_path, name, content="x\n"):
    root = _git_worktree(tmp_path, name)
    (Path(root) / "f.txt").write_text(content, encoding="utf-8")
    env = _git_identity_env()
    subprocess.run(
        ["git", "-C", root, "-c", "core.hooksPath=/dev/null", "add", "f.txt"],
        check=True, capture_output=True, env=env,
    )
    subprocess.run(
        ["git", "-C", root, "-c", "core.hooksPath=/dev/null",
         "commit", "-m", name],
        check=True, capture_output=True, env=env,
    )
    return root


def _nested_submodule_tree(tmp_path, smod_path="smod"):
    """R with submodule at smod_path that itself holds submodule inner."""
    root = _repo_with_file(tmp_path, "main")
    lib = _repo_with_file(tmp_path, "lib", "l\n")
    inner = _repo_with_file(tmp_path, "inner", "i\n")
    _add_submodule(lib, inner, "inner")
    # If smod_path has parent dirs, create and track them first.
    smod_parent = Path(root) / Path(smod_path).parent
    if Path(smod_path).parent != Path("."):
        smod_parent.mkdir(parents=True, exist_ok=True)
        tracked = smod_parent / "tracked.py"
        if not tracked.exists():
            tracked.write_text("t\n", encoding="utf-8")
            env = _git_identity_env()
            rel = str(Path(smod_path).parent / "tracked.py")
            subprocess.run(
                ["git", "-C", root, "-c", "core.hooksPath=/dev/null",
                 "add", rel],
                check=True, capture_output=True, env=env,
            )
            subprocess.run(
                ["git", "-C", root, "-c", "core.hooksPath=/dev/null",
                 "commit", "-m", "track parent"],
                check=True, capture_output=True, env=env,
            )
    _add_submodule(root, lib, smod_path)
    env = _git_identity_env()
    subprocess.run(
        ["git", "-C", root, "-c", "protocol.file.allow=always",
         "submodule", "update", "--init", "--recursive"],
        check=True, capture_output=True, env=env,
    )
    return root


def test_writing_seat_cwd_submodule_of_submodule_is_refused(tmp_path):
    """R/smod/inner (submodule of a submodule) -> under_review."""
    root = _nested_submodule_tree(tmp_path, "smod")
    inner = str(Path(root) / "smod" / "inner")
    assert plan.git_toplevel(inner) != plan.git_toplevel(root)
    assert plan._cwd_guard_verdict(inner, root) == plan._GUARD_UNDER_REVIEW
    with pytest.raises(plan.PlanError) as exc:
        plan.validate(
            ["implement"], SEATS, in_git_worktree=True,
            cwds=[inner], run_root=root,
        )
    assert "cut a worktree" in str(exc.value)
    assert "git failed" not in str(exc.value)


def test_writing_seat_cwd_git_init_under_gitlink_is_refused(tmp_path):
    """R/smod/scratch plain git init under a gitlink -> under_review."""
    root = _repo_with_file(tmp_path, "main")
    lib = _repo_with_file(tmp_path, "lib")
    _add_submodule(root, lib, "smod")
    scratch = Path(root) / "smod" / "scratch"
    scratch.mkdir()
    subprocess.run(
        ["git", "init"], cwd=str(scratch), check=True, capture_output=True,
    )
    (scratch / "x.txt").write_text("x\n", encoding="utf-8")
    env = _git_identity_env()
    subprocess.run(
        ["git", "-C", str(scratch), "-c", "core.hooksPath=/dev/null",
         "add", "x.txt"],
        check=True, capture_output=True, env=env,
    )
    subprocess.run(
        ["git", "-C", str(scratch), "-c", "core.hooksPath=/dev/null",
         "commit", "-m", "scratch"],
        check=True, capture_output=True, env=env,
    )
    assert plan._cwd_guard_verdict(str(scratch), root) == plan._GUARD_UNDER_REVIEW


def test_writing_seat_cwd_worktree_cut_from_submodule_is_refused(tmp_path):
    """R/smod/wt worktree cut from the submodule -> under_review."""
    root = _repo_with_file(tmp_path, "main")
    lib = _repo_with_file(tmp_path, "lib")
    _add_submodule(root, lib, "smod")
    smod = str(Path(root) / "smod")
    wt = Path(root) / "smod" / "wt"
    subprocess.run(
        ["git", "-C", smod, "-c", "core.hooksPath=/dev/null",
         "worktree", "add", str(wt), "-b", "smod-wt"],
        check=True, capture_output=True, env=_git_identity_env(),
    )
    assert plan._cwd_guard_verdict(str(wt), root) == plan._GUARD_UNDER_REVIEW


def test_writing_seat_cwd_nested_submodule_not_first_component_is_refused(tmp_path):
    """R/sub/smod/inner where gitlink is not first path component -> under_review."""
    root = _nested_submodule_tree(tmp_path, "sub/smod")
    inner = str(Path(root) / "sub" / "smod" / "inner")
    assert plan._cwd_guard_verdict(inner, root) == plan._GUARD_UNDER_REVIEW
    with pytest.raises(plan.PlanError) as exc:
        plan.validate(
            ["implement"], SEATS, in_git_worktree=True,
            cwds=[inner], run_root=root,
        )
    assert "cut a worktree" in str(exc.value)


def test_writing_seat_cwd_git_init_under_tracked_dir_is_accepted(tmp_path):
    """R/sub/nested plain git init under a tracked dir -> accept.

    Distinguishes gitlink-ancestor rule from a tracked-ancestor rule: sub is
    tracked ordinary content, not a gitlink, so nested is harmless.
    """
    root = _repo_with_file(tmp_path, "main")
    sub = Path(root) / "sub"
    sub.mkdir()
    (sub / "tracked.py").write_text("t\n", encoding="utf-8")
    env = _git_identity_env()
    subprocess.run(
        ["git", "-C", root, "-c", "core.hooksPath=/dev/null",
         "add", "sub/tracked.py"],
        check=True, capture_output=True, env=env,
    )
    subprocess.run(
        ["git", "-C", root, "-c", "core.hooksPath=/dev/null",
         "commit", "-m", "sub"],
        check=True, capture_output=True, env=env,
    )
    # Place a gitlink BELOW sub so a naive "any 160000 under prefix" rule fails.
    lib = _repo_with_file(tmp_path, "lib")
    _add_submodule(root, lib, "sub/smod")
    nested = Path(root) / "sub" / "nested"
    nested.mkdir()
    subprocess.run(
        ["git", "init"], cwd=str(nested), check=True, capture_output=True,
    )
    (nested / "x.txt").write_text("x\n", encoding="utf-8")
    subprocess.run(
        ["git", "-C", str(nested), "-c", "core.hooksPath=/dev/null",
         "add", "x.txt"],
        check=True, capture_output=True, env=env,
    )
    subprocess.run(
        ["git", "-C", str(nested), "-c", "core.hooksPath=/dev/null",
         "commit", "-m", "nested"],
        check=True, capture_output=True, env=env,
    )
    # Helper must not treat ordinary tracked dir `sub` as a gitlink.
    assert plan._gitlink_at_or_above(root, str(nested)) is False
    assert plan._cwd_guard_verdict(str(nested), root) == plan._GUARD_ACCEPT
    got = plan.validate(
        ["implement"], SEATS, in_git_worktree=True,
        cwds=[str(nested)], run_root=root,
    )
    assert [s.id for s in got] == ["implement"]


def test_writing_seat_cwd_worktree_under_tracked_dir_is_accepted(tmp_path):
    """R/sub/wt2 worktree cut under a tracked dir -> accept."""
    root = _repo_with_file(tmp_path, "main")
    sub = Path(root) / "sub"
    sub.mkdir()
    (sub / "tracked.py").write_text("t\n", encoding="utf-8")
    env = _git_identity_env()
    subprocess.run(
        ["git", "-C", root, "-c", "core.hooksPath=/dev/null",
         "add", "sub/tracked.py"],
        check=True, capture_output=True, env=env,
    )
    subprocess.run(
        ["git", "-C", root, "-c", "core.hooksPath=/dev/null",
         "commit", "-m", "sub"],
        check=True, capture_output=True, env=env,
    )
    wt2 = Path(root) / "sub" / "wt2"
    subprocess.run(
        ["git", "-C", root, "-c", "core.hooksPath=/dev/null",
         "worktree", "add", str(wt2), "-b", "sub-wt2"],
        check=True, capture_output=True, env=env,
    )
    assert plan._cwd_guard_verdict(str(wt2), root) == plan._GUARD_ACCEPT
    got = plan.validate(
        ["implement"], SEATS, in_git_worktree=True,
        cwds=[str(wt2)], run_root=root,
    )
    assert [s.id for s in got] == ["implement"]


def _rename_on_disk(src, dst):
    """Rename src to dst on disk without updating the git index."""
    Path(src).rename(dst)
    return str(dst)


def test_writing_seat_cwd_case_renamed_submodule_dir_is_refused(tmp_path):
    """Index spells smod; disk is SMOD — refuse at SMOD and SMOD/inner.

    String equality against the filesystem-derived prefix misses the gitlink;
    inode containment against the whole index must catch both depths.
    """
    root = _repo_with_file(tmp_path, "main")
    lib = _repo_with_file(tmp_path, "lib")
    _add_submodule(root, lib, "smod")
    smod = Path(root) / "smod"
    # Probe case-insensitivity the same way as _case_variant.
    probe = Path(root) / "_CaseProbe_Seats_"
    try:
        probe.mkdir(exist_ok=True)
        alt_probe = Path(root) / "_cASEpROBE_sEATS_"
        case_insensitive = alt_probe.exists() and probe.samefile(alt_probe)
    finally:
        try:
            probe.rmdir()
        except OSError:
            pass
    if not case_insensitive:
        pytest.skip("filesystem is case-sensitive; case-renamed dir N/A")
    renamed = Path(root) / "SMOD"
    _rename_on_disk(smod, renamed)
    # Index still has smod; pathspec on SMOD finds nothing.
    env = _git_identity_env()
    empty = subprocess.run(
        ["git", "-C", root, "ls-files", "-s", "--", "SMOD"],
        capture_output=True, text=True, env=env,
    )
    assert empty.stdout == ""
    present = subprocess.run(
        ["git", "-C", root, "ls-files", "-s", "--", "smod"],
        capture_output=True, text=True, env=env,
    )
    assert "160000" in present.stdout

    assert plan._cwd_guard_verdict(str(renamed), root) == plan._GUARD_UNDER_REVIEW
    with pytest.raises(plan.PlanError) as exc:
        plan.validate(
            ["implement"], SEATS, in_git_worktree=True,
            cwds=[str(renamed)], run_root=root,
        )
    assert "cut a worktree" in str(exc.value)
    assert "git failed" not in str(exc.value)

    inner = renamed / "inner"
    inner.mkdir()
    subprocess.run(
        ["git", "init"], cwd=str(inner), check=True, capture_output=True,
    )
    (inner / "x.txt").write_text("x\n", encoding="utf-8")
    subprocess.run(
        ["git", "-C", str(inner), "-c", "core.hooksPath=/dev/null",
         "add", "x.txt"],
        check=True, capture_output=True, env=env,
    )
    subprocess.run(
        ["git", "-C", str(inner), "-c", "core.hooksPath=/dev/null",
         "commit", "-m", "inner"],
        check=True, capture_output=True, env=env,
    )
    assert plan._cwd_guard_verdict(str(inner), root) == plan._GUARD_UNDER_REVIEW
    with pytest.raises(plan.PlanError) as exc2:
        plan.validate(
            ["implement"], SEATS, in_git_worktree=True,
            cwds=[str(inner)], run_root=root,
        )
    assert "cut a worktree" in str(exc2.value)


def test_writing_seat_cwd_nfd_submodule_dir_is_refused(tmp_path):
    """Index holds NFC gitlink; disk path is NFD — refuse at depth.

    git's pathspec may match via core.precomposeunicode and print the NFC
    index spelling; string equality against the NFD prefix then rejects the
    hit. Inode containment must still refuse.

    When the skip below fires (prefix already NFC), this test's coverage of
    the NFD hazard is exactly zero: every assertion after it — including the
    only one that distinguishes inode containment from string containment —
    never runs. That is intentional; removing the skip fails on a normalising
    volume. The inode property is then single-pinned by the symlink test on
    any normalising or case-sensitive filesystem (including Linux CI). The
    skip is not only for a normalising filesystem: git's core.precomposeunicode
    can also produce prefix == nfc on a non-normalising volume.
    """
    import unicodedata
    nfc = unicodedata.normalize("NFC", "がぞう")
    nfd = unicodedata.normalize("NFD", "がぞう")
    if nfc == nfd:
        pytest.skip("NFC and NFD forms are identical")
    root = _repo_with_file(tmp_path, "main")
    lib = _repo_with_file(tmp_path, "lib")
    _add_submodule(root, lib, nfc)
    # Force on-disk NFD spelling. On APFS both forms resolve, but listdir
    # and realpath basenames follow the last rename's form — which is what
    # breaks path-string equality against the NFC index entry.
    nfc_path = Path(root) / nfc
    nfd_path = Path(root) / nfd
    try:
        nfc_path.rename(nfd_path)
    except OSError:
        pass
    if not nfd_path.exists():
        pytest.skip("filesystem did not preserve NFD spelling")
    if not (Path(root) / nfc).exists():
        pytest.skip("index NFC spelling does not resolve on this FS")
    if not Path(root, nfc).samefile(Path(root, nfd)):
        pytest.skip("NFC and NFD are different inodes on this FS")
    env = _git_identity_env()
    # Submodule directory itself is refused (tracked or gitlink).
    assert plan._cwd_guard_verdict(str(Path(root) / nfd), root) == plan._GUARD_UNDER_REVIEW

    inner = Path(root) / nfd / "inner"
    inner.mkdir()
    subprocess.run(
        ["git", "init"], cwd=str(inner), check=True, capture_output=True,
    )
    (inner / "x.txt").write_text("x\n", encoding="utf-8")
    subprocess.run(
        ["git", "-C", str(inner), "-c", "core.hooksPath=/dev/null",
         "add", "x.txt"],
        check=True, capture_output=True, env=env,
    )
    subprocess.run(
        ["git", "-C", str(inner), "-c", "core.hooksPath=/dev/null",
         "commit", "-m", "inner"],
        check=True, capture_output=True, env=env,
    )
    # Prove the path-string trap: _rel_under basenames are NFD, index is NFC.
    cwd_top = plan.git_toplevel(str(inner))
    rel = plan._rel_under(cwd_top, root)
    assert rel is not None and rel != "."
    prefix = Path(rel).parts[0]
    assert unicodedata.normalize("NFD", prefix) == nfd
    if prefix == nfc:
        pytest.skip(
            "prefix already NFC (filesystem normalisation and/or "
            "git core.precomposeunicode); NFD-hazard coverage is zero here — "
            "inode containment is single-pinned by the symlink test"
        )
    assert prefix != nfc  # string equality against index spelling would miss
    assert plan._cwd_guard_verdict(str(inner), root) == plan._GUARD_UNDER_REVIEW
    with pytest.raises(plan.PlanError) as exc:
        plan.validate(
            ["implement"], SEATS, in_git_worktree=True,
            cwds=[str(inner)], run_root=root,
        )
    assert "cut a worktree" in str(exc.value)
    assert "git failed" not in str(exc.value)


def test_writing_seat_cwd_pathspec_magic_dirname_is_accepted(tmp_path):
    """A directory literally named :(x) must not make the guard git_failed.

    Per-component pathspecs treat ':(x)' as pathspec magic. Listing the whole
    index with no pathspec avoids that; nested under :(x) is untracked and
    accepted.
    """
    root = _repo_with_file(tmp_path, "main")
    magic = Path(root) / ":(x)"
    magic.mkdir()
    nested = magic / "nested"
    nested.mkdir()
    subprocess.run(
        ["git", "init"], cwd=str(nested), check=True, capture_output=True,
    )
    (nested / "x.txt").write_text("x\n", encoding="utf-8")
    env = _git_identity_env()
    subprocess.run(
        ["git", "-C", str(nested), "-c", "core.hooksPath=/dev/null",
         "add", "x.txt"],
        check=True, capture_output=True, env=env,
    )
    subprocess.run(
        ["git", "-C", str(nested), "-c", "core.hooksPath=/dev/null",
         "commit", "-m", "nested"],
        check=True, capture_output=True, env=env,
    )
    assert plan._cwd_guard_verdict(str(nested), root) == plan._GUARD_ACCEPT
    got = plan.validate(
        ["implement"], SEATS, in_git_worktree=True,
        cwds=[str(nested)], run_root=root,
    )
    assert [s.id for s in got] == ["implement"]


def _tracked_magic_nested_worktree(tmp_path, dirname):
    """Run root with dirname/f.txt tracked, then git init inside dirname.

    Writing into the nested worktree moves the superproject rev (porcelain
    `` M dirname/f.txt``). Without ``--literal-pathspecs`` the tracked check
    misreads the pathspec and the guard accepts.
    """
    env = _git_identity_env()
    root = _repo_with_file(tmp_path, "main")
    magic = Path(root) / dirname
    magic.mkdir()
    (magic / "f.txt").write_text("f\n", encoding="utf-8")
    subprocess.run(
        ["git", "-C", root, "--literal-pathspecs", "-c", "core.hooksPath=/dev/null",
         "add", f"{dirname}/f.txt"],
        check=True, capture_output=True, env=env,
    )
    subprocess.run(
        ["git", "-C", root, "-c", "core.hooksPath=/dev/null",
         "commit", "-m", "track magic"],
        check=True, capture_output=True, env=env,
    )
    subprocess.run(
        ["git", "init"], cwd=str(magic), check=True, capture_output=True,
    )
    (magic / "seat.txt").write_text("s\n", encoding="utf-8")
    subprocess.run(
        ["git", "-C", str(magic), "-c", "core.hooksPath=/dev/null",
         "add", "seat.txt"],
        check=True, capture_output=True, env=env,
    )
    subprocess.run(
        ["git", "-C", str(magic), "-c", "core.hooksPath=/dev/null",
         "commit", "-m", "seat"],
        check=True, capture_output=True, env=env,
    )
    return root, str(magic)


def test_writing_seat_cwd_tracked_pathspec_magic_invalid_is_refused(tmp_path):
    """Tracked dir literally named :(x) (loud: plain ls-files rc 128) -> under_review.

    Plain pathspecs exit 128 ("Invalid pathspec magic"); without
    --literal-pathspecs the helper treats that as untracked and the guard
    accepts while a write still moves the run root's rev.
    """
    root, cwd = _tracked_magic_nested_worktree(tmp_path, ":(x)")
    assert plan._tracked_in_superproject(root, cwd) is True
    assert plan._cwd_guard_verdict(cwd, root) == plan._GUARD_UNDER_REVIEW
    with pytest.raises(plan.PlanError) as exc:
        plan.validate(
            ["implement"], SEATS, in_git_worktree=True,
            cwds=[cwd], run_root=root,
        )
    assert "cut a worktree" in str(exc.value)


def test_writing_seat_cwd_tracked_pathspec_magic_valid_is_refused(tmp_path):
    """Tracked dir literally named :(icase)q (quiet: plain ls-files rc 1) -> under_review.

    Valid pathspec magic exits 1 — the same code as a genuine miss — so an
    rc-only fix that only special-cases 128 still accepts. --literal-pathspecs
    makes the lookup answer tracked (0).
    """
    root, cwd = _tracked_magic_nested_worktree(tmp_path, ":(icase)q")
    assert plan._tracked_in_superproject(root, cwd) is True
    assert plan._cwd_guard_verdict(cwd, root) == plan._GUARD_UNDER_REVIEW
    with pytest.raises(plan.PlanError) as exc:
        plan.validate(
            ["implement"], SEATS, in_git_worktree=True,
            cwds=[cwd], run_root=root,
        )
    assert "cut a worktree" in str(exc.value)


def test_tracked_in_superproject_rc_128_is_none_not_false(monkeypatch, tmp_path):
    """ls-files rc 128 must yield None so the guard is git_failed, not accept.

    Pins the three-outcome discipline without depending on a magic name:
    --literal-pathspecs can make the two magic-name tests pass even if a
    future edit collapses rc 128 back into False.
    """
    root = _repo_with_file(tmp_path, "main")
    nested = Path(root) / "nested"
    nested.mkdir()
    subprocess.run(
        ["git", "init"], cwd=str(nested), check=True, capture_output=True,
    )
    real_run = subprocess.run

    def fake_run(argv, *args, **kwargs):
        argv = list(argv)
        if "ls-files" in argv and "--error-unmatch" in argv:
            class P:
                returncode = 128
                stdout = b""
                stderr = b"fatal: simulated\n"
            return P()
        return real_run(argv, *args, **kwargs)

    monkeypatch.setattr(subprocess, "run", fake_run)
    assert plan._tracked_in_superproject(root, str(nested)) is None
    assert plan._cwd_guard_verdict(str(nested), root) == plan._GUARD_GIT_FAILED


def test_tracked_in_superproject_non_utf8_pathspec_is_false_not_none(
    monkeypatch, tmp_path,
):
    """Non-UTF-8 pathspec must be False (untracked), not None (over-refuse).

    On Linux a nested writing-seat worktree can have a non-UTF-8 name; git
    echoes it on stderr. text=True raises UnicodeDecodeError (caught -> None
    -> git_failed for a legitimate untracked nested tree). Bytes mode returns
    rc 1. On-disk non-UTF-8 names are unreachable on this host (APFS errno
    92 on both volumes), so the failure mode is simulated by monkeypatch.
    """
    root = _repo_with_file(tmp_path, "main")
    nested = Path(root) / "nested"
    nested.mkdir()
    subprocess.run(
        ["git", "init"], cwd=str(nested), check=True, capture_output=True,
    )
    real_run = subprocess.run

    def fake_run(argv, *args, **kwargs):
        if kwargs.get("text"):
            # Simulate the strict decode text=True would hit on non-UTF-8 stderr.
            raise UnicodeDecodeError("utf-8", b"\xff", 0, 1, "simulated")
        argv = list(argv)
        if "ls-files" in argv and "--error-unmatch" in argv:
            class P:
                returncode = 1
                stdout = b""
                stderr = b"error: pathspec 'nested\xff' did not match any file(s)\n"
            return P()
        return real_run(argv, *args, **kwargs)

    monkeypatch.setattr(subprocess, "run", fake_run)
    assert plan._tracked_in_superproject(root, str(nested)) is False
    assert plan._cwd_guard_verdict(str(nested), root) == plan._GUARD_ACCEPT


def test_writing_seat_cwd_non_utf8_index_path_does_not_block_accept(tmp_path):
    """One non-UTF-8 path anywhere in the index must not refuse a distant nested cwd.

    text=True on ls-files -z raises UnicodeDecodeError for a single bad path
    and collapses every nested writing-seat cwd to git_failed. Bytes +
    os.fsdecode keep the guard usable for paths that never touch the bad entry.
    """
    env = _git_identity_env()
    root = _git_worktree(tmp_path, "main")
    (Path(root) / "m.txt").write_text("m\n", encoding="utf-8")
    subprocess.run(
        ["git", "-C", root, "-c", "core.hooksPath=/dev/null", "add", "m.txt"],
        check=True, capture_output=True, env=env,
    )
    subprocess.run(
        ["git", "-C", root, "-c", "core.hooksPath=/dev/null", "commit", "-m", "m"],
        check=True, capture_output=True, env=env,
    )
    blob = subprocess.run(
        ["git", "-C", root, "hash-object", "-w", "--stdin"],
        input=b"x\n", capture_output=True, check=True, env=env,
    ).stdout.strip()
    index_info = b"100644 " + blob + b" 0\tbad\xff.txt\0"
    subprocess.run(
        ["git", "-C", root, "update-index", "-z", "--index-info"],
        input=index_info, capture_output=True, check=True, env=env,
    )
    subprocess.run(
        ["git", "-C", root, "-c", "core.hooksPath=/dev/null", "commit", "-m", "bad"],
        check=True, capture_output=True, env=env,
    )
    nested = Path(root) / "plain" / "wt"
    nested.mkdir(parents=True)
    subprocess.run(
        ["git", "init"], cwd=str(nested), check=True, capture_output=True,
    )
    (nested / "y.txt").write_text("y\n", encoding="utf-8")
    subprocess.run(
        ["git", "-C", str(nested), "-c", "core.hooksPath=/dev/null",
         "add", "y.txt"],
        check=True, capture_output=True, env=env,
    )
    subprocess.run(
        ["git", "-C", str(nested), "-c", "core.hooksPath=/dev/null",
         "commit", "-m", "y"],
        check=True, capture_output=True, env=env,
    )
    assert plan._cwd_guard_verdict(str(nested), root) == plan._GUARD_ACCEPT
    assert plan._index_gitlinks(root) is not None
    got = plan.validate(
        ["implement"], SEATS, in_git_worktree=True,
        cwds=[str(nested)], run_root=root,
    )
    assert [s.id for s in got] == ["implement"]


def test_index_gitlinks_preserves_cr_in_submodule_path(tmp_path):
    """A CR inside a submodule path must survive _index_gitlinks.

    text=True universal newlines rewrite CR to LF, so the helper returns a
    path that does not exist and _gitlink_at_or_above is inert for the real
    directory. Assert the CR path itself is among the returned links and that
    _gitlink_at_or_above is True. git_toplevel now returns the cwd's own
    toplevel (bytes + no .strip()), so the guard verdict is also assertable:
    under_review for a writing seat at the CR gitlink.
    """
    import os
    env = _git_identity_env()
    root = _repo_with_file(tmp_path, "main")
    sm_name = "sm\rod"
    sm_path = Path(root) / sm_name
    sm_path.mkdir()
    # Populate submodule-like tree, then register as gitlink by path with CR.
    (sm_path / "a.txt").write_text("a\n", encoding="utf-8")
    subprocess.run(
        ["git", "init"], cwd=str(sm_path), check=True, capture_output=True,
    )
    subprocess.run(
        ["git", "-C", str(sm_path), "-c", "core.hooksPath=/dev/null",
         "add", "a.txt"],
        check=True, capture_output=True, env=env,
    )
    subprocess.run(
        ["git", "-C", str(sm_path), "-c", "core.hooksPath=/dev/null",
         "commit", "-m", "a"],
        check=True, capture_output=True, env=env,
    )
    sha = subprocess.run(
        ["git", "-C", str(sm_path), "rev-parse", "HEAD"],
        capture_output=True, check=True, env=env,
    ).stdout.strip()
    # Index entry path is bytes with a literal CR (0x0d).
    index_info = b"160000 " + sha + b" 0\tsm\rod\0"
    subprocess.run(
        ["git", "-C", root, "update-index", "-z", "--index-info"],
        input=index_info, capture_output=True, check=True, env=env,
    )
    links = plan._index_gitlinks(root)
    assert links is not None
    assert any(os.path.samefile(p, sm_path) for p in links if os.path.exists(p)), links
    assert plan._gitlink_at_or_above(root, str(sm_path)) is True
    assert plan.git_toplevel(str(sm_path)) == os.path.realpath(str(sm_path))
    assert plan._cwd_guard_verdict(str(sm_path), root) == plan._GUARD_UNDER_REVIEW
    with pytest.raises(plan.PlanError) as exc:
        plan.validate(
            ["implement"], SEATS, in_git_worktree=True,
            cwds=[str(sm_path)], run_root=root,
        )
    assert "cut a worktree" in str(exc.value)


def test_git_toplevel_trailing_space_without_sibling_is_own_path(tmp_path):
    """Trailing-space cwd: git_toplevel is the cwd itself when no sibling exists.

    Separates the no-sibling path-bytes pin from the fail-open-with-sibling
    layout so a failure in one does not mask the other.
    """
    import os
    env = _git_identity_env()
    root = _repo_with_file(tmp_path, "main")
    smod_space = Path(root) / "smod "
    smod_space.mkdir()
    (smod_space / "a.txt").write_text("a\n", encoding="utf-8")
    subprocess.run(
        ["git", "init"], cwd=str(smod_space), check=True, capture_output=True,
    )
    subprocess.run(
        ["git", "-C", str(smod_space), "-c", "core.hooksPath=/dev/null",
         "add", "a.txt"],
        check=True, capture_output=True, env=env,
    )
    subprocess.run(
        ["git", "-C", str(smod_space), "-c", "core.hooksPath=/dev/null",
         "commit", "-m", "a"],
        check=True, capture_output=True, env=env,
    )
    sha = subprocess.run(
        ["git", "-C", str(smod_space), "rev-parse", "HEAD"],
        capture_output=True, check=True, env=env,
    ).stdout.strip()
    index_info = b"160000 " + sha + b" 0\tsmod \0"
    subprocess.run(
        ["git", "-C", root, "update-index", "-z", "--index-info"],
        input=index_info, capture_output=True, check=True, env=env,
    )
    assert plan.git_toplevel(str(smod_space)) == os.path.realpath(str(smod_space))


def test_writing_seat_cwd_trailing_space_rev_parse_not_stripped_sibling(tmp_path):
    """Trailing space: _git_rev_parse must not strip into a sibling and accept.

    .strip() on rev-parse stdout drops a trailing space from the path. When a
    sibling repo exists under the stripped name, the guard answers about that
    sibling and returns accept — fail-open. Bytes + only trailing newline
    removed keeps the cwd's own toplevel. Sibling is built first so the
    assertions exercise the layout the docstring names.
    """
    import os
    env = _git_identity_env()
    root = _repo_with_file(tmp_path, "main")
    smod_space = Path(root) / "smod "
    smod_space.mkdir()
    (smod_space / "a.txt").write_text("a\n", encoding="utf-8")
    subprocess.run(
        ["git", "init"], cwd=str(smod_space), check=True, capture_output=True,
    )
    subprocess.run(
        ["git", "-C", str(smod_space), "-c", "core.hooksPath=/dev/null",
         "add", "a.txt"],
        check=True, capture_output=True, env=env,
    )
    subprocess.run(
        ["git", "-C", str(smod_space), "-c", "core.hooksPath=/dev/null",
         "commit", "-m", "a"],
        check=True, capture_output=True, env=env,
    )
    sha = subprocess.run(
        ["git", "-C", str(smod_space), "rev-parse", "HEAD"],
        capture_output=True, check=True, env=env,
    ).stdout.strip()
    index_info = b"160000 " + sha + b" 0\tsmod \0"
    subprocess.run(
        ["git", "-C", root, "update-index", "-z", "--index-info"],
        input=index_info, capture_output=True, check=True, env=env,
    )

    sibling = Path(root) / "smod"
    sibling.mkdir()
    (sibling / "b.txt").write_text("b\n", encoding="utf-8")
    subprocess.run(
        ["git", "init"], cwd=str(sibling), check=True, capture_output=True,
    )
    subprocess.run(
        ["git", "-C", str(sibling), "-c", "core.hooksPath=/dev/null",
         "add", "b.txt"],
        check=True, capture_output=True, env=env,
    )
    subprocess.run(
        ["git", "-C", str(sibling), "-c", "core.hooksPath=/dev/null",
         "commit", "-m", "b"],
        check=True, capture_output=True, env=env,
    )
    cwd_top = plan.git_toplevel(str(smod_space))
    assert cwd_top == os.path.realpath(str(smod_space))
    assert cwd_top != os.path.realpath(str(sibling))
    assert plan._cwd_guard_verdict(str(smod_space), root) == plan._GUARD_UNDER_REVIEW
    with pytest.raises(plan.PlanError) as exc:
        plan.validate(
            ["implement"], SEATS, in_git_worktree=True,
            cwds=[str(smod_space)], run_root=root,
        )
    assert "cut a worktree" in str(exc.value)


def test_git_toplevel_cr_in_name_without_sibling_is_own_path(tmp_path):
    """CR in cwd name: git_toplevel is the cwd itself when no LF sibling exists."""
    import os
    env = _git_identity_env()
    root = _repo_with_file(tmp_path, "main")
    sm_cr = Path(root) / "sm\rod"
    sm_cr.mkdir()
    (sm_cr / "a.txt").write_text("a\n", encoding="utf-8")
    subprocess.run(
        ["git", "init"], cwd=str(sm_cr), check=True, capture_output=True,
    )
    subprocess.run(
        ["git", "-C", str(sm_cr), "-c", "core.hooksPath=/dev/null",
         "add", "a.txt"],
        check=True, capture_output=True, env=env,
    )
    subprocess.run(
        ["git", "-C", str(sm_cr), "-c", "core.hooksPath=/dev/null",
         "commit", "-m", "a"],
        check=True, capture_output=True, env=env,
    )
    sha = subprocess.run(
        ["git", "-C", str(sm_cr), "rev-parse", "HEAD"],
        capture_output=True, check=True, env=env,
    ).stdout.strip()
    index_info = b"160000 " + sha + b" 0\tsm\rod\0"
    subprocess.run(
        ["git", "-C", root, "update-index", "-z", "--index-info"],
        input=index_info, capture_output=True, check=True, env=env,
    )
    assert plan.git_toplevel(str(sm_cr)) == os.path.realpath(str(sm_cr))


def test_writing_seat_cwd_cr_in_name_rev_parse_not_lf_sibling(tmp_path):
    """CR in name: _git_rev_parse must not rewrite to an LF sibling and accept.

    text=True universal newlines rewrite CR inside the path to LF. When a
    sibling repo exists under the LF spelling, the guard answers about that
    sibling and returns accept — fail-open. Bytes decode keeps the CR path.
    Sibling is built first so the assertions exercise that layout.
    """
    import os
    env = _git_identity_env()
    root = _repo_with_file(tmp_path, "main")
    sm_cr = Path(root) / "sm\rod"
    sm_cr.mkdir()
    (sm_cr / "a.txt").write_text("a\n", encoding="utf-8")
    subprocess.run(
        ["git", "init"], cwd=str(sm_cr), check=True, capture_output=True,
    )
    subprocess.run(
        ["git", "-C", str(sm_cr), "-c", "core.hooksPath=/dev/null",
         "add", "a.txt"],
        check=True, capture_output=True, env=env,
    )
    subprocess.run(
        ["git", "-C", str(sm_cr), "-c", "core.hooksPath=/dev/null",
         "commit", "-m", "a"],
        check=True, capture_output=True, env=env,
    )
    sha = subprocess.run(
        ["git", "-C", str(sm_cr), "rev-parse", "HEAD"],
        capture_output=True, check=True, env=env,
    ).stdout.strip()
    index_info = b"160000 " + sha + b" 0\tsm\rod\0"
    subprocess.run(
        ["git", "-C", root, "update-index", "-z", "--index-info"],
        input=index_info, capture_output=True, check=True, env=env,
    )

    sm_lf = Path(root) / "sm\nod"
    sm_lf.mkdir()
    (sm_lf / "b.txt").write_text("b\n", encoding="utf-8")
    subprocess.run(
        ["git", "init"], cwd=str(sm_lf), check=True, capture_output=True,
    )
    subprocess.run(
        ["git", "-C", str(sm_lf), "-c", "core.hooksPath=/dev/null",
         "add", "b.txt"],
        check=True, capture_output=True, env=env,
    )
    subprocess.run(
        ["git", "-C", str(sm_lf), "-c", "core.hooksPath=/dev/null",
         "commit", "-m", "b"],
        check=True, capture_output=True, env=env,
    )
    cwd_top = plan.git_toplevel(str(sm_cr))
    assert cwd_top == os.path.realpath(str(sm_cr))
    assert cwd_top != os.path.realpath(str(sm_lf))
    assert plan._cwd_guard_verdict(str(sm_cr), root) == plan._GUARD_UNDER_REVIEW
    with pytest.raises(plan.PlanError) as exc:
        plan.validate(
            ["implement"], SEATS, in_git_worktree=True,
            cwds=[str(sm_cr)], run_root=root,
        )
    assert "cut a worktree" in str(exc.value)


def test_writing_seat_cwd_gitlink_via_symlink_is_refused(tmp_path):
    """Index spells link/smod; disk reaches real/smod via symlink — refuse.

    Pins inode containment vs string equality without case folding or Unicode
    normalisation. The index holds the gitlink only as link/smod; on disk
    link is a symlink to real, so realpath(link/smod) is real/smod. String
    equality of cwd_top against the index path accepts; _rel_under refuses.

    This layout does not move the run root's rev (git does not traverse the
    symlink into the submodule), so the test pins the containment property,
    not a hazard demonstration.
    """
    import os
    env = _git_identity_env()
    root = _repo_with_file(tmp_path, "main")
    real_smod = Path(root) / "real" / "smod"
    real_smod.mkdir(parents=True)
    subprocess.run(
        ["git", "init"], cwd=str(real_smod), check=True, capture_output=True,
    )
    (real_smod / "a.txt").write_text("a\n", encoding="utf-8")
    subprocess.run(
        ["git", "-C", str(real_smod), "-c", "core.hooksPath=/dev/null",
         "add", "a.txt"],
        check=True, capture_output=True, env=env,
    )
    subprocess.run(
        ["git", "-C", str(real_smod), "-c", "core.hooksPath=/dev/null",
         "commit", "-m", "a"],
        check=True, capture_output=True, env=env,
    )
    sha = subprocess.run(
        ["git", "-C", str(real_smod), "rev-parse", "HEAD"],
        capture_output=True, check=True, env=env,
    ).stdout.strip()
    try:
        os.symlink("real", str(Path(root) / "link"))
    except OSError:
        pytest.skip("os.symlink failed")
    index_info = b"160000 " + sha + b" 0\tlink/smod\0"
    subprocess.run(
        ["git", "-C", root, "update-index", "-z", "--index-info"],
        input=index_info, capture_output=True, check=True, env=env,
    )
    assert plan._cwd_guard_verdict(str(real_smod), root) == plan._GUARD_UNDER_REVIEW
    with pytest.raises(plan.PlanError) as exc:
        plan.validate(
            ["implement"], SEATS, in_git_worktree=True,
            cwds=[str(real_smod)], run_root=root,
        )
    assert "cut a worktree" in str(exc.value)
    assert "git failed" not in str(exc.value)


# --- Wave 15: finding 4 (180k warn), empty cwd -------------------------------


def test_warn_prompt_budget_over_threshold_warns_and_returns_briefs():
    import io
    # chars/4 > 180_000 => need > 720_000 characters.
    heavy = "x" * (plan.PROMPT_TOKEN_WARN * 4 + 40)
    light = "short brief"
    buf = io.StringIO()
    warnings = plan.warn_prompt_budget([heavy, light], file=buf)
    assert len(warnings) == 1
    assert "brief[0]" in warnings[0]
    assert str(plan.PROMPT_TOKEN_WARN) in warnings[0]
    assert "Not refusing" in warnings[0]
    # The function does not refuse: caller still holds the same seats/briefs.
    assert "brief[0]" in buf.getvalue()
    assert "brief[1]" not in buf.getvalue()


def test_warn_prompt_budget_under_threshold_is_silent():
    import io
    light = "x" * 100
    buf = io.StringIO()
    warnings = plan.warn_prompt_budget([light, light], file=buf)
    assert warnings == []
    assert buf.getvalue() == ""


# --- --seat-cwd CLI: the pre-dispatch check for a writing set ---------------


def test_assign_seat_cwds_none_or_empty_is_none():
    assert plan.assign_seat_cwds(["implement"], None) is None
    assert plan.assign_seat_cwds(["implement"], []) is None


def test_assign_seat_cwds_fills_bake_off_in_order():
    got = plan.assign_seat_cwds(
        ["implement", "citation", "implement"],
        ["implement=/a", "implement=/b"],
    )
    assert got == ["/a", None, "/b"]


def test_assign_seat_cwds_extra_spec_is_refused():
    with pytest.raises(plan.PlanError) as exc:
        plan.assign_seat_cwds(
            ["implement"], ["implement=/a", "implement=/b"],
        )
    assert "implement" in str(exc.value)
    assert "unmatched" in str(exc.value)


def test_assign_seat_cwds_malformed_spec_is_refused():
    for spec in ("implement", "= /a", "implement=", "=/a"):
        with pytest.raises(plan.PlanError) as exc:
            plan.assign_seat_cwds(["implement"], [spec])
        assert "id=path" in str(exc.value), spec


def test_main_writing_seat_without_seat_cwd_still_names_main_tree(
        monkeypatch, capsys):
    monkeypatch.setattr(plan.catalog, "load", lambda: SEATS)
    code = plan.main(["implement"])
    err = capsys.readouterr().err
    assert code == 1
    assert "writing seat has no cwd" in err


def test_main_writing_seat_cwd_flag_is_not_the_seat_worktree(
        tmp_path, monkeypatch, capsys):
    """--cwd names the tree under review, not the writing seat's worktree.

    Measured 2026-09-13: `plan.py implement --cwd <lane>` exited 1 with
    'writing seat has no cwd' even when the worktree existed. That is still
    the CLI: pass the lane with --seat-cwd.
    """
    monkeypatch.setattr(plan.catalog, "load", lambda: SEATS)
    wt = _git_worktree(tmp_path, "lane")
    code = plan.main(["implement", "--cwd", wt])
    err = capsys.readouterr().err
    assert code == 1
    assert "writing seat has no cwd" in err


def test_main_writing_seat_with_seat_cwd_is_accepted(
        tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(plan.catalog, "load", lambda: SEATS)
    root = _git_worktree(tmp_path, "main")
    _commit_empty(root)
    sibling = tmp_path / "sibling"
    _linked_worktree(root, str(sibling), "seat-sib")
    code = plan.main([
        "implement",
        "--cwd", root,
        "--seat-cwd", f"implement={sibling}",
    ])
    captured = capsys.readouterr()
    assert code == 0, captured.err
    assert "implement" in captured.out


def test_main_seat_cwd_equal_run_root_is_refused(
        tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(plan.catalog, "load", lambda: SEATS)
    root = _git_worktree(tmp_path, "main")
    code = plan.main([
        "implement",
        "--cwd", root,
        "--seat-cwd", f"implement={root}",
    ])
    err = capsys.readouterr().err
    assert code == 1
    assert "tree under review" in err


def test_main_seat_cwd_on_inspection_is_refused(
        tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(plan.catalog, "load", lambda: SEATS)
    wt = _git_worktree(tmp_path, "inspect-wt")
    code = plan.main([
        "citation",
        "--seat-cwd", f"citation={wt}",
    ])
    err = capsys.readouterr().err
    assert code == 1
    assert "citation" in err
    assert "inspection" in err or "cwd is only for writing" in err


def test_writing_seat_empty_cwd_names_empty_not_git_failed(tmp_path):
    root = _git_worktree(tmp_path, "main")
    with pytest.raises(plan.PlanError) as exc:
        plan.validate(
            ["implement"], SEATS, in_git_worktree=True,
            cwds=[""], run_root=root,
        )
    msg = str(exc.value)
    assert "implement" in msg
    assert "empty" in msg.lower()
    assert "git failed" not in msg


# --- external is mandatory on a first-wave panel ----------------------------


def _ids(seats):
    return [s.id for s in seats]


def _readonly(*ids):
    """Resolve ids through validate so the tests read the shipped seat objects."""
    return plan.validate(list(ids), SEATS, in_git_worktree=True)


def test_a_first_wave_panel_without_external_is_refused():
    chosen = _readonly("coldread", "assumption", "attacker", "citation")
    with pytest.raises(plan.PlanError) as exc:
        plan.check_external(chosen)
    msg = str(exc.value)
    assert "external" in msg
    assert "--without-external" in msg


def test_a_panel_carrying_external_passes():
    chosen = _readonly("coldread", "external", "attacker")
    assert plan.check_external(chosen) is None


def test_the_opt_out_needs_its_reason():
    chosen = _readonly("coldread", "attacker")
    with pytest.raises(plan.PlanError) as exc:
        plan.check_external(chosen, "   ")
    assert "reason" in str(exc.value)
    # A stated reason is accepted; the run's command line now carries it.
    assert plan.check_external(chosen, "no network in this sandbox") is None


def test_a_second_wave_dispatch_is_exempt_because_it_cannot_carry_external():
    """outside and completeness take `findings` as material.

    A dispatch of those alone IS the second wave -- there is no first-wave
    panel for `external` to sit beside, and `external` cannot read findings
    it was never shown. Demanding it here would make the second wave
    unrunnable.
    """
    by_id = {s.id: s for s in SEATS}
    for seat in ("outside", "completeness"):
        assert "findings" in by_id[seat].material
    chosen = _readonly("outside", "completeness")
    assert plan.check_external(chosen) is None


def test_a_mixed_wave_is_still_judged_on_its_first_wave_seats():
    chosen = _readonly("coldread", "completeness")
    with pytest.raises(plan.PlanError):
        plan.check_external(chosen)


def test_a_writing_only_set_is_exempt(tmp_path):
    chosen = plan.validate(
        ["implement"], SEATS, in_git_worktree=True,
        cwds=[_git_worktree(tmp_path, "w1")],
    )
    assert _ids(chosen) == ["implement"]
    assert plan.check_external(chosen) is None


def test_main_refuses_a_default_four_and_names_the_flag(monkeypatch, capsys):
    monkeypatch.setattr(plan.catalog, "load", lambda: SEATS)
    code = plan.main(["coldread", "assumption", "attacker", "citation"])
    err = capsys.readouterr().err
    assert code == 1
    assert err.startswith("plan error:")
    assert "external" in err


def test_main_accepts_the_same_four_with_a_reason(monkeypatch, capsys):
    monkeypatch.setattr(plan.catalog, "load", lambda: SEATS)
    code = plan.main([
        "coldread", "assumption", "attacker", "citation",
        "--without-external", "the question is about this tree's own history",
    ])
    assert code == 0
    assert capsys.readouterr().err == ""


def _mix(*ids, reason=None):
    by_id = {s.id: s for s in SEATS}
    plan.check_evidence_kinds([by_id[i] for i in ids], reason)


def test_a_panel_that_can_only_quote_a_line_is_refused():
    # Four seats whose every tool is `read`. They differ in what they are not
    # shown and in nothing else, which is the panel whose seats reached no
    # subject their neighbours did not also reach.
    with pytest.raises(plan.PlanError) as exc:
        _mix("coldread", "assumption", "citation", "backward")
    assert "only quote a line" in str(exc.value)


def test_one_seat_is_exempt_because_it_duplicates_nothing():
    # grill-plan's frame-doubt gate dispatches exactly one seat.
    _mix("coldread")


def test_a_grep_seat_satisfies_the_rule_at_plan_time():
    # Measured and deliberate: the rule can only read the catalogue, and
    # whether the capability is used is the ledger's question, not this one.
    _mix("coldread", "assumption", "citation", "attacker")


def test_a_web_seat_satisfies_the_rule():
    _mix("coldread", "assumption", "citation", "external")


def test_a_stated_reason_lets_a_single_kind_panel_through():
    _mix("coldread", "assumption", reason="docs only: nothing here to search")


def test_a_blank_reason_is_the_same_panel_with_a_flag_in_front():
    with pytest.raises(plan.PlanError) as exc:
        _mix("coldread", "assumption", reason="   ")
    assert "needs the reason" in str(exc.value)


def test_second_wave_is_exempt():
    by_id = {s.id: s for s in SEATS}
    second = [by_id["completeness"]]
    assert "findings" in by_id["completeness"].material
    plan.check_evidence_kinds(second)


def test_a_writing_only_set_has_no_inspection_dimension():
    by_id = {s.id: s for s in SEATS}
    plan.check_evidence_kinds([by_id["implement"]])


# --- the run root must enclose the brief paths -------------------------------
#
# Measured 2026-10-02: of the 20 recorded loops whose run root is still on
# disk, 19 have a run root that IS its own git toplevel, where the rule has
# nothing to compare. The twentieth is the one whose seats were launched one
# directory below the repository and could not open the plan they were
# reviewing.


def _mismatch_tree(tmp_path):
    """A repository whose `_dev/plan/` holds the plan, and a run root there."""
    root = Path(_git_worktree(tmp_path, "repo"))
    (root / "_dev/plan").mkdir(parents=True)
    (root / "_dev/plan/topic.md").write_text("# topic\n", encoding="utf-8")
    (root / "scripts").mkdir()
    (root / "scripts/check.py").write_text("x\n", encoding="utf-8")
    return root


def test_a_run_root_below_the_toplevel_names_every_path_it_cannot_open(tmp_path):
    root = _mismatch_tree(tmp_path)
    briefs = [("coldread", "the plan under review is `_dev/plan/topic.md`"),
              ("attacker", "walk `_dev/plan/topic.md` against `scripts/check.py`")]
    got = plan.root_mismatches(briefs, str(root / "_dev/plan"))
    assert sorted(got) == [("attacker", "_dev/plan/topic.md"),
                           ("attacker", "scripts/check.py"),
                           ("coldread", "_dev/plan/topic.md")]


def test_the_same_briefs_from_the_repository_root_are_silent(tmp_path):
    root = _mismatch_tree(tmp_path)
    briefs = [("coldread", "the plan under review is `_dev/plan/topic.md`")]
    assert plan.root_mismatches(briefs, str(root)) == ()


def test_a_run_root_that_is_its_own_toplevel_is_inert(tmp_path):
    """The 19 loops in 20 case: nothing to compare, so no path can be named."""
    root = _mismatch_tree(tmp_path)
    briefs = [("coldread", "see `nowhere/at/all.md` and `_dev/plan/topic.md`")]
    assert plan.root_mismatches(briefs, str(root)) == ()


def test_a_path_that_resolves_nowhere_is_not_a_finding(tmp_path):
    root = _mismatch_tree(tmp_path)
    briefs = [("coldread", "see `docs/absent.md`")]
    assert plan.root_mismatches(briefs, str(root / "_dev/plan")) == ()


def test_a_home_relative_path_is_not_a_root_mismatch(tmp_path, monkeypatch):
    """The four false positives the wider rule produced, in one shape.

    `.claude/settings.json` resolves under the owner's home, which is an
    ancestor of every run root on this machine and is not a tree any run is
    about. Bounding the search at the repository takes it to zero.
    """
    root = _mismatch_tree(tmp_path)
    home = tmp_path / "home"
    (home / ".claude").mkdir(parents=True)
    (home / ".claude/settings.json").write_text("{}\n", encoding="utf-8")
    moved = home / "repo"
    root.rename(moved)
    briefs = [("coldread", "the host's hooks are in `.claude/settings.json`")]
    assert plan.root_mismatches(briefs, str(moved / "_dev/plan")) == ()


def test_outside_a_git_repository_the_rule_fails_open(tmp_path):
    bare = tmp_path / "plain"
    (bare / "sub").mkdir(parents=True)
    (bare / "topic.md").write_text("x\n", encoding="utf-8")
    assert plan.root_mismatches([("coldread", "see `topic.md`")],
                                str(bare / "sub")) == ()


def test_check_run_root_refuses_and_names_the_repository(tmp_path):
    root = _mismatch_tree(tmp_path)
    briefs = [("coldread", "the plan under review is `_dev/plan/topic.md`")]
    with pytest.raises(plan.PlanError) as exc:
        plan.check_run_root(briefs, str(root / "_dev/plan"))
    message = str(exc.value)
    assert "does not enclose the brief paths" in message
    assert "_dev/plan/topic.md" in message
    assert str(root) in message
    assert "--allow-outside-root" in message


def test_a_stated_reason_lets_the_mismatch_through(tmp_path):
    root = _mismatch_tree(tmp_path)
    briefs = [("coldread", "the plan under review is `_dev/plan/topic.md`")]
    plan.check_run_root(briefs, str(root / "_dev/plan"),
                        "the subject is one file and the brief quotes it whole")


def test_a_blank_reason_is_the_same_run_with_a_flag_in_front(tmp_path):
    root = _mismatch_tree(tmp_path)
    briefs = [("coldread", "the plan under review is `_dev/plan/topic.md`")]
    with pytest.raises(plan.PlanError) as exc:
        plan.check_run_root(briefs, str(root / "_dev/plan"), "  ")
    assert "needs the reason" in str(exc.value)


def test_the_refusal_summarises_past_four_paths(tmp_path):
    root = _mismatch_tree(tmp_path)
    for name in ("a.md", "b.md", "c.md", "d.md", "e.md"):
        (root / "scripts" / name).write_text("x\n", encoding="utf-8")
    brief = " ".join(f"`scripts/{n}`" for n in
                     ("a.md", "b.md", "c.md", "d.md", "e.md"))
    with pytest.raises(plan.PlanError) as exc:
        plan.check_run_root([("coldread", brief)], str(root / "_dev/plan"))
    assert "5 path(s)" in str(exc.value)
    assert "and 1 more" in str(exc.value)
