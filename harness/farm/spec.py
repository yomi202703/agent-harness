"""Farm bindings for Spec rows; all v3 data operations stay in todo_v3."""
from pathlib import Path
import re
import subprocess
import sys
import tomllib

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))
import todo_v3 as V3


def enabled(repo):
    return V3.v3_queue(Path(repo) / V3.records.ROWS)


def binding(repo, contract, entry=None):
    if not enabled(repo):
        return None
    # A branch lane's row and Spec are its branch's until it lands
    # (docs/specs/branch-lanes.md item 5).
    rows, specs = V3.load(V3.row_tree(Path(repo), contract.row_id))
    identity, path = contract.row_id, contract.spec
    historical = not identity and not path and entry is not None
    if historical:
        # Lanes already open at migration retain their anchored contracts and
        # their landing authority (section 10.8). Bind only an unambiguous
        # annotated archived row carried into v3, as ready_rows does; any other
        # legacy lane lands as before, never assigned to unrelated new work.
        text = V3.records.locate(Path(repo), entry.contract).read_text()
        mentioned = set(re.findall(r"\bt-ah-\d{8}-\d{6}\b", text))
        archive = V3.rows_from(V3.read_utf8(Path(repo) / V3.ARCHIVE))
        archived = [r for r in archive if r.get("id") in mentioned]
        if len(mentioned) != 1 or len(archived) != 1:
            return None
        identity = archived[0]["id"]
        path = next((r["spec"] for r in rows if r["id"] == identity), None)
        if path is None:
            return None
    row = next((r for r in rows if r["id"] == identity), None)
    if row is None or row["spec"] != path:
        raise ValueError("lane contract does not bind an existing row to its Spec")
    if entry is not None and not historical and (entry.row_id != row["id"] or entry.spec != row["spec"]):
        raise ValueError("lane registry row/Spec binding differs from the contract")
    return row, specs[row["spec"]]


def check_open(repo, contract, tree=None):
    """With `tree`, the existing worktree a branch lane opens in, whose branch
    holds the row and its Spec (docs/specs/branch-lanes.md item 4)."""
    tree = Path(tree or repo)
    if enabled(repo) and (not contract.row_id or not contract.spec):
        raise ValueError("new v3 lanes require row_id and spec in the generated contract")
    bound = binding(tree, contract)
    if bound is None:
        return
    row, _ = bound
    if row not in V3.ready_rows(tree):
        raise ValueError("row is not executable (state, dependencies, active lane or ownership)")
    expected = tomllib.loads(V3.contract_for(tree, row["id"], contract.lane))
    if (contract.owned_paths != expected["owned_paths"] or
            contract.forbidden_paths != expected["forbidden_paths"] or
            [(a.name, a.command) for a in contract.acceptance] !=
            [(a["name"], a["command"]) for a in expected["acceptance"]]):
        raise ValueError("dispatch must use the contract generated from the committed Spec")


def check_lane(repo, lane, contract, entry):
    if binding(repo, contract, entry) is not None:
        tree = V3.row_tree(Path(repo), contract.row_id)
        V3.validate_lane(tree, lane, *V3.load(tree))


