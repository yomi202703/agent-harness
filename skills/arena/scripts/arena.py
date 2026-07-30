#!/usr/bin/env python3
"""Arena: a sealed debate machine.

Every protocol rule below was taken from a repository that implements it, not
invented here. The sources are named in reference/protocol.md and in the
`borrowed_from` field of every final synthesis this produces.

  debate    one seat per source (a paper, a repo, a document). Each seat reads
            ONLY its own material and takes a position on every agenda.
              r0  sealed    no seat can see another (discuss-skill blind briefs)
              r1  cross     an objection must carry a concrete alternative
                            (co-evolution's Bounce Protocol)
              r2  final     no NEW objection may be raised and every inherited
                            objection must be resolved (co-evolution's
                            convergence rule) - this is what bounds the run

  reduce    one chair reads the whole record and writes one result, carrying
            surviving disagreement rather than averaging it (counterpoint).

`--staged` swaps that last step for a chair per agenda, then a debate among the
resulting plans, then a final chair. It is opt-in because it lost 3-0 on the one
blind comparison that has been run: same evidence, same model, criteria sealed
by a worker that saw neither result. It reached the same design and paid two
extra rounds for it (docs/arena-first-run.md).

One file per seat per round, written with os.replace, so no seat can overwrite
another's contribution (ensemble). Seats never co-edit one document: that shape
was put to 27 repo-seats and lost.

Usage:
  arena.py seats-from-dirs   <dir>  --out seats.json   one seat per subdirectory
  arena.py seats-from-files  <glob> --out seats.json   one seat per file
  arena.py stage1 --run <dir>
  arena.py reduce --run <dir> [--staged]
  arena.py report --run <dir>

A run directory holds: agendas.json, seats.json, question.txt, then r0/ r1/ r2/,
FINAL.json and ledger.jsonl, plus plans/ s0/ s1/ s2/ when --staged ran.
"""
import argparse
import concurrent.futures as cf
import glob as globmod
import json
import os
import sys
import tempfile
import threading

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _worker import launcher_drift, run_worker  # noqa: E402

MAX_PARALLEL = int(os.environ.get("ARENA_PARALLEL", "6"))
TIMEOUT = int(os.environ.get("ARENA_TIMEOUT", "1500"))
MAX_OBJECTIONS = int(os.environ.get("ARENA_MAX_OBJECTIONS", "4"))
WORD_CAP = int(os.environ.get("ARENA_WORD_CAP", "180"))
_LOCK = threading.Lock()


# ---------------------------------------------------------------- plumbing

def atomic_write(path, text):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path) or ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def ledger(run, entry):
    with _LOCK:
        with open(os.path.join(run, "ledger.jsonl"), "a") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")


def clip(s, n):
    s = str(s or "")
    return s if len(s) <= n else s[:n] + " ..."


def load_json(path, what):
    if not os.path.exists(path):
        sys.exit(f"arena: missing {what}: {path}")
    return json.load(open(path))


def load_round(run, name):
    out, d = {}, os.path.join(run, name)
    if not os.path.isdir(d):
        return out
    for fn in sorted(os.listdir(d)):
        if fn.endswith(".json"):
            rec = json.load(open(os.path.join(d, fn)))
            out[rec["seat"]] = rec.get("payload")
    return out


def run_jobs(jobs):
    out = {}
    with cf.ThreadPoolExecutor(max_workers=MAX_PARALLEL) as ex:
        for key, val in ex.map(lambda j: j(), jobs):
            out[key] = val
    return out


def job(run, key, prompt, schema, dest, label):
    def go():
        if os.path.exists(dest):
            return key, json.load(open(dest)).get("payload")
        res = run_worker(prompt, schema, f"{label}:{key}",
                         timeout=TIMEOUT, max_turns=40)
        atomic_write(dest, json.dumps(
            {"seat": key, "round": label, "ok": res.ok, "error": res.error,
             "resumes": res.resumes, "payload": res.payload},
            ensure_ascii=False, indent=1))
        ledger(run, {"seat": key, "round": label, "ok": res.ok,
                     "error": res.error, "resumes": res.resumes})
        print(f"[{label}] {'ok  ' if res.ok else 'FAIL'} {key}"
              f"{'' if res.ok else ' :: ' + str(res.error)[:140]}", flush=True)
        return key, res.payload
    return go


# ---------------------------------------------------------------- schemas

