import pathlib
import re
import unittest

FORMS = (
    pathlib.Path(__file__).resolve().parents[2]
    / "skills" / "hallmark" / "references" / "macrostructures"
)

SURFACES = {"persuade", "operate", "read", "experience"}
REQUIRES = {
    "multiple-ideas", "no-single-cta", "self-evident-value", "real-metric",
    "existing-ui", "real-questions", "non-transactional", "real-photography",
    "real-testimonials", "explicit-request", "flat-inventory", "browse-intent",
    "real-sequence", "splittable-attention", "desktop-primary",
    "custom-typeface", "service-business", "spatial-content",
    "multi-source-content",
}


def parse(path):
    """Four scalar-or-list keys, no nesting. Written by hand rather than with
    a YAML library because design/ imports stdlib only."""
    text = path.read_text(encoding="utf-8")
    if not text.startswith("---\n"):
        return None
    body = text.split("\n---\n", 1)[0][4:]
    out = {}
    for line in body.split("\n"):
        if not line.strip():
            continue
        key, _, value = line.partition(":")
        value = value.strip()
        if value.startswith("["):
            out[key.strip()] = [v.strip() for v in value[1:-1].split(",") if v.strip()]
        else:
            out[key.strip()] = value.strip('"')
    return out


class TestFrontmatter(unittest.TestCase):
    def setUp(self):
        self.files = sorted(FORMS.glob("*.md"))

    def test_there_are_twenty_one(self):
        self.assertEqual(len(self.files), 21)

    def test_every_file_has_frontmatter(self):
        missing = [p.name for p in self.files if parse(p) is None]
        self.assertEqual(missing, [])

    def test_id_matches_the_filename(self):
        for p in self.files:
            self.assertEqual(parse(p)["id"], p.name[:2], p.name)

    def test_only_the_four_keys(self):
        for p in self.files:
            self.assertEqual(set(parse(p)), {"id", "surfaces", "requires", "tags"}, p.name)

    def test_surfaces_are_from_the_closed_set(self):
        for p in self.files:
            fm = parse(p)
            self.assertTrue(fm["surfaces"], f"{p.name} has no surface")
            self.assertTrue(set(fm["surfaces"]) <= SURFACES, p.name)

    def test_requires_are_from_the_closed_vocabulary(self):
        for p in self.files:
            self.assertTrue(set(parse(p)["requires"]) <= REQUIRES, p.name)

    def test_the_prose_body_is_untouched(self):
        for p in self.files:
            text = p.read_text(encoding="utf-8")
            self.assertRegex(text, r"\n---\n\n## \d\d · ")

    def test_specimen_requires_an_explicit_request(self):
        fm = parse(FORMS / "10-specimen.md")
        self.assertIn("explicit-request", fm["requires"])


if __name__ == "__main__":
    unittest.main()
