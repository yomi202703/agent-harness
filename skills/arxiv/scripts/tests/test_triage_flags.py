import json
import os
import subprocess
import sys

HERE = os.path.dirname(__file__)
TRIAGE = os.path.join(HERE, "..", "triage.py")

ASPECTS = """\
## aspects

- memory-write: the mechanism writes the agent's own execution records to a store
- skill-library: distilled procedures the agent later retrieves as skills

## criterion

anything
"""

NO_ASPECTS = "## criterion\n\nanything\n"


def _vault(tmp_path, status, verdicts):
    v = tmp_path / "vault"
    v.mkdir(parents=True)
    (v / "recs.json").write_text(json.dumps(
        [{"id": r["id"], "title": "A paper", "abstract": "x"} for r in verdicts]),
        encoding="utf-8")
    (v / "verdicts.json").write_text(json.dumps(verdicts), encoding="utf-8")
    (v / "STATUS.md").write_text(status, encoding="utf-8")
    return v


def _check(v, *extra):
    p = subprocess.run([sys.executable, TRIAGE, "check", "recs.json", "verdicts.json", *extra],
                       capture_output=True, text=True, cwd=str(v))
    return p, json.loads(p.stdout)


def _prompt(v, *extra):
    p = subprocess.run([sys.executable, TRIAGE, "prompt", "STATUS.md", *extra],
                       capture_output=True, text=True, cwd=str(v), check=True)
    return p


def _prompt_expecting_failure(v, *extra):
    return subprocess.run([sys.executable, TRIAGE, "prompt", "STATUS.md", *extra],
                          capture_output=True, text=True, cwd=str(v))


FLAGGED = [{"id": "2607.00001", "verdict": "in", "flag": "memory-write",
            "why": "stores and reuses traces"},
           {"id": "2607.00002", "verdict": "out", "why": "retrieval over documents"}]


def test_check_without_aspects_ignores_flags_entirely(tmp_path):
    """The backward-compatibility case: a vault frozen before aspects existed has
    no `flag` anywhere, and must still verify. Nothing about `flag` is read, so
    the report does not even carry the keys."""
    v = _vault(tmp_path, NO_ASPECTS, [
        {"id": "2607.00001", "verdict": "in", "why": "stores and reuses traces"},
        {"id": "2607.00002", "verdict": "out", "why": "retrieval over documents"}])
    p, report = _check(v)
    assert p.returncode == 0
    assert report["ok"] is True
    assert "flag_missing" not in report


def test_missing_flag_on_an_in_is_named(tmp_path):
    v = _vault(tmp_path, ASPECTS, [
        {"id": "2607.00001", "verdict": "in", "why": "stores and reuses traces"},
        {"id": "2607.00002", "verdict": "out", "why": "retrieval over documents"}])
    p, report = _check(v, "--aspects", "STATUS.md")
    assert p.returncode == 1
    assert report["ok"] is False
    # Named, not counted: the point is that the owner can go to the id.
    assert report["flag_missing"] == ["2607.00001"]
    assert report["flag_unknown"] == []


def test_unknown_slug_is_named_rather_than_normalized(tmp_path):
    v = _vault(tmp_path, ASPECTS, [
        {"id": "2607.00001", "verdict": "in", "flag": "memory_write",
         "why": "stores and reuses traces"}])
    p, report = _check(v, "--aspects", "STATUS.md")
    assert p.returncode == 1
    assert report["flag_unknown"] == [{"id": "2607.00001", "flags": ["memory_write"]}]


def test_flag_unknown_counts_papers_not_verdicts(tmp_path):
    """A canary carries one verdict per batch by design. Counting per verdict
    would report one bad paper read by three batches as three, on a report where
    every other number is papers -- two scales in one document, and the wrong one
    attached to the field that decides `ok`."""
    v = _vault(tmp_path, ASPECTS, [
        {"id": "2607.00001", "verdict": "in", "flag": "memory_write",
         "why": "stores and reuses traces"},
        {"id": "2607.00001", "verdict": "in", "flag": "memory_write",
         "why": "stores and reuses traces"},
        {"id": "2607.00001", "verdict": "in", "flag": "skill_library",
         "why": "stores and reuses traces"}])
    p, report = _check(v, "--aspects", "STATUS.md")
    assert p.returncode == 1
    assert report["flag_unknown_total"] == 1
    # Both bad slugs are kept: the id is the unit, not the reason to drop detail.
    assert report["flag_unknown"] == [
        {"id": "2607.00001", "flags": ["memory_write", "skill_library"]}]