def position_item():
    return {"type": "object",
            "required": ["agenda_id", "stance", "argument", "evidence"],
            "properties": {
                "agenda_id": {"type": "string"},
                "stance": {"type": "string",
                           "enum": ["support", "oppose", "partial",
                                    "not_applicable"]},
                "argument": {"type": "string"},
                "evidence": {"type": "string"}}}


R0_SCHEMA = {"type": "object",
             "required": ["seat", "what_it_actually_holds", "commitments",
                          "positions"],
             "properties": {
                 "seat": {"type": "string"},
                 "what_it_actually_holds": {"type": "string"},
                 "commitments": {"type": "array", "items": {"type": "string"}},
                 "positions": {"type": "array", "items": position_item()}}}

R1_SCHEMA = {"type": "object",
             "required": ["seat", "contests", "revised_positions"],
             "properties": {
                 "seat": {"type": "string"},
                 "contests": {"type": "array", "items": {
                     "type": "object",
                     "required": ["agenda_id", "target_seat", "objection",
                                  "concrete_alternative"],
                     "properties": {
                         "agenda_id": {"type": "string"},
                         "target_seat": {"type": "string"},
                         "objection": {"type": "string"},
                         "concrete_alternative": {"type": "string"}}}},
                 "revised_positions": {"type": "array",
                                       "items": position_item()}}}

R2_SCHEMA = {"type": "object",
             "required": ["seat", "resolutions", "final_positions"],
             "properties": {
                 "seat": {"type": "string"},
                 "resolutions": {"type": "array", "items": {
                     "type": "object",
                     "required": ["from_seat", "agenda_id", "resolution",
                                  "conceded"],
                     "properties": {
                         "from_seat": {"type": "string"},
                         "agenda_id": {"type": "string"},
                         "resolution": {"type": "string"},
                         "conceded": {"type": "boolean"}}}},
                 "final_positions": {"type": "array",
                                     "items": position_item()}}}

PLAN_SCHEMA = {"type": "object",
               "required": ["agenda_id", "verdict", "plan",
                            "load_bearing_mechanisms", "unresolved"],
               "properties": {
                   "agenda_id": {"type": "string"},
                   "verdict": {"type": "string",
                               "enum": ["accept", "reject",
                                        "accept_with_conditions",
                                        "undecided"]},
                   "plan": {"type": "string"},
                   "load_bearing_mechanisms": {"type": "array", "items": {
                       "type": "object",
                       "required": ["mechanism", "from_seat", "why"],
                       "properties": {"mechanism": {"type": "string"},
                                      "from_seat": {"type": "string"},
                                      "why": {"type": "string"}}}},
                   "unresolved": {"type": "array", "items": {
                       "type": "object",
                       "required": ["question", "sides"],
                       "properties": {"question": {"type": "string"},
                                      "sides": {"type": "string"}}}}}}

S0_SCHEMA = {"type": "object",
             "required": ["seat", "answer", "non_negotiables",
                          "concessions_open"],
             "properties": {
                 "seat": {"type": "string"},
                 "answer": {"type": "string"},
                 "non_negotiables": {"type": "array",
                                     "items": {"type": "string"}},
                 "concessions_open": {"type": "array",
                                      "items": {"type": "string"}}}}

S1_SCHEMA = {"type": "object",
             "required": ["seat", "contests", "revised_answer"],
             "properties": {
                 "seat": {"type": "string"},
                 "contests": {"type": "array", "items": {
                     "type": "object",
                     "required": ["target_seat", "objection",
                                  "concrete_alternative"],
                     "properties": {"target_seat": {"type": "string"},
                                    "objection": {"type": "string"},
                                    "concrete_alternative": {"type": "string"}}}},
                 "revised_answer": {"type": "string"}}}

S2_SCHEMA = {"type": "object",
             "required": ["seat", "resolutions", "final_answer",
                          "must_survive"],
             "properties": {
                 "seat": {"type": "string"},
                 "resolutions": {"type": "array", "items": {
                     "type": "object",
                     "required": ["from_seat", "resolution", "conceded"],
                     "properties": {"from_seat": {"type": "string"},
                                    "resolution": {"type": "string"},
                                    "conceded": {"type": "boolean"}}}},
                 "final_answer": {"type": "string"},
                 "must_survive": {"type": "array",
                                  "items": {"type": "string"}}}}

