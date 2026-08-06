"""Every relative link inside a skill package must resolve.

A dangling link is invisible at runtime: the executor is told to open a file,
finds nothing, and continues without it. This test is the only thing that sees it.

`design/` was scanned alongside the skill packages for the same reason: it held
prose an executor was told to open (the gates, the named tells, the form
catalogue), and a scan limited to skills/ missed eleven breaks the moment two
files moved into it. That unit was retired with hallmark on 2026-08-06
(d-ah-20260806-007). The root is still tested for rather than assumed, so a
comparable prose unit added later is picked up without editing this file.
"""
import re
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
LINK = re.compile(r"\]\(([^)#][^)]*)\)")


def scanned_roots():
    """Every directory whose markdown an executor is told to open, by name."""
    roots = [d for d in sorted((REPO / "skills").iterdir()) if (d / "SKILL.md").exists()]
    design = REPO / "design"
    if design.is_dir():
        roots.append(design)
    return roots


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
KNOWN = set()


class SkillLinksResolve(unittest.TestCase):
    def test_no_dangling_link_outside_the_known_set(self):
        found = set()
        for root in scanned_roots():
            for src, target in collect_dangling(root):
                found.add((root.name, src, target))
        new_breaks = sorted(found - KNOWN)
        self.assertEqual(new_breaks, [], f"{len(new_breaks)} new dangling links: {new_breaks[:10]}")

    def test_known_set_holds_nothing_already_gone(self):
        """A KNOWN entry for a file that no longer exists is a stale allowance."""
        by_name = {r.name: r for r in scanned_roots()}
        stale = sorted(e for e in KNOWN
                       if e[0] not in by_name or not (by_name[e[0]] / e[1]).exists())
        self.assertEqual(stale, [], f"KNOWN carries {len(stale)} entries whose file is gone: {stale}")


if __name__ == "__main__":
    unittest.main()
