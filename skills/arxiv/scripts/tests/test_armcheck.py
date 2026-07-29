"""armcheck: pre-sweep gate that refuses a predicate set with no arm for a
declared aspect or boundary class. Fixtures are inline; no real vault is read.
"""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(__file__)
ARMCHECK = os.path.join(HERE, "..", "armcheck.py")


def _vault(tmp_path, status):
    v = tmp_path / "vault"
    v.mkdir(parents=True)
    (v / "STATUS.md").write_text(status, encoding="utf-8")
    return v


def _preds(tmp_path, names, filename="preds.json"):
    path = tmp_path / filename
    path.write_text(json.dumps(names), encoding="utf-8")
    return str(path)


def _run(v, preds_path, *extra):
    return subprocess.run(
        [sys.executable, ARMCHECK, str(v), "--predicates", preds_path, *extra],
        capture_output=True, text=True)


TWO_ASPECTS = """\
## aspects

- memory-write: the mechanism writes the agents own execution records to a store
- skill-library: distilled procedures the agent later retrieves as skills

## criterion

An LLM-based agent that stores and reuses its own records.
"""


def test_one_of_two_aspects_uncovered(tmp_path):
    """Two aspects, predicates covering only one: exit 1, only the uncovered slug."""
    v = _vault(tmp_path, TWO_ASPECTS)
    # memory + write / agents / execution / records / store cover memory-write;
    # nothing carries skill or library or distilled or procedures or retrieves.
    # Subject vocab subtracts agent/records/stores/etc.; distinctive words remain.
    p = _run(v, _preds(tmp_path, ["memory write", "execution records"]))
    out = p.stdout + p.stderr
    assert p.returncode == 1, out
    assert "skill-library" in out
    # Covered aspect must not appear as uncovered.
    # Accept either absence of the slug, or presence only under a covered list.
    if "memory-write" in out:
        # If named at all, it must not sit in an uncovered report line.
        for line in out.splitlines():
            if "memory-write" in line:
                assert "uncover" not in line.lower() or "covered" in line.lower(), line


def test_both_aspects_covered(tmp_path):
    v = _vault(tmp_path, TWO_ASPECTS)
    p = _run(v, _preds(tmp_path, [
        "memory write store",
        "skill library procedures",
    ]))
    assert p.returncode == 0, p.stdout + p.stderr


def test_prefix_matching_agent_agents_and_age(tmp_path):
    """agents covers agent (shorter >= 5); age does not (shorter under 5 / too short).

    Subject has `agents` and `plan` only; the aspect's `agent` is a different
    token so it stays distinctive, and the prefix rule still applies.
    """
    status = """\
## aspects

- agent-loop: an agent that plans and acts over multiple turns

## criterion

agents that plan.
"""
    v = _vault(tmp_path, status)

    p_ok = _run(v, _preds(tmp_path, ["llm agents"], "ok.json"))
    assert p_ok.returncode == 0, p_ok.stdout + p_ok.stderr

    p_bad = _run(v, _preds(tmp_path, ["age model"], "bad.json"))
    out = p_bad.stdout + p_bad.stderr
    assert p_bad.returncode == 1, out
    assert "agent-loop" in out


def test_boundary_class_measurement_uncovered(tmp_path):
    """Boundary class paragraph needs an arm for its content words (measurement)."""
    status = """\
## aspects

## criterion

In scope are methods papers and evaluation work.

Boundary class 1, measurement papers.

Default-out are pure surveys.
"""
    v = _vault(tmp_path, status)
    # methods / evaluation are subject vocab (non-boundary paragraphs), so they
    # do not cover the boundary. Distinctive word left is measurement.
    p = _run(v, _preds(tmp_path, ["methods evaluation", "survey overview"]))
    out = p.stdout + p.stderr
    assert p.returncode == 1, out
    # Name the item somehow and show that measurement was looked for.
    assert "measurement" in out.lower()
    assert "boundary" in out.lower()