FINAL_SCHEMA = {"type": "object",
                "required": ["design", "borrowed_from", "unresolved",
                             "what_is_new"],
                "properties": {
                    "design": {"type": "string"},
                    "borrowed_from": {"type": "array", "items": {
                        "type": "object",
                        "required": ["mechanism", "source", "why"],
                        "properties": {"mechanism": {"type": "string"},
                                       "source": {"type": "string"},
                                       "why": {"type": "string"}}}},
                    "unresolved": {"type": "array", "items": {
                        "type": "object",
                        "required": ["question", "sides", "who_decides"],
                        "properties": {"question": {"type": "string"},
                                       "sides": {"type": "string"},
                                       "who_decides": {"type": "string"}}}},
                    "what_is_new": {"type": "string"}}}


# ---------------------------------------------------------------- prompts

BUDGET = (
    "Keep every field under {cap} words and raise at most {k} objections. "
    "This is not a style note: a run measured on 2026-07-30 lost 5 of 84 "
    "workers to output truncation because the fields were unbounded.")

SEAT_COMMON = """You are one seat in a structured multi-agent debate. You do not speak
for yourself. You speak for exactly one piece of material, and your whole
position must be derived from what that material actually says.

YOUR SEAT: {seat}
YOUR MATERIAL (on disk, read-only): {context}

Rules that bind you:
- Read your material. Where it is code, read source, protocol documents,
  schemas and tests, NOT the README: a README is what the author says about
  themselves, the tests are what they committed to. Where it is a paper, read
  the claim and its evidence, not the abstract alone.
- You may read ONLY your own material. Do not read another seat's material and
  do not search the web. Your authority is your material, nothing else.
- Every claim must name the file (and section, symbol or line where useful) it
  came from. A claim with nothing behind it does not count.
- If your material genuinely holds no position on a proposition, say
  not_applicable. Inventing a position it does not hold is the one failure that
  makes the whole exercise worthless.
{extra}
THE PROPOSITIONS UNDER DEBATE:
{agendas}
"""

R0_PROMPT = SEAT_COMMON + """
THIS IS ROUND 0. You cannot see any other seat. Work alone.

1. Read until you can state what your material actually holds, at the level of
   mechanism or claim, not of features or topic.
2. For EACH proposition take a stance: support / oppose / partial /
   not_applicable, with the argument your material implies and the evidence
   (path plus locator) that shows it.

""" + BUDGET + """

Emit the JSON object the schema demands. Nothing else.
"""

R1_PROMPT = SEAT_COMMON + """
THIS IS ROUND 1. Every seat's round-0 position is below. Read them.

{digest}

1. Object where your material gives you standing to object. An objection is
   admissible ONLY if it carries a concrete alternative: what should be done
   instead, specific enough to act on. Bare dissent is discarded.
2. Aim each objection at a named target_seat and a named agenda_id.
3. Revise your own positions if the others moved you. Changing your mind is a
   legitimate result; pretending you did not is not.

""" + BUDGET + """

Emit the JSON object the schema demands. Nothing else.
"""

R2_PROMPT = SEAT_COMMON + """
THIS IS ROUND 2, THE FINAL PASS. The convergence rule now binds you:

  - You may NOT raise any new objection. None.
  - You MUST resolve every inherited objection aimed at you: either concede
    (conceded=true, saying what you concede) or refuse (conceded=false) with
    the specific reason your material survives it. Restating your original
    claim is not a resolution.

This rule is what makes the debate end in a bounded number of passes instead of
chaining forever. Breaking it breaks the run.

Objections aimed at you:
{inbound}

The round-1 record:
{digest}

Then state your FINAL position on every proposition.

""" + BUDGET + """

Emit the JSON object the schema demands. Nothing else.
"""

PLAN_PROMPT = """You are the chair for ONE agenda of a debate that has already finished.
You did not take part. Turn the record into one plan.

THE AGENDA YOU CHAIR:
{aid} ({title}): {proposition}

THE RECORD (every final position, every objection with its proposed
alternative, and how each objection was resolved on the final pass):

{dossier}

Rules that bind you:
- Controlled convergence, not false consensus. Real disagreement that survived
  the final pass goes in `unresolved` with both sides named. Do not average two
  positions into a mush and do not pick a winner just to have one. A surviving
  tradeoff is a finding.
- Every mechanism in the plan must name the seat it came from. A mechanism with
  no source is not admissible.
- `verdict` is your ruling on the PROPOSITION itself, read off the record.
- `plan` is prose someone can act on: what to do, in what order, at what cost.

Emit the JSON object the schema demands. Nothing else.
"""

