"""Farm bindings for Spec rows; all v3 data operations stay in todo_v3."""
from pathlib import Path
import re
import subprocess
import sys
import tomllib
import unicodedata

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))
import todo_v3 as V3


def enabled(repo):
    queue = Path(repo) / V3.QUEUE
    return queue.is_file() and V3.v3_queue(queue)


def binding(repo, contract, entry=None):
    if not enabled(repo):
        return None
    rows, specs = V3.load(Path(repo))
    identity, path = contract.row_id, contract.spec
    historical = not identity and not path and entry is not None
    if historical:
        # Lanes already open at migration retain their anchored contracts and
        # their landing authority (section 10.8). Bind only an unambiguous
        # annotated archived row carried into v3, as ready_rows does; any other
        # legacy lane lands as before, never assigned to unrelated new work.
        text = (Path(repo) / entry.contract).read_text()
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


def check_open(repo, contract):
    if enabled(repo) and (not contract.row_id or not contract.spec):
        raise ValueError("new v3 lanes require row_id and spec in the generated contract")
    bound = binding(repo, contract)
    if bound is None:
        return
    row, _ = bound
    if row not in V3.ready_rows(Path(repo)):
        raise ValueError("row is not executable (state, dependencies, active lane or ownership)")
    expected = tomllib.loads(V3.contract_for(Path(repo), row["id"], contract.lane))
    if (contract.owned_paths != expected["owned_paths"] or
            contract.forbidden_paths != expected["forbidden_paths"] or
            [(a.name, a.command) for a in contract.acceptance] !=
            [(a["name"], a["command"]) for a in expected["acceptance"]]):
        raise ValueError("dispatch must use the contract generated from the committed Spec")


def check_lane(repo, lane, contract, entry):
    if binding(repo, contract, entry) is not None:
        V3.validate_lane(Path(repo), lane, *V3.load(Path(repo)))


APPROVALS = {"approve", "approved", "yes", "ok", "okay", "lgtm", "land", "merge", "go",
             "はい", "了解", "承認", "承認する", "承認します", "承認です", "お願いします",
             "取り込む", "取り込み", "取り込みましょう", "取り込んで", "取り込んでください",
             "本体に入れる", "本体に入れて", "本体に入れてください"}
FILLER = {"it", "landing", "the", "lane", "please", "ahead", "now"}


def approves(answer, lane):
    """Only an explicit affirmative is permission.

    Every word must be an approval word or filler, so a refusal, a condition, a
    question or prose that merely contains an approval word stops landing.
    """
    text = unicodedata.normalize("NFKC", answer).strip().casefold()
    if "?" in text:
        return False
    text = text.removeprefix(f"{unicodedata.normalize('NFKC', lane).casefold()}は")
    words = [w for w in re.split(r"[\s、,;:.!。]+", text) if w]
    return (bool(words) and all(w in APPROVALS or w in FILLER for w in words)
            and any(w in APPROVALS for w in words))


def preflight(repo, contract, entry, head, args):
    bound = binding(repo, contract, entry)
    if bound is None:
        return None
    row, _ = bound
    branch = V3.git(Path(repo), "symbolic-ref", "--short", "HEAD").stdout.decode().strip()
    import repo_policy
    config = repo_policy.settings(repo)
    if branch != (config['main_branch'] if config else 'main'):
        raise ValueError("v3 landing and reconciliation must run on main")
    late_continue = (args is not None and args.outcome == "CONTINUE"
                     and V3.late_next_steps(Path(repo), row["id"], contract.owned_paths))
    if not late_continue and (args is None or not args.owner_approved or not args.owner_input):
        raise ValueError("v3 landing needs --owner-approved and --owner-input for the owner's answered LANDING request")
    if not late_continue:
        item = next((i for i in V3.input_records(Path(repo)) if i.get("id") == args.owner_input), None)
        if (not item or item.get("type") != "LANDING" or item.get("recipient") != "owner"
                or item.get("status") != "answered" or not item.get("answer", "").strip()
                or row["id"] not in item.get("rows", []) or head not in item.get("evidence", [])):
            raise ValueError("owner input must be an answered LANDING request for this row and lane head")
        if not approves(item["answer"], contract.lane):
            raise ValueError("owner's LANDING answer does not explicitly approve landing; "
                             "an affirmative answer such as 'approve', 'OK' or '取り込む' is required")
    if not args.outcome or not args.note or not args.note.strip():
        raise ValueError("v3 landing needs a controller --outcome and --note to reconcile after landing")
    if args.outcome == "DONE":
        # Known before the merge, so refuse rather than land an unrecordable DONE.
        issues = V3.next_step_issues(Path(repo), row["id"], contract.owned_paths)
        if issues:
            raise ValueError(f"DONE cannot finish next steps {[r['id'] for r in issues]}; land CONTINUE")
        rows, _ = V3.load(Path(repo))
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
        V3.read_spec(Path(repo), args.remainder_spec)
    return row


