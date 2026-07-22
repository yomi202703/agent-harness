import json
import os
import subprocess
import sys

HERE = os.path.dirname(__file__)
BAKE = os.path.join(HERE, "..", "bake.py")

GOOD = "2607.14256"
BAD = "2607.14396"
MD = "The agent writes a note after each failure and reuses it later.\n"


def _card(i, quote):
    return {"id": i, "fit": "answers", "mechanism": "m", "refute": "r",
            "fit_why": "w", "evidence": [{"quote": quote, "about": "mechanism"}]}


MANIFEST = {"since": "2026-07-01", "until": "2026-07-21",
            "effective_until": "2026-07-20", "gross": 520, "unique": 359}


def _vault(tmp_path, ids=(GOOD,), synth=None, manifest=None, verdicts=None, status=None):
    """A vault with one verifiable card (GOOD) and one whose span is not in the
    md, so it comes out rejected (BAD). Mirrors the fixture shape in
    test_answers_cites.py, extended with the manifest/verdicts/STATUS inputs
    bake.py additionally reads."""
    v = tmp_path / "vault"
    (v / "cards").mkdir(parents=True)
    (v / "raw" / "arxiv").mkdir(parents=True)
    (v / "pilot.json").write_text(json.dumps(list(ids)), encoding="utf-8")
    (v / "recs.json").write_text(json.dumps(
        [{"id": GOOD, "title": "A paper"}, {"id": BAD, "title": "B paper"}]),
        encoding="utf-8")
    for i, quote in ((GOOD, "The agent writes a note after each failure and reuses it later"), (BAD, "The agent discards every note it writes and never consults them")):
        if i in ids:
            (v / "cards" / (i + ".json")).write_text(json.dumps(_card(i, quote)), encoding="utf-8")
            (v / "raw" / "arxiv" / (i + ".md")).write_text(MD, encoding="utf-8")
    if synth is not None:
        (v / "synth").mkdir()
        for name, text in synth.items():
            (v / "synth" / name).write_text(text, encoding="utf-8")
    (v / "manifest.json").write_text(
        json.dumps(manifest if manifest is not None else MANIFEST), encoding="utf-8")
    (v / "verdicts.json").write_text(json.dumps(
        verdicts if verdicts is not None else
        [{"id": GOOD, "verdict": "in"}, {"id": BAD, "verdict": "in"}]),
        encoding="utf-8")
    (v / "STATUS.md").write_text(
        status if status is not None else
        "# vault\n\n## criterion\n\nAn LLM agent storing and reusing its own experience.\n",
        encoding="utf-8")
    return v


def _check(v, *extra):
    return subprocess.run([sys.executable, BAKE, str(v), "--ids", "pilot.json",
                           "--check", *extra], capture_output=True, text=True, cwd=str(v))


def _bake(v, *extra):
    p = subprocess.run([sys.executable, BAKE, str(v), "--ids", "pilot.json",
                        "--out", "closed.html", *extra],
                       capture_output=True, text=True, cwd=str(v), check=True)
    return p, (v / "closed.html").read_text(encoding="utf-8")


def _bake_expecting_failure(v, *extra):
    return subprocess.run([sys.executable, BAKE, str(v), "--ids", "pilot.json",
                           "--out", "closed.html", *extra],
                          capture_output=True, text=True, cwd=str(v))


# (a) all cards ok + a healthy synth -> --check exit 0, --out bakes a page
# whose <div> tags balance.
def test_a_clean_vault_checks_and_bakes(tmp_path):
    v = _vault(tmp_path, ids=(GOOD,), synth={"_top.md": "The mechanism is [[%s]].\n" % GOOD})
    p = _check(v, "--synthesis-dir", "synth")
    assert p.returncode == 0
    p, html = _bake(v, "--synthesis-dir", "synth")
    assert p.returncode == 0
    assert html.count("<div") == html.count("</div>")
    assert GOOD in html
    assert "検証却下" not in html


# (b) a rejected card -> --check exit 1 (the strict health gate), but --out
# still writes the page with that card rendered red: the closed line does not
# vanish the whole page over one failed quote (phase-4 brief, "--check と
# --out は別モード").
def test_a_rejected_card_fails_the_check_but_still_bakes(tmp_path):
    v = _vault(tmp_path, ids=(GOOD, BAD), synth={"_top.md": "Cites [[%s]].\n" % GOOD})
    p = _check(v, "--synthesis-dir", "synth")
    assert p.returncode == 1
    assert "REJECTED" in p.stdout
    p, html = _bake(v, "--synthesis-dir", "synth")
    assert p.returncode == 0
    assert (v / "closed.html").exists()
    assert "検証却下" in html
    assert 'class="card rejected"' in html


