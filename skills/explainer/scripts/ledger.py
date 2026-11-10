"""The claim ledger: one claims.jsonl per project, one claim per line, written only under the project lock.

A fact claim rests on evidence locators; a hypothesis rests on `from`, the fact claims it was inferred from.
"""
from __future__ import annotations

import json
import re

from project import Project, canonical, validate, write_atomic


def read(project: Project, broken: dict | None = None) -> tuple[list[dict], list[str]]:
    """The claims in file order, and the failures of lines that are not one claim each.

    broken, when given, gains each failing line that names a claim id, so a replace or remove of that id repairs it."""
    claims, errs, seen = [], [], {}
    if not project.ledger.exists():
        return claims, errs
    for n, line in enumerate(project.ledger.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            errs.append(f"{project.ledger.name}:{n}: blank line")
            continue
        try:
            c = json.loads(line)
        except ValueError as exc:
            errs.append(f"{project.ledger.name}:{n}: not JSON: {exc}")
            continue
        bad = validate("claim", c, f"{project.ledger.name}:{n}")
        if bad:
            errs += bad
            if broken is not None and isinstance(c, dict) and isinstance(c.get("id"), str):
                broken.setdefault(c["id"], []).extend(bad)
            continue
        if c["id"] in seen:
            first = seen[c["id"]]
            same = canonical(first) == canonical(c)
            e = f"claim {c['id']}: defined twice" + ("" if same else " with different content")
            errs.append(e)
            if broken is not None:
                broken.setdefault(c["id"], []).append(e)
            continue
        seen[c["id"]] = c
        claims.append(c)
    return claims, errs


def write(project: Project, claims: list[dict]) -> None:
    write_atomic(project.ledger, "".join(json.dumps(c, ensure_ascii=False) + "\n" for c in claims))


def highest(claims: list[dict], floor: int = 0) -> int:
    return max([floor, *(int(c["id"][1:]) for c in claims)])


def next_id(claims: list[dict], floor: int = 0) -> str:
    """The next claim id, above every id ever given (floor), so a removed id is never given again."""
    return f"c{highest(claims, floor) + 1}"


def claim_errors(project: Project, c: dict, by_id: dict[str, dict], model) -> list[str]:
    """The failures of one claim that need no model judgment."""
    at = f"claim {c.get('id', '?')}"
    if c.get("kind") == "fact" and not c.get("evidence"):
        return [f"{at}: a fact claim has no evidence; a fact without evidence cannot enter the ledger"]
    if c.get("kind") == "hypothesis" and not c.get("from"):
        return [f"{at}: a hypothesis has no from: name the fact claims it was inferred from"]
    errs = validate("claim", c, at)
    if errs:
        return errs
    if "short" in c:
        from compose import mechanical, proper_nouns
        errs += [f"{at}: short {e}: {c['short']}" for e in mechanical(c["short"], [c], proper_nouns(project, model))]
    for a in c["about"]:
        if a not in model.elements:
            errs.append(f"{at}: about {a} is not an element identifier of the exported workspace")
    if c["kind"] == "fact":
        for loc in c["evidence"]:
            text, why = project.located(loc)
            if why:
                errs.append(f"{at}: {why}")
                continue
            if project.source_class(loc["source"]) is None:
                errs.append(f"{at}: source {loc['source']} ({project.sources()[loc['source']]['kind']}) is not in an "
                            f"evidence class explainer.json admits")
            if "excerpt" in loc and project.sources()[loc["source"]]["kind"] != "book":
                errs.append(f"{at}: only a book locator carries an excerpt")
    else:
        for f in c["from"]:
            if f not in by_id:
                errs.append(f"{at}: from {f} is not a claim in the ledger")
            elif by_id[f]["kind"] != "fact":
                errs.append(f"{at}: from {f} is a hypothesis; a hypothesis is inferred from fact claims only")
    return errs


def ledger_errors(project: Project, claims: list[dict], model) -> list[str]:
    by_id = {c["id"]: c for c in claims}
    return [e for c in claims for e in claim_errors(project, c, by_id, model)]


def evidence_classes(project: Project, c: dict) -> list[str]:
    """The evidence classes of a fact claim, derived from its sources' registered paths."""
    return sorted({project.source_class(loc["source"]) or "not admitted" for loc in c.get("evidence", ())})


def uses(project: Project, claim_id: str, claims: list[dict], pages: list[dict], layouts: list[dict]) -> list[str]:
    """Where a claim is referred to, so that removing it does not leave a reference behind."""
    out = [f"claim {c['id']} from" for c in claims if claim_id in c.get("from", ())]
    for p in pages:
        for s in p["sections"]:
            out += [f"page {p['id']} {s['id']} table" for t in s.get("table", ()) for r in t["rows"] if claim_id in r["claims"]]
            out += [f"page {p['id']} {h['id']}" for h in s["subs"] if claim_id in h["claims"]]
    out += [f"layout {lay['id']} box {b['id']}" for lay in layouts for b in lay.get("boxes", ()) if b.get("claim") == claim_id]
    return out


ID = re.compile(r"^c[0-9]+$")
