"""Regression tests for the leak gate's HOMEPATH detector.

The detector used to fire on any `home/<word>` segment, including one sitting in the middle of a
relative path with no absolute root behind it.
Test fixtures that build a fake home under a temp directory (`mkdir -p "$case_dir/home/config"`)
produced hundreds of hits with no real home path and no real name anywhere in them, which trained
workers to bypass the gate with `--no-verify`.

A later lookbehind-based "rooted" fix silenced those fragments but also silenced real leaks that
share a word character immediately before the slash: `-I/home/<name>` and indented diff markers.
A token-level rule was prototyped and REFUTED: it recovered the flags but reintroduced
`$(pwd)/home/x` / `${TMPDIR}/home/x` false positives and still could not fire `cd/home/<n>` without
also firing `foo/home/bar`.

The current design matches unanchored, then classifies the whole path shape (keyhog-style
post-match prefix class), not a single lookbehind character.

These tests pin both directions of every boundary the redesign claims to settle.
They drive `leak_scan.sh` end to end rather than importing the pattern, so a rewrite of the script
still has to keep the behaviour.
"""

import subprocess
import tempfile
import unittest
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[1] / "skills" / "leak-check" / "leak_scan.sh"

# Categories that make the gate exit non-zero.
HARD_CATEGORIES = ("SECRET", "EMAIL", "HOMEPATH", "DENY")


class LeakScanResult:
    def __init__(self, returncode, hits):
        self.returncode = returncode
        self.hits = hits

    def lines(self, category):
        """1-indexed source line numbers that reported a hit in `category`."""
        return sorted(self.hits.get(category, []))

    def other_hard_hits(self, category):
        """True when a hard category other than `category` fired.

        The global denylist lives outside the repository and differs per machine, so a test that
        asserts on the exit code has to tolerate an unrelated DENY hit rather than go red on a
        machine whose denylist happens to match a test string.
        """
        return any(self.hits.get(k) for k in HARD_CATEGORIES if k != category)


def scan(lines):
    """Run the real gate over `lines` and return the parsed report."""
    with tempfile.TemporaryDirectory() as tmp:
        target = Path(tmp) / "fixture.sh"
        target.write_text("\n".join(lines) + "\n", encoding="utf-8")
        proc = subprocess.run(
            ["sh", str(SCRIPT), str(target)],
            capture_output=True,
            text=True,
            cwd=tmp,
        )

    hits, category = {}, None
    for line in proc.stdout.splitlines():
        if line.startswith("["):
            name = line[1:].partition("]")[0]
            category = name if name in HARD_CATEGORIES else None
            continue
        if category is None:
            continue
        if not line.strip():
            category = None
            continue
        body = line.strip()
        if body.startswith("…"):
            raise AssertionError(
                f"{category} report hit the 25-entry cap; split the case batch so every hit is "
                "visible to the assertion"
            )
        location = body.partition("  ")[0]
        hits.setdefault(category, []).append(int(location.rsplit(":", 1)[1]))
    return LeakScanResult(proc.returncode, hits)