# (c) a synthesis citing a card that was never read -> no_card, poisons the
# synthesis, so this is the trigger that actually refuses the page write on
# both routes.
def test_a_citation_to_an_unread_paper_fails(tmp_path):
    v = _vault(tmp_path, ids=(GOOD,), synth={"_top.md": "Also cites [[2607.99999]].\n"})
    p = _check(v, "--synthesis-dir", "synth")
    assert p.returncode == 1
    assert "no_card" in p.stdout
    p = _bake_expecting_failure(v, "--synthesis-dir", "synth")
    assert p.returncode == 1
    assert not (v / "closed.html").exists()
    assert "no_card" in p.stderr


# (d) a synth file name that is neither `_top` nor a declared aspect slug ->
# 4b reports a problem and both routes exit 1.
def test_a_synth_name_outside_the_declared_aspects_is_a_problem(tmp_path):
    status = ("# vault\n\n## aspects\n- memory-write: writes and reuses failure records\n\n"
              "## criterion\n\nAn LLM agent storing and reusing its own experience.\n")
    v = _vault(tmp_path, ids=(GOOD,), status=status,
              synth={"typo-aspect.md": "Cites [[%s]].\n" % GOOD})
    p = _check(v, "--synthesis-dir", "synth")
    assert p.returncode == 1
    assert "typo-aspect.md" in p.stdout
    assert "no declared aspect" in p.stdout
    p = _bake_expecting_failure(v, "--synthesis-dir", "synth")
    assert p.returncode == 1
    assert not (v / "closed.html").exists()
    assert "typo-aspect.md" in p.stderr


# A declared slug that matches passes 4b cleanly.
def test_a_synth_name_matching_a_declared_aspect_is_not_a_problem(tmp_path):
    status = ("# vault\n\n## aspects\n- memory-write: writes and reuses failure records\n\n"
              "## criterion\n\nAn LLM agent storing and reusing its own experience.\n")
    v = _vault(tmp_path, ids=(GOOD,), status=status,
              synth={"memory-write.md": "Cites [[%s]].\n" % GOOD})
    p = _check(v, "--synthesis-dir", "synth")
    assert p.returncode == 0
    assert "no declared aspect" not in p.stdout


# A vault with no `## aspects` section at all skips 4b entirely: any synth
# file name is accepted (matches the real ~/research/agent-experience vault).
def test_no_aspects_section_skips_the_slug_check(tmp_path):
    v = _vault(tmp_path, ids=(GOOD,), synth={"whatever-name.md": "Cites [[%s]].\n" % GOOD})
    p = _check(v, "--synthesis-dir", "synth")
    assert p.returncode == 0
    assert "no declared aspect" not in p.stdout


# A `## aspects` heading present but with no readable slug lines under it
# declares zero slugs -- the same degenerate input triage.py:415 reads as
# "declares no aspects" -- so 4b must skip it too, not flag every non-`_top`
# synth file against an empty declared set. Contrast with
# test_a_synth_name_outside_the_declared_aspects_is_a_problem above, where the
# section DOES declare a real slug and a mismatched name is correctly flagged.
def test_an_aspects_heading_with_no_readable_lines_skips_the_slug_check(tmp_path):
    status = "# vault\n\n## aspects\n\n## criterion\n\nAn LLM agent storing and reusing its own experience.\n"
    v = _vault(tmp_path, ids=(GOOD,), status=status,
              synth={"foo.md": "Cites [[%s]].\n" % GOOD})
    p = _check(v, "--synthesis-dir", "synth")
    assert p.returncode == 0
    assert "no declared aspect" not in p.stdout
    p, html = _bake(v, "--synthesis-dir", "synth")
    assert p.returncode == 0
    assert (v / "closed.html").exists()