PLAN_SEAT_COMMON = """You are one seat in the SECOND stage. You carry exactly one plan and
you argue from it. You are not neutral and you are not a summariser: your
authority is the plan you hold, and every claim must be traceable to it.

THE PLAN YOU CARRY ({seat}, {title}):

{plan_text}

THE QUESTION THIS STAGE EXISTS TO ANSWER:
{question}
"""

S0_PROMPT = PLAN_SEAT_COMMON + """
ROUND 0 OF STAGE 2. You cannot see the other plans. Work alone.

- answer: your plan's answer to the question, as something buildable.
- non_negotiables: what your plan cannot give up without ceasing to work. Each
  entry names the mechanism AND the failure it prevents.
- concessions_open: where your plan is genuinely indifferent, so another plan
  can have it. Naming these honestly is what lets one plan emerge.

""" + BUDGET + """

Emit the JSON object the schema demands. Nothing else.
"""

S1_PROMPT = PLAN_SEAT_COMMON + """
ROUND 1 OF STAGE 2. Every plan's round-0 answer is below.

{digest}

- Object where another plan would break YOUR plan's mechanism. Every objection
  carries a concrete alternative. Pick the objections that decide the build.
- revised_answer: your answer after reading the others. Moving is allowed.

""" + BUDGET + """

Emit the JSON object the schema demands. Nothing else.
"""

S2_PROMPT = PLAN_SEAT_COMMON + """
ROUND 2 OF STAGE 2, THE FINAL PASS. The convergence rule binds you:

  - You may NOT raise any new objection.
  - You MUST resolve every inherited objection aimed at your plan: concede
    (conceded=true) or refuse with the specific reason your mechanism survives
    (conceded=false). Restating your claim is not a resolution.

Objections aimed at you:
{inbound}

The round-1 record:
{digest}

- final_answer: your plan's last word.
- must_survive: the few things that MUST appear in the single final result or
  it fails. Be ruthless: if everything must survive, nothing does.

""" + BUDGET + """

Emit the JSON object the schema demands. Nothing else.
"""

FINAL_PROMPT = """You are the chair of the last stage. The plans have finished debating.
Turn the record into ONE result.

THE QUESTION:
{question}

THE RECORD (each plan's final answer, what it says must survive, and how it
resolved the objections aimed at it):

{record}

Rules that bind you:
- One result, actionable. State each load-bearing choice as a decision, not a
  menu.
- borrowed_from names, for every mechanism you adopt, the seat it came from. A
  mechanism with no named source is not admissible.
- unresolved carries what genuinely did not converge, with both sides and who
  has to decide it. Do not manufacture agreement.
- what_is_new states honestly which part of this result is NOT present in any
  seat's material. If the answer is "nothing", say so.

Emit the JSON object the schema demands. Nothing else.
"""


# ---------------------------------------------------------------- digests

def agenda_block(agendas):
    return "\n".join(f"{a['id']} ({a['title']}): {a['proposition']}"
                     for a in agendas)


def digest_r0(payloads):
    out = []
    for seat, p in sorted(payloads.items()):
        if not p:
            continue
        lines = [f"### {seat}",
                 f"holds: {clip(p.get('what_it_actually_holds'), 400)}"]
        for pos in p.get("positions", []) or []:
            lines.append(f"  {pos.get('agenda_id')}: {pos.get('stance')} -- "
                         f"{clip(pos.get('argument'), 380)} "
                         f"[{clip(pos.get('evidence'), 90)}]")
        out.append("\n".join(lines))
    return "\n\n".join(out)


def digest_r1(payloads):
    out = []
    for seat, p in sorted(payloads.items()):
        if not p:
            continue
        lines = [f"### {seat}"]
        for c in p.get("contests", []) or []:
            lines.append(f"  CONTESTED {c.get('agenda_id')} -> "
                         f"{c.get('target_seat')}: "
                         f"{clip(c.get('objection'), 300)} || ALT: "
                         f"{clip(c.get('concrete_alternative'), 300)}")
        for pos in p.get("revised_positions", []) or []:
            lines.append(f"  {pos.get('agenda_id')}: {pos.get('stance')} -- "
                         f"{clip(pos.get('argument'), 260)}")
        out.append("\n".join(lines))
    return "\n\n".join(out)


