"""Hash-pinned task contracts. No agent invocation or repository writes here."""
from dataclasses import dataclass
import base64
import hashlib
import json
from pathlib import Path, PurePosixPath
import re

from process_scope import RunError

SCHEMA = Path(__file__).resolve().parents[1] / "specs/schema.json"


class ScopeError(RunError):
    """A repairable verification failure, not a request to widen owner scope."""


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def relative_path(value):
    if not isinstance(value, str) or not value or "\\" in value:
        raise RunError(f"invalid repository-relative path: {value!r}")
    path = PurePosixPath(value)
    if path.is_absolute() or any(p in ("", ".", "..") for p in value.rstrip("/").split("/")):
        raise RunError(f"invalid repository-relative path: {value!r}")
    return value


def resolve_inside(repo, value):
    relative_path(value)
    path = (Path(repo) / value).resolve()
    if not path.is_relative_to(Path(repo).resolve()):
        raise RunError(f"path resolves outside checkout: {value}")
    return path


def contains(path, scope):
    return any(path == p.rstrip("/") or (p.endswith("/") and path.startswith(p)) for p in scope)


def _shape(value, schema, location="spec"):
    """Validate the deliberately small JSON Schema vocabulary used by schema.json."""
    kind = schema.get("type")
    types = {"object": dict, "array": list, "string": str, "integer": int}
    if kind and (not isinstance(value, types[kind]) or (kind == "integer" and isinstance(value, bool))):
        raise RunError(f"{location}: expected {kind}")
    if "const" in schema and value != schema["const"]:
        raise RunError(f"{location}: expected {schema['const']!r}")
    if kind == "string":
        if not value.strip() or len(value) < schema.get("minLength", 0):
            raise RunError(f"{location}: empty text")
        if "pattern" in schema and not re.fullmatch(schema["pattern"], value):
            raise RunError(f"{location}: invalid id")
    if kind == "object":
        missing = set(schema.get("required", [])) - value.keys()
        extra = value.keys() - schema.get("properties", {}).keys()
        if missing or (extra and schema.get("additionalProperties") is False):
            raise RunError(f"{location}: missing {sorted(missing)}, unexpected {sorted(extra)}")
        for key, item in value.items():
            if key in schema.get("properties", {}):
                _shape(item, schema["properties"][key], location + "." + key)
    if kind == "array":
        if len(value) < schema.get("minItems", 0):
            raise RunError(f"{location}: too few items")
        if schema.get("uniqueItems") and len({json.dumps(v, sort_keys=True) for v in value}) != len(value):
            raise RunError(f"{location}: duplicate items")
        for index, item in enumerate(value):
            _shape(item, schema["items"], f"{location}[{index}]")


def _object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise RunError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def lint_bytes(data, repo, *, existing_paths=None):
    """Lint exact bytes; existing_paths can pin existence to an admitted git tree."""
    try:
        spec = json.loads(data.decode("utf-8"), object_pairs_hook=_object)
    except (ValueError, UnicodeError) as error:
        raise RunError(f"invalid spec JSON: {error}") from error
    _shape(spec, json.loads(SCHEMA.read_text()))
    entries = spec["requirements"] + spec["constraints"] + spec["acceptance"]
    ids = [entry["id"] for entry in entries]
    if len(set(ids)) != len(ids):
        raise RunError("duplicate ids")
    requirements = {r["id"] for r in spec["requirements"]}
    covered = set()
    for acc in spec["acceptance"]:
        if set(acc["requirements"]) - requirements:
            raise RunError(f"{acc['id']}: dangling requirement reference")
        covered.update(acc["requirements"])
    if requirements - covered:
        raise RunError(f"uncovered REQ: {sorted(requirements - covered)}")
    scope = spec["scope"]
    for path in scope["paths"] + scope["existing"] + scope["new"]:
        resolve_inside(repo, path)
    for path in scope["existing"]:
        exists = ((Path(repo) / path).exists() if existing_paths is None
                  else path.rstrip("/") in existing_paths)
        if not exists:
            raise RunError(f"missing declared-existing path: {path}")
    for path in scope["existing"] + scope["new"]:
        if not contains(path.rstrip("/"), scope["paths"]):
            raise RunError(f"declared path outside scope: {path}")
    return spec


