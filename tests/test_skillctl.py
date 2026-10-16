import importlib.util
import os
import sys
import tempfile
import unittest
from pathlib import Path


MODULE_PATH = Path(__file__).resolve().parents[1] / "scripts" / "skillctl.py"
SPEC = importlib.util.spec_from_file_location("skillctl", MODULE_PATH)
skillctl = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
sys.modules[SPEC.name] = skillctl
SPEC.loader.exec_module(skillctl)


class SkillctlTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.repo = self.root / "repo"
        self.claude = self.root / "claude"
        self.codex = self.root / "agents"
        self.legacy = self.root / "legacy"
        self.state = self.root / "state"
        skill = self.repo / "skills" / "demo"
        skill.mkdir(parents=True)
        (skill / "SKILL.md").write_text(
            "---\nname: demo\ndescription: Demo skill for tests.\n---\n\n# Demo\n",
            encoding="utf-8",
        )
        (self.repo / "registry.toml").write_text(
            f'''version = 1
protected_runtime_paths = ["_dev"]
[targets.claude]
root = "{self.claude}"
[targets.codex]
root = "{self.codex}"
[inventory_roots]
claude = "{self.claude}"
codex = "{self.codex}"
codex_legacy = "{self.legacy}"
[skills.demo]
source = "skills/demo"
targets = ["claude", "codex"]
''',
            encoding="utf-8",
        )
        self.manager = skillctl.Manager(self.repo, self.state)

    def tearDown(self):
        self.temp.cleanup()

    def test_install_audit_and_rollback(self):
        transaction, _ = self.manager.install()
        self.assertIsNotNone(transaction)
        self.assertTrue((self.claude / "demo").is_symlink())
        self.assertEqual({row["status"] for row in self.manager.audit()}, {"ok-link"})
        self.manager.rollback(transaction)
        self.assertFalse(os.path.lexists(self.claude / "demo"))
        self.assertFalse(os.path.lexists(self.codex / "demo"))

    def test_collision_requires_replace_and_is_restored(self):
        existing = self.claude / "demo"
        existing.mkdir(parents=True)
        (existing / "SKILL.md").write_text("old", encoding="utf-8")
        with self.assertRaises(skillctl.SkillError):
            self.manager.install()
        transaction, _ = self.manager.install(replace=True)
        self.assertTrue(existing.is_symlink())
        self.manager.rollback(transaction)
        self.assertFalse(existing.is_symlink())
        self.assertEqual((existing / "SKILL.md").read_text(encoding="utf-8"), "old")

    def test_rollback_refuses_to_overwrite_a_post_transaction_change(self):
        transaction, _ = self.manager.install()
        target = self.claude / "demo"
        target.unlink()
        target.write_text("changed by another actor", encoding="utf-8")
        with self.assertRaisesRegex(skillctl.SkillError, "rollback conflict"):
            self.manager.rollback(transaction)
        self.assertEqual(target.read_text(encoding="utf-8"), "changed by another actor")

    def test_dry_run_does_not_mutate(self):
        transaction, messages = self.manager.install(dry_run=True)
        self.assertIsNone(transaction)
        self.assertEqual(len(messages), 2)
        self.assertFalse(self.claude.exists())

    def test_retire_legacy_is_transactional(self):
        legacy = self.legacy / "demo"
        legacy.mkdir(parents=True)
        (legacy / "SKILL.md").write_text("legacy", encoding="utf-8")
        transaction, messages = self.manager.install(retire_legacy=True)
        self.assertFalse(os.path.lexists(legacy))
        self.assertIn("RETIRE codex_legacy/demo", messages)
        self.manager.rollback(transaction)
        self.assertEqual((legacy / "SKILL.md").read_text(encoding="utf-8"), "legacy")

    def test_protected_runtime_state_must_be_adopted(self):
        existing = self.claude / "demo"
        protected = existing / "_dev"
        protected.mkdir(parents=True)
        (protected / "TODO.md").write_text("keep me", encoding="utf-8")
        with self.assertRaisesRegex(skillctl.SkillError, "preserve it in the canonical source"):
            self.manager.install(replace=True)
        transaction, messages = self.manager.adopt_state(["demo"])
        self.assertIsNotNone(transaction)
        self.assertIn("ADOPT-STATE claude/demo/_dev", messages[0])
        install_transaction, _ = self.manager.install(["demo"], replace=True)
        self.assertTrue((self.repo / "skills" / "demo" / "_dev" / "TODO.md").is_file())
        self.manager.rollback(install_transaction)
        self.manager.rollback(transaction)
        self.assertFalse((self.repo / "skills" / "demo" / "_dev").exists())

    def test_regular_file_hash_tracks_bytes(self):
        runtime = self.root / 'runtime'
        canonical = self.root / 'canonical'
        runtime.write_bytes(b'owner runtime notes')
        canonical.write_bytes(b'canonical notes')
        self.assertNotEqual(skillctl.tree_hash(runtime), skillctl.tree_hash(canonical))
        canonical.write_bytes(runtime.read_bytes())
        self.assertEqual(skillctl.tree_hash(runtime), skillctl.tree_hash(canonical))

    def test_adopt_state_refuses_conflicting_protected_file(self):
        runtime = self.claude / 'demo/_dev'
        runtime.parent.mkdir(parents=True)
        runtime.write_bytes(b'owner runtime notes')
        canonical = self.repo / 'skills/demo/_dev'
        canonical.write_bytes(b'canonical notes')
        with self.assertRaisesRegex(skillctl.SkillError, 'protected state collision'):
            self.manager.adopt_state(['demo'])
        self.assertEqual(runtime.read_bytes(), b'owner runtime notes')
        self.assertEqual(canonical.read_bytes(), b'canonical notes')

    def test_install_refuses_conflicting_protected_file(self):
        runtime = self.claude / 'demo/_dev'
        runtime.parent.mkdir(parents=True)
        runtime.write_bytes(b'owner runtime notes')
        canonical = self.repo / 'skills/demo/_dev'
        canonical.write_bytes(b'canonical notes')
        with self.assertRaisesRegex(skillctl.SkillError, 'protected runtime state'):
            self.manager.install(replace=True)
        self.assertFalse(runtime.parent.is_symlink())
        self.assertEqual(runtime.read_bytes(), b'owner runtime notes')
        self.assertEqual(canonical.read_bytes(), b'canonical notes')

    def test_nested_skill_is_rejected(self):
        nested = self.repo / "skills" / "demo" / "internal"
        nested.mkdir()
        (nested / "SKILL.md").write_text(
            "---\nname: internal\ndescription: Internal.\n---\n", encoding="utf-8"
        )
        errors = self.manager.validate()
        self.assertIn("demo", errors)
        self.assertIn("nested SKILL.md", errors["demo"][0])

    def test_top_level_vendor_is_rejected_until_integrity_is_enforced(self):
        vendored = self.repo / "skills" / "demo" / "vendor" / "upstream"
        vendored.mkdir(parents=True)
        (vendored / "SKILL.md").write_text(
            "---\nname: upstream\ndescription: Vendored upstream skill.\n---\n",
            encoding="utf-8",
        )
        errors = self.manager.validate()
        self.assertIn("demo", errors)
        self.assertTrue(
            any("vendor/ is unsupported" in item for item in errors["demo"])
        )

    def test_nested_skill_under_a_lookalike_directory_is_rejected(self):
        nested = self.repo / "skills" / "demo" / "vendored"
        nested.mkdir()
        (nested / "SKILL.md").write_text(
            "---\nname: vendored\ndescription: Not the exemption.\n---\n",
            encoding="utf-8",
        )
        errors = self.manager.validate()
        self.assertIn("demo", errors)
        self.assertIn("nested SKILL.md", errors["demo"][0])

    def test_vendor_below_the_top_level_does_not_hide_a_nested_skill(self):
        nested = self.repo / "skills" / "demo" / "internal" / "vendor"
        nested.mkdir(parents=True)
        (nested / "SKILL.md").write_text(
            "---\nname: buried\ndescription: Buried under a deeper vendor dir.\n---\n",
            encoding="utf-8",
        )
        errors = self.manager.validate()
        self.assertIn("demo", errors)
        self.assertIn("nested SKILL.md", errors["demo"][0])

    def test_invalid_yaml_description_is_rejected(self):
        skill = self.repo / "skills" / "demo" / "SKILL.md"
        skill.write_text(
            "---\nname: demo\ndescription: Invalid: unquoted colon.\n---\n",
            encoding="utf-8",
        )
        errors = self.manager.validate(["demo"])
        self.assertIn("invalid YAML", " ".join(errors["demo"]))

    def test_frontmatter_rules_run_in_tree(self):
        skill = self.repo / "skills" / "demo" / "SKILL.md"
        for body, message in (
            ("name: demo\ndescription: Uses <angle> brackets.\n", "angle brackets"),
            ("name: demo\ndescription: '[TODO: write]'\n", "unfinished TODO"),
            ("name: demo\ndescription: " + "x" * 1025 + "\n", "longer than 1024"),
        ):
            skill.write_text("---\n" + body + "---\n", encoding="utf-8")
            errors = self.manager.validate(["demo"])
            self.assertIn(message, " ".join(errors["demo"]))

    def test_allowed_frontmatter_keys_pass(self):
        skill = self.repo / "skills" / "demo" / "SKILL.md"
        skill.write_text(
            "---\n"
            "name: demo\n"
            "description: Demo skill for tests.\n"
            "license: MIT\n"
            "allowed-tools: Bash\n"
            "metadata: owner=test\n"
            "---\n\n# Demo\n",
            encoding="utf-8",
        )
        self.assertNotIn("demo", self.manager.validate())

    def test_unknown_frontmatter_key_is_rejected(self):
        skill = self.repo / "skills" / "demo" / "SKILL.md"
        skill.write_text(
            "---\nname: demo\ndescription: Demo.\ncompatibility: claude\n---\n",
            encoding="utf-8",
        )
        errors = self.manager.validate(["demo"])
        self.assertIn("demo", errors)
        self.assertTrue(
            any(
                "frontmatter key compatibility not allowed" in item
                for item in errors["demo"]
            )
        )

    def test_missing_frontmatter_description_is_rejected(self):
        skill = self.repo / "skills" / "demo" / "SKILL.md"
        skill.write_text("---\nname: demo\n---\n", encoding="utf-8")
        errors = self.manager.validate(["demo"])
        self.assertIn("demo", errors)
        self.assertIn("frontmatter missing description", errors["demo"])

    def test_tilde_targets_resolve_against_supplied_home(self):
        (self.repo / "registry.toml").write_text(
            """version = 1
protected_runtime_paths = ["_dev"]
[targets.claude]
root = "~/.claude/skills"
[targets.codex]
root = "~/.agents/skills"
[inventory_roots]
claude = "~/.claude/skills"
codex = "~/.agents/skills"
[skills.demo]
source = "skills/demo"
targets = ["claude", "codex"]
""",
            encoding="utf-8",
        )
        isolated_home = self.root / "isolated-home"
        manager = skillctl.Manager(self.repo, self.state, isolated_home)
        manager.install()
        self.assertTrue((isolated_home / ".claude" / "skills" / "demo").is_symlink())
        self.assertTrue((isolated_home / ".agents" / "skills" / "demo").is_symlink())

    def _add_skill(self, name, targets='["claude", "codex"]', requires=None):
        skill = self.repo / "skills" / name
        (skill / "scripts").mkdir(parents=True)
        (skill / "SKILL.md").write_text(
            f"---\nname: {name}\ndescription: {name} for tests.\n---\n\n# {name}\n",
            encoding="utf-8",
        )
        block = f'\n[skills.{name}]\nsource = "skills/{name}"\ntargets = {targets}\n'
        if requires is not None:
            block += f"requires = {requires}\n"
        registry = self.repo / "registry.toml"
        registry.write_text(registry.read_text(encoding="utf-8") + block, encoding="utf-8")
        return skill

    def _errors(self, name):
        return skillctl.Manager(self.repo, self.state)._requires_errors(
            skillctl.Manager(self.repo, self.state).skills[name]
        )

    def test_a_link_into_a_required_skill_passes(self):
        lib = self._add_skill("lib")
        (lib / "scripts" / "client.py").write_text("X = 1\n", encoding="utf-8")
        use = self._add_skill("use", requires='["lib"]')
        os.symlink("../../lib/scripts/client.py", use / "scripts" / "client.py")
        self.assertEqual(self._errors("use"), [])

    def test_a_link_out_of_the_skill_needs_requires(self):
        lib = self._add_skill("lib")
        (lib / "scripts" / "client.py").write_text("X = 1\n", encoding="utf-8")
        use = self._add_skill("use")
        os.symlink("../../lib/scripts/client.py", use / "scripts" / "client.py")
        self.assertTrue(any("add that skill to requires" in e for e in self._errors("use")))

    def test_absolute_and_dangling_links_are_rejected(self):
        use = self._add_skill("use")
        os.symlink(str(self.repo / "registry.toml"), use / "scripts" / "abs.py")
        os.symlink("../../nowhere/x.py", use / "scripts" / "gone.py")
        errors = self._errors("use")
        self.assertTrue(any("is absolute" in e for e in errors))
        self.assertTrue(any("is dangling" in e for e in errors))

    def test_required_skill_must_cover_the_consumers_targets(self):
        self._add_skill("lib", targets='["claude"]')
        self._add_skill("use", targets='["claude", "codex"]', requires='["lib"]')
        self.assertTrue(any("not installed on target(s) codex" in e for e in self._errors("use")))

    def test_unknown_required_skill_is_rejected(self):
        self._add_skill("use", requires='["ghost"]')
        self.assertTrue(any("unknown skill 'ghost'" in e for e in self._errors("use")))

    def test_install_refuses_a_consumer_before_what_it_requires(self):
        self._add_skill("lib")
        self._add_skill("use", requires='["lib"]')
        manager = skillctl.Manager(self.repo, self.state)
        with self.assertRaises(skillctl.SkillError) as raised:
            manager.install(["use"], dry_run=True)
        self.assertIn("requires lib", str(raised.exception))
        manager.install(["lib", "use"], dry_run=True)




class FrontmatterBoundaryTest(unittest.TestCase):
    def test_body_name_cannot_supply_missing_yaml_name_and_parser_is_required(self):
        from unittest import mock
        with tempfile.TemporaryDirectory() as raw:
            path = Path(raw) / 'SKILL.md'
            path.write_text('---\ndescription: Test.\n---\nname: demo\n')
            self.assertIsNone(skillctl.frontmatter_name(path))
            self.assertIn('frontmatter missing name', skillctl.frontmatter_errors(path))
            path.write_text('---\nname: demo\ndescription: Test.\n---\n')
            with mock.patch.dict(sys.modules, {'yaml': None}):
                self.assertTrue(any('PyYAML' in e for e in skillctl.frontmatter_errors(path)))


if __name__ == "__main__":
    unittest.main()
