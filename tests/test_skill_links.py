"""Every relative link inside a skill package must resolve.

A dangling link is invisible at runtime: the executor is told to open a file,
finds nothing, and continues without it. This test is the only thing that sees it.
"""
import re
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
LINK = re.compile(r"\]\(([^)#][^)]*)\)")


def collect_dangling(skill_dir):
    """Return [(source relative to skill_dir, unresolved target), ...]."""
    out = []
    for path in sorted(skill_dir.rglob("*.md")):
        if path.is_symlink() and not path.exists():
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        for match in LINK.finditer(text):
            target = match.group(1)
            if target.startswith(("http://", "https://", "mailto:", "#")):
                continue
            resolved = (path.parent / target).resolve()
            if not (resolved.exists() or resolved.is_symlink()):
                out.append((str(path.relative_to(skill_dir)), target))
    return out


# Breaks that predate this test, each one inside donor content that is on its way
# out. The test asserts the set never grows; whatever deletes the file deletes its
# entry here too, and an empty list is the end state.
KNOWN = {
    # The donor documents a `refine` verb and ships no example directory for it.
    ("hallmark", "examples/verbs/redesign/notes.md", "../refine/"),
}


class SkillLinksResolve(unittest.TestCase):
    def test_no_dangling_link_outside_the_known_set(self):
        found = set()
        for skill in sorted((REPO / "skills").iterdir()):
            if not (skill / "SKILL.md").exists():
                continue
            for src, target in collect_dangling(skill):
                found.add((skill.name, src, target))
        new_breaks = sorted(found - KNOWN)
        self.assertEqual(new_breaks, [], f"{len(new_breaks)} new dangling links: {new_breaks[:10]}")

    def test_known_set_holds_nothing_already_gone(self):
        """A KNOWN entry for a file that no longer exists is a stale allowance."""
        stale = sorted(e for e in KNOWN if not (REPO / "skills" / e[0] / e[1]).exists())
        self.assertEqual(stale, [], f"KNOWN carries {len(stale)} entries whose file is gone: {stale}")


if __name__ == "__main__":
    unittest.main()
