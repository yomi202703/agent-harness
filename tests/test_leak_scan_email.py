"""Regression tests for the leak gate's EMAIL detector.

`git@github.com:owner/repo.git` -- the standard SSH remote URL form -- matched EMAIL and was
excluded by nothing, so any CONTRIBUTING.md or README documenting SSH cloning trips the gate.
Measured on a real push (firstmate repo): two hits, both SSH clone URLs inside backticks in
CONTRIBUTING.md's contributor workflow section.

Adding the host to EMAIL_OK was rejected: a host allowlist goes silently narrow by every host
nobody thought of, and it would also excuse a genuine address at an excluded host. Instead this
follows the HOMEPATH precedent (decisions/2026-07-26-leak-homepath-path-shape.md): classify the
shape of each match post-hoc rather than widening an exclusion list. The shape is `git@host:` --
local part exactly `git`, AND the character right after the matched domain is `:`. Neither
condition alone is sufficient.

These tests drive `leak_scan.sh` end to end (same harness as test_leak_scan_homepath.py), so a
rewrite of the script still has to keep the behaviour.
"""

import subprocess
import tempfile
import unittest
from pathlib import Path


# The harness below (SCRIPT .. scan()) deliberately mirrors test_leak_scan_homepath.py instead of
# sharing a module. Extraction trigger: when a third test file needs this same leak_scan.sh-driving
# harness, extract it into a shared module then -- not before.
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
        target = Path(tmp) / "fixture.md"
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


class EmailSshUrlFalsePositiveTest(unittest.TestCase):
    """`git@host:path` is an SSH remote URL, not a personal email address."""

    def test_ssh_remote_urls_stay_clean(self):
        cases = [
            "git@github.com:owner/repo.git",
            "git@gitlab.com:group/sub/proj.git",
            # the two real CONTRIBUTING.md lines that motivated this fix
            "set your local `origin` back to the parent (`git@github.com:kunchenguid/firstmate.git`)",
            "`no-mistakes init --fork-url git@github.com:<you>/firstmate.git`",
            "git@my-forge.internal.example:team/repo.git",
        ]
        result = scan(cases)
        self.assertEqual(
            result.lines("EMAIL"),
            [],
            "an SSH remote URL (git@host:path) must not be read as a personal email address",
        )
        if not result.other_hard_hits("EMAIL"):
            self.assertEqual(result.returncode, 0, "the gate must not fail on documented SSH clone URLs")

    def test_shape_requires_both_the_git_local_part_and_the_trailing_colon(self):
        """Neither condition alone is sufficient; both sides of each must still fire.

        Domains are deliberately kept off EMAIL_OK (`example.com`/`.org`/`.net` are excluded
        there already, which would confound this test with the pre-existing exclusion instead
        of the new shape classifier).
        """
        cases = [
            "git@company.com",                     # leak-ok  local part git, but no colon
            "person@company.com",                  # leak-ok  unchanged behaviour
            "someone@company.com: notes here",     # leak-ok  colon present, local part not git
            "git@github.com",                      # leak-ok  no colon, bare address at that host
        ]
        result = scan(cases)
        self.assertEqual(
            result.lines("EMAIL"),
            list(range(1, len(cases) + 1)),
            "the narrowing must only exclude the exact git@host: shape, not its near-misses",
        )
        self.assertEqual(result.returncode, 1)

    def test_a_real_address_on_the_same_line_as_an_ssh_url_still_fires(self):
        """One excused match on a line must not excuse the whole line.

        The gate's `leak-ok` marker suppresses a whole line by design; the SSH-URL shape
        classification must not accidentally acquire that behaviour. Classification happens
        per match, not per line.
        """
        result = scan(["git@github.com:owner/repo.git contact person@company.com for access"])  # leak-ok
        self.assertEqual(
            result.lines("EMAIL"),
            [1],
            "a genuine address must still fire even when an SSH URL on the same line is excused",
        )
        self.assertEqual(result.returncode, 1)


if __name__ == "__main__":
    unittest.main()
