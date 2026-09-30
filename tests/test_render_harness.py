import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path


MODULE_PATH = Path(__file__).resolve().parents[1] / "scripts" / "render_harness.py"
SPEC = importlib.util.spec_from_file_location("render_harness", MODULE_PATH)
render_harness = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
sys.modules[SPEC.name] = render_harness
SPEC.loader.exec_module(render_harness)


def render_settings_declaring(repo: Path, declaration: str):
    """Render `declaration` as harness/config/settings.toml from a bare repo."""
    (repo / "harness" / "machines").mkdir(parents=True, exist_ok=True)
    (repo / "harness" / "machines" / "default.toml").write_text(
        'version = 1\ndevice = "test"\npython = "python3"\n', encoding="utf-8"
    )
    (repo / "harness" / "config").mkdir(parents=True, exist_ok=True)
    (repo / "harness" / "config" / "settings.toml").write_text(
        declaration, encoding="utf-8"
    )
    context = render_harness.machine_context("default", repo=repo, home=repo)
    return render_harness.render_settings(context)


def render_hooks_declaring(repo: Path, declaration: str, *, events: list[str]):
    """Render `declaration` as harness/config/hooks.toml from a bare repo.

    The external-hook tests used to read the live config, where Tabby's
    attention hook was the only `external_script` declared. Tabby was removed
    on 2026-07-30 and the assertions went with it, taking the renderer
    invariants they were really about. A synthetic declaration keeps those
    invariants pinned without depending on which hook happens to be installed.
    """
    (repo / "harness" / "machines").mkdir(parents=True, exist_ok=True)
    (repo / "harness" / "machines" / "default.toml").write_text(
        'version = 1\ndevice = "test"\npython = "python3"\n', encoding="utf-8"
    )
    (repo / "harness" / "config").mkdir(parents=True, exist_ok=True)
    (repo / "harness" / "config" / "hooks.toml").write_text(
        declaration, encoding="utf-8"
    )
    listed = ", ".join(f'"{event}"' for event in events)
    (repo / "harness" / "config" / "surfaces.toml").write_text(
        f"version = 1\n[surfaces.claude]\nevents = [{listed}]\n"
        "[surfaces.codex]\nevents = []\n",
        encoding="utf-8",
    )
    context = render_harness.machine_context("default", repo=repo, home=repo)
    return render_harness.render_hooks(context)


EXTERNAL_HOOK = """version = 1
[[hooks]]
id = "demo-external"
external_script = "$HOME/.local/bin/demo-hook"
claude_events = ["Notification", "Stop", "UserPromptSubmit"]
codex_events = []
default_timeout = 5

[hooks.event_args]
Notification = ["attention"]
Stop = ["attention"]
UserPromptSubmit = ["clear"]

[hooks.matchers]
Notification = "permission_prompt"
"""