def test_a_flag_on_an_out_is_reported(tmp_path):
    """The schema says an `out` carries no flag. A documented contract with no
    mechanical check is a contract that drifts."""
    v = _vault(tmp_path, ASPECTS, [
        {"id": "2607.00001", "verdict": "out", "flag": "memory-write",
         "why": "retrieval over documents"}])
    p, report = _check(v, "--aspects", "STATUS.md")
    assert p.returncode == 1
    assert report["ok"] is False
    assert report["flag_on_out"] == [{"id": "2607.00001", "flags": ["memory-write"]}]
    assert report["flag_on_out_total"] == 1


def test_a_flag_on_an_out_is_invisible_without_aspects(tmp_path):
    v = _vault(tmp_path, ASPECTS, [
        {"id": "2607.00001", "verdict": "out", "flag": "memory-write",
         "why": "retrieval over documents"}])
    p, report = _check(v)
    assert p.returncode == 0
    assert "flag_on_out" not in report


def test_other_is_a_legitimate_flag(tmp_path):
    v = _vault(tmp_path, ASPECTS, [
        {"id": "2607.00001", "verdict": "in", "flag": "other",
         "why": "stores and reuses traces"}])
    p, report = _check(v, "--aspects", "STATUS.md")
    assert p.returncode == 0
    assert report["ok"] is True


def test_an_out_needs_no_flag_even_with_aspects(tmp_path):
    v = _vault(tmp_path, ASPECTS, FLAGGED)
    p, report = _check(v, "--aspects", "STATUS.md")
    assert p.returncode == 0
    assert report["ok"] is True
    assert report["aspects"] == ["memory-write", "skill-library"]


def test_prompt_carries_the_aspect_definitions(tmp_path):
    v = _vault(tmp_path, ASPECTS, FLAGGED)
    p = _prompt(v)
    assert "- memory-write: the mechanism writes" in p.stdout
    assert "skill-library" in p.stdout
    assert json.loads(p.stderr)["aspects"] == 2


def test_prompt_reports_zero_aspects_without_the_section(tmp_path):
    v = _vault(tmp_path, NO_ASPECTS, FLAGGED)
    p = _prompt(v)
    assert json.loads(p.stderr)["aspects"] == 0
    # The placeholder itself, not the word `other`: the fixed PROMPT text says
    # `other` in three places, so asserting on it passes no matter what the
    # aspect block renders.
    assert "(none declared in this vault: every `in` takes the flag `other`)" in p.stdout


def test_an_unreadable_aspect_line_fails_the_prompt(tmp_path):
    """The silent drop this layer is exposed to. An underscore in a slug does not
    match, the aspect vanishes from the prompt, its papers all land on `other`,
    and `check --aspects` passes because `other` is legitimate. Nothing anywhere
    reports that the owner declared three aspects and got two."""
    v = _vault(tmp_path, ASPECTS.replace(
        "- skill-library:", "- skill_library:"), FLAGGED)
    p = _prompt_expecting_failure(v)
    assert p.returncode != 0
    # The offending line and the expected form, so the owner can fix their typo.
    assert "- skill_library: distilled procedures" in p.stderr
    assert "[a-z][a-z0-9-]{1,23}" in p.stderr
    assert p.stdout == ""


def test_a_prose_line_in_the_aspects_section_fails_the_prompt(tmp_path):
    v = _vault(tmp_path, ASPECTS.replace(
        "## aspects\n", "## aspects\n\nThe owner reads the in set in these blocks.\n"),
        FLAGGED)
    p = _prompt_expecting_failure(v)
    assert p.returncode != 0
    assert "The owner reads the in set in these blocks." in p.stderr


def test_a_repeated_slug_fails_the_prompt(tmp_path):
    """Two definitions of one slug silently collapse in the check's slug set while
    the prompt carries both, so the executor is told two different things about
    one flag and the check has no opinion."""
    v = _vault(tmp_path, ASPECTS.replace(
        "## criterion", "- memory-write: a second, different definition\n\n## criterion"),
        FLAGGED)
    p = _prompt_expecting_failure(v)
    assert p.returncode != 0
    assert "memory-write" in p.stderr


def test_a_vault_without_an_aspects_section_still_prompts(tmp_path):
    """The strict read must not reach vaults frozen before aspects existed."""
    v = _vault(tmp_path, NO_ASPECTS, FLAGGED)
    p = _prompt(v)
    assert p.returncode == 0
    assert "anything" in p.stdout