def inbound_for(seat, payloads, agenda_id=None):
    hits = []
    for src, p in sorted(payloads.items()):
        if not p or src == seat:
            continue
        for c in p.get("contests", []) or []:
            if (c.get("target_seat") or "").strip().lower() not in (
                    seat.lower(), seat.split("/")[-1].lower()):
                continue
            if agenda_id and c.get("agenda_id") != agenda_id:
                continue
            tag = f" on {c.get('agenda_id')}" if c.get("agenda_id") else ""
            hits.append(f"- from {src}{tag}: {c.get('objection')}\n"
                        f"  ALTERNATIVE PROPOSED: "
                        f"{c.get('concrete_alternative')}")
    return "\n".join(hits) if hits else "(no objection was aimed at you)"


def dossier(aid, r1, r2):
    lines = ["## FINAL POSITIONS"]
    for seat, p in sorted(r2.items()):
        for pos in (p or {}).get("final_positions", []) or []:
            if pos.get("agenda_id") == aid:
                lines.append(f"- {seat}: {pos.get('stance')} -- "
                             f"{clip(pos.get('argument'), 700)} "
                             f"[evidence: {clip(pos.get('evidence'), 160)}]")
    lines += ["", "## OBJECTIONS RAISED ON THIS AGENDA"]
    for seat, p in sorted(r1.items()):
        for c in (p or {}).get("contests", []) or []:
            if c.get("agenda_id") == aid:
                lines.append(f"- {seat} -> {c.get('target_seat')}: "
                             f"{clip(c.get('objection'), 500)}\n"
                             f"  ALTERNATIVE: "
                             f"{clip(c.get('concrete_alternative'), 500)}")
    lines += ["", "## HOW THEY WERE RESOLVED ON THE FINAL PASS"]
    for seat, p in sorted(r2.items()):
        for r in (p or {}).get("resolutions", []) or []:
            if r.get("agenda_id") == aid:
                lines.append(
                    f"- {seat} vs {r.get('from_seat')}: "
                    f"{'CONCEDED' if r.get('conceded') else 'REFUSED'} -- "
                    f"{clip(r.get('resolution'), 400)}")
    return "\n".join(lines)


# ---------------------------------------------------------------- stages

def stage1(run):
    agendas = load_json(os.path.join(run, "agendas.json"), "agendas.json")
    seats = load_json(os.path.join(run, "seats.json"), "seats.json")
    extra = ""
    hint = os.path.join(run, "seat_framing.txt")
    if os.path.exists(hint):
        extra = "\n" + open(hint).read().strip() + "\n"
    ag = agenda_block(agendas)
    budget = {"cap": WORD_CAP, "k": MAX_OBJECTIONS}

    def base(s):
        return {"seat": s["id"], "context": s["context"], "agendas": ag,
                "extra": extra, **budget}

    r0 = run_jobs([job(run, s["id"], R0_PROMPT.format(**base(s)), R0_SCHEMA,
                       os.path.join(run, "r0", s["id"].replace("/", "_") + ".json"),
                       "r0") for s in seats])
    d0 = digest_r0(r0)
    atomic_write(os.path.join(run, "digest-r0.md"), d0)
    print(f"r0: {sum(1 for v in r0.values() if v)}/{len(seats)}", flush=True)

    r1 = run_jobs([job(run, s["id"],
                       R1_PROMPT.format(digest=d0, **base(s)), R1_SCHEMA,
                       os.path.join(run, "r1", s["id"].replace("/", "_") + ".json"),
                       "r1") for s in seats])
    d1 = digest_r1(r1)
    atomic_write(os.path.join(run, "digest-r1.md"), d1)
    print(f"r1: {sum(1 for v in r1.values() if v)}/{len(seats)}", flush=True)

    r2 = run_jobs([job(run, s["id"],
                       R2_PROMPT.format(digest=d1,
                                        inbound=inbound_for(s["id"], r1),
                                        **base(s)), R2_SCHEMA,
                       os.path.join(run, "r2", s["id"].replace("/", "_") + ".json"),
                       "r2") for s in seats])
    print(f"r2: {sum(1 for v in r2.values() if v)}/{len(seats)}", flush=True)