# (e) the four reduction-trail numbers come from manifest/verdicts/ids, not
# from the rec count or the card count.
def test_the_reduction_trail_reads_manifest_verdicts_and_ids(tmp_path):
    v = _vault(tmp_path, ids=(GOOD,),
              synth={"_top.md": "Cites [[%s]].\n" % GOOD},
              manifest={"since": "2026-07-01", "until": "2026-07-21",
                        "effective_until": "2026-07-20", "gross": 42, "unique": 17},
              verdicts=[{"id": GOOD, "verdict": "in"}, {"id": BAD, "verdict": "in"},
                       {"id": "2607.00003", "verdict": "out"}])
    p, html = _bake(v, "--synthesis-dir", "synth")
    trail = "enumerated 42 → unique 17 → in 2 → 読んだ 1"
    assert json.loads(p.stdout)["trail"] == trail
    assert trail in html


# A duplicate verdict row for the same id (a predicate-migration residue seen
# in the real vault) must not double-count that paper: `in` counts PAPERS
# (deduped by id, first verdict wins), not raw verdict rows, and only ids
# also present in recs.json count -- report.py's exact semantics.
def test_duplicate_verdict_rows_for_the_same_id_do_not_double_count_in(tmp_path):
    v = _vault(tmp_path, ids=(GOOD,),
              synth={"_top.md": "Cites [[%s]].\n" % GOOD},
              manifest={"since": "2026-07-01", "until": "2026-07-21",
                        "effective_until": "2026-07-20", "gross": 42, "unique": 17},
              verdicts=[{"id": GOOD, "verdict": "in"}, {"id": GOOD, "verdict": "in"},
                       {"id": BAD, "verdict": "in"},
                       {"id": "2607.00003", "verdict": "in"}])
    p, html = _bake(v, "--synthesis-dir", "synth")
    # Raw rows: GOOD twice + BAD + 2607.00003 = 4 "in" rows. Deduped by id: GOOD,
    # BAD, 2607.00003 = 3. Intersected with recs.json (which has GOOD and BAD
    # only, not 2607.00003): in 2.
    trail = "enumerated 42 → unique 17 → in 2 → 読んだ 1"
    assert json.loads(p.stdout)["trail"] == trail
    assert trail in html


# gross/unique fall back when the manifest field is absent (an older manifest).
def test_gross_and_unique_fall_back_when_the_manifest_field_is_absent(tmp_path):
    v = _vault(tmp_path, ids=(GOOD,),
              synth={"_top.md": "Cites [[%s]].\n" % GOOD},
              manifest={"since": "2026-07-01", "until": "2026-07-21",
                        "effective_until": "2026-07-20",
                        "predicate_hits": {"a": 3, "b": 2}},
              verdicts=[{"id": GOOD, "verdict": "in"}])
    p, _ = _bake(v, "--synthesis-dir", "synth")
    out = json.loads(p.stdout)
    # gross falls back to sum(predicate_hits) = 5; unique falls back to
    # len(recs.json) = 2 (GOOD and BAD are both in the fixture's recs.json).
    assert out["trail"] == "enumerated 5 → unique 2 → in 1 → 読んだ 1"


# (f) the effective window uses manifest['effective_until'], never the
# declared 'until'.
def test_the_window_uses_effective_until_not_the_declared_until(tmp_path):
    v = _vault(tmp_path, ids=(GOOD,),
              synth={"_top.md": "Cites [[%s]].\n" % GOOD},
              manifest={"since": "2026-07-01", "until": "2026-07-21",
                        "effective_until": "2026-07-19", "gross": 1, "unique": 1})
    p, html = _bake(v, "--synthesis-dir", "synth")
    out = json.loads(p.stdout)
    assert out["window"] == "2026-07-01..2026-07-19"
    assert "2026-07-19" in html
    assert "2026-07-21" not in html


# A missing manifest is an error, not an empty trail: the run stops naming
# the path rather than baking a page with no reduction trail.
def test_a_missing_manifest_fails_instead_of_baking_without_a_trail(tmp_path):
    v = _vault(tmp_path, ids=(GOOD,), synth={"_top.md": "Cites [[%s]].\n" % GOOD})
    (v / "manifest.json").unlink()
    p = _bake_expecting_failure(v, "--synthesis-dir", "synth")
    assert p.returncode != 0
    assert "no manifest at" in p.stderr
    assert not (v / "closed.html").exists()


