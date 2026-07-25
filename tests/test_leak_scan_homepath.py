"""Regression tests for the leak gate's HOMEPATH detector.

The detector used to fire on any `home/<word>` segment, including one sitting in the middle of a
relative path with no absolute root behind it.
Test fixtures that build a fake home under a temp directory (`mkdir -p "$case_dir/home/config"`)
produced hundreds of hits with no real home path and no real name anywhere in them, which trained
workers to bypass the gate with `--no-verify`.

These tests pin both directions, because silent detector drift is the failure mode this gate has
been bitten by before.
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
        # These four need no `leak-ok` marker: inside the Python source the marker character sits
        # behind a quote, so the two-character lookbehind matches and the detector stays silent.
        cases = [
            "-/home/agent",                             # removed line
            "+/home/agent",                             # added line
            "-/home/agent/work",                       # /Users/ branch
            "+/home/agent/work",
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