SINGLE_PROMPT = """You are the single chair of a finished debate. Turn the record into ONE
result. There is no second stage: you are the only reduction step, and you see
the whole record at once.

THE QUESTION:
{question}

THE RECORD. Every seat spoke for one piece of material it alone read, took a
position on each proposition, cross-examined the others under a rule that an
objection must carry a concrete alternative, and then made a final pass in
which no new objection could be raised and every inherited one had to be
resolved. All of it is below, grouped by proposition.

{record}

Rules that bind you:
- One result, actionable. State each load-bearing choice as a decision, not a
  menu.
- borrowed_from names, for every mechanism you adopt, the seat it came from. A
  mechanism with no named source is not admissible.
- unresolved carries what genuinely did not converge, with both sides and who
  has to decide it. Do not manufacture agreement.
- what_is_new states honestly which part of this result is NOT present in any
  seat's material. If the answer is "nothing", say so.

Emit the JSON object the schema demands. Nothing else.
"""


def whole_record(agendas, r1, r2):
    """Every dossier concatenated: what one chair sees instead of seven."""
    return "\n".join(
        f"===== {a['id']} ({a['title']}): {a['proposition']}\n"
        + dossier(a["id"], r1, r2) for a in agendas)


def reduce_single(run):
    """Default reduction: one chair, whole record, one result."""
    agendas = load_json(os.path.join(run, "agendas.json"), "agendas.json")
    question = open(os.path.join(run, "question.txt")).read().strip()
    r1, r2 = load_round(run, "r1"), load_round(run, "r2")
    rec = whole_record(agendas, r1, r2)
    atomic_write(os.path.join(run, "record-whole.md"), rec)
    print(f"record handed to the chair: {len(rec)} chars", flush=True)
    res = run_worker(SINGLE_PROMPT.format(question=question, record=rec),
                     FINAL_SCHEMA, "single", timeout=TIMEOUT, max_turns=25)
    atomic_write(os.path.join(run, "FINAL.json"), json.dumps(
        {"ok": res.ok, "error": res.error, "reduction": "single",
         "payload": res.payload}, ensure_ascii=False, indent=1))
    ledger(run, {"seat": "single", "round": "final", "ok": res.ok,
                 "error": res.error, "resumes": res.resumes})
    print("final: " + ("ok" if res.ok else "FAIL " + str(res.error)[:200]),
          flush=True)