def preflight(repo, contract, entry, head, args, judged=None):
    """Check the controller outcome before anything is pushed or merged.

    With `judged`, run in the farm's temporary detached checkout of the judged
    head that builds the lane's record commit (local-main-pr-only item 4):
    that checkout's HEAD must be the judged head. Without it (a repository
    with no `.agent-harness.json`, which lands locally) HEAD must be main.
    """
    bound = binding(repo, contract, entry)
    if bound is None:
        return None
    row, _ = bound
    if judged is not None:
        current = V3.git(Path(repo), "rev-parse", "--verify", "HEAD").stdout.decode().strip()
        if current != judged:
            raise ValueError("the lane's records are built in a checkout whose HEAD is the judged head")
    else:
        branch = V3.git(Path(repo), "symbolic-ref", "--short", "HEAD").stdout.decode().strip()
        if f"refs/heads/{branch}" != V3.main_ref(Path(repo)):
            raise ValueError("v3 landing and reconciliation must run on main")
    # The owner's merge of the PR on GitHub, or the owner's own local landing
    # run, is the landing approval; no answered LANDING request is required.
    if not args.outcome or not args.note or not args.note.strip():
        raise ValueError("v3 landing needs a controller --outcome and --note to reconcile")
    if args.outcome == "DONE":
        tree = V3.row_tree(Path(repo), row["id"])
        # Known before the push, so refuse rather than publish an unrecordable DONE.
        issues = V3.next_step_issues(tree, row["id"], contract.owned_paths)
        if issues:
            raise ValueError(f"DONE cannot finish next steps {[r['id'] for r in issues]}; land CONTINUE")
        rows, _ = V3.load(tree)
        unmet = [d for d in row["depends_on"] if next(r for r in rows if r["id"] == d)["status"] != "done"]
        if unmet:
            raise ValueError(f"DONE needs finished dependencies: {unmet}")
    if args.outcome == "REMAINDER" and not args.remainder_spec:
        raise ValueError("REMAINDER needs --remainder-spec")
    if args.outcome == "CONSOLIDATE" and not (args.target or args.remainder_spec):
        raise ValueError("CONSOLIDATE needs --target or --remainder-spec")
    if args.target and (args.outcome != "CONSOLIDATE" or args.remainder_spec):
        raise ValueError("--target is only for CONSOLIDATE with an existing survivor")
    if args.remainder_spec and args.outcome not in {"REMAINDER", "CONSOLIDATE"}:
        raise ValueError("--remainder-spec is only for REMAINDER or a derived CONSOLIDATE")
    if args.remainder_spec:
        # At a configured main checkout the controller keeps the derived Spec
        # under `_dev/farm/records/` (docs/specs/controller-no-main.md item 3).
        located = V3.records.locate(Path(repo), args.remainder_spec)
        stored = located != Path(repo) / args.remainder_spec and located.is_file()
        V3.read_spec(Path(repo), args.remainder_spec,
                     {args.remainder_spec: V3.read_utf8(located)} if stored else None)
    return row


def finish(repo, contract, entry, commit, args, *, lane=None):
    """Write the controller outcome as records in this checkout.

    In the farm's temporary checkout of the judged head (`lane` given) it
    commits nothing: the records and Spec edits it makes there become the
    lane's record commit (local-main-pr-only item 4), and `commit` is the
    judged head the reconciliation names. In a repository that lands locally
    (no `lane`) it commits them on main, as that repository's landing does.
    Reconciliation is idempotent: its retry check is the row's state record.
    """
    bound = binding(repo, contract, entry)
    if bound is None:
        return
    row, _ = bound
    root = Path(repo)
    derived = None
    if args.remainder_spec and args.outcome in {"REMAINDER", "CONSOLIDATE"}:
        derived = root / args.remainder_spec
        original = derived.read_bytes()
        child = V3.read_spec(root, args.remainder_spec)
        if row["spec"] not in child.text or commit not in child.text:
            origin = (f"originating lane {lane} at judged head {commit}" if lane
                      else f"originating integration commit {commit}")
            V3.atomic_write(derived, V3.add_note(child.text, f"Derived from {row['spec']}; {origin}."))
    try:
        V3.reconcile(root, row["id"], args.outcome, commit, note=args.note,
                     target=args.target, remainder_path=args.remainder_spec, lane=lane)
    except BaseException:
        if derived is not None:
            V3.atomic_write(derived, original)
        raise
    # The row is reconciled, even if the outcome keeps it open, so no older
    # LANDING request stays live; the withdrawal is a record of this tree.
    V3.close_landing_inputs(root, row["id"], commit, here=lane is not None)
    if lane is not None:
        return
    paths = [V3.records.ROWS, V3.records.INPUT_WITHDRAWALS, row["spec"]]
    if args.remainder_spec:
        paths.append(args.remainder_spec)
    paths = [p for p in paths if (root / p).exists()]
    result = subprocess.run(["git", "-C", str(repo), "add", "--", *paths], capture_output=True, text=True)
    if result.returncode:
        raise ValueError(result.stderr.strip())
    staged = V3.git(root, "diff", "--cached", "--quiet", "--", *paths, check=False)
    if staged.returncode:
        result = subprocess.run(["git", "-C", str(repo), "commit", "-m",
                                 f"Reconcile {row['id']} after landing: {args.outcome}", "--", *paths],
                                capture_output=True, text=True)
        if result.returncode:
            raise ValueError(result.stderr.strip() or result.stdout.strip())