def test_blank_lines_in_the_aspects_section_are_fine(tmp_path):
    v = _vault(tmp_path, ASPECTS.replace(
        "- skill-library:", "\n- skill-library:"), FLAGGED)
    p = _prompt(v)
    assert json.loads(p.stderr)["aspects"] == 2


def test_check_names_a_broken_aspect_line_rather_than_refusing_the_file(tmp_path):
    """`check` reports instead of raising: it is a report, and its job is to lay
    out every defect at once. The paper side (`flag_unknown`) and the aspect side
    (`aspects_unreadable`) are both named, neither implied by the other."""
    v = _vault(tmp_path, ASPECTS.replace("- skill-library:", "- skill_library:"), [
        {"id": "2607.00001", "verdict": "in", "flag": "skill_library",
         "why": "stores and reuses traces"}])
    p, report = _check(v, "--aspects", "STATUS.md")
    assert p.returncode == 1
    assert report["flag_unknown"] == [{"id": "2607.00001", "flags": ["skill_library"]}]
    assert report["aspects_unreadable"] == ["- skill_library: distilled procedures "
                                            "the agent later retrieves as skills"]


def test_an_unreadable_aspect_is_named_even_when_no_verdict_carries_it(tmp_path):
    """The reachable hole this closes. A typo'd slug that no paper happened to be
    flagged with used to leave `flag_unknown` empty and `ok` true: the owner had
    declared two aspects, the run carried one, and the only trace was that the
    `aspects` array was shorter than their STATUS. Editing `## aspects` moves no
    criterion hash, so this edit can land after the prompt was approved."""
    v = _vault(tmp_path, ASPECTS.replace("- skill-library:", "- skill_library:"), [
        {"id": "2607.00001", "verdict": "in", "flag": "memory-write",
         "why": "stores and reuses traces"}])
    p, report = _check(v, "--aspects", "STATUS.md")
    assert p.returncode == 1
    assert report["ok"] is False
    assert report["flag_unknown"] == []          # no paper carried the lost slug
    assert report["aspects_unreadable_total"] == 1
    assert "skill_library" in report["aspects_unreadable"][0]


def test_an_unreadable_aspect_is_invisible_without_aspects(tmp_path):
    v = _vault(tmp_path, ASPECTS.replace("- skill-library:", "- skill_library:"), [
        {"id": "2607.00001", "verdict": "in", "why": "stores and reuses traces"}])
    p, report = _check(v)
    assert p.returncode == 0
    assert "aspects_unreadable" not in report


def test_aspects_pointed_at_a_status_declaring_none_is_a_caller_error(tmp_path):
    """Checking against an empty aspect set would render a caller's mistake as one
    `flag_unknown` per correctly-flagged paper -- hundreds of findings about the
    data, none of them about the data."""
    v = _vault(tmp_path, NO_ASPECTS, FLAGGED)
    p = subprocess.run(
        [sys.executable, TRIAGE, "check", "recs.json", "verdicts.json",
         "--aspects", "STATUS.md"], capture_output=True, text=True, cwd=str(v))
    assert p.returncode != 0
    assert "no `## aspects` section" in p.stderr
    assert p.stdout == ""


EMPTY_SECTION = "## aspects\n\n## criterion\n\nanything\n"
ALL_BROKEN = ("## aspects\n\n- skill_library: distilled procedures\n"
              "- memory_write: writes its own traces\n\n## criterion\n\nanything\n")


def test_an_empty_aspects_section_declares_nothing_in_both_commands(tmp_path):
    """A heading with nothing under it has to mean the same thing to both
    commands. It used to mean "no aspects" to `prompt` (exit 0) and "an empty
    aspect set" to `check`, which then reported every correctly flagged paper as
    `flag_unknown` with nothing naming the cause."""
    v = _vault(tmp_path, EMPTY_SECTION, FLAGGED)
    p = _prompt(v)
    assert json.loads(p.stderr)["aspects"] == 0
    c = subprocess.run(
        [sys.executable, TRIAGE, "check", "recs.json", "verdicts.json",
         "--aspects", "STATUS.md"], capture_output=True, text=True, cwd=str(v))
    assert c.returncode != 0
    assert "declares no aspects" in c.stderr
    # The caller's error, not 89 findings about the papers.
    assert c.stdout == ""


def test_a_section_whose_lines_are_all_unreadable_is_reported_not_a_caller_error(tmp_path):
    """The neighbouring case, which must NOT take the caller-error exit: lines are
    present, so the owner did declare aspects and this script failed to read them.
    That is a finding about the file, so it belongs in the report."""
    v = _vault(tmp_path, ALL_BROKEN, FLAGGED)
    p, report = _check(v, "--aspects", "STATUS.md")
    assert p.returncode == 1
    assert report["ok"] is False
    assert report["aspects"] == []
    assert report["aspects_unreadable_total"] == 2
    assert p.stdout != ""  # reported, then failed