def stage2(run):
    agendas = load_json(os.path.join(run, "agendas.json"), "agendas.json")
    question = open(os.path.join(run, "question.txt")).read().strip()
    r1, r2 = load_round(run, "r1"), load_round(run, "r2")
    by_id = {a["id"]: a for a in agendas}
    budget = {"cap": WORD_CAP, "k": MAX_OBJECTIONS}

    plans = run_jobs([
        job(run, a["id"],
            PLAN_PROMPT.format(aid=a["id"], title=a["title"],
                               proposition=a["proposition"],
                               dossier=dossier(a["id"], r1, r2)),
            PLAN_SCHEMA, os.path.join(run, "plans", f"{a['id']}.json"), "plan")
        for a in agendas])
    print(f"plans: {sum(1 for v in plans.values() if v)}/{len(agendas)}",
          flush=True)

    def plan_text(aid):
        p = plans.get(aid) or {}
        mech = "\n".join(
            f"  - {m.get('mechanism')} (from {m.get('from_seat')}): "
            f"{m.get('why')}"
            for m in p.get("load_bearing_mechanisms", []) or [])
        unres = "\n".join(f"  - {u.get('question')} || sides: {u.get('sides')}"
                          for u in p.get("unresolved", []) or [])
        return (f"verdict: {p.get('verdict')}\n\n{p.get('plan')}\n\n"
                f"load-bearing mechanisms:\n{mech}\n\nunresolved:\n{unres}")

    def base(aid):
        return {"seat": aid, "title": by_id[aid]["title"],
                "plan_text": plan_text(aid), "question": question, **budget}

    s0 = run_jobs([job(run, a["id"], S0_PROMPT.format(**base(a["id"])),
                       S0_SCHEMA, os.path.join(run, "s0", f"{a['id']}.json"),
                       "s0") for a in agendas])
    d0 = "\n\n".join(
        f"### {k} ({by_id[k]['title']})\n"
        f"answer: {clip((v or {}).get('answer'), 1200)}\n"
        f"non-negotiable: "
        f"{'; '.join((v or {}).get('non_negotiables', []) or [])}\n"
        f"open: {'; '.join((v or {}).get('concessions_open', []) or [])}"
        for k, v in sorted(s0.items()))
    atomic_write(os.path.join(run, "digest-s0.md"), d0)
    print(f"s0: {sum(1 for v in s0.values() if v)}/{len(agendas)}", flush=True)

    s1 = run_jobs([job(run, a["id"], S1_PROMPT.format(digest=d0,
                                                      **base(a["id"])),
                       S1_SCHEMA, os.path.join(run, "s1", f"{a['id']}.json"),
                       "s1") for a in agendas])
    d1 = "\n\n".join(
        f"### {k}\nrevised: {clip((v or {}).get('revised_answer'), 900)}\n" +
        "\n".join(f"  CONTESTED -> {c.get('target_seat')}: "
                  f"{clip(c.get('objection'), 300)} || ALT: "
                  f"{clip(c.get('concrete_alternative'), 300)}"
                  for c in ((v or {}).get("contests", []) or []))
        for k, v in sorted(s1.items()))
    atomic_write(os.path.join(run, "digest-s1.md"), d1)
    print(f"s1: {sum(1 for v in s1.values() if v)}/{len(agendas)}", flush=True)

    s2 = run_jobs([job(run, a["id"],
                       S2_PROMPT.format(digest=d1,
                                        inbound=inbound_for(a["id"], s1),
                                        **base(a["id"])),
                       S2_SCHEMA, os.path.join(run, "s2", f"{a['id']}.json"),
                       "s2") for a in agendas])
    print(f"s2: {sum(1 for v in s2.values() if v)}/{len(agendas)}", flush=True)

    record = "\n\n".join(
        f"### {k} ({by_id[k]['title']})\n"
        f"final: {clip((v or {}).get('final_answer'), 1500)}\n"
        f"must survive: {'; '.join((v or {}).get('must_survive', []) or [])}\n"
        + "\n".join(f"  resolved vs {r.get('from_seat')}: "
                    f"{'CONCEDED' if r.get('conceded') else 'REFUSED'} -- "
                    f"{clip(r.get('resolution'), 300)}"
                    for r in ((v or {}).get("resolutions", []) or []))
        for k, v in sorted(s2.items()))
    atomic_write(os.path.join(run, "record-s2.md"), record)

    final = run_worker(FINAL_PROMPT.format(question=question, record=record),
                       FINAL_SCHEMA, "final", timeout=TIMEOUT, max_turns=25)
    atomic_write(os.path.join(run, "FINAL.json"), json.dumps(
        {"ok": final.ok, "error": final.error, "reduction": "staged",
         "payload": final.payload}, ensure_ascii=False, indent=1))
    ledger(run, {"seat": "final", "round": "final", "ok": final.ok,
                 "error": final.error, "resumes": final.resumes})
    print("final: " + ("ok" if final.ok
                       else "FAIL " + str(final.error)[:200]), flush=True)


# ---------------------------------------------------------------- report