class HomepathFalsePositiveTest(unittest.TestCase):
    """A `home/` or `Users/` segment with no absolute root is not a home path."""

    def test_relative_fixture_paths_stay_clean(self):
        cases = [
            'mkdir -p "$case_dir/home/config"',       # the reported reproduction
            "./home/config",
            "foo/home/bar",
            "$case_dir/Users/config",                  # same defect on the /Users/ branch
            "$(pwd)/home/somebody",                    # after a command substitution
            "${TMPDIR}/home/somebody",                 # after a braced expansion
            "tests/fixtures/home/config",
        ]
        result = scan(cases)
        self.assertEqual(
            result.lines("HOMEPATH"),
            [],
            "relative paths carrying a home/ or Users/ segment must not be read as home paths",
        )
        if not result.other_hard_hits("HOMEPATH"):
            self.assertEqual(result.returncode, 0, "the gate must not fail on ordinary fixtures")

    def test_absolute_home_paths_still_fire(self):
        # `alice` and `bob` are placeholder names on HOME_OK, so a real-looking name is needed to
        # exercise the detector itself rather than the placeholder exclusion.
        # A test that proves the detector fires has to contain a string the detector fires on, so
        # each of these carries `leak-ok`.
        # That is the marker's intended use, a deliberate positive fixture, and is the opposite of
        # using it to annotate away the false positive this change exists to remove.
        cases = [
            "/home/agent",                              # leak-ok
            "/home/agent",                             # leak-ok
            r"C:\Users\jdoe",                          # leak-ok
            'cd "/home/agent/work"',                    # quoted, absolute       leak-ok
            "prefix=/home/agent/work",                 # after an assignment    leak-ok
            "(/home/agent)",                            # after an opening paren leak-ok
            "see /home/agent for details",             # after whitespace       leak-ok
            "file:///home/agent/work",                 # after a doubled slash  leak-ok
        ]
        result = scan(cases)
        self.assertEqual(
            result.lines("HOMEPATH"),
            list(range(1, len(cases) + 1)),
            "every absolutely-rooted home path must still be reported",
        )
        self.assertEqual(result.returncode, 1, "a real home path must fail the gate")

    def test_absolute_root_is_what_distinguishes_the_two(self):
        """The same trailing text fires or not purely on whether it is absolutely rooted."""
        result = scan(["/home/agent/work", "$case_dir/home/agent/work"])   # leak-ok
        self.assertEqual(result.lines("HOMEPATH"), [1])

    def test_diff_marker_at_line_start_still_fires(self):
        """A diff line whose body is a home path is a leak, and `.patch`/`.diff` are scanned as text.

        `+` and `-` are path-continuing characters mid-line, but at the head of a line they are
        markers rather than the tail of a path component, so the rooted slash behind them is real.
        """
        # The suppress marker on each source line keeps tracking this test file from failing the
        # gate; scan() writes only the string body, without the comment, so the e2e assertion
        # still sees a bare home path.
        cases = [
            "-/home/agent",                             # removed line            leak-ok
            "+/home/agent",                             # added line              leak-ok
            "-/home/agent/work",                       # /Users/ branch          leak-ok
            "+/home/agent/work",                       #                         leak-ok
        ]
        result = scan(cases)
        self.assertEqual(
            result.lines("HOMEPATH"),
            list(range(1, len(cases) + 1)),
            "a rooted home path at the head of a diff line must be reported",
        )
        self.assertEqual(result.returncode, 1)

    def test_path_syntax_at_line_start_stays_suppressed(self):
        """Characters that genuinely end a path component suppress even at the head of a line."""
        cases = [
            "./home/config",                           # the acceptance-criteria relative path
            "**/home/config",                          # a glob, two markers deep
            "~/home/config",
            "%USERPROFILE%/home/config",
            "$PWD/home/config",
        ]
        result = scan(cases)
        self.assertEqual(
            result.lines("HOMEPATH"),
            [],
            "line-start path and glob syntax must not be read as an absolute root",
        )
        if not result.other_hard_hits("HOMEPATH"):
            self.assertEqual(result.returncode, 0)


