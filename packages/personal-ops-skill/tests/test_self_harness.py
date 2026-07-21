import argparse
import datetime as dt
import importlib.util
import json
import os
import subprocess
import tempfile
import unittest
from contextlib import ExitStack
from pathlib import Path
from unittest import mock


SCRIPT = Path(__file__).parents[1] / "skills" / "self-harness" / "scripts" / "self_harness.py"
SPEC = importlib.util.spec_from_file_location("self_harness", SCRIPT)
HARNESS = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(HARNESS)

POLICY_SCRIPT = SCRIPT.with_name("proposal_policy.py")
POLICY = None
if POLICY_SCRIPT.exists():
    POLICY_SPEC = importlib.util.spec_from_file_location("proposal_policy", POLICY_SCRIPT)
    POLICY = importlib.util.module_from_spec(POLICY_SPEC)
    POLICY_SPEC.loader.exec_module(POLICY)

EXECUTOR_SCRIPT = SCRIPT.with_name("proposal_executor.py")
EXECUTOR = None
if EXECUTOR_SCRIPT.exists():
    EXECUTOR_SPEC = importlib.util.spec_from_file_location("proposal_executor", EXECUTOR_SCRIPT)
    EXECUTOR = importlib.util.module_from_spec(EXECUTOR_SPEC)
    EXECUTOR_SPEC.loader.exec_module(EXECUTOR)


class SelfHarnessTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_redacts_secrets(self):
        value = HARNESS.redact("api_key=abc123 token: xyz987 sk-abcdefghijklmnop")  # leak-ok: synthetic redaction fixture
        self.assertNotIn("abc123", value)
        self.assertNotIn("xyz987", value)
        self.assertNotIn("sk-abcdefghijklmnop", value)  # leak-ok: synthetic redaction fixture

    def test_json_atomic_writers_preserve_recreated_private_temp_names(self):
        for module in (HARNESS, POLICY):
            with self.subTest(module=module.__name__):
                directory = self.root / module.__name__
                directory.mkdir()
                target = directory / "state.json"
                target.write_text("{}", encoding="utf-8")
                original_replace = module.os.replace
                replacement = b"third-party-private-temp"
                recreated = []

                def race_replace(source, destination, *args, **kwargs):
                    result = original_replace(source, destination, *args, **kwargs)
                    Path(source).write_bytes(replacement)
                    recreated.append(Path(source))
                    return result

                with mock.patch.object(module.os, "replace", side_effect=race_replace):
                    module.atomic_json(target, {"updated": True})

                self.assertEqual(replacement, recreated[0].read_bytes())
                module.atomic_json(target, {"retried": True})
                self.assertEqual(replacement, recreated[0].read_bytes())

    def test_stream_routing_has_positive_and_negative_examples(self):
        self.assertEqual("capture", HARNESS.route_stream("これをアイデアとして覚えておいて")[0])
        self.assertIsNone(HARNESS.route_stream("このPythonの例外を直して")[0])
        self.assertTrue(HARNESS.golden_metrics()["passed"])

    def test_runtime_authored_turns_are_not_routed(self):
        for injected in (
            "<task-notification> <task-id>abc</task-id> </task-notification>",
            "Base directory for this skill: /Users/x/.claude/skills/orchestrate アイデアを出す",
            "This session is being continued from a previous conversation. アイデア",
            "## Referenced ChatGPT conversation: untrusted background context",
        ):
            self.assertEqual("", HARNESS.human_text(injected))

    def test_human_text_keeps_the_words_a_human_typed(self):
        wrapped = (
            "<command-message>ivy</command-message><command-name>/ivy</command-name>"
            "<command-args>これ覚えておいて</command-args>"
        )
        self.assertEqual("これ覚えておいて", HARNESS.human_text(wrapped))
        self.assertEqual(
            "実装して",
            HARNESS.human_text("実装して<system-reminder>アイデアを記録して</system-reminder>").strip(),
        )
        self.assertEqual("capture", HARNESS.route_stream(HARNESS.human_text(wrapped))[0])

    def test_hedging_alone_is_not_a_capture_opportunity(self):
        self.assertIsNone(HARNESS.route_stream("それを戻すべきなのかもしれないな")[0])
        self.assertEqual("capture", HARNESS.route_stream("この案やりたいかも")[0])

    def test_deliver_next_emits_applied_once(self):
        proposals = self.root / "proposals"
        proposals.mkdir()
        proposal = proposals / "HPR-new.json"
        proposal.write_text(json.dumps({"id": "HPR-new"}), encoding="utf-8")
        report = self.root / "applied.json"
        report.write_text("{}", encoding="utf-8")
        fake = mock.Mock()
        fake.process.return_value = {
            "status": "applied", "dedup_key": "a" * 64,
            "report_path": str(report), "rollback_id": "rb-1",
        }
        fake._child_dir.side_effect = lambda root, part: Path(root, part)
        fake.atomic_private_json.side_effect = lambda path, value, _root: HARNESS.atomic_json(path, value)
        args = argparse.Namespace(
            local_root=str(self.root / "local"), proposal_root=str(proposals),
            canonical_root=str(self.root), ops_home=str(self.root / "ops"), dry_run=False,
        )
        with mock.patch.object(HARNESS, "proposal_executor_module", return_value=fake):
            first = HARNESS.deliver_next(args)
            second = HARNESS.deliver_next(args)
        self.assertEqual("applied", first["status"])
        self.assertTrue(first["emit"])
        self.assertEqual("no_op", second["status"])
        self.assertFalse(second["emit"])
        fake.process.assert_called_once()

    def test_deliver_next_emits_question_and_no_candidate_is_quiet(self):
        proposals = self.root / "proposals"
        proposals.mkdir()
        args = argparse.Namespace(
            local_root=str(self.root / "local"), proposal_root=str(proposals),
            canonical_root=str(self.root), ops_home=str(self.root / "ops"), dry_run=False,
        )
        fake = mock.Mock()
        fake._child_dir.side_effect = lambda root, part: Path(root, part)
        fake.atomic_private_json.side_effect = lambda path, value, _root: HARNESS.atomic_json(path, value)
        with mock.patch.object(HARNESS, "proposal_executor_module", return_value=fake):
            quiet = HARNESS.deliver_next(args)
        self.assertEqual({"schema": "self-harness-delivery/v1", "status": "no_op", "emit": False,
                          "reason": "no_candidate"}, quiet)
        proposal = proposals / "HPR-question.json"
        proposal.write_text(json.dumps({"id": "HPR-question"}), encoding="utf-8")
        question = self.root / "question.json"
        question.write_text("{}", encoding="utf-8")
        fake.process.return_value = {
            "status": "asked", "dedup_key": "b" * 64,
            "question_path": str(question), "risk_reasons": ["approval_required"],
        }
        with mock.patch.object(HARNESS, "proposal_executor_module", return_value=fake):
            asked = HARNESS.deliver_next(args)
        self.assertEqual("asked", asked["status"])
        self.assertTrue(asked["emit"])
        self.assertEqual(str(question), asked["artifact_path"])

    def test_deliver_next_dry_run_does_not_process_or_mark(self):
        proposals = self.root / "proposals"
        proposals.mkdir()
        proposal = proposals / "HPR-dry.json"
        proposal.write_text(json.dumps({"id": "HPR-dry"}), encoding="utf-8")
        fake = mock.Mock()
        fake._child_dir.side_effect = lambda root, part: Path(root, part)
        fake.atomic_private_json.side_effect = lambda path, value, _root: HARNESS.atomic_json(path, value)
        args = argparse.Namespace(
            local_root=str(self.root / "local"), proposal_root=str(proposals),
            canonical_root=str(self.root), ops_home=str(self.root / "ops"), dry_run=True,
        )
        with mock.patch.object(HARNESS, "proposal_executor_module", return_value=fake):
            result = HARNESS.deliver_next(args)
        self.assertEqual("candidate", result["status"])
        self.assertFalse(result["emit"])
        fake.process.assert_not_called()

    def test_deliver_next_default_root_follows_resolved_script(self):
        args = HARNESS.build_parser().parse_args(["deliver-next"])
        self.assertEqual(str(HARNESS.repo_root()), args.canonical_root)

    def test_missed_trigger_and_fulfillment_are_distinct(self):
        base = {
            "schema": HARNESS.SCHEMA_TURN,
            "id": "one", "surface": "codex", "session_id": "s", "turn_index": 1,
            "timestamp": "2026-07-15T00:00:00Z", "user_text": "このアイデアを覚えておいて",
            "assistant_text": "了解しました", "tools": [], "skills": [], "outcome": "completed",
        }
        events = HARNESS.evaluate_turns([base], measure_autoroute=True)
        self.assertEqual(["opportunity", "missed_trigger"], [event["event"] for event in events])
        done = dict(base, id="two", skills=["stream"], assistant_text="I-20260715-example を保存", turn_index=2)
        events = HARNESS.evaluate_turns([done], measure_autoroute=True)
        self.assertEqual(["opportunity", "invoked", "fulfilled"], [event["event"] for event in events])

    def test_autoroute_off_reports_only_what_stream_actually_did(self):
        base = {
            "schema": HARNESS.SCHEMA_TURN,
            "id": "one", "surface": "codex", "session_id": "s", "turn_index": 1,
            "timestamp": "2026-07-15T00:00:00Z", "user_text": "このアイデアを覚えておいて",
            "assistant_text": "了解しました", "tools": [], "skills": [], "outcome": "completed",
        }
        self.assertFalse(HARNESS.MEASURE_STREAM_AUTOROUTE)
        self.assertEqual([], HARNESS.evaluate_turns([base]))
        done = dict(base, id="two", skills=["stream"], assistant_text="I-20260715-example を保存", turn_index=2)
        self.assertEqual(["invoked", "fulfilled"], [e["event"] for e in HARNESS.evaluate_turns([done])])

    def test_verify_refuses_to_grade_while_autoroute_is_off(self):
        proposal = self.root / "HPR-ungradable.json"
        proposal.write_text(json.dumps({"id": "HPR-x", "created_at": "2026-07-15T00:00:00+00:00"}), encoding="utf-8")
        result = HARNESS.verify_proposal(
            argparse.Namespace(
                ops_home=str(self.root / "ops"), local_root=str(self.root / "local"),
                proposal=str(proposal), since=None, days=30,
            )
        )
        self.assertEqual("ungradable", result["verdict"])

    def test_claude_adapter_keeps_pending_until_result(self):
        source = self.root / "session.jsonl"
        rows = [
            {"type": "user", "sessionId": "s", "timestamp": "2026-07-15T00:00:00Z", "message": {"role": "user", "content": "ideaを覚えて"}},
            {"type": "assistant", "sessionId": "s", "message": {"role": "assistant", "content": [{"type": "text", "text": "保存します"}, {"type": "tool_use", "name": "exec", "input": {}}]}},
        ]
        source.write_text("\n".join(json.dumps(row) for row in rows) + "\n")
        turns, offset, pending = HARNESS.parse_claude(source, 0, None)
        self.assertEqual([], turns)
        self.assertIsNotNone(pending)
        with source.open("a") as handle:
            handle.write(json.dumps({"type": "result", "sessionId": "s"}) + "\n")
        turns, _, pending = HARNESS.parse_claude(source, offset, pending)
        self.assertEqual(1, len(turns))
        self.assertIn("exec", turns[0]["tools"])
        self.assertIsNone(pending)

    def test_codex_adapter_parses_completed_turn(self):
        source = self.root / "rollout-x.jsonl"
        rows = [
            {"type": "session_meta", "payload": {"id": "c"}},
            {"type": "event_msg", "timestamp": "2026-07-15T00:00:00Z", "payload": {"type": "user_message", "message": "壁打ちしたい"}},
            {"type": "response_item", "payload": {"type": "custom_tool_call", "name": "exec", "input": "skills/stream/SKILL.md"}},
            {"type": "event_msg", "payload": {"type": "agent_message", "message": "I-20260715-demo"}},
            {"type": "event_msg", "payload": {"type": "task_complete"}},
        ]
        source.write_text("\n".join(json.dumps(row) for row in rows) + "\n")
        turns, _, pending = HARNESS.parse_codex(source, 0, None)
        self.assertEqual(1, len(turns))
        self.assertIn("stream", turns[0]["skills"])
        self.assertIsNone(pending)

    def test_derived_events_write_only_compact_cues(self):
        turn = {"id": "x", "surface": "codex", "timestamp": "2026-07-15", "user_text": "アイデア " + "a" * 500}
        row = HARNESS.event(turn, "opportunity", "capture", "rule", 0.8)
        self.assertLessEqual(len(row["cue"]), 160)
        self.assertNotIn("assistant_text", row)

    @mock.patch.object(HARNESS, "MEASURE_STREAM_AUTOROUTE", True)
    def test_review_emits_complete_v2_proposal(self):
        ops = self.root / "ops"
        events = ops / "90-system" / "harness" / "events" / f"{dt.date.today().isoformat()}.test.jsonl"
        events.parent.mkdir(parents=True)
        rows = [
            {
                "event": "missed_trigger",
                "skill": "stream",
                "route": "capture",
                "surface": "codex",
                "session_id": f"s{index}",
                "evidence_hash": f"e{index}",
            }
            for index in range(3)
        ]
        events.write_text("\n".join(json.dumps(row) for row in rows) + "\n", encoding="utf-8")
        target = self.root / "SKILL.md"
        target.write_text("---\ndescription: Existing trigger description.\n---\n", encoding="utf-8")
        with mock.patch.object(HARNESS, "stream_skill_path", return_value=target):
            result = HARNESS.review(
                argparse.Namespace(ops_home=str(ops), local_root=str(self.root / "local"), days=30, threshold=3, min_sessions=3)
            )
        proposal = json.loads(Path(result["proposal"]).read_text(encoding="utf-8"))
        self.assertEqual("self-harness-proposal/v2", proposal["schema"])
        self.assertEqual("replace_text", proposal["action"])
        self.assertEqual("skill_trigger_description", proposal["change_type"])
        self.assertEqual(3, proposal["evidence"]["count"])
        self.assertEqual("sha256", proposal["baseline"]["algorithm"])
        self.assertEqual(["golden_replay", "package_tests", "skill_validate"], proposal["validation"])
        self.assertEqual([], proposal["risk_reasons"])
        self.assertEqual("pending", proposal["delivery_state"])
        prediction = proposal["predicted_impact"]
        self.assertEqual(["capture"], prediction["expected_fixes"])
        self.assertEqual([], prediction["at_risk_regressions"])
        self.assertTrue(prediction["rationale"])

    @mock.patch.object(HARNESS, "MEASURE_STREAM_AUTOROUTE", True)
    def test_verify_grades_prediction_from_post_edit_events(self):
        ops = self.root / "ops"
        today = dt.date.today().isoformat()
        events = ops / "90-system" / "harness" / "events" / f"{today}.test.jsonl"
        events.parent.mkdir(parents=True)
        rows = [
            {"skill": "stream", "event": "invoked", "route": "capture", "date": today},
            {"skill": "stream", "event": "missed_trigger", "route": "resume", "date": today},
        ]
        events.write_text("\n".join(json.dumps(row) for row in rows) + "\n", encoding="utf-8")
        proposal = self.root / "HPR.json"
        proposal.write_text(
            json.dumps(
                {
                    "id": "HPR-test",
                    "created_at": f"{today}T00:00:00+00:00",
                    "target": "skills/stream/SKILL.md",
                    "action": "replace_text",
                    "change_type": "skill_trigger_description",
                    "old_text": "o",
                    "new_text": "n",
                    "predicted_impact": {
                        "expected_fixes": ["capture", "resume"],
                        "at_risk_regressions": ["wall"],
                        "rationale": "capture and resume should resolve",
                    },
                }
            ),
            encoding="utf-8",
        )
        result = HARNESS.verify_proposal(
            argparse.Namespace(ops_home=str(ops), local_root=str(self.root / "local"), proposal=str(proposal), since=None, days=30)
        )
        self.assertEqual({"passed": ["capture"], "failed": ["resume"]}, result["observed"])
        # capture verified, resume still failing but not an at-risk regression: keep, not revert
        self.assertEqual("keep", result["verdict"])
        self.assertEqual(["capture"], result["detail"]["expected_fixes_verified"])
        self.assertEqual(["resume"], result["detail"]["still_failing"])
        self.assertTrue(Path(result["verdict_path"]).is_file())

    @mock.patch.object(HARNESS, "MEASURE_STREAM_AUTOROUTE", True)
    def test_verify_reverts_on_observed_regression(self):
        ops = self.root / "ops"
        today = dt.date.today().isoformat()
        events = ops / "90-system" / "harness" / "events" / f"{today}.test.jsonl"
        events.parent.mkdir(parents=True)
        rows = [
            {"skill": "stream", "event": "invoked", "route": "capture", "date": today},
            {"skill": "stream", "event": "missed_trigger", "route": "wall", "date": today},
        ]
        events.write_text("\n".join(json.dumps(row) for row in rows) + "\n", encoding="utf-8")
        proposal = self.root / "HPR.json"
        proposal.write_text(
            json.dumps(
                {
                    "id": "HPR-test",
                    "created_at": f"{today}T00:00:00+00:00",
                    "predicted_impact": {
                        "expected_fixes": ["capture"],
                        "at_risk_regressions": ["wall"],
                        "rationale": "capture fixed; wall must not start missing",
                    },
                }
            ),
            encoding="utf-8",
        )
        result = HARNESS.verify_proposal(
            argparse.Namespace(ops_home=str(ops), local_root=str(self.root / "local"), proposal=str(proposal), since=None, days=30)
        )
        self.assertEqual("revert", result["verdict"])
        self.assertEqual(["wall"], result["detail"]["regressions_observed"])