def test_neither_source_declared_is_exit_zero_and_named(tmp_path):
    status = """\
## criterion

A single-subject question about transformer attention that does not split.
"""
    v = _vault(tmp_path, status)
    p = _run(v, _preds(tmp_path, ["transformer attention"]))
    out = p.stdout + p.stderr
    assert p.returncode == 0, out
    # Must say which of the two sources was empty, not just "ok".
    low = out.lower()
    assert "aspect" in low
    assert "boundary" in low or "criterion" in low


def test_force_overrides_with_reason_and_uncovered(tmp_path):
    v = _vault(tmp_path, TWO_ASPECTS)
    p = _run(v, _preds(tmp_path, ["memory write"]),
             "--force", "checked by hand")
    out = p.stdout + p.stderr
    assert p.returncode == 0, out
    assert "checked by hand" in out
    assert "skill-library" in out


# --- distinctive-word coverage (subject vocabulary subtraction) ---

AGENT_SUBJECT_AND_BOUNDARY = """\
## aspects

## criterion

Subject. An LLM-based agent that acts over multiple steps.

Boundary class 1, measurement papers. Papers that measure, benchmark, analyze
or characterize agent behavior without a store-and-reuse mechanism.
"""


def test_subject_vocab_alone_does_not_cover_boundary(tmp_path):
    """Real failure shape: every predicate says agent, none say measurement/benchmark.

    Expect exit 1, boundary uncovered, and agent never listed as a match reason
    or as a word looked for on that item.
    """
    v = _vault(tmp_path, AGENT_SUBJECT_AND_BOUNDARY)
    p = _run(v, _preds(tmp_path, [
        "agent memory",
        "agent skill",
        "llm agent trajectory",
    ]), "--explain")
    out = p.stdout + p.stderr
    assert p.returncode == 1, out
    assert "uncovered" in out.lower()
    assert "measurement" in out.lower() or "benchmark" in out.lower()
    assert "boundary" in out.lower()
    # agent must not be the reason for anything (no matched-on agent, and not
    # in the distinctive look-for list for the boundary).
    for line in out.splitlines():
        low = line.lower()
        if "matched on" in low:
            assert "agent" not in low.split("matched on", 1)[1].split()[0], line
        if "words looked for:" in low:
            looked = low.split("words looked for:", 1)[1]
            assert "agent" not in looked.split(), line


def test_boundary_covered_on_distinctive_benchmark(tmp_path):
    """Same vault; one predicate carries benchmark: exit 0, covered on benchmark."""
    v = _vault(tmp_path, AGENT_SUBJECT_AND_BOUNDARY)
    p = _run(v, _preds(tmp_path, [
        "agent memory",
        "agent skill",
        "benchmark suite",
    ]), "--explain")
    out = p.stdout + p.stderr
    assert p.returncode == 0, out
    assert "matched on benchmark" in out.lower()
    assert "boundary" in out.lower()
    # agent must not be the covering reason
    for line in out.splitlines():
        if "matched on" in line.lower():
            after = line.lower().split("matched on", 1)[1]
            assert after.strip().startswith("benchmark"), line


def test_item_wholly_inside_subject_vocab_is_undecidable(tmp_path):
    """Item whose every word is already subject vocabulary: undecidable, exit 1.

    Output must distinguish this from a plain uncovered item (which still has
    distinctive words that simply were not carried).
    """
    status = """\
## aspects

- agent-plans: an agent that plans

## criterion

Subject. An LLM-based agent that plans.
"""
    v = _vault(tmp_path, status)
    # Predicates that would have covered under the old rule.
    p = _run(v, _preds(tmp_path, ["llm agent plans"]))
    out = p.stdout + p.stderr
    assert p.returncode == 1, out
    assert "undecidable" in out.lower()
    assert "agent-plans" in out
    # Not a plain uncovered report for this item: undecidable is its own list.
    assert "cannot speak" in out.lower() or "does not name itself" in out.lower()
    # Distinguish from uncovered: the item line is not a "words looked for" line.
    for line in out.splitlines():
        if "agent-plans" in line:
            assert "words looked for:" not in line.lower()
    assert "uncovered" not in out.lower() or "agent-plans" not in [
        ln for ln in out.splitlines() if "words looked for:" in ln.lower()
    ]