class HomepathPathShapeTest(unittest.TestCase):
    """Post-match path-shape classifier: both sides of every settled boundary.

    Corpus style follows keyhog's REJECTED/ACCEPTED tables: pin the fire side and the clean
    side of the same ambiguity, including every case from the two refuted rounds.
    """

    def test_flag_glued_absolute_paths_fire(self):
        """Gap 1: single-letter (and longer) flags glued to an absolute home path."""
        cases = [
            "gcc -I/home/agent/include -L/home/agent/lib",  # leak-ok
            "ssh -i/home/agent/.ssh/id_rsa",                # leak-ok
            "tar -C/home/agent",                            # leak-ok
            "pip install -e/home/agent/pkg",                # leak-ok
            "CFLAGS+=-I/home/agent/include",                # leak-ok
            "gcc -isystem/home/agent/inc",                  # leak-ok
        ]
        result = scan(cases)
        # line 1 has two hits (/home and /Users); the report lists one row per hit but our
        # parser records line numbers, so line 1 appears twice.
        self.assertEqual(result.lines("HOMEPATH"), [1, 1, 2, 3, 4, 5, 6])
        self.assertEqual(result.returncode, 1)

    def test_indented_diff_markers_fire(self):
        """Gap 2: diff markers after indent / quote, not only at column 0."""
        cases = [
            "    -/home/agent",                             # 4-space indent      leak-ok
            "\t-/home/agent",                               # tab indent (real tab at e2e write)
            "> -/home/agent",                               # quoted diff         leak-ok
            "    +/home/agent/work",                       # indented add        leak-ok
        ]
        result = scan(cases)
        self.assertEqual(result.lines("HOMEPATH"), list(range(1, len(cases) + 1)))
        self.assertEqual(result.returncode, 1)

    def test_redirects_still_fire(self):
        """Bare > and < are real redirects; must not go dark."""
        cases = [
            "echo >/home/agent/out",                        # leak-ok
            "cat </home/agent/f",                           # leak-ok
        ]
        result = scan(cases)
        self.assertEqual(result.lines("HOMEPATH"), [1, 2])
        self.assertEqual(result.returncode, 1)

    def test_real_home_path_after_a_markup_tag_fires(self):
        """Gap 3: a `<word>` before the path may be markup wrapping a REAL absolute path.

        `.md` and `.html` are scanned as text, so suppressing every contiguous `<word>` tail
        took real home paths inside markup dark in a fail-on-hit gate. Nothing local separates
        a markup tag from a doc placeholder, and an HTML tag-name allowlist is not a local
        discriminator, so the class fires and the placeholder side is a counted 誤爆.
        """
        cases = [
            "<li>/home/agent",                              # leak-ok
            "Set <var>/home/agent as root",                 # leak-ok
        ]
        result = scan(cases)
        self.assertEqual(result.lines("HOMEPATH"), list(range(1, len(cases) + 1)))
        self.assertEqual(result.returncode, 1)

    def test_closing_tag_glued_to_the_name_now_fires(self):
        """Closed 2026-07-30 (d-ah-20260730-042). Was a capture hole, not path shape.

        The old class `[^/\\s"'`)]+` did not stop at `<`, so the captured name was `jdoe<`
        and the trailing `<` is what failed `^[A-Za-z0-9._-]{2,}$`. The stop set now holds
        every character the scanner already treats as a path boundary, so the name ends at
        the tag and the path is reported. Rootedness is unaffected: `>` was already an
        introducer, so these lines were always rooted and only the name was lost.
        """
        cases = [
            "<code>/home/agent</code>",                  # leak-ok
            "<td>/home/agent</td>",                      # leak-ok
            "<b>/home/agent</b>",                       # leak-ok
        ]
        result = scan(cases)
        self.assertEqual(result.lines("HOMEPATH"), [1, 2, 3])
        self.assertEqual(result.returncode, 1)

    def test_angle_placeholder_tail_is_a_counted_false_positive(self):
        """The other side of the same ambiguity: a doc placeholder tail fires too.

        This is the accepted cost of the test above - a loud false positive beats a silent
        false negative in a leak gate. Pinned so the trade stays visible and matches the
        SKILL.md 誤爆 ledger; suppress such a line with `leak-ok`, not with a classifier knob.
        """
        cases = [
            "Inspect <world>/home/state/<id>.meta for the deposit",   # leak-ok
            "see <case>/home/config after setup",                     # leak-ok
        ]
        result = scan(cases)
        self.assertEqual(result.lines("HOMEPATH"), [1, 2])

    def test_leak_ok_suppresses_the_placeholder_false_positive(self):
        """The documented escape hatch for the 誤爆 above actually works."""
        cases = [
            "Inspect <world>/home/state/<id>.meta for the deposit  (leak-ok)",
        ]
        result = scan(cases)
        self.assertEqual(result.lines("HOMEPATH"), [])

    def test_windows_drive_requires_token_boundary(self):
        """Gap 4: unanchored Windows branch must not read a word's last letter as a drive."""
        fire = [
            r"C:\Users\jdoe",                              # leak-ok
            r"Path=C:\Users\jdoe\bin",                     # leak-ok
            r";D:\Users\jdoe\bin",                         # leak-ok
        ]
        clean = [
            r"prefixX:\Users\jdoe",                        # last letter is not a drive
            r"noteX:\Users\jdoe\x",
        ]
        result = scan(fire)
        self.assertEqual(result.lines("HOMEPATH"), list(range(1, len(fire) + 1)))
        result = scan(clean)
        self.assertEqual(
            result.lines("HOMEPATH"),
            [],
            "a letter mid-word must not be read as a Windows drive letter",
        )

    def test_refuted_token_rule_false_positives_stay_clean(self):
        """Regression pins from the refuted token-level rule (must-stay-clean side).

        Treating `)` / `}` as token boundaries made `$(pwd)/home/x` and `${TMPDIR}/home/x`
        look absolute. Path-shape classification keeps closers as path-continuing.
        """
        cases = [
            "$(pwd)/home/somebody",
            "${TMPDIR}/home/somebody",
            "${HOME}/home/agent",
            "foo/home/bar",
            'mkdir -p "$case_dir/home/config"',
            ")/home/agent",
            "}/home/agent",
            "]/home/agent",
            "**/home/config",
            "*/home/config",
            "https://example.com/home/agent",
        ]
        result = scan(cases)
        self.assertEqual(result.lines("HOMEPATH"), [])
        if not result.other_hard_hits("HOMEPATH"):
            self.assertEqual(result.returncode, 0)

    def test_bare_word_command_glue_is_honest_residual(self):
        """cd/home/<n> has the same path shape as foo/home/bar.

        Bare-word suppression is required to keep fragments clean; the same shape kills
        cd/pushd/source glued without a space. That conflict is proven (token-rule verify
        report), not a knob. Pin the residual false negative so a future round cannot
        "fix" it by reintroducing the refuted FPs.
        """
        cases = [
            "cd/home/agent",
            "pushd/home/agent",
            "source/home/agent/.bashrc",
            "foo/home/bar",
        ]
        result = scan(cases)
        self.assertEqual(
            result.lines("HOMEPATH"),
            [],
            "word-glued /home is mid-path shape; cd/home is an honest residual FN",
        )

    def test_minus_word_in_diff_marker_position_is_not_read_as_a_flag(self):
        """A '-' in diff marker position is a marker, so '-<word>/home/x' is a removed path.

        Reading it as a glued option flag made the gate asymmetric: foo/home/bar with a
        leading '-' fired while the identical '+' twin and the bare form stayed clean,
        which is the fixture-noise false-fire class this detector exists to remove. The cost
        is pinned below: a genuine '-I/home/<n>' in marker position is an honest residual FN,
        because nothing local separates it from a diff-removed relative path.
        """
        cases = [
            "-foo/home/bar",
            "-fixtures/home/config",
            "-cache/home/state",
            "-cd/home/agent",
            "+foo/home/bar",
            "-tests/fixtures/home/config",
            "-I/home/agent",                                # honest residual FN
            "--prefix/home/agent",                          # honest residual FN
        ]
        result = scan(cases)
        self.assertEqual(
            result.lines("HOMEPATH"),
            [],
            "a '-' in marker position plus a bare word must classify like its '+' twin",
        )

    def test_marker_position_is_symmetric_at_every_indent_and_quote_depth(self):
        """The '+'/'-' twins must land on the same side in every supported diff context.

        Fixing only column 0 left the asymmetry alive exactly where indented and quoted
        diffs are a first-class supported context. `_home_marker_position` is one shared
        definition used by both the bare-marker branch and the flag-glue branch, so there is
        no per-context rule that can drift apart again.
        """
        for marker in ("-", "+"):
            cases = [
                f" {marker}foo/home/bar",                   # single-space indent
                f"    {marker}cache/home/state",            # 4-space indent
                f"\t{marker}cache/home/state",              # tab indent
                f'"{marker}foo/home/bar"',                  # quoted
                f"> {marker}foo/home/bar",                  # >-quoted
                f"{marker}-foo/home/bar",                   # marker in front of the twin
                f" {marker}I/home/agent",                    # honest residual FN, both sides
            ]
            result = scan(cases)
            self.assertEqual(
                result.lines("HOMEPATH"),
                [],
                f"'{marker}' in marker position must not be read as an option flag",
            )

    def test_marker_position_does_not_swallow_real_in_line_flags(self):
        """The narrowing must not reach a '-' that has a real token in front of it."""
        cases = [
            "gcc -I/home/agent/include",                    # leak-ok
            "    gcc -I/home/agent/include",                # leak-ok
            "> make -C/home/agent",                         # leak-ok
            "CFLAGS+=-I/home/agent/include",                # leak-ok
        ]
        result = scan(cases)
        self.assertEqual(result.lines("HOMEPATH"), list(range(1, len(cases) + 1)))
        self.assertEqual(result.returncode, 1)

    def test_quoted_in_line_flags_fire(self):
        """A quote mid-line is a token boundary, not a diff context.

        Sharing the marker predicate with the flag branch inverted its fail-safe: any quote
        behind the candidate read as a diff marker position, so every quoted in-line flag went
        silent while its unquoted twin fired. The predicate now requires the quote to itself
        sit in marker position, which is what its docstring always said.
        """
        cases = [
            'gcc "-I/home/agent/include"',                  # leak-ok
            "gcc '-I/home/agent'",                          # leak-ok
            '["-I/home/agent/include"]',                    # leak-ok
            'CC="-I/home/agent"',                           # leak-ok
            'run(["cc","-isystem/home/agent/inc"])',        # leak-ok
        ]
        result = scan(cases)
        self.assertEqual(result.lines("HOMEPATH"), list(range(1, len(cases) + 1)))
        self.assertEqual(result.returncode, 1)

    def test_marker_glued_to_the_root_fires_unless_mid_token(self):
        """`-/home/<n>` is rooted whatever the marker is; only a word behind it is mid-token.

        Narrowing the marker predicate must not reach this branch: it asks whether the `-` is
        the tail of a component, not whether the line is a diff. Trading the quoted-flag miss
        for a silent `echo "-/home/<n>"` would swap one false negative for another.

        "Tail of a component" means the character IMMEDIATELY behind. Skipping an indent run
        first and judging what lay beyond it called a free-standing marker mid-token, so
        a space-separated marker in front of `foo/home/bar` read clean, while
        `cp -- -/home/<n> .` fired only because the character past its space happened to be
        another `-`.
        """
        fire = [
            'echo "-/home/agent"',                          # leak-ok
            'echo "+/home/agent"',                          # leak-ok
            "cp -- -/home/agent .",                         # leak-ok
            "foo -/home/bar",                              # free-standing marker  leak-ok
            "foo +/home/bar",                              # its twin              leak-ok
            "ls -/home/agent",                              # leak-ok
        ]
        clean = [
            "foo-/home/bar",
            "foo+/home/bar",
        ]
        result = scan(fire)
        self.assertEqual(result.lines("HOMEPATH"), list(range(1, len(fire) + 1)))
        result = scan(clean)
        self.assertEqual(
            result.lines("HOMEPATH"),
            [],
            "a marker that is the tail of a word keeps the path mid-token",
        )

    def test_long_quote_run_does_not_abort_the_scan(self):
        """A deep quote run must not turn a fail-on-hit gate into no gate at all.

        The marker-position walk was tail-recursive, one frame per quote behind the candidate,
        so ~1000 consecutive quotes raised RecursionError and killed the scan mid-file instead
        of producing a verdict. Iteration has no depth limit.
        """
        cases = [
            '"' * 4000 + "-I/home/agent",                   # leak-ok
            '"' * 4000 + "/home/agent",                     # leak-ok
        ]
        result = scan(cases)
        self.assertEqual(result.returncode, 1, "the scan must still reach a verdict")
        self.assertEqual(result.lines("HOMEPATH"), [2])

    def test_extended_length_windows_prefixes_fire(self):
        """`\\\\?\\C:\\Users\\<n>` is a rooted absolute path, not a mid-word drive letter.

        Closing the mid-word drive false positive by rejecting any `\\` before the drive took
        the extended-length and device namespace prefixes with it. The classifier now walks
        the separator/selector run back to a token boundary instead, so the two cases split
        on shape rather than on an enumerated prefix string.
        """
        fire = [
            r"\\?\C:\Users\jdoe\Documents",                # leak-ok
            r"\\.\C:\Users\jdoe",                          # leak-ok
            r"Path=\\?\D:\Users\jdoe\bin",                 # leak-ok
        ]
        clean = [
            r"prefixX:\Users\jdoe",
            r"share\C:\Users\jdoe",                        # separator run reaches a word
        ]
        result = scan(fire)
        self.assertEqual(result.lines("HOMEPATH"), list(range(1, len(fire) + 1)))
        self.assertEqual(result.returncode, 1)
        result = scan(clean)
        self.assertEqual(
            result.lines("HOMEPATH"),
            [],
            "a drive letter reached from a word must stay clean",
        )

    def test_trailing_punctuation_in_the_name_now_fires(self):
        """Closed 2026-07-30 (d-ah-20260730-042). The worst shape this hole had.

        The name capture used to swallow the delimiter after it, so `jdoe:` failed the name
        charset and a whole `/etc/passwd` line read clean. The feared trade (punctuated
        tails read as usernames) does not happen, because rootedness is decided separately:
        a name only reaches the charset check on a line the shape classifier already called
        rooted, and `:` was already an introducer.
        """
        cases = [
            "/home/agent:/bin/bash",                     # leak-ok
            "jdoe:x:1000:1000::/home/agent:/bin/bash",   # leak-ok
            "see /home/agent, then stop",                # leak-ok
        ]
        result = scan(cases)
        self.assertEqual(result.lines("HOMEPATH"), [1, 2, 3])
        self.assertEqual(result.returncode, 1)

    def test_placeholders_stay_clean_after_the_stop_set_widened(self):
        """The other direction of the same change: a wider stop set must not create hits.

        A doc placeholder captures an empty name (the class stops at `<`), and a shell
        expansion captures `$`; both fail the name check, so widening the stop set moves
        these from 'rejected by charset' to 'rejected by length' without changing the
        verdict. Pinned because the change could plausibly have made them fire.
        """
        cases = [
            "doc placeholder /home/<name>/x",
            "expand /home/${USER}/x",
            "rel foo/home/bar is clean",
            "expand $case_dir/home/config",
        ]
        result = scan(cases)
        self.assertEqual(result.lines("HOMEPATH"), [])
        self.assertEqual(result.returncode, 0)

    def test_spaced_and_equals_flags_still_fire(self):
        """Pre-existing fire cases the lookbehind already got right must not regress."""
        cases = [
            "gcc -I /home/agent/include",                   # leak-ok
            "-I=/home/agent/include",                      # leak-ok
            "--prefix=/home/agent",                         # leak-ok
            "cd /home/agent",                               # leak-ok
        ]
        result = scan(cases)
        self.assertEqual(result.lines("HOMEPATH"), list(range(1, len(cases) + 1)))


class HomepathUnchangedBehaviourTest(unittest.TestCase):
    """Behaviour this pass deliberately did not touch, pinned so the fix cannot drift into it."""

    def test_placeholder_names_remain_excluded(self):
        result = scan(["/home/alice", "/Users/alice", r"C:\Users\alice", "/home/user"])
        self.assertEqual(
            result.lines("HOMEPATH"),
            [],
            "HOME_OK placeholder names stay excluded; the anchoring fix must not remove them",
        )

    def test_home_expansions_are_not_homepath_hits(self):
        """`$HOME/x` and `~/x` are the gate's own prescribed remediation, not leaks.

        The report line for this category literally tells the author to relativise to `~` / `$HOME`,
        and this repository's own `AGENTS.md` and `README.md` reference `~/.claude/skills`.
        Making these forms fire would make the repository permanently unable to pass its own gate.
        """
        result = scan(["$HOME/x", "~/x", r"%USERPROFILE%\x", "~/.claude/skills"])
        self.assertEqual(result.lines("HOMEPATH"), [])


if __name__ == "__main__":
    unittest.main()