class RenderHarnessTest(unittest.TestCase):
    def test_global_contains_only_exact_claude_guidance(self):
        rendered = render_harness.render_global()
        self.assertIn(
            render_harness.CLAUDE_GLOBAL.read_text(encoding="utf-8").strip(), rendered
        )
        self.assertNotIn("# Codex surface adapter", rendered)

    def test_claude_agent_converts_to_codex_toml(self):
        source = render_harness.CLAUDE_AGENTS / "researcher.md"
        name, rendered = render_harness.render_agent(source)
        self.assertEqual(name, "researcher")
        self.assertIn('name = "researcher"', rendered)
        self.assertIn("developer_instructions = ", rendered)
        self.assertNotIn("Codex surface adapter", rendered)
        self.assertIn(f'model = "{render_harness.codex_client.MODEL}"', rendered)

    def test_opus_agent_converts_to_the_codex_ops_pin(self):
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary) / "reviewer.md"
            source.write_text(
                "---\nname: reviewer\ndescription: Reviews.\nmodel: opus\n---\nReview.\n",
                encoding="utf-8",
            )
            _, rendered = render_harness.render_agent(source)
        self.assertIn(f'model = "{render_harness.codex_client.MODEL}"', rendered)
        self.assertIn(f'model_reasoning_effort = "{render_harness.codex_client.EFFORT}"', rendered)

    def test_unknown_agent_model_is_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary) / "bad.md"
            source.write_text(
                "---\nname: bad\ndescription: Bad.\nmodel: inherited\n---\nBad.\n",
                encoding="utf-8",
            )
            with self.assertRaisesRegex(ValueError, "unknown or missing agent model"):
                render_harness.render_agent(source)

    def test_runtime_render_resolves_repo_root_and_codex_carries_only_lavish(self):
        # The personal-ops (stream) hook was the only codex-side hook and the
        # only consumer of the machine device/home values; it is retired
        # (decisions/2026-07-25-deregister-stream-hook), and this test asserted
        # an empty codex hook set from then until 2026-08-02.
        #
        # It is one hook again, and not by a new registration: lavish-axi's
        # SessionStart hook had been live in ~/.codex/hooks.json since the
        # 2026-07-25 render while being declared nowhere in this repo. An
        # unmanaged file at a managed path stops every install, so the choice
        # was to adopt it or to delete it, and the owner kept the behaviour.
        # What this test holds is that adoption stayed scoped: codex carries
        # that one external hook and nothing this repo owns, and the claude
        # side still resolves under the repo ROOT by the machine overlay.
        with tempfile.TemporaryDirectory() as temporary:
            home = Path(temporary) / "home"
            out = Path(temporary) / "out"
            context = render_harness.machine_context("mac-main", home=home)
            values = render_harness.runtime_expected(out, context)
            claude = values[out / "claude-hooks.json"]
            codex = json.loads(values[out / "codex-hooks.json"])
            self.assertIn(str(render_harness.ROOT / "harness" / "hooks"), claude)
            self.assertEqual(list(codex["hooks"]), ["SessionStart"])
            groups = codex["hooks"]["SessionStart"]
            self.assertEqual(len(groups), 1)
            commands = [entry["command"] for entry in groups[0]["hooks"]]
            self.assertEqual(len(commands), 1)
            self.assertIn("lavish-axi", commands[0])
            self.assertNotIn(str(render_harness.ROOT / "harness" / "hooks"), commands[0])

    def test_a_matcher_reaches_the_rendered_group_and_no_tabby_survives(self):
        # This replaces two tests that asserted the Tabby attention indicator
        # renders on Stop, Notification and UserPromptSubmit. That registration
        # was dropped on 2026-07-30 (d-ah-20260730-018) because Tabby is not
        # installed and herdr carries semantic per-agent state instead. The
        # ruling landed and its tests did not, so the suite went red and stayed
        # red. Rewritten to assert the ruling rather than contradict it.
        #
        # The one property the old test held that nothing else did is that a
        # spec's matcher reaches the rendered group. exec-guard carries one, so
        # it is checked here. That $HOME survives rendering is held by
        # test_external_script_absence_is_left_for_probe below.
        context = render_harness.machine_context("mac-main")
        claude, codex = render_harness.render_hooks(context)
        guard = [
            group
            for group in claude["hooks"]["PreToolUse"]
            if any("exec-guard" in hook["command"] for hook in group["hooks"])
        ]
        self.assertEqual(len(guard), 1)
        self.assertEqual(guard[0]["matcher"], "Bash")
        self.assertNotIn("tabby", str(claude["hooks"]))
        self.assertNotIn("tabby", str(codex["hooks"]))

    def test_event_args_pick_the_mode_per_event(self):
        # Held against a synthetic spec rather than a registered hook. The only
        # multi-event hook this repo declared was the retired Tabby indicator,
        # and a behaviour should not stop being covered because the one hook
        # that happened to exercise it went away.
        spec = {
            "id": "demo",
            "claude_events": ["Stop", "UserPromptSubmit"],
            "args": ["shared"],
            "event_args": {"Stop": ["attention"], "UserPromptSubmit": ["clear"]},
        }
        modes = {
            event: render_harness.hook_event_args(spec, event)
            for event in ("Stop", "UserPromptSubmit")
        }
        self.assertEqual(modes, {"Stop": ["attention"], "UserPromptSubmit": ["clear"]})
        # No event_args at all: every event falls back to the shared args.
        shared = {"id": "demo", "claude_events": ["Stop"], "args": ["shared"]}
        self.assertEqual(render_harness.hook_event_args(shared, "Stop"), ["shared"])

    def test_event_args_must_cover_every_declared_event(self):
        spec = {
            "id": "demo",
            "claude_events": ["Stop", "Notification"],
            "event_args": {"Stop": ["attention"]},
        }
        with self.assertRaises(ValueError) as caught:
            render_harness.hook_event_args(spec, "Stop")
        self.assertIn("Notification", str(caught.exception))

    def test_hook_needs_exactly_one_script_kind(self):
        context = render_harness.machine_context("mac-main")
        with self.assertRaises(ValueError):
            render_harness.hook_invocation({"id": "demo"}, context)
        with self.assertRaises(ValueError):
            render_harness.hook_invocation(
                {"id": "demo", "script": "hook.py", "external_script": "$HOME/x"},
                context,
            )

    def test_external_script_absence_is_left_for_probe(self):
        # A machine may render for a project it does not have installed, so the
        # path is not checked here; probe reports it against the live HOME.
        context = render_harness.machine_context("mac-main")
        tokens = render_harness.hook_invocation(
            {"id": "demo", "external_script": "$HOME/nope/absent-script"}, context
        )
        self.assertEqual(tokens, ['"$HOME/nope/absent-script"'])

    def test_env_is_declared_and_carries_only_what_the_harness_owns(self):
        # Declaring `env` is the whole point: Claude injects the table into
        # every session's environment, an external bootstrap wrote
        # CLAUDE_CODE_EFFORT_LEVEL=max into it, and audit had nothing to say
        # because nothing owned the key. The declaration is the claim, and it
        # is exhaustive, so this pins the exact contents rather than a subset.
        # It was empty until 2026-07-30, when the compaction override moved in
        # from the live settings.json that every install was wiping
        # (d-ah-20260730-040), and SEATS_DEFAULT_RUNTIME joined it on
        # 2026-09-25 for the same reason, found as a drift row by audit.
        context = render_harness.machine_context("mac-main")
        settings = render_harness.render_settings(context)
        self.assertIn("env", settings)
        self.assertEqual(
            settings["env"],
            {
                "CLAUDE_AUTOCOMPACT_PCT_OVERRIDE": "30",
                "SEATS_DEFAULT_RUNTIME": "codex",
            },
        )

    def test_statusline_command_renders_in_home_form_under_machine_python(self):
        # The interpreter comes from the machine overlay, as hooks take it, so
        # a PC that spells Python differently renders its own. $HOME stays
        # unresolved: this is the value already live, and declaring a key must
        # not rewrite a working line into a drift the next install undoes.
        context = render_harness.machine_context("mac-main")
        settings = render_harness.render_settings(context)
        self.assertEqual(
            settings["statusLine"],
            {"type": "command", "command": 'python3 "$HOME/.claude/statusline.py"'},
        )

    def test_declaring_a_key_the_claude_ui_writes_is_rejected(self):
        # The UI rewrites permissions whenever the owner allows a tool, so a
        # declaration would fight it every install and lose the owner's list.
        with tempfile.TemporaryDirectory() as temporary:
            repo = Path(temporary)
            (repo / "harness" / "machines").mkdir(parents=True)
            (repo / "harness" / "machines" / "default.toml").write_text(
                'version = 1\ndevice = "test"\npython = "python3"\n', encoding="utf-8"
            )
            (repo / "harness" / "config").mkdir(parents=True)
            (repo / "harness" / "config" / "settings.toml").write_text(
                'version = 1\n[permissions]\nallow = ["Bash(*)"]\n', encoding="utf-8"
            )
            context = render_harness.machine_context("default", repo=repo, home=repo)
            with self.assertRaises(ValueError) as caught:
                render_harness.render_settings(context)
            self.assertIn("permissions", str(caught.exception))

    def test_declaring_a_scalar_settings_key_is_rejected(self):
        # An empty table declares that its key must be absent. A scalar has no
        # such spelling: `false` and `0` are empty to the merge, so declaring
        # one would delete the key it meant to set. Wanting one means designing
        # a way to say absent first, which is a decision, not a config edit.
        with tempfile.TemporaryDirectory() as temporary:
            repo = Path(temporary)
            (repo / "harness" / "machines").mkdir(parents=True)
            (repo / "harness" / "machines" / "default.toml").write_text(
                'version = 1\ndevice = "test"\npython = "python3"\n', encoding="utf-8"
            )
            (repo / "harness" / "config").mkdir(parents=True)
            (repo / "harness" / "config" / "settings.toml").write_text(
                "version = 1\nspinnerTipsEnabled = false\n", encoding="utf-8"
            )
            context = render_harness.machine_context("default", repo=repo, home=repo)
            with self.assertRaises(ValueError) as caught:
                render_harness.render_settings(context)
            self.assertIn("spinnerTipsEnabled", str(caught.exception))

    def test_declaring_hooks_is_rejected_because_hooks_toml_owns_the_key(self):
        # hooks is a table, so the scalar guard passes it, and it is not a key
        # the UI writes, so that guard passes it too. It still may not be
        # declared: install runs merge_settings on the output of merge_hooks
        # and takes a declared key whole, so a [hooks] line here would delete
        # the merged tree, foreign groups and the marker contract with it.
        with tempfile.TemporaryDirectory() as temporary:
            with self.assertRaises(ValueError) as caught:
                render_settings_declaring(Path(temporary), "version = 1\n[hooks]\n")
        self.assertIn("hooks", str(caught.exception))

    def test_declaring_the_plugin_toggle_the_claude_ui_writes_is_rejected(self):
        # enabledPlugins is the other live table that clears both guards. The
        # UI rewrites it whenever the owner enables a plugin, so declaring it
        # is the permissions tug-of-war under a different key.
        with tempfile.TemporaryDirectory() as temporary:
            with self.assertRaises(ValueError) as caught:
                render_settings_declaring(
                    Path(temporary), "version = 1\n[enabledPlugins]\ndemo = true\n"
                )
        self.assertIn("enabledPlugins", str(caught.exception))

    def test_truthy_scalar_setting_is_declarable(self):
        # disableSkillShellExecution is a boolean, not a table, and it has to be
        # declarable: `!`-lines in a SKILL.md execute at load time, before the
        # model reads the file and outside both the permission layer and the
        # PreToolUse guard, so the harness has to own the switch that closes it.
        with tempfile.TemporaryDirectory() as temporary:
            settings = render_settings_declaring(
                Path(temporary), "version = 1\ndisableSkillShellExecution = true\n"
            )
        self.assertIs(settings["disableSkillShellExecution"], True)

    def test_falsy_scalar_setting_is_rejected(self):
        # The collision lives in merge_settings, not in the syntax: it spells
        # "must be absent" as falsiness and pops the key, so `= false` would
        # delete the very key it meant to set. There is no spelling that tells
        # the two apart, so the declaration is refused rather than silently
        # meaning the opposite of what it reads as.
        for declaration in (
            "version = 1\ndisableSkillShellExecution = false\n",
            "version = 1\nsomeCount = 0\n",
        ):
            with tempfile.TemporaryDirectory() as temporary:
                with self.assertRaises(ValueError) as caught:
                    render_settings_declaring(Path(temporary), declaration)
            self.assertIn("falsy scalar", str(caught.exception))

    def test_secret_scanner_rejects_known_token_shapes(self):
        token_fixture = "sk-FAKE"  # leak-ok: synthetic detector fixture
        self.assertTrue(render_harness.contains_secret(token_fixture))
        self.assertTrue(render_harness.contains_secret({"api_key": "plain-value"}))
        self.assertFalse(render_harness.contains_secret("{env:OPENAI_API_KEY}"))
        self.assertFalse(
            render_harness.contains_secret({"api_key": "{env:OPENAI_API_KEY}"})
        )

    def test_mcp_secret_env_requires_well_formed_reference(self):
        with tempfile.TemporaryDirectory() as temporary:
            repo = Path(temporary)
            config = repo / "harness" / "config" / "mcp.toml"
            config.parent.mkdir(parents=True)
            config.write_text(
                """version = 1
[[servers]]
name = "demo"
command = "demo"
[servers.env]
API_KEY = "literal-secret" # leak-ok: synthetic rejected secret fixture
""",
                encoding="utf-8",
            )
            with self.assertRaises(ValueError):
                render_harness.render_mcp(repo)
            config.write_text(
                """version = 1
[[servers]]
name = "demo"
command = "demo"
[servers.env]
API_KEY = "{env:DEMO_API_KEY}" # leak-ok: synthetic accepted env-reference fixture
""",
                encoding="utf-8",
            )
            claude, codex, _ = render_harness.render_mcp(repo)
        self.assertEqual(
            claude["mcpServers"]["demo"]["env"]["API_KEY"], "{env:DEMO_API_KEY}"
        )
        self.assertIn("{env:DEMO_API_KEY}", codex)


if __name__ == "__main__":
    unittest.main()