# An id on --ids with no card file on disk is MISSING, a distinct branch from
# rejected. --check still fails the health gate on it, but --out no longer
# refuses the write over it: the card renders red as "カード欠落" instead
# (phase-4 brief, "--check と --out は別モード"). The synth here cites nothing,
# so cite_check has no problem of its own to refuse on.
def test_a_missing_card_file_fails_the_check_but_still_bakes(tmp_path):
    v = _vault(tmp_path, ids=(GOOD,), synth={"_top.md": "No citation in this section.\n"})
    (v / "cards" / (GOOD + ".json")).unlink()
    p = _check(v, "--synthesis-dir", "synth")
    assert p.returncode == 1
    assert "MISSING" in p.stdout
    p, html = _bake(v, "--synthesis-dir", "synth")
    assert p.returncode == 0
    assert (v / "closed.html").exists()
    assert "カード欠落" in html


# With no --ids at all, the card set is every `<id>.json` under `--cards`,
# not a named slice: the phase-4 brief's Validation block runs `bake.py
# <vault> --check` with no --ids flag against a vault whose full cards/
# directory is what must be read (Interfaces: "Consumes ... cards/*.json").
def test_with_no_ids_flag_every_card_under_cards_dir_is_read(tmp_path):
    v = _vault(tmp_path, ids=(GOOD,), synth={"_top.md": "Cites [[%s]].\n" % GOOD})
    p = subprocess.run([sys.executable, BAKE, str(v), "--check", "--synthesis-dir", "synth"],
                       capture_output=True, text=True, cwd=str(v))
    assert p.returncode == 0
    assert "%s ok" % GOOD in p.stdout


# `--synthesis-dir` defaults to "synth" (unlike answers.py's empty default):
# the Validation block in the phase-4 brief runs `bake.py <vault> --check`
# with no flag at all against a vault that DOES carry synth/, so omitting the
# flag must still exercise the citation and 4b gates. An explicit empty
# string is the only way to turn the synth-dir gates off, mirroring
# answers.py's own convention for the same flag.
def test_the_synth_dir_defaults_to_synth_with_no_flag_needed(tmp_path):
    v = _vault(tmp_path, ids=(GOOD,), synth={"_top.md": "Cites [[%s]].\n" % GOOD})
    p = _check(v)  # no --synthesis-dir at all
    assert p.returncode == 0
    assert '{"synth_files": 1}' in p.stdout


def test_an_explicitly_empty_synthesis_dir_turns_the_synth_gates_off(tmp_path):
    v = _vault(tmp_path, ids=(GOOD,))
    p = _check(v, "--synthesis-dir", "")
    assert p.returncode == 0
    assert "synth_files" not in p.stdout


def test_declared_aspects_group_the_page_by_meaning(tmp_path):
    # The owner reads the page as meaning-units, so a vault that declares aspects
    # and files its cards under them renders one section per aspect: the
    # definition, that aspect's synthesis, then only its cards. A declared aspect
    # nothing was filed under and nothing written for is skipped rather than shown
    # empty; a card under an undeclared slug lands in `other`, never dropped.
    status = ("# vault\n\n## aspects\n"
              "- record-schema: what the record holds and when it is written.\n"
              "- promotion-gate: what a record must pass to become guidance.\n"
              "\n## criterion\n\nAn LLM agent storing and reusing its own experience.\n")
    v = _vault(tmp_path, ids=(GOOD, BAD), status=status,
               synth={"_top.md": "Overall, [[%s]] leads.\n" % GOOD,
                      "record-schema.md": "The schema half, from [[%s]].\n" % GOOD})
    for i, flag in ((GOOD, "record-schema"), (BAD, "no-such-aspect")):
        p = v / "cards" / (i + ".json")
        d = json.loads(p.read_text(encoding="utf-8"))
        d["flag"] = flag
        p.write_text(json.dumps(d), encoding="utf-8")

    _, html = _bake(v, "--synthesis-dir", "synth")
    assert "統合所見 · 全体" in html
    assert "観点 · record-schema" in html
    assert "what the record holds and when it is written." in html
    assert "The schema half" in html
    assert "観点 · promotion-gate" not in html
    assert "観点 · other" in html
    assert GOOD in html and BAD in html
    assert html.index("観点 · record-schema") < html.index("観点 · other")


def test_a_vault_without_aspects_still_renders_flat(tmp_path):
    # Nothing to group by: the page keeps the flat shape (one synthesis, then
    # every card under one heading).
    v = _vault(tmp_path, ids=(GOOD,), synth={"_top.md": "Overall, [[%s]] leads.\n" % GOOD})
    _, html = _bake(v, "--synthesis-dir", "synth")
    assert "検証済みカード" in html
    assert "観点 · " not in html