def spec_reference(unit_text):
    lines = [line for line in unit_text.splitlines() if re.match(r"^- spec_ref(?:\s|:|$)", line)]
    if not lines:
        return None
    if len(lines) != 1 or not lines[0].startswith("- spec_ref: "):
        raise RunError("invalid or duplicate spec_ref; expected one inline JSON object")
    try:
        ref = json.loads(lines[0][len("- spec_ref: "):], object_pairs_hook=_object)
    except ValueError as error:
        raise RunError("invalid spec_ref JSON") from error
    if (not isinstance(ref, dict) or set(ref) != {"path", "sha256"}
            or not isinstance(ref["sha256"], str) or not re.fullmatch(r"[0-9a-f]{64}", ref["sha256"])):
        raise RunError("invalid spec_ref path/sha256")
    relative_path(ref["path"])
    return ref


@dataclass(frozen=True)
class Contract:
    reference: dict
    data: bytes
    spec: dict

    @classmethod
    def read(cls, repo, reference, *, existing_paths=None):
        path = resolve_inside(repo, reference["path"])
        try:
            data = path.read_bytes()  # single source read; hash and lint use these exact bytes
        except OSError as error:
            raise RunError(f"missing/unreadable spec: {path}: {error}") from error
        if sha256(data) != reference["sha256"]:
            raise RunError("spec SHA-256 mismatch; no fallback to unit text")
        return cls(reference, data, lint_bytes(data, repo, existing_paths=existing_paths))

    def unchanged(self, repo):
        path = resolve_inside(repo, self.reference["path"])
        try:
            current = path.read_bytes()
        except OSError as error:
            raise RunError(f"admitted spec unavailable at completion: {error}") from error
        if sha256(current) != self.reference["sha256"]:
            raise RunError("admitted spec changed; completion refused")

    def check_paths(self, paths, existing_paths):
        scope = self.spec["scope"]
        outside = [p for p in paths if not contains(p, scope["paths"])]
        if outside:
            raise ScopeError("lasting changes outside spec scope: " + ", ".join(sorted(outside)))
        for path in paths:
            category = "existing" if path in existing_paths else "new"
            if not contains(path, scope[category]):
                raise ScopeError(f"lasting change not declared {category} in spec scope: {path}")


def task_contract(contract, row_id, snapshot=None):
    return (f"Work TODO row {row_id}. The queue identifies work; the unit is the governance record.\n"
            "The spec below is the sole source of task-specific build obligations. Conflicting unit text, "
            "row text, intent/quoted owner words and non_goals add no build obligations. Existing controller "
            "and repository safety rules still apply. Do not edit the TODO queue.\n"
            "Owner authority: intent, requirements, constraints, environment, acceptance, freedom, scope, "
            "non_goals. Writer authority: implementation and verification procedures, fixtures, shims, "
            "measurements and expected results derivable from these correctness conditions. Never invent "
            "or relax a correctness criterion. Scope limits lasting changes, not reading; runtime effects "
            "and temporary artifacts follow requirements, constraints and environment.\n"
            "Reviewer: assess independently every applicable ACC, all CONs and scope against branch changes "
            "and verification evidence. A writer assertion of success is not evidence. Completion requires "
            "every applicable ACC demonstrated, every CON holding, lasting changes within scope and no "
            "unresolved owner-level decision.\n"
            "Resolve implementation problems, failed tests and inadequate evidence within delegated authority. "
            "Stop via existing needs_decision artifacts with the question and evidence only when continuing "
            "requires an undelegated owner decision: incompatible requirements, indeterminate ACC meaning, "
            "unresolved product behaviour, a false environment precondition without a permitted workaround, "
            "or no compliant in-scope solution. Two plausible readings requiring different correctness rules "
            "and intent/normative conflicts are owner questions unless explicitly delegated. A false assumption "
            "or proposed out-of-scope change alone does not stop work while a compliant alternative remains. "
            "The admitted spec is immutable; the owner's answer requires a new unit, never a spec edit.\n"
            f"Authoritative spec path: {contract.reference['path']}\n"
            f"Authoritative spec SHA-256: {contract.reference['sha256']}\n"
            + (f"Exact admitted snapshot: {snapshot}\n" if snapshot else "")
            + "Exact spec bytes are base64 encoded to survive text-delivery newline conversion. "
            "Decode them (or read the snapshot bytes) and verify the SHA-256 before work/review.\n"
            "BEGIN EXACT SPEC BYTES (BASE64)\n" + base64.b64encode(contract.data).decode("ascii")
            + "\nEND EXACT SPEC BYTES\n"
            "BEGIN SPEC TEXT (UTF-8 reference view)\n" + contract.data.decode("utf-8")
            + "\nEND SPEC TEXT\n")