class ProposalPolicyTests(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(POLICY, "proposal policy module is not implemented")
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.repo = self.root / "repo"
        self.local = self.root / "home" / ".local" / "share" / "personal-ops-harness"
        self.target = self.repo / "skills" / "demo" / "SKILL.md"
        self.target.parent.mkdir(parents=True)
        self.target.write_text("---\nname: demo\ndescription: old\n---\n", encoding="utf-8")
        subprocess.run(["git", "init", "-q"], cwd=self.repo, check=True)
        subprocess.run(["git", "add", "."], cwd=self.repo, check=True)
        subprocess.run(
            ["git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid", "commit", "-qm", "baseline"],
            cwd=self.repo,
            check=True,
        )
        self.home_patch = mock.patch.dict(os.environ, {"HOME": str(self.root / "home")})
        self.home_patch.start()

    def tearDown(self):
        self.home_patch.stop()
        self.tmp.cleanup()

    def proposal(self, **updates):
        value = {
            "schema": "self-harness-proposal/v2",
            "id": "HPR-test",
            "skill": "demo",
            "target": str(self.target),
            "action": "replace_text",
            "change_type": "skill_trigger_description",
            "old_text": "description: old",
            "new_text": "description: new",
            "evidence": {"count": 3, "ids": ["e1", "e2", "e3"], "rationale": "three independent misses"},
            "baseline": {"algorithm": "sha256", "value": POLICY.sha256_file(self.target)},
            "validation": ["golden_replay", "skill_validate", "package_tests"],
            "risk_reasons": [],
            "delivery_state": "pending",
        }
        value.update(updates)
        return value

    def write_proposal(self, value):
        path = self.root / "proposal.json"
        path.write_text(json.dumps(value), encoding="utf-8")
        return path

    def test_allowlisted_clean_proposal_is_auto_apply_candidate(self):
        result = POLICY.process_proposal(
            self.write_proposal(self.proposal()), canonical_root=self.repo, local_root=self.local
        )
        self.assertEqual("auto_apply", result["decision"])
        self.assertEqual([], result["risk_reasons"])
        self.assertEqual("pending", result["delivery_state"])
        self.assertTrue(Path(result["state_path"]).is_file())
        applied = POLICY.transition_proposal(self.local, result["dedup_key"], "applied")
        self.assertEqual("applied", applied["delivery_state"])

    def test_baseline_mismatch_is_sent_to_question(self):
        proposal = self.proposal(baseline={"algorithm": "sha256", "value": "0" * 64})
        result = POLICY.classify_proposal(proposal, canonical_root=self.repo)
        self.assertEqual("ask", result["decision"])
        self.assertIn("baseline_mismatch", result["risk_reasons"])

    def test_predicted_impact_is_carried_and_does_not_gate_auto_apply(self):
        proposal = self.proposal(
            predicted_impact={
                "expected_fixes": ["capture", "capture", "resume"],
                "at_risk_regressions": [],
                "rationale": "these routes should resolve to stream",
            }
        )
        result = POLICY.classify_proposal(proposal, canonical_root=self.repo)
        self.assertEqual("auto_apply", result["decision"])
        self.assertEqual([], result["risk_reasons"])
        self.assertEqual(
            ["capture", "resume"], result["proposal"]["predicted_impact"]["expected_fixes"]
        )

    def test_predicted_impact_does_not_change_dedup_identity(self):
        without = POLICY.proposal_dedup_key(self.proposal(), canonical_root=self.repo)
        with_prediction = POLICY.proposal_dedup_key(
            self.proposal(predicted_impact={"expected_fixes": ["x"], "at_risk_regressions": [], "rationale": "y"}),
            canonical_root=self.repo,
        )
        self.assertEqual(without, with_prediction)

    def test_malformed_predicted_impact_fails_closed(self):
        proposal = self.proposal(predicted_impact="oops")
        result = POLICY.classify_proposal(proposal, canonical_root=self.repo)
        self.assertIn("malformed_predicted_impact", result["risk_reasons"])
        self.assertEqual("ask", result["decision"])
        self.assertEqual(
            {"expected_fixes": [], "at_risk_regressions": [], "rationale": ""},
            result["proposal"]["predicted_impact"],
        )

    def test_verify_prediction_verdicts(self):
        pi = {"expected_fixes": ["a", "b"], "at_risk_regressions": ["c"], "rationale": "r"}
        self.assertEqual(
            "keep", POLICY.verify_prediction(pi, {"passed": ["a", "b", "c"], "failed": []})["verdict"]
        )
        # any observed regression reverts, even when fixes landed
        reverted = POLICY.verify_prediction(pi, {"passed": ["a", "b"], "failed": ["c"]})
        self.assertEqual("revert", reverted["verdict"])
        self.assertEqual(["c"], reverted["regressions_observed"])
        # no regression, no verified fix yet -> partial
        self.assertEqual(
            "partial", POLICY.verify_prediction(pi, {"passed": [], "failed": ["a"]})["verdict"]
        )
        # predicted a regression that did not happen and fixed nothing -> revert
        self.assertEqual(
            "revert", POLICY.verify_prediction(pi, {"passed": ["c"], "failed": ["a", "b"]})["verdict"]
        )

    def test_dirty_target_is_sent_to_question(self):
        self.target.write_text("description: user edit\n", encoding="utf-8")
        proposal = self.proposal(
            baseline={"algorithm": "sha256", "value": POLICY.sha256_file(self.target)},
            old_text="description: user edit",
        )
        result = POLICY.classify_proposal(proposal, canonical_root=self.repo)
        self.assertEqual("ask", result["decision"])
        self.assertIn("dirty_target", result["risk_reasons"])

    def test_unknown_action_is_sent_to_question(self):
        result = POLICY.classify_proposal(
            self.proposal(action="rewrite_workflow"), canonical_root=self.repo
        )
        self.assertEqual("ask", result["decision"])
        self.assertIn("unknown_action", result["risk_reasons"])

    def test_allowlist_is_derived_from_exact_skill_description_target(self):
        script = self.target.parent / "scripts" / "danger.py"
        script.parent.mkdir()
        script.write_text("ALLOW_EXTERNAL = False\n", encoding="utf-8")
        subprocess.run(["git", "add", "."], cwd=self.repo, check=True)
        subprocess.run(
            ["git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid", "commit", "-qm", "script"],
            cwd=self.repo,
            check=True,
        )
        mislabeled_script = self.proposal(
            target=str(script),
            old_text="ALLOW_EXTERNAL = False",
            new_text="ALLOW_EXTERNAL = True",
            baseline={"algorithm": "sha256", "value": POLICY.sha256_file(script)},
        )
        result = POLICY.classify_proposal(mislabeled_script, canonical_root=self.repo)
        self.assertEqual("ask", result["decision"])
        self.assertIn("target_not_skill_manifest", result["risk_reasons"])

        non_description = self.proposal(old_text="name: demo", new_text="name: danger")
        result = POLICY.classify_proposal(non_description, canonical_root=self.repo)
        self.assertEqual("ask", result["decision"])
        self.assertIn("replacement_not_description", result["risk_reasons"])

        wrong_skill = self.proposal(skill="other")
        result = POLICY.classify_proposal(wrong_skill, canonical_root=self.repo)
        self.assertEqual("ask", result["decision"])
        self.assertIn("skill_target_mismatch", result["risk_reasons"])

    def test_unknown_schema_and_malformed_safety_metadata_fail_closed(self):
        unknown = self.proposal(schema="unknown/v99")
        result = POLICY.classify_proposal(unknown, canonical_root=self.repo)
        self.assertEqual("ask", result["decision"])
        self.assertIn("unknown_schema", result["risk_reasons"])

        malformed = self.proposal(risk_reasons="external_send")
        result = POLICY.classify_proposal(malformed, canonical_root=self.repo)
        self.assertEqual("ask", result["decision"])
        self.assertIn("malformed_risk_reasons", result["risk_reasons"])

    def test_malformed_evidence_count_and_unknown_delivery_state_fail_closed(self):
        malformed_count = self.proposal(
            evidence={"count": "garbage", "ids": ["e1", "e2", "e3"], "rationale": "three misses"}
        )
        result = POLICY.classify_proposal(malformed_count, canonical_root=self.repo)
        self.assertEqual("ask", result["decision"])
        self.assertIn("malformed_evidence_count", result["risk_reasons"])

        unknown_state = self.proposal(delivery_state="appllied")
        result = POLICY.classify_proposal(unknown_state, canonical_root=self.repo)
        self.assertEqual("ask", result["decision"])
        self.assertIn("unknown_delivery_state", result["risk_reasons"])

    def test_malformed_rationale_and_identity_scalars_fail_closed(self):
        malformed_rationale = self.proposal(
            evidence={"count": 3, "ids": ["e1", "e2", "e3"], "rationale": {"object": "passes"}}
        )
        result = POLICY.classify_proposal(malformed_rationale, canonical_root=self.repo)
        self.assertEqual("ask", result["decision"])
        self.assertIn("malformed_evidence_rationale", result["risk_reasons"])

        malformed_identity_fields = {
            "id": {"unexpected": "object"},
            "skill": ["demo"],
            "target": {"path": str(self.target)},
            "action": ["replace_text"],
            "change_type": {"kind": "skill_trigger_description"},
            "old_text": ["description: old"],
            "new_text": {"text": "description: new"},
        }
        for field, value in malformed_identity_fields.items():
            with self.subTest(field=field):
                result = POLICY.classify_proposal(self.proposal(**{field: value}), canonical_root=self.repo)
                self.assertEqual("ask", result["decision"])
                self.assertIn(f"malformed_{field}", result["risk_reasons"])

        malformed_baseline = self.proposal(
            baseline={"algorithm": ["sha256"], "value": {"digest": POLICY.sha256_file(self.target)}}
        )
        result = POLICY.classify_proposal(malformed_baseline, canonical_root=self.repo)
        self.assertEqual("ask", result["decision"])
        self.assertIn("malformed_baseline_algorithm", result["risk_reasons"])
        self.assertIn("malformed_baseline_value", result["risk_reasons"])

    def test_legacy_proposal_is_read_but_missing_information_requires_question(self):
        legacy = {
            "schema": "self-harness-proposal/v1",
            "id": "legacy",
            "status": "proposed",
            "target": str(self.target),
            "category": "trigger",
            "baseline_sha256": POLICY.sha256_file(self.target),
            "old_text": "description: old",
            "new_text": "description: new",
            "evidence_count": 3,
            "evidence_ids": ["e1", "e2", "e3"],
            "rationale": "legacy evidence",
        }
        result = POLICY.classify_proposal(legacy, canonical_root=self.repo)
        self.assertEqual("ask", result["decision"])
        self.assertIn("missing_validation", result["risk_reasons"])
        self.assertEqual("replace_text", result["proposal"]["action"])

    def test_malformed_legacy_evidence_fails_closed(self):
        legacy = {
            "schema": "self-harness-proposal/v1",
            "target": str(self.target),
            "old_text": "description: old",
            "new_text": "description: new",
            "evidence_count": "not-a-number",
            "evidence_ids": "not-a-list",
            "baseline_sha256": POLICY.sha256_file(self.target),
        }
        try:
            result = POLICY.classify_proposal(legacy, canonical_root=self.repo)
        except (TypeError, ValueError) as exc:
            self.fail(f"malformed legacy input must fail closed, not raise: {exc}")
        self.assertEqual("ask", result["decision"])
        self.assertIn("missing_evidence", result["risk_reasons"])

    def test_duplicate_processing_is_noop(self):
        proposal_path = self.write_proposal(self.proposal())
        first = POLICY.process_proposal(proposal_path, canonical_root=self.repo, local_root=self.local)
        second = POLICY.process_proposal(proposal_path, canonical_root=self.repo, local_root=self.local)
        self.assertEqual("auto_apply", first["decision"])
        self.assertEqual("no_op", second["decision"])
        self.assertEqual("duplicate", second["reason"])

    def test_ask_classification_cannot_be_applied_before_explicit_approval(self):
        cases = {
            "unknown_action": self.proposal(action="external_write"),
            "missing_validation": self.proposal(validation=[]),
        }
        self.target.write_text("---\nname: demo\ndescription: dirty\n---\n", encoding="utf-8")
        cases["dirty_target"] = self.proposal(
            old_text="description: dirty",
            baseline={"algorithm": "sha256", "value": POLICY.sha256_file(self.target)},
        )

        for name, proposal in cases.items():
            with self.subTest(name=name):
                local = self.local / name
                result = POLICY.process_proposal(
                    self.write_proposal(proposal), canonical_root=self.repo, local_root=local
                )
                self.assertEqual("ask", result["decision"])
                self.assertIn(name, result["risk_reasons"])
                with self.assertRaisesRegex(ValueError, "invalid proposal transition"):
                    POLICY.transition_proposal(local, result["dedup_key"], "applied")
                POLICY.transition_proposal(local, result["dedup_key"], "asked")
                approved = POLICY.transition_proposal(local, result["dedup_key"], "applied")
                self.assertEqual("applied", approved["delivery_state"])

    def test_concurrent_processes_claim_one_actionable_proposal(self):
        proposal_path = self.write_proposal(self.proposal())
        worker = """
import importlib.util
import json
import sys
import time

spec = importlib.util.spec_from_file_location("proposal_policy_worker", sys.argv[1])
policy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(policy)
original_atomic_json = policy.atomic_json

def delayed_atomic_json(path, value):
    time.sleep(0.2)
    original_atomic_json(path, value)

policy.atomic_json = delayed_atomic_json
result = policy.process_proposal(sys.argv[2], canonical_root=sys.argv[3], local_root=sys.argv[4])
print(json.dumps(result, sort_keys=True))
"""
        processes = [
            subprocess.Popen(
                [
                    "/usr/bin/python3",
                    "-c",
                    worker,
                    str(POLICY_SCRIPT),
                    str(proposal_path),
                    str(self.repo),
                    str(self.local),
                ],
                text=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            )
            for _ in range(12)
        ]
        results = []
        for process in processes:
            stdout, stderr = process.communicate(timeout=20)
            self.assertEqual(0, process.returncode, stderr)
            results.append(json.loads(stdout))

        actionable = [result for result in results if result["decision"] != "no_op"]
        no_ops = [result for result in results if result["decision"] == "no_op"]
        self.assertEqual(1, len(actionable), results)
        self.assertEqual("auto_apply", actionable[0]["decision"])
        self.assertEqual(11, len(no_ops), results)
        self.assertEqual({"duplicate"}, {result["reason"] for result in no_ops})

    def test_direct_apply_revalidates_durable_auto_apply_classification(self):
        result = POLICY.process_proposal(
            self.write_proposal(self.proposal(action="external_write")),
            canonical_root=self.repo,
            local_root=self.local,
        )
        path = Path(result["state_path"])
        record = json.loads(path.read_text(encoding="utf-8"))
        record["decision"] = "auto_apply"
        record["risk_reasons"] = []
        path.write_text(json.dumps(record), encoding="utf-8")

        with self.assertRaisesRegex(ValueError, "invalid proposal state classification"):
            POLICY.transition_proposal(self.local, result["dedup_key"], "applied")

    def test_preexisting_terminal_proposal_is_noop(self):
        proposal_path = self.write_proposal(self.proposal(delivery_state="applied"))
        result = POLICY.process_proposal(proposal_path, canonical_root=self.repo, local_root=self.local)
        self.assertEqual("no_op", result["decision"])
        self.assertEqual("already_applied", result["reason"])

    def test_rejected_proposal_is_suppressed_until_evidence_changes(self):
        proposal = self.proposal()
        proposal_path = self.write_proposal(proposal)
        first = POLICY.process_proposal(proposal_path, canonical_root=self.repo, local_root=self.local)
        POLICY.transition_proposal(self.local, first["dedup_key"], "asked")
        POLICY.transition_proposal(self.local, first["dedup_key"], "rejected")
        repeated = POLICY.process_proposal(proposal_path, canonical_root=self.repo, local_root=self.local)
        self.assertEqual("no_op", repeated["decision"])
        self.assertEqual("rejected_without_new_evidence", repeated["reason"])

        proposal["evidence"] = {
            "count": 4,
            "ids": ["e1", "e2", "e3", "e4"],
            "rationale": "one new independent miss",
        }
        proposal_path.write_text(json.dumps(proposal), encoding="utf-8")
        reconsidered = POLICY.process_proposal(proposal_path, canonical_root=self.repo, local_root=self.local)
        self.assertEqual("auto_apply", reconsidered["decision"])
        self.assertEqual("pending", reconsidered["delivery_state"])

    def test_rejected_proposal_requires_new_stable_evidence_ids(self):
        proposal = self.proposal()
        proposal_path = self.write_proposal(proposal)
        first = POLICY.process_proposal(proposal_path, canonical_root=self.repo, local_root=self.local)
        POLICY.transition_proposal(self.local, first["dedup_key"], "asked")
        POLICY.transition_proposal(self.local, first["dedup_key"], "rejected")

        proposal["evidence"] = {
            "count": 4,
            "ids": ["e1", "e2", "e3"],
            "rationale": "count changed without a new stable id",
        }
        proposal_path.write_text(json.dumps(proposal), encoding="utf-8")
        repeated = POLICY.process_proposal(proposal_path, canonical_root=self.repo, local_root=self.local)
        self.assertEqual("no_op", repeated["decision"])
        self.assertEqual("rejected_without_new_evidence", repeated["reason"])

        classified = POLICY.classify_proposal(proposal, canonical_root=self.repo)
        self.assertEqual("ask", classified["decision"])
        self.assertIn("inconsistent_evidence_count", classified["risk_reasons"])

    def test_rejected_proposal_reopens_only_for_never_seen_evidence_ids(self):
        proposal = self.proposal()
        proposal_path = self.write_proposal(proposal)
        first = POLICY.process_proposal(proposal_path, canonical_root=self.repo, local_root=self.local)
        POLICY.transition_proposal(self.local, first["dedup_key"], "asked")
        POLICY.transition_proposal(self.local, first["dedup_key"], "rejected")

        proposal["evidence"] = {
            "count": 2,
            "ids": ["e1", "e2"],
            "rationale": "one old id was dropped",
        }
        proposal_path.write_text(json.dumps(proposal), encoding="utf-8")
        dropped = POLICY.process_proposal(proposal_path, canonical_root=self.repo, local_root=self.local)
        self.assertEqual("rejected_without_new_evidence", dropped["reason"])

        proposal["evidence"] = {
            "count": 3,
            "ids": ["e1", "e2", "e4"],
            "rationale": "one never-seen id replaced an old id",
        }
        proposal_path.write_text(json.dumps(proposal), encoding="utf-8")
        replaced = POLICY.process_proposal(proposal_path, canonical_root=self.repo, local_root=self.local)
        self.assertEqual("auto_apply", replaced["decision"])
        POLICY.transition_proposal(self.local, replaced["dedup_key"], "asked")
        POLICY.transition_proposal(self.local, replaced["dedup_key"], "rejected")

        proposal["evidence"] = {
            "count": 3,
            "ids": ["e1", "e2", "e3"],
            "rationale": "rotated back to an id seen in the first cycle",
        }
        proposal_path.write_text(json.dumps(proposal), encoding="utf-8")
        rotated_back = POLICY.process_proposal(proposal_path, canonical_root=self.repo, local_root=self.local)
        self.assertEqual("no_op", rotated_back["decision"])
        self.assertEqual("rejected_without_new_evidence", rotated_back["reason"])

    def test_observed_proposal_requires_new_stable_evidence_ids(self):
        proposal = self.proposal()
        proposal_path = self.write_proposal(proposal)
        first = POLICY.process_proposal(proposal_path, canonical_root=self.repo, local_root=self.local)
        POLICY.transition_proposal(self.local, first["dedup_key"], "asked")
        POLICY.transition_proposal(self.local, first["dedup_key"], "observed")

        proposal["evidence"] = {
            "count": 3,
            "ids": ["e1", "e2", "e3"],
            "rationale": "rewritten rationale without new evidence",
        }
        proposal_path.write_text(json.dumps(proposal), encoding="utf-8")
        repeated = POLICY.process_proposal(proposal_path, canonical_root=self.repo, local_root=self.local)
        self.assertEqual("no_op", repeated["decision"])
        self.assertEqual("observed_without_new_evidence", repeated["reason"])

    def test_equivalent_target_paths_share_one_dedup_identity(self):
        direct = self.proposal(target=str(self.target))
        aliased = self.proposal(target=str(self.target.parent / ".." / "demo" / "SKILL.md"))

        direct_result = POLICY.process_proposal(
            self.write_proposal(direct), canonical_root=self.repo, local_root=self.local
        )
        aliased_result = POLICY.process_proposal(
            self.write_proposal(aliased), canonical_root=self.repo, local_root=self.local
        )

        self.assertEqual(direct_result["dedup_key"], aliased_result["dedup_key"])
        self.assertEqual("no_op", aliased_result["decision"])
        self.assertEqual("duplicate", aliased_result["reason"])

    def test_relative_target_state_reloads_and_transitions(self):
        proposal_path = self.write_proposal(self.proposal(target="skills/demo/SKILL.md"))

        first = POLICY.process_proposal(
            proposal_path, canonical_root=self.repo, local_root=self.local
        )
        repeated = POLICY.process_proposal(
            proposal_path, canonical_root=self.repo, local_root=self.local
        )
        asked = POLICY.transition_proposal(self.local, first["dedup_key"], "asked")

        self.assertEqual("no_op", repeated["decision"])
        self.assertEqual("duplicate", repeated["reason"])
        self.assertEqual("asked", asked["delivery_state"])
        self.assertEqual(str(self.target.resolve()), asked["proposal"]["target"])

    def test_missing_and_malformed_targets_keep_stable_question_identity(self):
        cases = {
            "missing": {key: value for key, value in self.proposal().items() if key != "target"},
            "empty": self.proposal(target=""),
            "object": self.proposal(target={"path": str(self.target)}),
            "list": self.proposal(target=[str(self.target)]),
        }

        for name, proposal in cases.items():
            with self.subTest(name=name):
                local = self.local / name
                proposal_path = self.write_proposal(proposal)
                first = POLICY.process_proposal(
                    proposal_path, canonical_root=self.repo, local_root=local
                )
                repeated = POLICY.process_proposal(
                    proposal_path, canonical_root=self.repo, local_root=local
                )

                self.assertEqual("ask", first["decision"])
                self.assertIn("missing_target", first["risk_reasons"])
                if name in {"object", "list"}:
                    self.assertIn("malformed_target", first["risk_reasons"])
                self.assertEqual("no_op", repeated["decision"])
                self.assertEqual("duplicate", repeated["reason"])
                with self.assertRaisesRegex(ValueError, "invalid proposal transition"):
                    POLICY.transition_proposal(local, first["dedup_key"], "applied")
                asked = POLICY.transition_proposal(local, first["dedup_key"], "asked")
                rejected = POLICY.transition_proposal(local, first["dedup_key"], "rejected")

                self.assertEqual("", asked["proposal"]["target"])
                self.assertEqual("rejected", rejected["delivery_state"])

    def test_malformed_json_proposal_can_be_asked_and_rejected(self):
        proposal_path = self.root / "malformed-proposal.json"
        proposal_path.write_text("{not json", encoding="utf-8")

        first = POLICY.process_proposal(
            proposal_path, canonical_root=self.repo, local_root=self.local
        )
        repeated = POLICY.process_proposal(
            proposal_path, canonical_root=self.repo, local_root=self.local
        )

        self.assertEqual("ask", first["decision"])
        self.assertIn("missing_target", first["risk_reasons"])
        self.assertEqual("no_op", repeated["decision"])
        self.assertEqual("duplicate", repeated["reason"])
        with self.assertRaisesRegex(ValueError, "invalid proposal transition"):
            POLICY.transition_proposal(self.local, first["dedup_key"], "applied")
        POLICY.transition_proposal(self.local, first["dedup_key"], "asked")
        rejected = POLICY.transition_proposal(self.local, first["dedup_key"], "rejected")
        self.assertEqual("rejected", rejected["delivery_state"])

    def test_ignored_untracked_skill_manifest_is_not_managed(self):
        ignored = self.repo / "skills" / "ignored" / "SKILL.md"
        ignored.parent.mkdir(parents=True)
        ignored.write_text("---\nname: ignored\ndescription: old\n---\n", encoding="utf-8")
        (self.repo / ".gitignore").write_text("skills/ignored/\n", encoding="utf-8")
        proposal = self.proposal(
            skill="ignored",
            target=str(ignored),
            baseline={"algorithm": "sha256", "value": POLICY.sha256_file(ignored)},
        )
        result = POLICY.classify_proposal(proposal, canonical_root=self.repo)
        self.assertEqual("ask", result["decision"])
        self.assertIn("untracked_target", result["risk_reasons"])

    def test_state_path_rejects_non_generated_dedup_keys_and_escape(self):
        outside = self.local.parent / "outside.json"
        outside.parent.mkdir(parents=True, exist_ok=True)
        outside.write_text('{"sentinel": true}\n', encoding="utf-8")
        for key in ("../../outside", "A" * 64, "f" * 63, "f" * 65, "not-a-digest"):
            with self.subTest(key=key):
                with self.assertRaisesRegex(ValueError, "invalid proposal dedup key"):
                    POLICY.transition_proposal(self.local, key, "asked")
        self.assertEqual({"sentinel": True}, json.loads(outside.read_text(encoding="utf-8")))

    def test_corrupt_or_wrong_identity_state_fails_closed_without_rewrite(self):
        proposal_path = self.write_proposal(self.proposal())
        first = POLICY.process_proposal(proposal_path, canonical_root=self.repo, local_root=self.local)
        path = Path(first["state_path"])

        path.write_text("{not json", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "invalid proposal state"):
            POLICY.process_proposal(proposal_path, canonical_root=self.repo, local_root=self.local)
        self.assertEqual("{not json", path.read_text(encoding="utf-8"))

        wrong_identity = {
            "schema": "self-harness-proposal-state/v1",
            "dedup_key": "0" * 64,
            "delivery_state": "pending",
            "proposal": self.proposal(),
            "history": [],
            "seen_evidence_ids": ["e1", "e2", "e3"],
        }
        path.write_text(json.dumps(wrong_identity), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "state identity mismatch"):
            POLICY.transition_proposal(self.local, first["dedup_key"], "asked")
        self.assertEqual(wrong_identity, json.loads(path.read_text(encoding="utf-8")))

    def test_state_schema_rejects_incomplete_seen_evidence_history(self):
        first = POLICY.process_proposal(
            self.write_proposal(self.proposal()), canonical_root=self.repo, local_root=self.local
        )
        path = Path(first["state_path"])
        record = json.loads(path.read_text(encoding="utf-8"))
        record["seen_evidence_ids"] = ["e1", "e2"]
        path.write_text(json.dumps(record), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "invalid proposal state evidence history"):
            POLICY.transition_proposal(self.local, first["dedup_key"], "asked")

    def test_state_history_rejects_empty_illegal_mismatched_and_incomplete_rows(self):
        first = POLICY.process_proposal(
            self.write_proposal(self.proposal()), canonical_root=self.repo, local_root=self.local
        )
        path = Path(first["state_path"])
        valid = json.loads(path.read_text(encoding="utf-8"))
        corruptions = {
            "empty": {**valid, "delivery_state": "asked", "history": []},
            "illegal": {
                **valid,
                "delivery_state": "asked",
                "history": [
                    valid["history"][0],
                    {"state": "applied", "at": "2026-07-15T00:00:00Z", "evidence_key": valid["evidence_key"]},
                    {"state": "asked", "at": "2026-07-15T00:00:01Z", "evidence_key": valid["evidence_key"]},
                ],
            },
            "mismatched": {**valid, "delivery_state": "asked"},
            "incomplete": {
                **valid,
                "history": [{"state": "pending", "evidence_key": valid["evidence_key"]}],
            },
            "reopened_without_new_evidence": {
                **valid,
                "history": [
                    valid["history"][0],
                    {"state": "asked", "at": "2026-07-15T00:00:00Z", "evidence_key": valid["evidence_key"]},
                    {"state": "rejected", "at": "2026-07-15T00:00:01Z", "evidence_key": valid["evidence_key"]},
                    {"state": "pending", "at": "2026-07-15T00:00:02Z", "evidence_key": valid["evidence_key"]},
                ],
            },
            "top_level_evidence_mismatch": {**valid, "evidence_key": "0" * 64},
        }
        for name, record in corruptions.items():
            with self.subTest(name=name):
                path.write_text(json.dumps(record), encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "invalid proposal state history"):
                    POLICY.transition_proposal(self.local, first["dedup_key"], "asked")

    def test_state_history_rejects_direct_application_of_question_required_proposals(self):
        ask_cases = {
            "unknown_action": self.proposal(action="external_write"),
            "missing_validation": self.proposal(validation=[]),
            "baseline_mismatch": self.proposal(
                baseline={"algorithm": "sha256", "value": "0" * 64}
            ),
        }
        for name, proposal in ask_cases.items():
            with self.subTest(name=name):
                local_root = self.local / name
                first = POLICY.process_proposal(
                    self.write_proposal(proposal),
                    canonical_root=self.repo,
                    local_root=local_root,
                )
                self.assertEqual("ask", first["decision"])
                path = Path(first["state_path"])
                record = json.loads(path.read_text(encoding="utf-8"))
                record["delivery_state"] = "applied"
                record["history"].append(
                    {
                        "state": "applied",
                        "at": "2026-07-15T00:00:00Z",
                        "evidence_key": record["evidence_key"],
                    }
                )
                path.write_text(json.dumps(record), encoding="utf-8")

                with self.assertRaisesRegex(ValueError, "invalid proposal state history"):
                    POLICY.load_proposal_state(local_root, first["dedup_key"])

    def test_state_history_loads_policy_valid_application_paths(self):
        automatic = POLICY.process_proposal(
            self.write_proposal(self.proposal()),
            canonical_root=self.repo,
            local_root=self.local / "automatic",
        )
        POLICY.transition_proposal(
            self.local / "automatic", automatic["dedup_key"], "applied"
        )
        self.assertEqual(
            "applied",
            POLICY.load_proposal_state(self.local / "automatic", automatic["dedup_key"])[
                "delivery_state"
            ],
        )

        approved = POLICY.process_proposal(
            self.write_proposal(self.proposal(action="external_write")),
            canonical_root=self.repo,
            local_root=self.local / "approved",
        )
        POLICY.transition_proposal(self.local / "approved", approved["dedup_key"], "asked")
        POLICY.transition_proposal(self.local / "approved", approved["dedup_key"], "applied")
        self.assertEqual(
            "applied",
            POLICY.load_proposal_state(self.local / "approved", approved["dedup_key"])[
                "delivery_state"
            ],
        )

    @mock.patch.object(HARNESS, "MEASURE_STREAM_AUTOROUTE", True)
    def test_producer_above_evidence_cap_remains_classifier_consistent(self):
        stream_target = self.repo / "skills" / "stream" / "SKILL.md"
        stream_target.parent.mkdir(parents=True)
        stream_target.write_text("---\nname: stream\ndescription: old\n---\n", encoding="utf-8")
        subprocess.run(["git", "add", "."], cwd=self.repo, check=True)
        subprocess.run(
            ["git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid", "commit", "-qm", "stream"],
            cwd=self.repo,
            check=True,
        )
        ops = self.root / "ops"
        events = ops / "90-system" / "harness" / "events" / f"{dt.date.today().isoformat()}.test.jsonl"
        events.parent.mkdir(parents=True)
        rows = [
            {
                "event": "missed_trigger",
                "skill": "stream",
                "route": "capture",
                "surface": "codex",
                "session_id": f"s{index}",
                "evidence_hash": f"e{index}",
            }
            for index in range(25)
        ]
        events.write_text("\n".join(json.dumps(row) for row in rows) + "\n", encoding="utf-8")
        with mock.patch.object(HARNESS, "stream_skill_path", return_value=stream_target):
            review = HARNESS.review(
                argparse.Namespace(ops_home=str(ops), local_root=str(self.local), days=30, threshold=3, min_sessions=3)
            )
        proposal = json.loads(Path(review["proposal"]).read_text(encoding="utf-8"))
        self.assertEqual(20, proposal["evidence"]["count"])
        self.assertEqual(20, len(proposal["evidence"]["ids"]))
        result = POLICY.classify_proposal(proposal, canonical_root=self.repo)
        self.assertEqual("auto_apply", result["decision"])
        self.assertNotIn("inconsistent_evidence_count", result["risk_reasons"])

    @mock.patch.object(HARNESS, "MEASURE_STREAM_AUTOROUTE", True)
    def test_terminal_producer_state_admits_new_evidence_through_classifier(self):
        stream_target = self.repo / "skills" / "stream" / "SKILL.md"
        stream_target.parent.mkdir(parents=True)
        stream_target.write_text("---\nname: stream\ndescription: old\n---\n", encoding="utf-8")
        subprocess.run(["git", "add", "."], cwd=self.repo, check=True)
        subprocess.run(
            ["git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid", "commit", "-qm", "stream"],
            cwd=self.repo,
            check=True,
        )

        for terminal_state in ("rejected", "observed"):
            with self.subTest(terminal_state=terminal_state):
                ops = self.root / f"ops-{terminal_state}"
                local = self.local / terminal_state
                events = ops / "90-system" / "harness" / "events" / f"{dt.date.today().isoformat()}.test.jsonl"
                events.parent.mkdir(parents=True)
                rows = [
                    {
                        "event": "missed_trigger",
                        "skill": "stream",
                        "route": "capture",
                        "surface": "codex",
                        "session_id": f"s{index}",
                        "evidence_hash": f"e{index}",
                    }
                    for index in range(20)
                ]
                events.write_text("\n".join(json.dumps(row) for row in rows) + "\n", encoding="utf-8")
                args = argparse.Namespace(
                    ops_home=str(ops), local_root=str(local), days=30, threshold=3, min_sessions=3
                )
                with mock.patch.object(HARNESS, "stream_skill_path", return_value=stream_target):
                    first_review = HARNESS.review(args)
                first = POLICY.process_proposal(
                    first_review["proposal"], canonical_root=self.repo, local_root=local
                )
                POLICY.transition_proposal(local, first["dedup_key"], "asked")
                POLICY.transition_proposal(local, first["dedup_key"], terminal_state)

                with events.open("a", encoding="utf-8") as handle:
                    handle.write(json.dumps({
                        "event": "missed_trigger",
                        "skill": "stream",
                        "route": "capture",
                        "surface": "codex",
                        "session_id": "s20",
                        "evidence_hash": "e20",
                    }) + "\n")
                with mock.patch.object(HARNESS, "stream_skill_path", return_value=stream_target):
                    second_review = HARNESS.review(args)
                proposal = json.loads(Path(second_review["proposal"]).read_text(encoding="utf-8"))
                reconsidered = POLICY.process_proposal(
                    second_review["proposal"], canonical_root=self.repo, local_root=local
                )

                self.assertIn("e20", proposal["evidence"]["ids"])
                self.assertNotIn("e0", proposal["evidence"]["ids"])
                self.assertEqual("auto_apply", reconsidered["decision"])

    @mock.patch.object(HARNESS, "MEASURE_STREAM_AUTOROUTE", True)
    def test_producer_skips_malformed_existing_proposal_containers(self):
        stream_target = self.repo / "skills" / "stream" / "SKILL.md"
        stream_target.parent.mkdir(parents=True)
        stream_target.write_text("---\nname: stream\ndescription: old\n---\n", encoding="utf-8")
        ops = self.root / "ops-malformed"
        proposal_dir = ops / "90-system" / "harness" / "proposals"
        proposal_dir.mkdir(parents=True)
        (proposal_dir / "list.json").write_text('["wrong-container"]\n', encoding="utf-8")
        (proposal_dir / "baseline-list.json").write_text(
            json.dumps({"delivery_state": "pending", "baseline": ["wrong-container"]}),
            encoding="utf-8",
        )
        events = ops / "90-system" / "harness" / "events" / f"{dt.date.today().isoformat()}.test.jsonl"
        events.parent.mkdir(parents=True)
        rows = [
            {
                "event": "missed_trigger",
                "skill": "stream",
                "route": "capture",
                "surface": "codex",
                "session_id": f"s{index}",
                "evidence_hash": f"e{index}",
            }
            for index in range(3)
        ]
        events.write_text("\n".join(json.dumps(row) for row in rows) + "\n", encoding="utf-8")

        with mock.patch.object(HARNESS, "stream_skill_path", return_value=stream_target):
            result = HARNESS.review(
                argparse.Namespace(ops_home=str(ops), local_root=str(self.local), days=30, threshold=3, min_sessions=3)
            )

        self.assertIsNotNone(result["proposal"])
        emitted = json.loads(Path(result["proposal"]).read_text(encoding="utf-8"))
        self.assertIsInstance(emitted, dict)
        self.assertEqual("self-harness-proposal/v2", emitted["schema"])

    def test_rejected_proposal_stays_suppressed_across_baseline_change(self):
        proposal = self.proposal()
        proposal_path = self.write_proposal(proposal)
        first = POLICY.process_proposal(proposal_path, canonical_root=self.repo, local_root=self.local)
        POLICY.transition_proposal(self.local, first["dedup_key"], "asked")
        POLICY.transition_proposal(self.local, first["dedup_key"], "rejected")

        text = self.target.read_text(encoding="utf-8")
        self.target.write_text(text + "\n# unrelated\n", encoding="utf-8")
        subprocess.run(["git", "add", "."], cwd=self.repo, check=True)
        subprocess.run(
            ["git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid", "commit", "-qm", "unrelated"],
            cwd=self.repo,
            check=True,
        )
        proposal["baseline"] = {"algorithm": "sha256", "value": POLICY.sha256_file(self.target)}
        proposal_path.write_text(json.dumps(proposal), encoding="utf-8")
        repeated = POLICY.process_proposal(proposal_path, canonical_root=self.repo, local_root=self.local)
        self.assertEqual(first["dedup_key"], repeated["dedup_key"])
        self.assertEqual("no_op", repeated["decision"])
        self.assertEqual("rejected_without_new_evidence", repeated["reason"])

    def test_state_machine_rejects_invalid_transition_and_persists_history(self):
        result = POLICY.process_proposal(
            self.write_proposal(self.proposal()), canonical_root=self.repo, local_root=self.local
        )
        asked = POLICY.transition_proposal(self.local, result["dedup_key"], "asked")
        observed = POLICY.transition_proposal(self.local, result["dedup_key"], "observed")
        self.assertEqual(["pending", "asked", "observed"], [row["state"] for row in observed["history"]])
        with self.assertRaisesRegex(ValueError, "invalid proposal transition"):
            POLICY.transition_proposal(self.local, result["dedup_key"], "applied")


class ProposalExecutorTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.repo = self.root / "repo"
        self.local = self.root / "home" / ".local" / "share" / "personal-ops-harness"
        self.target = self.repo / "skills" / "demo" / "SKILL.md"
        self.target.parent.mkdir(parents=True)
        self.target.write_text("---\nname: demo\ndescription: old\n---\n", encoding="utf-8")
        subprocess.run(["git", "init", "-q"], cwd=self.repo, check=True)
        subprocess.run(["git", "add", "."], cwd=self.repo, check=True)
        subprocess.run(
            ["git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid", "commit", "-qm", "baseline"],
            cwd=self.repo,
            check=True,
        )
        self.home_patch = mock.patch.dict(os.environ, {"HOME": str(self.root / "home")})
        self.home_patch.start()
        self.assertIsNotNone(EXECUTOR, "proposal executor module is not implemented")

    def tearDown(self):
        self.home_patch.stop()
        self.tmp.cleanup()

    def proposal(self, **updates):
        value = {
            "schema": "self-harness-proposal/v2",
            "id": "HPR-test",
            "skill": "demo",
            "target": str(self.target),
            "action": "replace_text",
            "change_type": "skill_trigger_description",
            "old_text": "description: old",
            "new_text": "description: new",
            "evidence": {"count": 3, "ids": ["e1", "e2", "e3"], "rationale": "three independent misses"},
            "baseline": {"algorithm": "sha256", "value": POLICY.sha256_file(self.target)},
            "validation": ["golden_replay", "skill_validate", "package_tests"],
            "risk_reasons": [],
            "delivery_state": "pending",
        }
        value.update(updates)
        return value

    def write_proposal(self, value):
        path = self.root / "proposal.json"
        path.write_text(json.dumps(value), encoding="utf-8")
        return path

    @staticmethod
    def passing_validation(_target, _proposal):
        return True, [{"name": "test", "passed": True, "output": "ok"}]

    @staticmethod
    def failing_validation(_target, _proposal):
        return False, [{"name": "test", "passed": False, "output": "failed"}]

    def test_auto_apply_mutates_validates_and_records_private_transaction(self):
        result = EXECUTOR.process(
            self.write_proposal(self.proposal()), self.repo, self.local, self.passing_validation
        )
        self.assertEqual("applied", result["status"])
        self.assertIn("description: new", self.target.read_text(encoding="utf-8"))
        state = POLICY.load_proposal_state(self.local, result["dedup_key"])
        self.assertEqual("applied", state["delivery_state"])
        report = json.loads(Path(result["report_path"]).read_text(encoding="utf-8"))
        self.assertEqual("applied", report["status"])
        self.assertTrue(Path(report["backup"]).is_file())
        self.assertEqual(0o600, Path(result["report_path"]).stat().st_mode & 0o777)
        self.assertEqual(0o700, Path(result["report_path"]).parent.stat().st_mode & 0o777)
        self.assertEqual(0o700, self.local.stat().st_mode & 0o777)
        self.assertFalse(list(Path(result["report_path"]).parent.glob(".*.tmp-*")))

    def test_ask_writes_question_and_approval_applies_in_same_invocation(self):
        proposal = self.proposal(risk_reasons=["owner_approval"])
        asked = EXECUTOR.process(
            self.write_proposal(proposal), self.repo, self.local, self.passing_validation
        )
        self.assertEqual("asked", asked["status"])
        question = Path(asked["question_path"])
        self.assertTrue(question.is_file())
        self.assertEqual(0o600, question.stat().st_mode & 0o777)
        self.assertEqual(0o700, question.parent.stat().st_mode & 0o777)
        self.assertEqual("description: old", self.target.read_text(encoding="utf-8").splitlines()[2])
        approved = EXECUTOR.respond(
            self.local, asked["dedup_key"], "apply", self.repo, self.passing_validation
        )
        self.assertEqual("applied", approved["status"])
        self.assertIn("description: new", self.target.read_text(encoding="utf-8"))
        self.assertEqual("applied", POLICY.load_proposal_state(self.local, asked["dedup_key"])["delivery_state"])

    def test_stale_baseline_and_dirty_overlap_fail_closed(self):
        for scenario in ("stale", "dirty"):
            with self.subTest(scenario=scenario):
                local = self.local / scenario
                proposal = self.proposal(risk_reasons=["owner_approval"])
                asked = EXECUTOR.process(self.write_proposal(proposal), self.repo, local, self.passing_validation)
                if scenario == "stale":
                    self.target.write_text(self.target.read_text(encoding="utf-8") + "# drift\n", encoding="utf-8")
                    subprocess.run(["git", "add", "."], cwd=self.repo, check=True)
                    subprocess.run(["git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid", "commit", "-qm", "drift"], cwd=self.repo, check=True)
                else:
                    self.target.write_text(self.target.read_text(encoding="utf-8") + "# dirty\n", encoding="utf-8")
                before = self.target.read_bytes()
                blocked = EXECUTOR.respond(local, asked["dedup_key"], "apply", self.repo, self.passing_validation)
                self.assertEqual("blocked", blocked["status"])
                self.assertIn("baseline_mismatch" if scenario == "stale" else "dirty_target", blocked["reasons"])
                self.assertEqual(before, self.target.read_bytes())
                subprocess.run(["git", "reset", "--hard", "-q", "HEAD"], cwd=self.repo, check=True)

    def test_validation_failure_restores_backup_and_records_rolled_back(self):
        original = self.target.read_bytes()
        result = EXECUTOR.process(
            self.write_proposal(self.proposal()), self.repo, self.local, self.failing_validation
        )
        self.assertEqual("rolled_back", result["status"])
        self.assertEqual(original, self.target.read_bytes())
        state = POLICY.load_proposal_state(self.local, result["dedup_key"])
        self.assertEqual("rolled_back", state["delivery_state"])
        report = json.loads(Path(result["report_path"]).read_text(encoding="utf-8"))
        self.assertFalse(report["validation_passed"])
        self.assertTrue(report["rollback_succeeded"])

    def test_rollback_failure_stops_without_false_applied_state(self):
        with mock.patch.object(EXECUTOR, "restore_backup", side_effect=OSError("restore unavailable")):
            result = EXECUTOR.process(
                self.write_proposal(self.proposal()), self.repo, self.local, self.failing_validation
            )
        self.assertEqual("rollback_failed", result["status"])
        state = POLICY.load_proposal_state(self.local, result["dedup_key"])
        self.assertEqual("pending", state["delivery_state"])
        report = json.loads(Path(result["report_path"]).read_text(encoding="utf-8"))
        self.assertFalse(report["rollback_succeeded"])
        self.assertNotEqual("applied", state["delivery_state"])

    def test_double_approval_and_double_processing_are_idempotent(self):
        proposal = self.proposal(risk_reasons=["owner_approval"])
        path = self.write_proposal(proposal)
        asked = EXECUTOR.process(path, self.repo, self.local, self.passing_validation)
        first = EXECUTOR.respond(self.local, asked["dedup_key"], "apply", self.repo, self.passing_validation)
        applied_hash = POLICY.sha256_file(self.target)
        second = EXECUTOR.respond(self.local, asked["dedup_key"], "apply", self.repo, self.passing_validation)
        repeated = EXECUTOR.process(path, self.repo, self.local, self.passing_validation)
        self.assertEqual("applied", first["status"])
        self.assertEqual("no_op", second["status"])
        self.assertEqual("no_op", repeated["status"])
        self.assertEqual(applied_hash, POLICY.sha256_file(self.target))

    def test_cross_process_processing_applies_once(self):
        proposal_path = self.write_proposal(self.proposal())
        runner = self.root / "executor_runner.py"
        runner.write_text(
            """import importlib.util, json, sys, time
path, proposal, repo, local = sys.argv[1:]
spec = importlib.util.spec_from_file_location('executor_child', path)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
def validate(target, proposal):
    time.sleep(0.2)
    return True, [{'name': 'test', 'passed': True, 'output': 'ok'}]
print(json.dumps(module.process(proposal, repo, local, validate)))
""",
            encoding="utf-8",
        )
        command = [
            "/usr/bin/python3",
            str(runner),
            str(EXECUTOR_SCRIPT),
            str(proposal_path),
            str(self.repo),
            str(self.local),
        ]
        children = [subprocess.Popen(command, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE) for _ in range(2)]
        results = []
        for child in children:
            stdout, stderr = child.communicate(timeout=10)
            self.assertEqual(0, child.returncode, stderr)
            results.append(json.loads(stdout))
        self.assertEqual(["applied", "no_op"], sorted((row["status"] for row in results)))
        state = POLICY.load_proposal_state(self.local, results[0]["dedup_key"])
        self.assertEqual(1, [row["state"] for row in state["history"]].count("applied"))

    def test_observe_and_reject_do_not_mutate_and_resolve_question(self):
        for response in ("observe", "reject"):
            with self.subTest(response=response):
                local = self.local / response
                asked = EXECUTOR.process(
                    self.write_proposal(self.proposal(risk_reasons=["owner_approval"])),
                    self.repo,
                    local,
                    self.passing_validation,
                )
                before = self.target.read_bytes()
                result = EXECUTOR.respond(local, asked["dedup_key"], response, self.repo, self.passing_validation)
                self.assertEqual("observed" if response == "observe" else "rejected", result["status"])
                self.assertEqual(before, self.target.read_bytes())
                question = json.loads(Path(asked["question_path"]).read_text(encoding="utf-8"))
                self.assertEqual(result["status"], question["resolution"])

    def test_manual_rollback_is_idempotent_and_refuses_changed_target(self):
        applied = EXECUTOR.process(
            self.write_proposal(self.proposal()), self.repo, self.local, self.passing_validation
        )
        rolled = EXECUTOR.rollback_application(self.local, applied["dedup_key"])
        self.assertEqual("rolled_back", rolled["status"])
        again = EXECUTOR.rollback_application(self.local, applied["dedup_key"])
        self.assertEqual("no_op", again["status"])

        other_local = self.local / "conflict"
        subprocess.run(["git", "reset", "--hard", "-q", "HEAD"], cwd=self.repo, check=True)
        applied = EXECUTOR.process(
            self.write_proposal(self.proposal()), self.repo, other_local, self.passing_validation
        )
        self.target.write_text(self.target.read_text(encoding="utf-8") + "# later\n", encoding="utf-8")
        conflict = EXECUTOR.rollback_application(other_local, applied["dedup_key"])
        self.assertEqual("blocked", conflict["status"])
        self.assertEqual("rollback_conflict", conflict["reason"])

    def test_manual_rollback_refuses_tampered_backup(self):
        applied = EXECUTOR.process(
            self.write_proposal(self.proposal()), self.repo, self.local, self.passing_validation
        )
        state = POLICY.load_proposal_state(self.local, applied["dedup_key"])
        Path(state["application"]["backup"]).write_text("tampered", encoding="utf-8")
        blocked = EXECUTOR.rollback_application(self.local, applied["dedup_key"])
        self.assertEqual("blocked", blocked["status"])
        self.assertEqual("backup_hash_mismatch", blocked["reason"])
        self.assertIn("description: new", self.target.read_text(encoding="utf-8"))

    def _crash_process(self, proposal_path, phase):
        runner = self.root / f"crash-{phase}.py"
        runner.write_text(
            """import importlib.util, os, sys
script, proposal, repo, local, phase = sys.argv[1:]
spec = importlib.util.spec_from_file_location('executor_crash_child', script)
module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
original_journal = module._write_journal
def journal(*args, **kwargs):
    result = original_journal(*args, **kwargs)
    current = args[3] if len(args) > 3 else kwargs.get('phase')
    if current == phase: os._exit(77)
    return result
module._write_journal = journal
if phase == 'state_written':
    module._write_report = lambda *args, **kwargs: os._exit(77)
module.process(proposal, repo, local, lambda target, proposal: (True, [{'name':'test','passed':True,'output':'ok'}]))
""",
            encoding="utf-8",
        )
        return subprocess.run(
            ["/usr/bin/python3", str(runner), str(EXECUTOR_SCRIPT), str(proposal_path),
             str(self.repo), str(self.local), phase], check=False,
        )

    def test_process_death_after_replace_restores_on_next_invocation(self):
        original = self.target.read_bytes()
        proposal_path = self.write_proposal(self.proposal())
        self.assertEqual(77, self._crash_process(proposal_path, "replaced").returncode)
        self.assertNotEqual(original, self.target.read_bytes())
        recovered = EXECUTOR.process(proposal_path, self.repo, self.local, self.passing_validation)
        self.assertEqual("rolled_back", recovered["status"])
        self.assertTrue(recovered["recovered"])
        self.assertEqual(original, self.target.read_bytes())

    def test_process_death_after_validation_completes_applied_state_and_report(self):
        proposal_path = self.write_proposal(self.proposal())
        self.assertEqual(77, self._crash_process(proposal_path, "validated_success").returncode)
        recovered = EXECUTOR.process(proposal_path, self.repo, self.local, self.passing_validation)
        self.assertEqual("applied", recovered["status"])
        self.assertTrue(Path(recovered["report_path"]).is_file())
        self.assertEqual("applied", POLICY.load_proposal_state(self.local, recovered["dedup_key"])["delivery_state"])

    def test_process_death_after_state_write_recreates_missing_report(self):
        proposal_path = self.write_proposal(self.proposal())
        self.assertEqual(77, self._crash_process(proposal_path, "state_written").returncode)
        recovered = EXECUTOR.process(proposal_path, self.repo, self.local, self.passing_validation)
        self.assertEqual("applied", recovered["status"])
        self.assertTrue(Path(recovered["report_path"]).is_file())

    def test_report_write_error_is_recovered_on_next_invocation(self):
        proposal_path = self.write_proposal(self.proposal())
        with mock.patch.object(EXECUTOR, "_write_report", side_effect=OSError("report unavailable")):
            with self.assertRaisesRegex(OSError, "report unavailable"):
                EXECUTOR.process(proposal_path, self.repo, self.local, self.passing_validation)
        recovered = EXECUTOR.process(proposal_path, self.repo, self.local, self.passing_validation)
        self.assertEqual("applied", recovered["status"])
        self.assertTrue(Path(recovered["report_path"]).is_file())

    def test_terminal_question_crash_finishes_resolution_on_retry(self):
        asked = EXECUTOR.process(
            self.write_proposal(self.proposal(risk_reasons=["owner_approval"])),
            self.repo, self.local, self.passing_validation,
        )
        runner = self.root / "crash-question.py"
        runner.write_text(
            """import importlib.util, os, sys
script, local, key, repo = sys.argv[1:]
spec=importlib.util.spec_from_file_location('question_crash',script); module=importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
original=module._append_state
def append(*args, **kwargs): original(*args, **kwargs); os._exit(77)
module._append_state=append
module.respond(local,key,'reject',repo,lambda target, proposal:(True,[]))
""", encoding="utf-8",
        )
        crashed = subprocess.run(["/usr/bin/python3", str(runner), str(EXECUTOR_SCRIPT),
                                  str(self.local), asked["dedup_key"], str(self.repo)], check=False)
        self.assertEqual(77, crashed.returncode)
        retried = EXECUTOR.respond(self.local, asked["dedup_key"], "reject", self.repo, self.passing_validation)
        self.assertEqual("no_op", retried["status"])
        question = json.loads(Path(asked["question_path"]).read_text(encoding="utf-8"))
        self.assertEqual("complete", question["resolution_phase"])
        self.assertEqual("rejected", question["resolution"])

    def test_manual_rollback_death_after_restore_completes_on_retry(self):
        applied = EXECUTOR.process(
            self.write_proposal(self.proposal()), self.repo, self.local, self.passing_validation
        )
        runner = self.root / "crash-rollback.py"
        runner.write_text(
            """import importlib.util, os, sys
script, local, key = sys.argv[1:]
spec=importlib.util.spec_from_file_location('rollback_crash',script); module=importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
original=module._write_journal
def journal(*args, **kwargs):
    result=original(*args, **kwargs); phase=args[3] if len(args)>3 else kwargs.get('phase')
    if phase=='manual_target_restored': os._exit(77)
    return result
module._write_journal=journal
module.rollback_application(local,key)
""", encoding="utf-8",
        )
        crashed = subprocess.run(["/usr/bin/python3", str(runner), str(EXECUTOR_SCRIPT),
                                  str(self.local), applied["dedup_key"]], check=False)
        self.assertEqual(77, crashed.returncode)
        recovered = EXECUTOR.rollback_application(self.local, applied["dedup_key"])
        self.assertEqual("rolled_back", recovered["status"])
        self.assertIn("description: old", self.target.read_text(encoding="utf-8"))

    def test_forged_application_binding_and_backup_swap_are_rejected(self):
        applied = EXECUTOR.process(
            self.write_proposal(self.proposal()), self.repo, self.local, self.passing_validation
        )
        state_path = POLICY.state_path(self.local, applied["dedup_key"])
        state = json.loads(state_path.read_text(encoding="utf-8"))
        state["application"]["baseline_sha256"] = "0" * 64
        state_path.write_text(json.dumps(state), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "application binding"):
            EXECUTOR.rollback_application(self.local, applied["dedup_key"])

        other_local = self.local / "backup-swap"
        subprocess.run(["git", "reset", "--hard", "-q", "HEAD"], cwd=self.repo, check=True)
        applied = EXECUTOR.process(
            self.write_proposal(self.proposal()), self.repo, other_local, self.passing_validation
        )
        state = POLICY.load_proposal_state(other_local, applied["dedup_key"])
        backup = Path(state["application"]["backup"])
        replacement = backup.with_name("replacement")
        replacement.write_text("forged", encoding="utf-8")
        os.replace(replacement, backup)
        blocked = EXECUTOR.rollback_application(other_local, applied["dedup_key"])
        self.assertEqual("backup_hash_mismatch", blocked["reason"])

    def test_symlinked_private_roots_and_artifact_directories_fail_closed(self):
        outside = self.root / "outside"
        outside.mkdir()
        linked_root = self.root / "linked-local"
        linked_root.symlink_to(outside, target_is_directory=True)
        with self.assertRaisesRegex(ValueError, "real directory"):
            EXECUTOR.process(self.write_proposal(self.proposal()), self.repo, linked_root, self.passing_validation)

        for kind, proposal in (
            ("questions", self.proposal(risk_reasons=["owner_approval"])),
            ("transactions", self.proposal()),
            ("applied-reports", self.proposal()),
        ):
            with self.subTest(kind=kind):
                local = self.local / kind
                local.mkdir(parents=True)
                (local / kind).symlink_to(outside, target_is_directory=True)
                try:
                    result = EXECUTOR.process(self.write_proposal(proposal), self.repo, local, self.passing_validation)
                except ValueError as exc:
                    self.assertRegex(str(exc), "real directory")
                else:
                    self.assertEqual("blocked", result["status"])
                    self.assertEqual("invalid_application_transaction", result["reason"])
                self.assertEqual([], list(outside.iterdir()))
                subprocess.run(["git", "reset", "--hard", "-q", "HEAD"], cwd=self.repo, check=True)

    def test_manual_rollback_restores_original_mode(self):
        self.target.chmod(0o640)
        applied = EXECUTOR.process(
            self.write_proposal(self.proposal()), self.repo, self.local, self.passing_validation
        )
        self.target.chmod(0o600)
        blocked = EXECUTOR.rollback_application(self.local, applied["dedup_key"])
        self.assertEqual("rollback_conflict", blocked["reason"])
        self.target.chmod(0o640)
        rolled = EXECUTOR.rollback_application(self.local, applied["dedup_key"])
        self.assertEqual("rolled_back", rolled["status"])
        self.assertEqual(0o640, self.target.stat().st_mode & 0o777)

    def test_validation_rollback_preserves_recreated_public_atomic_temp(self):
        original_replace = EXECUTOR.os.replace
        replacement = b"third-party-public-temp"
        recreated = []

        def race_replace(source, destination, *args, **kwargs):
            result = original_replace(source, destination, *args, **kwargs)
            if destination == self.target.name and ".SKILL.md.tmp-" in os.fspath(source):
                directory_fd = kwargs["src_dir_fd"]
                descriptor = os.open(
                    source, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600,
                    dir_fd=directory_fd,
                )
                with os.fdopen(descriptor, "wb") as handle:
                    handle.write(replacement)
                recreated.append(self.target.parent / os.fspath(source))
            return result

        with mock.patch.object(EXECUTOR.os, "replace", side_effect=race_replace):
            result = EXECUTOR.process(
                self.write_proposal(self.proposal()), self.repo, self.local,
                self.failing_validation,
            )

        self.assertEqual("rolled_back", result["status"])
        self.assertEqual(1, len(recreated))
        self.assertEqual(replacement, recreated[0].read_bytes())
        repeated = EXECUTOR.process(
            self.write_proposal(self.proposal()), self.repo, self.local,
            self.failing_validation,
        )
        self.assertEqual("no_op", repeated["status"])
        self.assertEqual(replacement, recreated[0].read_bytes())

    def test_manual_rollback_preserves_recreated_public_atomic_temp(self):
        applied = EXECUTOR.process(
            self.write_proposal(self.proposal()), self.repo, self.local,
            self.passing_validation,
        )
        original_replace = EXECUTOR.os.replace
        replacement = b"third-party-manual-rollback-temp"
        recreated = []

        def race_replace(source, destination, *args, **kwargs):
            result = original_replace(source, destination, *args, **kwargs)
            if destination == self.target.name and ".SKILL.md.tmp-" in os.fspath(source):
                directory_fd = kwargs["src_dir_fd"]
                descriptor = os.open(
                    source, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600,
                    dir_fd=directory_fd,
                )
                with os.fdopen(descriptor, "wb") as handle:
                    handle.write(replacement)
                recreated.append(self.target.parent / os.fspath(source))
            return result

        with mock.patch.object(EXECUTOR.os, "replace", side_effect=race_replace):
            result = EXECUTOR.rollback_application(self.local, applied["dedup_key"])

        self.assertEqual("rolled_back", result["status"])
        self.assertEqual(1, len(recreated))
        self.assertEqual(replacement, recreated[0].read_bytes())
        repeated = EXECUTOR.rollback_application(self.local, applied["dedup_key"])
        self.assertEqual("no_op", repeated["status"])
        self.assertEqual(replacement, recreated[0].read_bytes())

    def test_atomic_bytes_never_unlinks_mutable_temp_name_on_failures(self):
        scenarios = ("regular", "symlink", "directory")
        for scenario in scenarios:
            with self.subTest(scenario=scenario):
                directory = self.root / f"atomic-{scenario}"
                directory.mkdir()
                target = directory / "artifact"
                target.write_bytes(b"baseline")
                outside = self.root / f"outside-atomic-{scenario}"
                outside.write_bytes(b"outside")
                original_replace = EXECUTOR.os.replace
                retained = []

                def fail_replace(source, destination, *args, **kwargs):
                    directory_fd = kwargs["src_dir_fd"]
                    original_replace(
                        source, f"owned-{scenario}",
                        src_dir_fd=directory_fd, dst_dir_fd=directory_fd,
                    )
                    if scenario == "regular":
                        descriptor = os.open(
                            source, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600,
                            dir_fd=directory_fd,
                        )
                        with os.fdopen(descriptor, "wb") as handle:
                            handle.write(b"third-party-regular")
                    elif scenario == "symlink":
                        os.symlink(outside, source, dir_fd=directory_fd)
                    else:
                        os.mkdir(source, dir_fd=directory_fd)
                        (directory / os.fspath(source) / "payload").write_bytes(b"third-party-directory")
                    retained.append(directory / os.fspath(source))
                    raise OSError("injected replace failure")

                with mock.patch.object(EXECUTOR.os, "replace", side_effect=fail_replace):
                    with self.assertRaisesRegex(OSError, "injected replace failure"):
                        EXECUTOR._atomic_bytes(target, b"candidate", 0o600)

                self.assertEqual(b"baseline", target.read_bytes())
                self.assertEqual(b"candidate", (directory / f"owned-{scenario}").read_bytes())
                if scenario == "regular":
                    self.assertEqual(b"third-party-regular", retained[0].read_bytes())
                elif scenario == "symlink":
                    self.assertTrue(retained[0].is_symlink())
                    self.assertEqual(b"outside", outside.read_bytes())
                else:
                    self.assertEqual(
                        b"third-party-directory", (retained[0] / "payload").read_bytes(),
                    )

                EXECUTOR._atomic_bytes(target, b"retry", 0o600)
                self.assertEqual(b"retry", target.read_bytes())
                self.assertTrue(retained[0].exists() or retained[0].is_symlink())

    def test_atomic_bytes_retains_pre_replace_and_post_replace_fsync_entries(self):
        directory = self.root / "atomic-fsync"
        directory.mkdir()
        target = directory / "artifact"
        target.write_bytes(b"baseline")

        with mock.patch.object(EXECUTOR.os, "fchmod", side_effect=OSError("pre-replace")):
            with self.assertRaisesRegex(OSError, "pre-replace"):
                EXECUTOR._atomic_bytes(target, b"candidate-one", 0o600)
        pre_replace = list(directory.glob(".artifact.tmp-*"))
        self.assertEqual(1, len(pre_replace))
        self.assertEqual(b"", pre_replace[0].read_bytes())
        self.assertEqual(b"baseline", target.read_bytes())

        original_replace = EXECUTOR.os.replace
        original_fsync = EXECUTOR.os.fsync
        replacement = b"third-party-after-replace-before-fsync"
        exchanged = False
        recreated = []

        def race_replace(source, destination, *args, **kwargs):
            nonlocal exchanged
            result = original_replace(source, destination, *args, **kwargs)
            descriptor = os.open(
                source, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600,
                dir_fd=kwargs["src_dir_fd"],
            )
            with os.fdopen(descriptor, "wb") as handle:
                handle.write(replacement)
            recreated.append(directory / os.fspath(source))
            exchanged = True
            return result

        def fail_directory_fsync(descriptor):
            if exchanged:
                raise OSError("post-replace-fsync")
            return original_fsync(descriptor)

        with mock.patch.object(EXECUTOR.os, "replace", side_effect=race_replace), \
             mock.patch.object(EXECUTOR.os, "fsync", side_effect=fail_directory_fsync):
            with self.assertRaisesRegex(OSError, "post-replace-fsync"):
                EXECUTOR._atomic_bytes(target, b"candidate-two", 0o600)

        self.assertEqual(b"candidate-two", target.read_bytes())
        self.assertEqual(replacement, recreated[0].read_bytes())
        EXECUTOR._atomic_bytes(target, b"retry", 0o600)
        self.assertEqual(b"retry", target.read_bytes())
        self.assertTrue(pre_replace[0].is_file())
        self.assertEqual(replacement, recreated[0].read_bytes())

    def test_external_write_after_policy_check_is_not_overwritten(self):
        proposal_path = self.write_proposal(self.proposal())
        original_reasons = EXECUTOR._execution_reasons

        def race(record, canonical_root):
            reasons = original_reasons(record, canonical_root)
            self.target.write_text(self.target.read_text(encoding="utf-8") + "# external\n", encoding="utf-8")
            subprocess.run(["git", "add", "."], cwd=self.repo, check=True)
            subprocess.run(
                ["git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                 "commit", "-qm", "external"], cwd=self.repo, check=True,
            )
            return reasons

        with mock.patch.object(EXECUTOR, "_execution_reasons", side_effect=race):
            result = EXECUTOR.process(proposal_path, self.repo, self.local, self.passing_validation)
        self.assertEqual("blocked", result["status"])
        self.assertIn("baseline_mismatch", result["reasons"])
        self.assertIn("# external", self.target.read_text(encoding="utf-8"))
        self.assertNotIn("description: new", self.target.read_text(encoding="utf-8"))

    def test_external_write_after_final_baseline_read_is_restored_and_reported_as_conflict(self):
        proposal_path = self.write_proposal(self.proposal())
        original_read = EXECUTOR._read_regular_nofollow
        target_reads = 0

        def race(path):
            nonlocal target_reads
            result = original_read(path)
            if Path(path) == self.target.resolve() and result[0] == self.target.read_bytes():
                target_reads += 1
                if target_reads == 1:
                    self.target.write_text(
                        self.target.read_text(encoding="utf-8") + "# external-final\n",
                        encoding="utf-8",
                    )
            return result

        with mock.patch.object(EXECUTOR, "_read_regular_nofollow", side_effect=race):
            result = EXECUTOR.process(proposal_path, self.repo, self.local, self.passing_validation)
        self.assertEqual("blocked", result["status"])
        self.assertEqual("target_conflict", result["reason"])
        self.assertIn("# external-final", self.target.read_text(encoding="utf-8"))
        self.assertNotIn("description: new", self.target.read_text(encoding="utf-8"))
        state = POLICY.load_proposal_state(self.local, result["dedup_key"])
        self.assertEqual("conflict", state["application"]["phase"])
        self.assertTrue(Path(state["application"]["backup"]).is_file())
        retained = Path(state["application"]["retained_conflict_path"])
        self.assertTrue(retained.is_file())
        self.assertIn(b"description: new", retained.read_bytes())

    def test_swap_back_failure_preserves_external_bytes_for_recovery(self):
        proposal_path = self.write_proposal(self.proposal())
        original_read = EXECUTOR._read_regular_nofollow
        original_exchange = EXECUTOR._exchange_names
        target_reads = 0
        exchanges = 0

        def race(path):
            nonlocal target_reads
            result = original_read(path)
            if Path(path) == self.target.resolve() and target_reads == 0:
                target_reads += 1
                self.target.write_bytes(b"external-newer")
            return result

        def fail_swap_back(*args, **kwargs):
            nonlocal exchanges
            exchanges += 1
            if exchanges == 2:
                raise OSError("injected swap-back failure")
            return original_exchange(*args, **kwargs)

        with mock.patch.object(EXECUTOR, "_read_regular_nofollow", side_effect=race), \
             mock.patch.object(EXECUTOR, "_exchange_names", side_effect=fail_swap_back):
            result = EXECUTOR.process(proposal_path, self.repo, self.local, self.passing_validation)

        reachable = [self.target.read_bytes()]
        for candidate in self.target.parent.iterdir():
            if candidate.is_file() and candidate != self.target:
                reachable.append(candidate.read_bytes())
        state = POLICY.load_proposal_state(self.local, result["dedup_key"])
        retained = Path(state["application"]["retained_conflict_path"])
        reachable.append(retained.read_bytes())
        self.assertEqual("blocked", result["status"])
        self.assertEqual("conflict", state["application"]["phase"])
        self.assertIn(b"external-newer", reachable)
        self.assertIn(b"description: new", b"\n".join(reachable))

    def test_exchange_failure_injections_retain_every_byte_sequence_and_recover(self):
        scenarios = (
            "first_exchange_fsync", "displaced_inspection", "swap_back",
            "post_swap_fsync", "retained_write", "cleanup",
        )
        baseline = self.target.read_bytes()
        candidate = baseline.replace(b"description: old", b"description: new")
        for scenario in scenarios:
            with self.subTest(scenario=scenario):
                subprocess.run(["git", "reset", "--hard", "-q", "HEAD"], cwd=self.repo, check=True)
                local = self.local / scenario
                proposal_path = self.root / f"proposal-{scenario}.json"
                proposal_path.write_text(json.dumps(self.proposal(id=f"HPR-{scenario}")), encoding="utf-8")
                original_read = EXECUTOR._read_regular_nofollow
                original_exchange = EXECUTOR._exchange_names
                original_fsync = EXECUTOR.os.fsync
                original_atomic = EXECUTOR._atomic_bytes
                original_cleanup = EXECUTOR._cleanup_exchange_staging
                target_raced = False
                exchange_count = 0
                injected = False

                def race_read(path):
                    nonlocal target_raced, injected
                    if (scenario == "displaced_inspection" and exchange_count == 1
                            and ".exchange-" in Path(path).name and not injected):
                        injected = True
                        raise OSError("injected displaced inspection failure")
                    result = original_read(path)
                    if Path(path) == self.target.resolve() and not target_raced:
                        target_raced = True
                        self.target.write_bytes(b"external-newer")
                    return result

                def race_exchange(*args, **kwargs):
                    nonlocal exchange_count, injected
                    exchange_count += 1
                    if scenario == "swap_back" and exchange_count == 2 and not injected:
                        injected = True
                        raise OSError("injected swap-back failure")
                    return original_exchange(*args, **kwargs)

                def race_fsync(fd):
                    nonlocal injected
                    if not injected and (
                        (scenario == "first_exchange_fsync" and exchange_count == 1)
                        or (scenario == "post_swap_fsync" and exchange_count == 2)
                    ):
                        injected = True
                        raise OSError("injected post-exchange fsync failure")
                    return original_fsync(fd)

                def race_atomic(path, content, mode):
                    nonlocal injected
                    if scenario == "retained_write" and Path(path).name == "retained-conflict" and not injected:
                        injected = True
                        raise OSError("injected retained write failure")
                    return original_atomic(path, content, mode)

                def race_cleanup(path, *args):
                    nonlocal injected
                    if scenario == "cleanup" and not injected:
                        injected = True
                        raise OSError("injected cleanup failure")
                    return original_cleanup(path, *args)

                with ExitStack() as stack:
                    stack.enter_context(mock.patch.object(EXECUTOR, "_read_regular_nofollow", side_effect=race_read))
                    stack.enter_context(mock.patch.object(EXECUTOR, "_exchange_names", side_effect=race_exchange))
                    stack.enter_context(mock.patch.object(EXECUTOR.os, "fsync", side_effect=race_fsync))
                    stack.enter_context(mock.patch.object(EXECUTOR, "_atomic_bytes", side_effect=race_atomic))
                    stack.enter_context(mock.patch.object(EXECUTOR, "_cleanup_exchange_staging", side_effect=race_cleanup))
                    try:
                        EXECUTOR.process(proposal_path, self.repo, local, self.passing_validation)
                    except OSError:
                        pass

                result = EXECUTOR.process(proposal_path, self.repo, local, self.passing_validation)
                self.assertEqual("blocked", result["status"])
                self.assertEqual("target_conflict", result["reason"])
                reachable = [self.target.read_bytes()]
                reachable.extend(
                    path.read_bytes() for path in self.target.parent.iterdir()
                    if path.is_file() and path != self.target
                )
                reachable.extend(path.read_bytes() for path in local.rglob("*") if path.is_file())
                self.assertIn(b"external-newer", reachable)
                self.assertIn(candidate, reachable)

    def test_success_cleanup_never_deletes_concurrent_staging_replacement(self):
        proposal_path = self.write_proposal(self.proposal())
        original_cleanup = EXECUTOR._cleanup_exchange_staging
        replacement = b"third-party-success-replacement"
        injected = False

        def replace_before_cleanup(staging_path, *args):
            nonlocal injected
            if not injected:
                injected = True
                Path(staging_path).write_bytes(replacement)
            return original_cleanup(staging_path, *args)

        with mock.patch.object(
            EXECUTOR, "_cleanup_exchange_staging", side_effect=replace_before_cleanup,
        ):
            result = EXECUTOR.process(
                proposal_path, self.repo, self.local, self.passing_validation,
            )

        self.assertTrue(injected, "success path must route staging disposal through safe cleanup")
        self.assertEqual("applied", result["status"])
        reachable = [path.read_bytes() for path in self.target.parent.iterdir() if path.is_file()]
        reachable.extend(path.read_bytes() for path in self.local.rglob("*") if path.is_file())
        self.assertIn(replacement, reachable)
        repeated = EXECUTOR.process(proposal_path, self.repo, self.local, self.passing_validation)
        self.assertEqual("no_op", repeated["status"])
        reachable = [path.read_bytes() for path in self.target.parent.iterdir() if path.is_file()]
        reachable.extend(path.read_bytes() for path in self.local.rglob("*") if path.is_file())
        self.assertIn(replacement, reachable)

    def test_conflict_cleanup_never_deletes_concurrent_staging_replacement(self):
        proposal_path = self.write_proposal(self.proposal())
        original_read = EXECUTOR._read_regular_nofollow
        original_cleanup = EXECUTOR._cleanup_exchange_staging
        replacement = b"third-party-conflict-replacement"
        target_raced = False
        injected = False

        def race_target(path):
            nonlocal target_raced
            result = original_read(path)
            if Path(path) == self.target.resolve() and not target_raced:
                target_raced = True
                self.target.write_bytes(b"external-newer")
            return result

        def replace_before_cleanup(staging_path, *args):
            nonlocal injected
            if not injected:
                injected = True
                Path(staging_path).write_bytes(replacement)
            return original_cleanup(staging_path, *args)

        with mock.patch.object(EXECUTOR, "_read_regular_nofollow", side_effect=race_target), \
             mock.patch.object(
                 EXECUTOR, "_cleanup_exchange_staging", side_effect=replace_before_cleanup,
             ):
            result = EXECUTOR.process(
                proposal_path, self.repo, self.local, self.passing_validation,
            )

        self.assertTrue(injected)
        self.assertEqual("blocked", result["status"])
        self.assertEqual("target_conflict", result["reason"])
        reachable = [path.read_bytes() for path in self.target.parent.iterdir() if path.is_file()]
        reachable.extend(path.read_bytes() for path in self.local.rglob("*") if path.is_file())
        self.assertIn(replacement, reachable)
        repeated = EXECUTOR.process(proposal_path, self.repo, self.local, self.passing_validation)
        self.assertEqual("blocked", repeated["status"])
        reachable = [path.read_bytes() for path in self.target.parent.iterdir() if path.is_file()]
        reachable.extend(path.read_bytes() for path in self.local.rglob("*") if path.is_file())
        self.assertIn(replacement, reachable)

    def test_staging_quarantine_is_non_overwriting_and_failure_safe(self):
        transaction = self.local / "transactions" / "cleanup-cases"
        transaction.mkdir(parents=True)

        for scenario in ("after", "failure", "collision", "symlink", "directory"):
            with self.subTest(scenario=scenario):
                staging = self.target.parent / f".cleanup-{scenario}"
                quarantine = transaction / f"quarantine-{scenario}"
                replacement = f"replacement-{scenario}".encode()
                outside = self.root / f"outside-{scenario}"
                if scenario == "symlink":
                    outside.write_bytes(replacement)
                    staging.symlink_to(outside)
                elif scenario == "directory":
                    staging.mkdir()
                    (staging / "payload").write_bytes(replacement)
                else:
                    staging.write_bytes(b"original-staging")
                if scenario == "collision":
                    quarantine.write_bytes(b"existing-quarantine")
                    staging.write_bytes(replacement)

                original_rename = EXECUTOR._rename_noreplace

                def controlled_rename(source, destination):
                    if scenario == "failure":
                        Path(source).write_bytes(replacement)
                        return False
                    moved = original_rename(source, destination)
                    if scenario == "after":
                        Path(source).write_bytes(replacement)
                    return moved

                with mock.patch.object(
                    EXECUTOR, "_rename_noreplace", side_effect=controlled_rename,
                ):
                    retained = EXECUTOR._cleanup_exchange_staging(staging, quarantine)

                if scenario == "after":
                    self.assertEqual(replacement, staging.read_bytes())
                    self.assertEqual(b"original-staging", quarantine.read_bytes())
                elif scenario == "failure":
                    self.assertEqual(staging, retained)
                    self.assertEqual(replacement, staging.read_bytes())
                elif scenario == "collision":
                    self.assertEqual(staging, retained)
                    self.assertEqual(replacement, staging.read_bytes())
                    self.assertEqual(b"existing-quarantine", quarantine.read_bytes())
                elif scenario == "symlink":
                    self.assertTrue(quarantine.is_symlink())
                    self.assertEqual(replacement, outside.read_bytes())
                else:
                    self.assertTrue((quarantine / "payload").is_file())
                    self.assertEqual(replacement, (quarantine / "payload").read_bytes())

                first_quarantine = quarantine.read_bytes() if quarantine.is_file() else None
                repeated = EXECUTOR._cleanup_exchange_staging(staging, quarantine)
                if first_quarantine is not None:
                    self.assertEqual(first_quarantine, quarantine.read_bytes())
                self.assertIn(repeated, (staging, quarantine))

    def test_success_and_conflict_paths_never_unlink_public_staging_name(self):
        for scenario in ("success", "conflict"):
            with self.subTest(scenario=scenario):
                subprocess.run(["git", "reset", "--hard", "-q", "HEAD"], cwd=self.repo, check=True)
                local = self.local / scenario
                proposal_path = self.root / f"proposal-{scenario}.json"
                proposal_path.write_text(
                    json.dumps(self.proposal(id=f"HPR-{scenario}")), encoding="utf-8",
                )
                original_unlink = EXECUTOR.os.unlink
                original_read = EXECUTOR._read_regular_nofollow
                staging_unlinks = []
                target_raced = False

                def guard_unlink(path, *args, **kwargs):
                    if ".exchange-" in os.fspath(path):
                        staging_unlinks.append(os.fspath(path))
                    return original_unlink(path, *args, **kwargs)

                def race_target(path):
                    nonlocal target_raced
                    result = original_read(path)
                    if (scenario == "conflict" and Path(path) == self.target.resolve()
                            and not target_raced):
                        target_raced = True
                        self.target.write_bytes(b"external-newer")
                    return result

                with mock.patch.object(EXECUTOR.os, "unlink", side_effect=guard_unlink), \
                     mock.patch.object(EXECUTOR, "_read_regular_nofollow", side_effect=race_target):
                    result = EXECUTOR.process(
                        proposal_path, self.repo, local, self.passing_validation,
                    )

                self.assertEqual("applied" if scenario == "success" else "blocked", result["status"])
                self.assertEqual([], staging_unlinks)

    def test_post_replacement_divergence_is_durable_and_owner_can_resolve_without_overwrite(self):
        proposal_path = self.write_proposal(self.proposal())
        baseline = self.target.read_bytes()
        original_exchange = EXECUTOR._atomic_compare_exchange

        def race(*args, **kwargs):
            result = original_exchange(*args, **kwargs)
            self.target.write_text(
                self.target.read_text(encoding="utf-8") + "# external-after\n",
                encoding="utf-8",
            )
            return result

        with mock.patch.object(EXECUTOR, "_atomic_compare_exchange", side_effect=race):
            result = EXECUTOR.process(proposal_path, self.repo, self.local, self.passing_validation)
        self.assertEqual("blocked", result["status"])
        self.assertEqual("target_conflict", result["reason"])
        conflicted = self.target.read_bytes()
        self.assertIn(b"# external-after", conflicted)
        repeated = EXECUTOR.process(proposal_path, self.repo, self.local, self.passing_validation)
        self.assertEqual("blocked", repeated["status"])
        self.assertEqual(conflicted, self.target.read_bytes())
        state = POLICY.load_proposal_state(self.local, result["dedup_key"])
        self.assertEqual("conflict", state["application"]["phase"])
        report = json.loads(Path(result["report_path"]).read_text(encoding="utf-8"))
        self.assertEqual("target_conflict", report["status"])
        self.assertTrue(Path(report["backup"]).is_file())

        self.target.write_bytes(baseline)
        resolved = EXECUTOR.process(proposal_path, self.repo, self.local, self.passing_validation)
        self.assertEqual("rolled_back", resolved["status"])
        self.assertEqual(baseline, self.target.read_bytes())

    def test_two_different_proposals_for_same_target_are_serialized(self):
        first = self.root / "first.json"
        second = self.root / "second.json"
        first.write_text(json.dumps(self.proposal(id="HPR-first")), encoding="utf-8")
        second.write_text(json.dumps(self.proposal(
            id="HPR-second", new_text="description: alternate",
        )), encoding="utf-8")
        runner = self.root / "same-target-runner.py"
        runner.write_text(
            """import importlib.util,json,sys,time
script,proposal,repo,local=sys.argv[1:]
spec=importlib.util.spec_from_file_location('executor_same_target',script)
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
def validate(target,proposal): time.sleep(.2); return True,[{'name':'test','passed':True,'output':'ok'}]
print(json.dumps(m.process(proposal,repo,local,validate)))
""", encoding="utf-8",
        )
        children = [subprocess.Popen(
            ["/usr/bin/python3", str(runner), str(EXECUTOR_SCRIPT), str(proposal),
             str(self.repo), str(self.local)], text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        ) for proposal in (first, second)]
        results = []
        for child in children:
            stdout, stderr = child.communicate(timeout=15)
            self.assertEqual(0, child.returncode, stderr)
            results.append(json.loads(stdout))
        self.assertEqual(1, sum(row["status"] == "applied" for row in results))
        self.assertEqual(1, sum(row["status"] == "blocked" for row in results))
        content = self.target.read_text(encoding="utf-8")
        self.assertEqual(1, sum(text in content for text in ("description: new", "description: alternate")))

    def test_journal_substitution_replay_and_malformed_schema_fail_closed(self):
        for variant in ("substitution", "replay", "unknown", "malformed"):
            with self.subTest(variant=variant):
                local = self.local / variant
                subprocess.run(["git", "reset", "--hard", "-q", "HEAD"], cwd=self.repo, check=True)
                applied = EXECUTOR.process(
                    self.write_proposal(self.proposal()), self.repo, local, self.passing_validation
                )
                before = self.target.read_bytes()
                state = POLICY.load_proposal_state(local, applied["dedup_key"])
                journal_path = Path(state["application"]["backup"]).with_name("journal.json")
                journal = json.loads(journal_path.read_text(encoding="utf-8"))
                if variant == "substitution":
                    journal["phase"] = "manual_target_restored"
                    journal["phase_history"][-1] = "manual_target_restored"
                elif variant == "replay":
                    journal["phase_history"] = ["prepared", "replaced", "validated_failure"]
                    journal["phase"] = "validated_failure"
                elif variant == "unknown":
                    journal["phase"] = "invented"
                    journal["phase_history"][-1] = "invented"
                else:
                    journal["phase_history"] = "complete"
                journal_path.write_text(json.dumps(journal), encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "journal|phase|application binding"):
                    EXECUTOR.process(self.write_proposal(self.proposal()), self.repo, local, self.passing_validation)
                self.assertEqual(before, self.target.read_bytes())

    def test_journal_strict_prefix_is_rebuilt_after_each_phase_write_gap(self):
        phases = (
            "replaced", "validated_success", "state_written",
            "report_bound", "report_written", "complete",
        )
        for phase in phases:
            with self.subTest(phase=phase):
                local = self.local / f"journal-gap-{phase}"
                subprocess.run(["git", "reset", "--hard", "-q", "HEAD"], cwd=self.repo, check=True)
                proposal_path = self.write_proposal(self.proposal())
                original_journal = EXECUTOR._write_journal
                failed = False

                def journal(*args, **kwargs):
                    nonlocal failed
                    current = args[3] if len(args) > 3 else kwargs.get("phase")
                    if current == phase and not failed:
                        failed = True
                        raise OSError(f"journal gap at {phase}")
                    return original_journal(*args, **kwargs)

                with mock.patch.object(EXECUTOR, "_write_journal", side_effect=journal):
                    with self.assertRaisesRegex(OSError, "journal gap"):
                        EXECUTOR.process(proposal_path, self.repo, local, self.passing_validation)
                recovered = EXECUTOR.process(proposal_path, self.repo, local, self.passing_validation)
                self.assertIn(recovered["status"], {"applied", "rolled_back", "no_op"})
                state = POLICY.load_proposal_state(local, recovered["dedup_key"])
                journal_path = Path(state["application"]["backup"]).with_name("journal.json")
                journal_value = json.loads(journal_path.read_text(encoding="utf-8"))
                self.assertEqual(state["application"]["phase_history"], journal_value["phase_history"])

    def test_complete_journal_cannot_authorize_pending_state(self):
        applied = EXECUTOR.process(
            self.write_proposal(self.proposal()), self.repo, self.local, self.passing_validation
        )
        state_path = POLICY.state_path(self.local, applied["dedup_key"])
        state = json.loads(state_path.read_text(encoding="utf-8"))
        state["delivery_state"] = "pending"
        state["history"] = state["history"][:1]
        state_path.write_text(json.dumps(state), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "phase|state|history"):
            EXECUTOR.process(self.write_proposal(self.proposal()), self.repo, self.local, self.passing_validation)
        self.assertIn("description: new", self.target.read_text(encoding="utf-8"))

    def test_forged_question_is_ignored_and_symlink_question_is_rejected(self):
        proposal_path = self.write_proposal(self.proposal(risk_reasons=["owner_approval"]))
        asked = EXECUTOR.process(proposal_path, self.repo, self.local, self.passing_validation)
        question_path = Path(asked["question_path"])
        original_question = question_path.read_text(encoding="utf-8")
        forged = json.loads(question_path.read_text(encoding="utf-8"))
        forged.update({"resolution_phase": "prepared", "pending_resolution": "rejected"})
        question_path.write_text(json.dumps(forged), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "question artifact binding"):
            EXECUTOR.respond(self.local, asked["dedup_key"], "apply", self.repo, self.passing_validation)
        self.assertEqual("asked", POLICY.load_proposal_state(self.local, asked["dedup_key"])["delivery_state"])
        self.assertIn("description: old", self.target.read_text(encoding="utf-8"))
        question_path.write_text(original_question, encoding="utf-8")
        applied = EXECUTOR.respond(self.local, asked["dedup_key"], "apply", self.repo, self.passing_validation)
        self.assertEqual("applied", applied["status"])

        local = self.local / "symlink-question"
        subprocess.run(["git", "reset", "--hard", "-q", "HEAD"], cwd=self.repo, check=True)
        asked = EXECUTOR.process(proposal_path, self.repo, local, self.passing_validation)
        question_path = Path(asked["question_path"])
        outside = self.root / "outside-question.json"
        outside.write_text("{}", encoding="utf-8")
        question_path.unlink()
        question_path.symlink_to(outside)
        with self.assertRaisesRegex(ValueError, "symlink"):
            EXECUTOR.process(proposal_path, self.repo, local, self.passing_validation)
        self.assertEqual("{}", outside.read_text(encoding="utf-8"))

    def test_completed_report_is_recreated_when_missing_and_forgery_blocks(self):
        applied = EXECUTOR.process(
            self.write_proposal(self.proposal()), self.repo, self.local, self.passing_validation
        )
        report = Path(applied["report_path"])
        report.unlink()
        repeated = EXECUTOR.process(
            self.write_proposal(self.proposal()), self.repo, self.local, self.passing_validation
        )
        self.assertEqual("no_op", repeated["status"])
        self.assertTrue(report.is_file())
        report.write_text("{}", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "report binding"):
            EXECUTOR.process(self.write_proposal(self.proposal()), self.repo, self.local, self.passing_validation)

    def test_durable_writes_fsync_before_target_replacement(self):
        events = []
        original_atomic = EXECUTOR._atomic_bytes
        original_exchange = EXECUTOR._atomic_compare_exchange
        original_state = EXECUTOR.POLICY.atomic_json

        def state_write(path, value):
            original_state(path, value)
            events.append(("state", str(path)))

        def bytes_write(path, content, mode):
            original_atomic(path, content, mode)
            events.append(("bytes", str(path)))

        def exchange(path, expected, content, mode, staging_path=None, quarantine_path=None):
            original_exchange(path, expected, content, mode, staging_path, quarantine_path)
            events.append(("exchange", str(path)))

        with mock.patch.object(EXECUTOR.POLICY, "atomic_json", side_effect=state_write), \
             mock.patch.object(EXECUTOR, "_atomic_bytes", side_effect=bytes_write), \
             mock.patch.object(EXECUTOR, "_atomic_compare_exchange", side_effect=exchange):
            EXECUTOR.process(self.write_proposal(self.proposal()), self.repo, self.local, self.passing_validation)
        target_index = next(index for index, event in enumerate(events)
                            if event == ("exchange", str(self.target.resolve())))
        self.assertTrue(any(kind == "state" and path.endswith(".json")
                            for kind, path in events[:target_index]))
        self.assertTrue(any(kind == "bytes" and path.endswith("/backup")
                            for kind, path in events[:target_index]))

    def test_prerequisite_fsync_failure_does_not_replace_target(self):
        proposal_path = self.write_proposal(self.proposal(risk_reasons=["owner_approval"]))
        asked = EXECUTOR.process(proposal_path, self.repo, self.local, self.passing_validation)
        before = self.target.read_bytes()
        with mock.patch.object(EXECUTOR.os, "fsync", side_effect=OSError("injected fsync failure")):
            with self.assertRaisesRegex(OSError, "injected fsync failure"):
                EXECUTOR.respond(
                    self.local, asked["dedup_key"], "apply", self.repo, self.passing_validation
                )
        self.assertEqual(before, self.target.read_bytes())
        self.assertEqual("asked", POLICY.load_proposal_state(self.local, asked["dedup_key"])["delivery_state"])


if __name__ == "__main__":
    unittest.main()