def report(run):
    import collections
    agendas = load_json(os.path.join(run, "agendas.json"), "agendas.json")
    seats = load_json(os.path.join(run, "seats.json"), "seats.json")
    r0, r1, r2 = (load_round(run, n) for n in ("r0", "r1", "r2"))
    out = [f"# arena report: {os.path.basename(os.path.abspath(run))}", "",
           f"seats: {len(seats)}   agendas: {len(agendas)}", ""]

    counts = collections.Counter()
    fails = collections.Counter()
    lpath = os.path.join(run, "ledger.jsonl")
    if os.path.exists(lpath):
        for line in open(lpath):
            d = json.loads(line)
            counts[d["round"]] += 1
            if not d.get("ok"):
                fails[d["round"]] += 1
    out.append("## workers")
    for rnd in ("r0", "r1", "r2", "plan", "s0", "s1", "s2", "final"):
        if counts[rnd]:
            out.append(f"- {rnd}: {counts[rnd] - fails[rnd]}/{counts[rnd]}")
    out.append("")

    out.append("## stance movement (round 0 -> final pass)")
    out.append("")
    out.append("| agenda | r0 sup/par/opp/na | r2 sup/par/opp/na |")
    out.append("|---|---|---|")
    for a in agendas:
        def tally(rr, key):
            c = collections.Counter()
            for p in rr.values():
                for pos in (p or {}).get(key, []) or []:
                    if pos.get("agenda_id") == a["id"]:
                        c[pos.get("stance")] += 1
            return (f"{c['support']}/{c['partial']}/{c['oppose']}/"
                    f"{c['not_applicable']}")
        out.append(f"| {a['id']} {a['title']} | {tally(r0, 'positions')} "
                   f"| {tally(r2, 'final_positions')} |")
    out.append("")

    contests = [c for p in r1.values() if p
                for c in (p.get("contests", []) or [])]
    res = [r for p in r2.values() if p
           for r in (p.get("resolutions", []) or [])]
    conceded = sum(1 for r in res if r.get("conceded"))
    out.append("## how much anyone actually moved")
    out.append("")
    out.append(f"- objections raised: {len(contests)}")
    out.append(f"- resolved on the final pass: {len(res)}")
    rate = f"{100 * conceded / len(res):.0f}%" if res else "n/a"
    out.append(f"- conceded: {conceded} ({rate}), refused: {len(res) - conceded}")
    out.append("")
    out.append("The concession rate is the honest measure of whether debate "
               "moved anyone. A low rate means the seats hardened rather than "
               "converged, and the chair's synthesis is doing the work.")
    out.append("")

    fp = os.path.join(run, "FINAL.json")
    if os.path.exists(fp):
        doc = json.load(open(fp)) or {}
        p = doc.get("payload") or {}
        how = doc.get("reduction") or "unrecorded"
        out += [f"## final (reduction: {how})", ""]
        if how == "staged":
            out.append("The staged reduction produced this. It lost the one "
                       "blind comparison that has been run, so do not present "
                       "it as the stronger result (docs/arena-first-run.md).")
            out.append("")
        out += [str(p.get("design", "")), "",
                "### what is new", "", str(p.get("what_is_new", "")), "",
                "### unresolved", ""]
        for u in p.get("unresolved", []) or []:
            out.append(f"- {u.get('question')}")
            out.append(f"  - sides: {u.get('sides')}")
            out.append(f"  - who decides: {u.get('who_decides')}")
    text = "\n".join(out) + "\n"
    atomic_write(os.path.join(run, "report.md"), text)
    print(text)


# ---------------------------------------------------------------- seats

def seats_from_dirs(root, out):
    seats = []
    for name in sorted(os.listdir(root)):
        path = os.path.join(root, name)
        if not os.path.isdir(path):
            continue
        inner = [p for p in sorted(globmod.glob(path + "/*"))
                 if os.path.isdir(p)]
        # A single wrapper directory (a tarball root) is the real material.
        seats.append({"id": name,
                      "context": inner[0] if len(inner) == 1 else path})
    atomic_write(out, json.dumps(seats, ensure_ascii=False, indent=1))
    print(f"{len(seats)} seats -> {out}")


def seats_from_files(pattern, out):
    seats = [{"id": os.path.splitext(os.path.basename(p))[0], "context": p}
             for p in sorted(globmod.glob(pattern)) if os.path.isfile(p)]
    atomic_write(out, json.dumps(seats, ensure_ascii=False, indent=1))
    print(f"{len(seats)} seats -> {out}")


def main():
    drift = launcher_drift()
    if drift:
        print(f"[arena] {drift}", flush=True)
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("seats-from-dirs")
    a.add_argument("root")
    a.add_argument("--out", required=True)
    b = sub.add_parser("seats-from-files")
    b.add_argument("pattern")
    b.add_argument("--out", required=True)
    for name in ("stage1", "report"):
        s = sub.add_parser(name)
        s.add_argument("--run", required=True)
    r = sub.add_parser("reduce")
    r.add_argument("--run", required=True)
    r.add_argument("--staged", action="store_true",
                   help="opt in to the two-stage reduction; it lost 3-0 to the "
                        "default on one blind comparison (docs/arena-first-run.md)")
    args = ap.parse_args()
    if args.cmd == "seats-from-dirs":
        seats_from_dirs(args.root, args.out)
    elif args.cmd == "seats-from-files":
        seats_from_files(args.pattern, args.out)
    elif args.cmd == "reduce":
        (stage2 if args.staged else reduce_single)(args.run)
    else:
        {"stage1": stage1, "report": report}[args.cmd](args.run)


if __name__ == "__main__":
    main()