def test_a_repeated_slug_is_reported_by_check_too(tmp_path):
    """`prompt` refuses a repeated slug, but `## aspects` can be edited after the
    prompt was approved -- editing it moves no criterion hash -- so a second,
    contradictory definition can land with no gate in between. The set union used
    to swallow it silently."""
    v = _vault(tmp_path, ASPECTS.replace(
        "## criterion", "- memory-write: a second, different definition\n\n## criterion"),
        FLAGGED)
    p, report = _check(v, "--aspects", "STATUS.md")
    assert p.returncode == 1
    assert report["ok"] is False
    assert report["aspects_duplicate"] == ["memory-write"]
    assert report["aspects_duplicate_total"] == 1


def test_a_verdict_without_an_id_still_gets_a_report(tmp_path):
    """`check` promises to lay out every defect and then fail. Sorting a mix of
    ids and None raised TypeError on the --aspects path only, so the operator got
    a traceback and no report at all -- and only when they asked for MORE checks."""
    v = _vault(tmp_path, ASPECTS, FLAGGED)
    # Both lists have to MIX a real id with the missing one: sorting a set whose
    # only element is None never compares anything, so a one-anomaly fixture
    # passes even against the unsafe sort.
    (v / "verdicts.json").write_text(json.dumps(FLAGGED + [
        {"verdict": "in", "why": "no id on this one at all"},
        {"id": "2607.09999", "verdict": "in", "why": "hallucinated id, no flag"}]),
        encoding="utf-8")
    for extra in ([], ["--aspects", "STATUS.md"]):
        p, report = _check(v, *extra)
        assert p.returncode == 1
        assert report["ok"] is False
        assert p.stderr == ""  # a report, not a traceback
        # Both anomalies are reported, and the id-less one sorts last.
        assert report["extra"] == ["2607.09999", None]
    p, report = _check(v, "--aspects", "STATUS.md")
    assert report["flag_missing"] == ["2607.09999", None]


def test_the_criterion_hash_does_not_move_when_aspects_are_added(tmp_path):
    """`## aspects` sits above `## criterion` precisely so it cannot truncate it.
    If it ever moved the hash, every owner approval in every vault would silently
    lapse, which is the one thing `split` exists to prevent."""
    bare = _vault(tmp_path / "a", NO_ASPECTS, FLAGGED)
    withaspects = _vault(tmp_path / "b", ASPECTS, FLAGGED)
    _prompt(bare)
    _prompt(withaspects)
    assert (bare / "STATUS.md.shown").read_text(encoding="utf-8") == \
        (withaspects / "STATUS.md.shown").read_text(encoding="utf-8")


def test_the_phrase_the_prompt_forbids_by_name_is_refused():
    """`not relevant` is exactly WHY_MIN characters, so the one shrug the
    contract calls out was the one the length floor waved through."""
    from triage import is_shrug
    assert is_shrug("not relevant")
    assert is_shrug("Not relevant.")
    assert is_shrug("  OUT OF SCOPE  ")


def test_a_reason_that_merely_starts_with_a_shrug_is_kept():
    """Matched against the whole `why`, never as a substring: naming what the
    paper is about instead IS the reason, and eating it would push executors
    toward shorter whys, which is the failure this gate exists to prevent."""
    from triage import is_shrug
    assert not is_shrug("out of scope: a retrieval paper over documents, not an agent")
    assert not is_shrug("irrelevant to memory, it is a speculative decoding paper")


def test_check_reports_a_shrug_under_no_why(tmp_path):
    """The gate has to fire from `check`, not only from the helper. A verdict
    whose reason is a shrug is a silent drop wearing a sentence."""
    import json
    import subprocess
    import sys
    recs = [{"id": "2607.00001", "title": "A", "abstract": "x"}]
    verdicts = [{"id": "2607.00001", "verdict": "out", "why": "not relevant"}]
    r = tmp_path / "recs.json"
    w = tmp_path / "verdicts.json"
    r.write_text(json.dumps(recs), encoding="utf-8")
    w.write_text(json.dumps(verdicts), encoding="utf-8")
    p = subprocess.run([sys.executable, TRIAGE, "check", str(r), str(w)],
                       capture_output=True, text=True)
    out = json.loads(p.stdout)
    assert out["no_why"] == ["2607.00001"] and out["ok"] is False