def finish(repo, contract, entry, commit, args):
    """Publish and commit the controller outcome before the farm closes a lane.

    Reconciliation is idempotent: after a post-merge interruption, invoke the
    same landing with the same outcome and note. It cannot merge twice.
    """
    bound = binding(repo, contract, entry)
    if bound is None:
        return
    row, _ = bound
    derived = None
    if args.remainder_spec and args.outcome in {"REMAINDER", "CONSOLIDATE"}:
        derived = Path(repo) / args.remainder_spec
        original = derived.read_bytes()
        child = V3.read_spec(Path(repo), args.remainder_spec)
        if row["spec"] not in child.text or commit not in child.text:
            # Provenance is known only after landing, not before its approval.
            V3.atomic_write(derived, V3.add_note(child.text,
                f"Derived from {row['spec']}; originating integration commit {commit}."))
    try:
        V3.reconcile(Path(repo), row["id"], args.outcome, commit, note=args.note,
                     target=args.target, remainder_path=args.remainder_spec)
    except BaseException:
        if derived is not None:
            V3.atomic_write(derived, original)
        raise
    # The merge already happened, even if the outcome keeps this row open, so
    # no sibling landing request stays live. Closing only after reconciliation
    # keeps a failed reconcile from leaving the row waiting on nothing.
    V3.close_landing_inputs(Path(repo), row["id"], commit)
    paths = [V3.QUEUE, row["spec"]]
    # Relinked Specs belong to this reconciliation too. Looking for its note
    # also recovers them on a retry after the queue was already published.
    marker = f"Reconciliation {commit} {row['id']} {args.outcome}:"
    _, specs = V3.load(Path(repo))
    paths.extend(s.path for s in specs.values() if s.path != row["spec"]
                 and marker in V3.sections(s.text).get("Execution notes", ""))
    if (Path(repo) / V3.INPUTS).exists():
        paths.append(V3.INPUTS)
    if args.remainder_spec:
        paths.append(args.remainder_spec)
    changed = V3.git(Path(repo), "status", "--porcelain", "--", *paths).stdout
    if changed:
        result = subprocess.run(["git", "-C", str(repo), "add", "--", *paths], capture_output=True, text=True)
        if result.returncode:
            raise ValueError(result.stderr.strip())
        result = subprocess.run(["git", "-C", str(repo), "commit", "--only", "-m",
                                 f"Reconcile {row['id']} after landing: {args.outcome}", "--", *paths],
                                capture_output=True, text=True)
        if result.returncode:
            raise ValueError(result.stderr.strip() or result.stdout.strip())
    # A successful return must mean the queue outcome is in history.
    committed = V3.git(Path(repo), "show", f"HEAD:{V3.QUEUE}").stdout.decode()
    saved = next(r for r in V3.rows_from(committed) if r["id"] == row["id"])
    if not saved["reason"].startswith(f"Reconciliation {commit} {row['id']} {args.outcome}:"):
        raise ValueError("post-landing reconciliation is not committed")
    committed_inputs = V3.git(Path(repo), "show", f"HEAD:{V3.INPUTS}", check=False)
    if committed_inputs.returncode == 0 and any(
            item.get("status") == "pending" and item.get("type") == "LANDING"
            and row["id"] in item.get("rows", [])
            for item in V3.rows_from(committed_inputs.stdout.decode())):
        raise ValueError("pending LANDING input remains for the landed row")
