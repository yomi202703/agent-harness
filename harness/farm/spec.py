from pathlib import Path
import re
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
    rows, specs = V3.load(V3.row_tree(Path(repo), contract.row_id))
    identity, path = contract.row_id, contract.spec
    historical = not identity and not path and entry is not None
    if historical:
        text = V3.records.locate(Path(repo), entry.contract).read_text()
        mentioned = set(re.findall(rf"\b{V3.records.ROW_ID}\b", text))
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
    if (contract.forbidden_paths != expected["forbidden_paths"] or
            [(a.name, a.command) for a in contract.acceptance] !=
            [(a["name"], a["command"]) for a in expected["acceptance"]]):
        raise ValueError("dispatch must use the contract generated from the committed Spec")


def check_lane(repo, lane, contract, entry):
    if binding(repo, contract, entry) is not None:
        tree = V3.row_tree(Path(repo), contract.row_id)
        V3.validate_lane(tree, lane, *V3.load(tree))


def preflight(repo, contract, entry, head, args):
    bound = binding(repo, contract, entry)
    if bound is None:
        return None
    row, _ = bound
    current = V3.git(Path(repo), "rev-parse", "--verify", "HEAD").stdout.decode().strip()
    if current != head:
        raise ValueError("the lane's records are built in a checkout whose HEAD is the judged head")
    if not args.outcome or not args.note or not args.note.strip():
        raise ValueError("v3 landing needs a controller --outcome and --note to reconcile")
    if args.outcome == "DONE":
        tree = V3.row_tree(Path(repo), row["id"])
        rows, _ = V3.load(tree)
        unmet = [d for d in row["depends_on"] if next(r for r in rows if r["id"] == d)["status"] != "done"]
        if unmet:
            raise ValueError(f"DONE needs finished dependencies: {unmet}")
    return row


def finish(repo, contract, entry, commit, args, *, lane):
    bound = binding(repo, contract, entry)
    if bound is None:
        return
    row, _ = bound
    root = Path(repo)
    V3.reconcile(root, row["id"], args.outcome, commit, note=args.note, lane=lane, accepted=True)
