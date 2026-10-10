# Scenario map: herdr-ops and codex-ops tests (t-ah-20261010-145705)

Every case collected at base 3e7e7674 (370) and where its scenario is covered now.
Regenerate the table from the base collection when a test moves; a case may leave
only as an exact duplicate of a test named here.

Destinations:

- **spine (process)**: the one complete fake-backed writer/reviewer round kept as a process integration test.
- **kept process test**: marked `@process_level`; its scripts and the fake herdr run as real processes
  (restart, submitted-launch rerun, round replacement and retry, abrupt exit, lock contention, shell quoting,
  real timeouts, signals, standalone hooks, CLI envelopes).
- **in-process unit**: the unchanged test body; `tests/inproc.py` runs each script `main` and the fake
  herdr in the test process with a fresh interpreter's import state per call (every module outside a fresh
  interpreter's own, the standard extensions and a few pinned standard packages is imported anew; shared
  modules' and classes' attributes are restored after the call), stdio encoded as the environment says, and
  a caller's timeout enforced at any blocking wait, so each scenario keeps its whole prefix and every
  assertion. `tests/test_inproc.py` compares the router with a real process on each of
  those points. `HERDR_OPS_TESTS_PROCESS=1` runs these as processes again.
  "virtual monotonic clock" marks `@virtual_time` cases, whose scripts' sleeps only pace polls of the
  fake: a sleep advances `time.monotonic` instead of waiting; the wall clock and file mtimes stay real.
- **fixture branch**: none. Generated checkpoint fixtures were not needed; see the departure note below.
- **removed: exact duplicate**: the case named in the note asserts a superset on the same fixture.
- **unchanged (codex-ops)**: codex-ops client tests, untouched; they were already in process.

Counts: in-process unit 263, kept process test 36, removed: exact duplicate 1, spine (process) 1, unchanged (codex-ops) 69; total 370.

Subtest cells removed as exact duplicates (no case id changed): in
`test_worker_failure.py::FailureRoundTests::test_disappearance_at_every_round_pane_entry_and_replacement`
the `start` site refused the same `pane run` submission as `prompt` (the fake answers a launch's brief
from the prompt entry and the round never types a prompt), and `wait_any_get` injected the same
launch-confirmation `agent get` failure as `confirm_get` (one branch of `inject`). Waiter loss stays the
`wait` site. Both roles of every remaining site still run.

Departure from the audit: the audit proposed rewriting process scenarios into unit tables and
generated, path-rebased checkpoint fixtures. Running the existing bodies in process removes the
interpreter starts that made up the cost while every prefix is still built by the production code, so
no fixture can drift from its producer, which the audit names as the checkpoint risk. Tests that need a
real boundary keep it.

| base case | destination | where / why |
| --- | --- | --- |
| `test_cleanup.py::CleanupTests::test_cleanup_close_failed` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_cleanup.py::CleanupTests::test_cleanup_dry_run_closes_nothing` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_cleanup.py::CleanupTests::test_cleanup_one_gone_one_closed` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_cleanup.py::CleanupTests::test_cleanup_refuses_self_tab` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_common.py::CommonTests::test_common_help_without_env` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_common.py::CommonTests::test_common_not_in_herdr` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_common.py::OutputCapTests::test_detail_oserror_does_not_crash_emit` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_common.py::OutputCapTests::test_fallback_detail_and_adversarial_many_fields` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_common.py::OutputCapTests::test_hook_self_contained_and_bounded` | kept process test | real process boundary: scripts and fake herdr run as processes |
| `test_common.py::OutputCapTests::test_huge_writer_and_explain_preserve_recipe_fields` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_deliver.py::DeliverTests::test_deliver_blocked` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_deliver.py::DeliverTests::test_deliver_never_passes_wait_flag` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_deliver.py::DeliverTests::test_deliver_ok_single_prompt` | kept process test | real process boundary: scripts and fake herdr run as processes |
| `test_deliver.py::DeliverTests::test_deliver_stalled_after_two_prompts` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_deliver.py::DeliverTests::test_finished_pane_confirms_new_attempt_status_without_leaving_done` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_deliver.py::DeliverTests::test_finished_pane_old_status_cannot_confirm_delivery` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_deliver.py::DeliverTests::test_get_branches_never_duplicate_an_active_task` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_deliver.py::DeliverTests::test_get_failure_does_not_resend` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_deliver.py::DeliverTests::test_idle_or_ready_allows_one_resend` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_deliver.py::DeliverTests::test_prior_done_get_observes_status_change` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_deliver.py::DeliverTests::test_prior_done_still_done_is_unconfirmed_without_resend` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_deliver.py::DeliverTests::test_prior_done_then_working_is_delivered` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_deliver.py::DeliverTests::test_prior_get_failure_sends_nothing` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_deliver.py::DeliverTests::test_prior_reports_require_writer_task_before_any_herdr_call` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_deliver.py::DeliverTests::test_prompt_refusal_recoverability_is_declared_by_delivery` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_deliver.py::DeliverTests::test_prompt_timeout_bounds_the_prompt_call_only` | kept process test | real process boundary: scripts and fake herdr run as processes |
| `test_deliver.py::DeliverTests::test_prompt_timeout_default_and_measurement` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_deliver.py::DeliverTests::test_prompt_timeout_refuses_non_positive` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_deliver.py::DeliverTests::test_task_envelope_and_raw_file` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_deliver.py::DeliverTests::test_task_requires_absolute_report_before_prompt` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_deliver.py::DeliverTests::test_terminal_ledger_refusals_are_marked_nonrecoverable_before_send` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_deliver.py::DeliverTests::test_wait_done_confirms_delivery` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_deliver.py::DeliverTests::test_writer_prior_reports_are_saved_and_sent_in_order` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_deliver.py::ReviewerDeliveryTests::test_argument_rules` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_deliver.py::ReviewerDeliveryTests::test_brief` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_deliver.py::ReviewerDeliveryTests::test_delivers_reviewer_task` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_deliver.py::DeferredStartTests::test_an_existing_launch_script_is_never_overwritten` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py); virtual monotonic clock |
| `test_deliver.py::DeferredStartTests::test_blocked_launch_is_reported_blocked_and_not_renamed` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py); virtual monotonic clock |
| `test_deliver.py::DeferredStartTests::test_blocked_launch_stays_blocked_with_a_fresh_report` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py); virtual monotonic clock |
| `test_deliver.py::DeferredStartTests::test_codex_queue_launch_oserror_is_transient` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py); virtual monotonic clock |
| `test_deliver.py::DeferredStartTests::test_codex_start_is_recorded_before_the_thread_lookup` | kept process test | real process boundary: scripts and fake herdr run as processes |
| `test_deliver.py::DeferredStartTests::test_codex_thread_is_recorded_and_later_prompts_are_queued_not_typed` | kept process test | real process boundary: scripts and fake herdr run as processes |
| `test_deliver.py::DeferredStartTests::test_failed_codex_queue_keeps_the_counted_recovery_path` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py); virtual monotonic clock |
| `test_deliver.py::DeferredStartTests::test_fake_herdr_refuses_what_herdr_refuses` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py); virtual monotonic clock |
| `test_deliver.py::DeferredStartTests::test_gone_pane_with_a_fresh_report_confirms_the_launch_by_its_report` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py); virtual monotonic clock |
| `test_deliver.py::DeferredStartTests::test_herdr_transport_failure_after_the_launch_yields_to_a_fresh_report` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py); virtual monotonic clock |
| `test_deliver.py::DeferredStartTests::test_identity_lost_across_the_rename_is_confirmed_by_a_fresh_report` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py); virtual monotonic clock |
| `test_deliver.py::DeferredStartTests::test_intent_is_recorded_before_the_launch_is_typed` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py); virtual monotonic clock |
| `test_deliver.py::DeferredStartTests::test_launch_herdr_does_not_recognise_is_launched_unregistered` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py); virtual monotonic clock |
| `test_deliver.py::DeferredStartTests::test_launch_into_a_gone_pane_reports_the_worker_gone` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py); virtual monotonic clock |
| `test_deliver.py::DeferredStartTests::test_launch_runs_a_private_script_and_is_confirmed_by_its_process` | kept process test | real process boundary: scripts and fake herdr run as processes |
| `test_deliver.py::DeferredStartTests::test_launch_whose_identity_changes_across_the_rename_is_launched_unregistered` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py); virtual monotonic clock |
| `test_deliver.py::DeferredStartTests::test_launch_whose_pane_goes_away_is_confirmed_by_a_fresh_report_and_died_without_one` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py); virtual monotonic clock |
| `test_deliver.py::DeferredStartTests::test_launched_agent_already_idle_is_never_prompted_again` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py); virtual monotonic clock |
| `test_deliver.py::DeferredStartTests::test_multiline_brief_reaches_the_worker_through_a_launch_line_herdr_accepts` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py); virtual monotonic clock |
| `test_deliver.py::DeferredStartTests::test_older_same_kind_agent_is_not_this_launch` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py); virtual monotonic clock |
| `test_deliver.py::DeferredStartTests::test_refused_pane_run_keeps_herdrs_verdict_and_is_never_sent_again` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py); virtual monotonic clock |
| `test_deliver.py::DeferredStartTests::test_report_written_since_the_launch_confirms_it_without_a_process` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py); virtual monotonic clock |
| `test_deliver.py::DeferredStartTests::test_rerun_after_a_rejected_identity_never_launches_again` | kept process test | real process boundary: a submitted launch rerun after its identity was rejected |
| `test_deliver.py::DeferredStartTests::test_rerun_after_submitted_never_runs_the_launch_again` | kept process test | real process boundary: a submitted launch restarted twice |
| `test_deliver.py::DeferredStartTests::test_rerun_on_a_submitted_entry_in_a_gone_pane_is_confirmed_by_a_fresh_report` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py); virtual monotonic clock |
| `test_deliver.py::DeferredStartTests::test_script_quotes_every_element_and_refuses_nul` | kept process test | real process boundary: scripts and fake herdr run as processes |
| `test_deliver.py::DeferredStartTests::test_status_only_change_with_an_old_report_is_refused` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py); virtual monotonic clock |
| `test_deliver.py::DeferredStartTests::test_unregistered_launch_whose_process_is_gone_is_confirmed_by_a_fresh_report` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py); virtual monotonic clock |
| `test_deny_herdr_commands.py::DenyHerdrCommandsTests::test_everything_else_passes` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_deny_herdr_commands.py::DenyHerdrCommandsTests::test_malformed_input_passes` | kept process test | real process boundary: scripts and fake herdr run as processes |
| `test_deny_herdr_commands.py::DenyHerdrCommandsTests::test_the_hook_output_is_a_deny_decision_with_the_move` | kept process test | real process boundary: scripts and fake herdr run as processes |
| `test_deny_herdr_commands.py::DenyHerdrCommandsTests::test_the_never_list_is_refused` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_flags.py::FlagsTests::test_flags_claude_args_empty` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_flags.py::FlagsTests::test_flags_codex_args_depth0_and_bypass` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_flags.py::FlagsTests::test_flags_codex_refusal_propagates` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_flags.py::FlagsTests::test_flags_codex_rejects_model_or_effort_changes` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_flags.py::FlagsTests::test_flags_codex_tui_effort_pinned` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_flags.py::FlagsTests::test_flags_codex_tui_effort_refuses_other_levels` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_flags.py::FlagsTests::test_flags_other_kind` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_next.py::NextTests::test_a_refusal_outside_herdr_carries_next` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_next.py::NextTests::test_a_usage_refusal_carries_next_at_exit_2` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_next.py::NextTests::test_an_unknown_code_gets_the_default_and_the_cap_keeps_next` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_next.py::NextTests::test_every_emitted_code_has_a_move` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_next.py::NextTests::test_every_move_fits_the_line_unshortened` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_pending.py::PendingTests::test_cleanup_dry_run_leaves_no_mark` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_pending.py::PendingTests::test_cleanup_marks_ledger_cleaned` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_pending.py::PendingTests::test_lists_uncleaned_runs_with_status` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_pending.py::PendingTests::test_outside_herdr_skips_tab_check` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_pending.py::SpawnReportTests::test_relative_report_refused` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_pending.py::SpawnReportTests::test_report_recorded` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_pending.py::DenyDelegationTests::test_denies_and_names_tool` | kept process test | real process boundary: scripts and fake herdr run as processes |
| `test_pending.py::DenyDelegationTests::test_denies_on_unreadable_input` | kept process test | real process boundary: scripts and fake herdr run as processes |
| `test_pending.py::DenyDelegationTests::test_skill_frontmatter_declares_the_hook` | kept process test | real process boundary: scripts and fake herdr run as processes |
| `test_pin_check.py::PinCheckTests::test_pin_check_generation_mismatch` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_pin_check.py::PinCheckTests::test_pin_check_match` | kept process test | real process boundary: scripts and fake herdr run as processes |
| `test_pin_check.py::PinCheckTests::test_pin_check_server_down` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_pin_check.py::PinCheckTests::test_pin_check_version_mismatch` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_review_summary.py::ReviewSummaryTests::test_byte_boundary_and_complete_large_envelope` | kept process test | real process boundary: scripts and fake herdr run as processes |
| `test_review_summary.py::ReviewSummaryTests::test_malformed` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_review_summary.py::ReviewSummaryTests::test_oversized_does_not_echo_body` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_review_summary.py::ReviewSummaryTests::test_unreadable` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_review_summary.py::ReviewSummaryTests::test_valid` | kept process test | real process boundary: scripts and fake herdr run as processes |
| `test_review_summary.py::ReviewSummaryTests::test_verdicts_and_no_checks_or_findings` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_review_summary.py::RefusedSampleTests::test_checks_with_parenthesised_qualifiers` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_review_summary.py::RefusedSampleTests::test_checks_with_qualifier_on_first_token` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_review_summary.py::RefusedSampleTests::test_finding_citing_a_bare_commit` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_review_summary.py::RefusedSampleTests::test_finding_with_colon_severity` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_review_summary.py::RefusedSampleTests::test_finding_without_brackets_or_line` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_review_summary.py::RefusedSampleTests::test_protocol_example_parses` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_review_summary.py::RefusedSampleTests::test_still_malformed_after_protocol_change` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_review_summary.py::RefusedSampleTests::test_writer_report_given_as_review` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_review_summary.py::ThemeTests::test_cli_validates_against_registry` | kept process test | real process boundary: scripts and fake herdr run as processes |
| `test_review_summary.py::ThemeTests::test_missing_unknown_malformed_and_duplicate_links_refused` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_review_summary.py::ThemeTests::test_valid_link_and_absent_link` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_round.py::RoundTests::test_answer_record_allows_resume_with_zero_receipts_at_both_crash_boundaries` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py); its abrupt-exit child stays a real process |
| `test_round.py::RoundTests::test_branch_refusal_before_any_spawn` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_round.py::RoundTests::test_changes_then_revision_task_fresh_attempts_and_prior` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_round.py::RoundTests::test_claude_writer_codex_reviewer_and_no_same_family_flag` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_round.py::RoundTests::test_completed_review_recovery_never_replays_either_worker` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_round.py::RoundTests::test_completed_worker_never_replayed_at_any_recovery_entry` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_round.py::RoundTests::test_controller_lost_after_send_waits_without_redelivery` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_round.py::RoundTests::test_died_round_retry_resends_recorded_answer_same_id_without_receipts` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_round.py::RoundTests::test_died_state_refuses_resume_even_with_exit_twelve_and_counts_retry` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_round.py::RoundTests::test_died_writer_gets_one_fresh_attempt_on_same_round` | kept process test | real process boundary: a died writer replaced by a counted retry |
| `test_round.py::RoundTests::test_failed_retry_is_exhausted_and_accepts_neither_recovery_flag` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_round.py::RoundTests::test_failure_after_answered_resume_has_the_counted_retry_path` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_round.py::RoundTests::test_gone_unfinished_worker_dies_on_resume_then_gets_counted_replacement` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_round.py::RoundTests::test_interrupted_round_never_resumes_and_second_interruption_exhausts` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_round.py::RoundTests::test_living_unfinished_worker_replays_from_each_retry_stage` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_round.py::RoundTests::test_malformed_legacy_history_is_json_refusal_before_spawn` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_round.py::RoundTests::test_missing_or_corrupt_round_record_has_persistent_terminal_stop` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_round.py::RoundTests::test_names_differ_across_lanes` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_round.py::RoundTests::test_needs_decision_requires_matching_answer_record_not_receipt_or_exit_code` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_round.py::RoundTests::test_ok_round_and_opposite_reviewer` | spine (process) | one complete writer/reviewer round, every script and fake call a real process |
| `test_round.py::RoundTests::test_process_died_at_reviewer_retries_same_record_and_retains_writer` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_round.py::RoundTests::test_question_surfaces_without_reviewer_or_cleanup_or_answer` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_round.py::RoundTests::test_recovery_reads_new_question_revision_before_replaying_old_answer` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_round.py::RoundTests::test_replacement_retry_includes_original_answer_id_and_exact_text` | kept process test | real process boundary: a replacement retry carrying a recorded answer |
| `test_round.py::RoundTests::test_resume_question_reuses_attempt_and_retains_chain` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_round.py::RoundTests::test_retry_allocated_round_before_ledger_exists` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_round.py::RoundTests::test_retry_from_spawn_closes_all_recorded_tabs_before_respawn` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_round.py::RoundTests::test_reviewer_kind_flag_is_refused_with_json_exit_two` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_round.py::RoundTests::test_reviewer_question_and_malformed_review` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_round.py::RoundTests::test_reviewer_wait_uses_writer_cutoff_and_ignores_writer_terminal_event` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_round.py::RoundTests::test_row_briefs_and_missing_nonopen_or_wrong_unit_refused` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_round.py::RoundTests::test_semantic_repeat_at_different_location_and_all_earlier_ids` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_round.py::RoundTests::test_terminal_delivery_refusals_are_not_exit_twelve` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_round.py::RoundTests::test_terminal_ledger_refusals_are_persisted_and_cannot_recover` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_round.py::RoundTests::test_timeout_retries_once_without_spending_round` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_round.py::RoundTests::test_unconfirmed_answer_closes_question_and_reaches_next_brief` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_round.py::RoundTests::test_unconfirmed_brief_uses_counted_retry_without_resending` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_round.py::RoundTests::test_unknown_repeat_id_refused` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_round.py::RoundTests::test_worker_blocked_question_can_retry_without_replaying_retired_questions` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_smoke_live.py::CheckWriterTests::test_base_repo_ignores_data` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_smoke_live.py::CheckWriterTests::test_committed_input_passes` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_smoke_live.py::CheckWriterTests::test_main_tree_touched_fails` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_smoke_live.py::CheckWriterTests::test_no_commit_fails` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_smoke_live.py::CheckWriterTests::test_wrong_content_and_missing_link_fail` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_smoke_live.py::SmokeDiagnosticsTests::test_blocked_diagnostics_include_visible_when_recent_refused` | kept process test | real process boundary: scripts and fake herdr run as processes |
| `test_smoke_live.py::SmokeDiagnosticsTests::test_smoke_defaults_and_optional_model_forwarding` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_smoke_live.py::SmokeDiagnosticsTests::test_smoke_reads_full_overflow_record` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_smoke_live.py::SmokeDiagnosticsTests::test_step_sets_trace_for_deliver_and_pin_check` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_smoke_live.py::SmokeDiagnosticsTests::test_trust_setup_names_are_valid_and_unique_with_uppercase_temp_suffixes` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_smoke_live.py::FixedSmokeRepoTests::test_default_created_once_and_reused` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_smoke_live.py::FixedSmokeRepoTests::test_env_override_and_flag_wins` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_smoke_live.py::FixedSmokeRepoTests::test_refuses_leftover_branches_and_names_them` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_smoke_live.py::FixedSmokeRepoTests::test_refuses_non_git_path` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_smoke_live.py::FixedSmokeRepoTests::test_refuses_repo_inside_output_before_cleanup` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_smoke_live.py::FixedSmokeRepoTests::test_refuses_unmarked_git_root_without_touching_it` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_smoke_live.py::FixedSmokeRepoTests::test_requires_clean_main` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_smoke_live.py::FixedSmokeRepoTests::test_requires_root_even_with_nested_marker` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_smoke_live.py::FixedSmokeRepoTests::test_trust_setup_leaves_one_reader_and_never_sends_keys` | kept process test | real process boundary: scripts and fake herdr run as processes |
| `test_smoke_live.py::FixedSmokeRepoTests::test_trust_setup_requires_live_opt_in` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_smoke_live.py::FixedSmokeRepoTests::test_writer_startup_blocks_report_trust_and_clean_up` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_spawn.py::SpawnTests::test_argv_prompt_kinds_defer_the_start_to_deliver` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_spawn.py::SpawnTests::test_environment_confirmed_before_start_and_values_never_recorded` | kept process test | real process boundary: scripts and fake herdr run as processes |
| `test_spawn.py::SpawnTests::test_environment_refuses_credentials_and_bad_keys_before_allocation` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_spawn.py::SpawnTests::test_export_ack_without_marker_never_starts` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_spawn.py::SpawnTests::test_failed_start_leaves_only_ledger_tab_for_cleanup` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_spawn.py::SpawnTests::test_name_not_found_is_normalized_without_hidden_tab_retry` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_spawn.py::SpawnTests::test_spawn_argument_refusals_create_nothing` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_spawn.py::SpawnTests::test_spawn_busy_eight_times_timeout` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_spawn.py::SpawnTests::test_spawn_busy_twice_then_ok` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_spawn.py::SpawnTests::test_spawn_codex_lands_on_the_pin` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_spawn.py::SpawnTests::test_spawn_codex_refusal_is_clean` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_spawn.py::SpawnTests::test_spawn_creates_ledger` | kept process test | real process boundary: scripts and fake herdr run as processes |
| `test_spawn.py::SpawnTests::test_spawn_defaults_to_claude_without_model` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_spawn.py::SpawnTests::test_spawn_focus_rejected` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_spawn.py::SpawnTests::test_spawn_from_pane_rejected` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_spawn.py::SpawnTests::test_spawn_occupied` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_spawn.py::SpawnTests::test_spawn_raw_argv_is_unchanged` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_spawn.py::SpawnTests::test_spawn_shell_foreground_keeps_retrying` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_spawn.py::SpawnTests::test_start_failure_marks_failed_for_waiter` | kept process test | real process boundary: scripts and fake herdr run as processes |
| `test_spawn.py::SpawnTests::test_unconfirmed_environment_does_not_start_and_marks_failed` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_trace_measure.py::TraceTests::test_absent_env_and_no_anchor_produce_no_trace` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_trace_measure.py::TraceTests::test_busy_retry_sleep_and_name_not_found` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_trace_measure.py::TraceTests::test_oserror_is_silent` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_trace_measure.py::TraceTests::test_spawn_deliver_round_trace` | kept process test | real process boundary: scripts and fake herdr run as processes |
| `test_trace_measure.py::TraceTests::test_stdout_bytes_and_exit_unchanged` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_trace_measure.py::MeasureTests::test_aggregation_distributions` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_trace_measure.py::MeasureTests::test_large_trace_cap_cli` | kept process test | real process boundary: scripts and fake herdr run as processes |
| `test_trace_measure.py::MeasureTests::test_percentiles` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_trace_measure.py::MeasureTests::test_runs_since_and_default_root` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_trace_measure.py::MeasureTests::test_skill_size` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_wait_any.py::RunTests::test_abandoned_start_expires_after_created_at` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_wait_any.py::RunTests::test_acked_open_question_is_immediately_reconciled_without_timeout` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_wait_any.py::RunTests::test_backend_error_does_not_hide_other_worker` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_wait_any.py::RunTests::test_bad_ack_cannot_consume_future_events` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_wait_any.py::RunTests::test_compaction_fresh_process_replays_questions_after_ack_and_report` | kept process test | real process boundary: scripts and fake herdr run as processes |
| `test_wait_any.py::RunTests::test_controller_death_before_send_or_before_receipt_recovers_with_zero_receipts` | kept process test | real process boundary: scripts and fake herdr run as processes |
| `test_wait_any.py::RunTests::test_event_during_handling_replays_old_and_new_ack_only_old` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_wait_any.py::RunTests::test_failed_overflow_keeps_events_unacked` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_wait_any.py::RunTests::test_failed_spawn_emits_once_and_completes` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_wait_any.py::RunTests::test_identity_mismatch_is_usage_in_spawn_wait_and_deliver` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_wait_any.py::RunTests::test_invalid_key_refused_before_send_and_newer_revision_not_closed` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_wait_any.py::RunTests::test_journal_crash_recovery_at_each_publication_boundary` | kept process test | real process boundary: scripts and fake herdr run as processes |
| `test_wait_any.py::RunTests::test_legacy_second_ledger_refuses_without_recovering_journal` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_wait_any.py::RunTests::test_missing_corrupt_and_unsupported_state_are_local_failures` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_wait_any.py::RunTests::test_new_status_precedes_pane_gone` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_wait_any.py::RunTests::test_old_answer_does_not_close_new_question_revision` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_wait_any.py::RunTests::test_overflow_retains_all_events_and_detail_not_overwritten` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_wait_any.py::RunTests::test_pane_observation_oserror_is_herdr_error` | kept process test | real process boundary: scripts and fake herdr run as processes |
| `test_wait_any.py::RunTests::test_partial_utf8_lines_and_replacement_cursor` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_wait_any.py::RunTests::test_pause_clears_on_positive_working` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_wait_any.py::RunTests::test_paused_suppresses_stall_until_activity` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_wait_any.py::RunTests::test_pending_disk_only_includes_cleaned_open_work_and_live_lock` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_wait_any.py::RunTests::test_pre_lifecycle_started_false_keeps_original_death_reading` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_wait_any.py::RunTests::test_receipt_write_failure_once_or_forever_never_reopens_answer` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_wait_any.py::RunTests::test_record_write_failure_sends_nothing` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_wait_any.py::RunTests::test_rejected_send_still_leaves_durable_answer` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_wait_any.py::RunTests::test_replay_keeps_id_and_exact_text_and_worker_acknowledges_once` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_wait_any.py::RunTests::test_replay_with_completed_report_never_observes_or_prompts_pane` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_wait_any.py::RunTests::test_replay_worker_disappearing_before_or_during_send_is_recoverable` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_wait_any.py::RunTests::test_replay_worker_reporting_during_get_or_send_finishes_without_confirmation_wait` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_wait_any.py::RunTests::test_report_precedes_status_and_never_drops_question` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_wait_any.py::RunTests::test_resolve_key_closes_only_one_and_ack_is_independent` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_wait_any.py::RunTests::test_resolve_key_reconciles_status_before_first_wait` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_wait_any.py::RunTests::test_running_agent_disappears` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_wait_any.py::RunTests::test_same_second_revisions_use_sequence_and_latest_text_is_idempotent` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_wait_any.py::RunTests::test_shrink_restarts_cursor_and_unkeyed_lines_have_distinct_keys` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_wait_any.py::RunTests::test_singleton_kill_reclaims_and_keeps_unacked_event` | kept process test | real process boundary: scripts and fake herdr run as processes |
| `test_wait_any.py::RunTests::test_stall_nonterminal_once_per_episode_then_report` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_wait_any.py::RunTests::test_starting_not_found_then_running_report` | kept process test | real process boundary: scripts and fake herdr run as processes |
| `test_wait_any.py::RunTests::test_two_reports_one_batch` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_wait_any.py::AllocationTests::test_admission_skips_unrelated_unreadable_and_large_files` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_wait_any.py::AllocationTests::test_allocates_unique_attempt_report_status_and_brief_identity` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_wait_any.py::AllocationTests::test_authoritative_admission_failures_name_path` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_wait_any.py::AllocationTests::test_existing_final_report_refused_even_without_ledger` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_wait_any.py::AllocationTests::test_failed_tab_allocation_can_retry_with_reserved_ledger` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_wait_any.py::AllocationTests::test_git_failure_after_worktree_creation_keeps_writer` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_wait_any.py::AllocationTests::test_git_launch_failure_in_writer_and_reader_is_git_failed` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_wait_any.py::AllocationTests::test_legacy_marker_discovery_and_unreadable_named_ledger` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_wait_any.py::AllocationTests::test_local_failures_after_creation_keep_resources` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_wait_any.py::AllocationTests::test_marker_brief_invalid_utf8_and_wrong_shape_do_not_veto_spawn` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_wait_any.py::AllocationTests::test_marker_only_full_read_failure_is_skipped` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_wait_any.py::AllocationTests::test_owner_record_protects_non_json_ledger_names` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_wait_any.py::AllocationTests::test_second_ledger_refused_before_wait_and_legacy_directory_adopted` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_wait_any.py::AllocationTests::test_shared_report_and_cross_channel_alias_refused_before_tab` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_wait_any.py::AllocationTests::test_start_launch_oserror_keeps_created_pane_and_writer` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_wait_any.py::AllocationTests::test_tab_launch_oserror_is_herdr_error` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_wait_any.py::AllocationTests::test_writer_wait_ack_then_reviewer_ledger_refused_at_spawn` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_wait_report.py::WaitReportTests::test_large_blocked_explain_saved_outside_stdout` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_wait_report.py::WaitReportTests::test_wait_report_blocked` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_wait_report.py::WaitReportTests::test_wait_report_created_file_is_unknown` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_wait_report.py::WaitReportTests::test_wait_report_died` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_wait_report.py::WaitReportTests::test_wait_report_done_held_is_protocol_violation` | removed: exact duplicate | subsumed by test_wait_report.py::WaitReportTests::test_wait_report_protocol_violation_names_the_hold (same fixture, same call, same two assertions, plus the hold-name assertion) |
| `test_wait_report.py::WaitReportTests::test_wait_report_file_appears` | kept process test | real process boundary: scripts and fake herdr run as processes |
| `test_wait_report.py::WaitReportTests::test_wait_report_needs_decision_before_violation` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_wait_report.py::WaitReportTests::test_wait_report_no_deadline_keeps_waiting` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_wait_report.py::WaitReportTests::test_wait_report_no_deadline_still_returns_on_file` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_wait_report.py::WaitReportTests::test_wait_report_other_get_error` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_wait_report.py::WaitReportTests::test_wait_report_paused_only_is_still_violation` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_wait_report.py::WaitReportTests::test_wait_report_protocol_violation_names_the_hold` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_wait_report.py::WaitReportTests::test_wait_report_relative_path_rejected` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_wait_report.py::WaitReportTests::test_wait_report_report_wins_over_status` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_wait_report.py::WaitReportTests::test_wait_report_status_from_skips_answered` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_wait_report.py::WaitReportTests::test_wait_report_tmp_only_times_out` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_wait_report.py::WaitReportTests::test_wait_report_worker_blocked_line` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_worker_failure.py::FailureRoundTests::test_disappearance_at_every_round_pane_entry_and_replacement` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_worker_failure.py::FailureRoundTests::test_recorded_answer_replacement_disappears_before_brief_for_both_roles` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_worker_failure.py::NormalizationTests::test_caller_bad_target_and_owned_worker_are_distinct` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_worker_failure.py::NormalizationTests::test_no_other_module_classifies_low_level_pane_failures_or_owns_stop_policy` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_worker_failure.py::NormalizationTests::test_transport_and_process_exit_normalize_before_policy` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_worker_failure.py::AuxiliaryFailureTests::test_cleanup_failure_sites_preserve_normalized_observation` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_worker_failure.py::AuxiliaryFailureTests::test_diagnostic_get_disappearance_and_dead_status_share_normalization` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_worker_failure.py::AuxiliaryFailureTests::test_environment_send_and_read_disappearance_use_round_policy` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_worker_failure.py::AuxiliaryFailureTests::test_failed_start_and_start_deadline_events_share_policy` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_worktree.py::SpawnWriteTests::test_allowlist_gitignore` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_worktree.py::SpawnWriteTests::test_farm_lane_adopted` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_worktree.py::SpawnWriteTests::test_farm_needs_lane` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_worktree.py::SpawnWriteTests::test_not_ignored_is_not_linked` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_worktree.py::SpawnWriteTests::test_reader_records_original_tree` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_worktree.py::SpawnWriteTests::test_tracked_marker_stays_and_children_link` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_worktree.py::SpawnWriteTests::test_vanished_start_keeps_writer_worktree_without_hidden_replacement` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_worktree.py::SpawnWriteTests::test_worktree_must_be_a_linked_worktree_of_this_repo` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_worktree.py::SpawnWriteTests::test_worktree_without_write` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_worktree.py::SpawnWriteTests::test_write_cuts_worktree_and_links_inputs` | kept process test | real process boundary: scripts and fake herdr run as processes |
| `test_worktree.py::SpawnWriteTests::test_write_outside_git_refused_before_herdr` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_worktree.py::CleanupReviewTests::test_reader_wrote_is_reported` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_worktree.py::CleanupReviewTests::test_writer_reported_and_worktree_kept` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_worktree.py::WorktreesTests::test_close_after_merge_keeps_inputs` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_worktree.py::WorktreesTests::test_close_refuses_non_deleg` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_worktree.py::WorktreesTests::test_discard_and_dirty` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_worktree.py::WorktreesTests::test_git_launch_failure_list_and_close_have_envelope` | in-process unit | same body; scripts and fake herdr in process (tests/inproc.py) |
| `test_worktree.py::WorktreesTests::test_list_and_unmerged_refused` | kept process test | real process boundary: scripts and fake herdr run as processes |
| `codex-ops/test_client.py::test_exec_pins` | unchanged (codex-ops) | client unit tests; version probes keep their shell stubs and the real `codex --version` canary |
| `codex-ops/test_client.py::test_tui_effort_is_high_while_exec_stays_medium` | unchanged (codex-ops) | client unit tests; version probes keep their shell stubs and the real `codex --version` canary |
| `codex-ops/test_client.py::test_the_compaction_pin_sits_under_the_reachable_ceiling` | unchanged (codex-ops) | client unit tests; version probes keep their shell stubs and the real `codex --version` canary |
| `codex-ops/test_client.py::test_check_version_wants_the_exact_tested_build` | unchanged (codex-ops) | client unit tests; version probes keep their shell stubs and the real `codex --version` canary |
| `codex-ops/test_client.py::test_check_version_reprobes_a_replaced_binary` | unchanged (codex-ops) | client unit tests; version probes keep their shell stubs and the real `codex --version` canary |
| `codex-ops/test_client.py::test_check_version_refuses_broken_and_missing_binaries` | unchanged (codex-ops) | client unit tests; version probes keep their shell stubs and the real `codex --version` canary |
| `codex-ops/test_client.py::test_live_codex_is_admitted` | unchanged (codex-ops) | client unit tests; version probes keep their shell stubs and the real `codex --version` canary |
| `codex-ops/test_client.py::test_report_is_an_error_line_and_a_next_line` | unchanged (codex-ops) | client unit tests; version probes keep their shell stubs and the real `codex --version` canary |
| `codex-ops/test_client.py::test_exec_argv_fresh_form` | unchanged (codex-ops) | client unit tests; version probes keep their shell stubs and the real `codex --version` canary |
| `codex-ops/test_client.py::test_exec_argv_resume_form_has_no_sandbox_flag_and_no_cd` | unchanged (codex-ops) | client unit tests; version probes keep their shell stubs and the real `codex --version` canary |
| `codex-ops/test_client.py::test_read_only_network_grants_search_and_network_without_writable_roots[None]` | unchanged (codex-ops) | client unit tests; version probes keep their shell stubs and the real `codex --version` canary |
| `codex-ops/test_client.py::test_read_only_network_grants_search_and_network_without_writable_roots[t-1]` | unchanged (codex-ops) | client unit tests; version probes keep their shell stubs and the real `codex --version` canary |
| `codex-ops/test_client.py::test_other_modes_do_not_acquire_network_policy_or_search[None-read-only]` | unchanged (codex-ops) | client unit tests; version probes keep their shell stubs and the real `codex --version` canary |
| `codex-ops/test_client.py::test_other_modes_do_not_acquire_network_policy_or_search[None-workspace-write]` | unchanged (codex-ops) | client unit tests; version probes keep their shell stubs and the real `codex --version` canary |
| `codex-ops/test_client.py::test_other_modes_do_not_acquire_network_policy_or_search[None-bypass]` | unchanged (codex-ops) | client unit tests; version probes keep their shell stubs and the real `codex --version` canary |
| `codex-ops/test_client.py::test_other_modes_do_not_acquire_network_policy_or_search[None-isolated]` | unchanged (codex-ops) | client unit tests; version probes keep their shell stubs and the real `codex --version` canary |
| `codex-ops/test_client.py::test_other_modes_do_not_acquire_network_policy_or_search[t-1-read-only]` | unchanged (codex-ops) | client unit tests; version probes keep their shell stubs and the real `codex --version` canary |
| `codex-ops/test_client.py::test_other_modes_do_not_acquire_network_policy_or_search[t-1-workspace-write]` | unchanged (codex-ops) | client unit tests; version probes keep their shell stubs and the real `codex --version` canary |
| `codex-ops/test_client.py::test_other_modes_do_not_acquire_network_policy_or_search[t-1-bypass]` | unchanged (codex-ops) | client unit tests; version probes keep their shell stubs and the real `codex --version` canary |
| `codex-ops/test_client.py::test_other_modes_do_not_acquire_network_policy_or_search[t-1-isolated]` | unchanged (codex-ops) | client unit tests; version probes keep their shell stubs and the real `codex --version` canary |
| `codex-ops/test_client.py::test_node_repl_is_switched_off_only_while_configured` | unchanged (codex-ops) | client unit tests; version probes keep their shell stubs and the real `codex --version` canary |
| `codex-ops/test_client.py::test_exec_argv_reads_node_repl_from_the_home_it_is_given` | unchanged (codex-ops) | client unit tests; version probes keep their shell stubs and the real `codex --version` canary |
| `codex-ops/test_client.py::test_exec_argv_bypass` | unchanged (codex-ops) | client unit tests; version probes keep their shell stubs and the real `codex --version` canary |
| `codex-ops/test_client.py::test_exec_argv_takes_no_model_or_effort` | unchanged (codex-ops) | client unit tests; version probes keep their shell stubs and the real `codex --version` canary |
| `codex-ops/test_client.py::test_exec_argv_refuses_a_bad_call[kwargs0-access]` | unchanged (codex-ops) | client unit tests; version probes keep their shell stubs and the real `codex --version` canary |
| `codex-ops/test_client.py::test_exec_argv_refuses_a_bad_call[kwargs1-prompt]` | unchanged (codex-ops) | client unit tests; version probes keep their shell stubs and the real `codex --version` canary |
| `codex-ops/test_client.py::test_exec_argv_refuses_a_bad_call[kwargs2-cwd]` | unchanged (codex-ops) | client unit tests; version probes keep their shell stubs and the real `codex --version` canary |
| `codex-ops/test_client.py::test_exec_argv_refuses_a_bad_call[kwargs3-resume]` | unchanged (codex-ops) | client unit tests; version probes keep their shell stubs and the real `codex --version` canary |
| `codex-ops/test_client.py::test_exec_argv_refuses_a_bad_call[kwargs4-schema_path]` | unchanged (codex-ops) | client unit tests; version probes keep their shell stubs and the real `codex --version` canary |
| `codex-ops/test_client.py::test_exec_argv_refuses_a_bad_call[kwargs5-last_message_path]` | unchanged (codex-ops) | client unit tests; version probes keep their shell stubs and the real `codex --version` canary |
| `codex-ops/test_client.py::test_builders_check_the_version` | unchanged (codex-ops) | client unit tests; version probes keep their shell stubs and the real `codex --version` canary |
| `codex-ops/test_client.py::test_tui_args_bypass_with_depth0` | unchanged (codex-ops) | client unit tests; version probes keep their shell stubs and the real `codex --version` canary |
| `codex-ops/test_client.py::test_auth_env_pins_codex_home` | unchanged (codex-ops) | client unit tests; version probes keep their shell stubs and the real `codex --version` canary |
| `codex-ops/test_client.py::test_strict_schema_hardens_every_object_without_mutating` | unchanged (codex-ops) | client unit tests; version probes keep their shell stubs and the real `codex --version` canary |
| `codex-ops/test_client.py::test_strict_schema_makes_optional_fields_nullable_and_walks_defs` | unchanged (codex-ops) | client unit tests; version probes keep their shell stubs and the real `codex --version` canary |
| `codex-ops/test_client.py::test_strict_schema_refuses_what_structured_outputs_refuses` | unchanged (codex-ops) | client unit tests; version probes keep their shell stubs and the real `codex --version` canary |
| `codex-ops/test_client.py::test_outcome_reads_thread_usage_and_payload` | unchanged (codex-ops) | client unit tests; version probes keep their shell stubs and the real `codex --version` canary |
| `codex-ops/test_client.py::test_outcome_fails_closed_on_the_stream` | unchanged (codex-ops) | client unit tests; version probes keep their shell stubs and the real `codex --version` canary |
| `codex-ops/test_client.py::test_outcome_retry_error_then_completion_is_not_a_failure` | unchanged (codex-ops) | client unit tests; version probes keep their shell stubs and the real `codex --version` canary |
| `codex-ops/test_client.py::test_outcome_names_each_failure` | unchanged (codex-ops) | client unit tests; version probes keep their shell stubs and the real `codex --version` canary |
| `codex-ops/test_client.py::test_outcome_payload_failures_keep_the_run` | unchanged (codex-ops) | client unit tests; version probes keep their shell stubs and the real `codex --version` canary |
| `codex-ops/test_client.py::test_run_exec_owns_the_process` | unchanged (codex-ops) | client unit tests; version probes keep their shell stubs and the real `codex --version` canary |
| `codex-ops/test_client.py::test_run_exec_resume_runs_in_cwd` | unchanged (codex-ops) | client unit tests; version probes keep their shell stubs and the real `codex --version` canary |
| `codex-ops/test_client.py::test_a_relative_cwd_is_made_absolute` | unchanged (codex-ops) | client unit tests; version probes keep their shell stubs and the real `codex --version` canary |
| `codex-ops/test_client.py::test_run_exec_timeout_is_a_kind` | unchanged (codex-ops) | client unit tests; version probes keep their shell stubs and the real `codex --version` canary |
| `codex-ops/test_client.py::test_every_kind_has_a_next_move` | unchanged (codex-ops) | client unit tests; version probes keep their shell stubs and the real `codex --version` canary |
| `codex-ops/test_client.py::test_callers_do_not_restate_codex_facts` | unchanged (codex-ops) | client unit tests; version probes keep their shell stubs and the real `codex --version` canary |
| `codex-ops/test_client.py::test_a_line_comparing_three_agents_is_not_a_restatement` | unchanged (codex-ops) | client unit tests; version probes keep their shell stubs and the real `codex --version` canary |
| `codex-ops/test_client.py::test_one_peer_is_still_a_restatement` | unchanged (codex-ops) | client unit tests; version probes keep their shell stubs and the real `codex --version` canary |
| `codex-ops/test_client.py::test_a_codex_fact_with_no_peer_still_fires` | unchanged (codex-ops) | client unit tests; version probes keep their shell stubs and the real `codex --version` canary |
| `codex-ops/test_client.py::test_tui_args_turn_the_update_prompt_off` | unchanged (codex-ops) | client unit tests; version probes keep their shell stubs and the real `codex --version` canary |
| `codex-ops/test_client.py::test_an_admitted_build_passes_check_version` | unchanged (codex-ops) | client unit tests; version probes keep their shell stubs and the real `codex --version` canary |
| `codex-ops/test_client.py::test_update_skips_a_codex_brew_did_not_install` | unchanged (codex-ops) | client unit tests; version probes keep their shell stubs and the real `codex --version` canary |
| `codex-ops/test_client.py::test_update_does_nothing_when_current_and_admitted` | unchanged (codex-ops) | client unit tests; version probes keep their shell stubs and the real `codex --version` canary |
| `codex-ops/test_client.py::test_update_upgrades_then_admits_through_the_live_suite` | unchanged (codex-ops) | client unit tests; version probes keep their shell stubs and the real `codex --version` canary |
| `codex-ops/test_client.py::test_a_failed_suite_leaves_the_new_build_refused` | unchanged (codex-ops) | client unit tests; version probes keep their shell stubs and the real `codex --version` canary |
| `codex-ops/test_client.py::test_a_hand_upgraded_build_is_admitted_without_brew_upgrading` | unchanged (codex-ops) | client unit tests; version probes keep their shell stubs and the real `codex --version` canary |
| `codex-ops/test_client.py::test_a_failed_brew_upgrade_is_an_update_error` | unchanged (codex-ops) | client unit tests; version probes keep their shell stubs and the real `codex --version` canary |
| `codex-ops/test_client.py::test_isolated_profile_closes_reads_to_the_named_paths` | unchanged (codex-ops) | client unit tests; version probes keep their shell stubs and the real `codex --version` canary |
| `codex-ops/test_client.py::test_isolated_profile_refuses_a_bad_call[kwargs0-profile name]` | unchanged (codex-ops) | client unit tests; version probes keep their shell stubs and the real `codex --version` canary |
| `codex-ops/test_client.py::test_isolated_profile_refuses_a_bad_call[kwargs1-profile name]` | unchanged (codex-ops) | client unit tests; version probes keep their shell stubs and the real `codex --version` canary |
| `codex-ops/test_client.py::test_isolated_profile_refuses_a_bad_call[kwargs2-writable]` | unchanged (codex-ops) | client unit tests; version probes keep their shell stubs and the real `codex --version` canary |
| `codex-ops/test_client.py::test_isolated_profile_refuses_a_bad_call[kwargs3-absolute]` | unchanged (codex-ops) | client unit tests; version probes keep their shell stubs and the real `codex --version` canary |
| `codex-ops/test_client.py::test_isolated_profile_refuses_a_bad_call[kwargs4-home]` | unchanged (codex-ops) | client unit tests; version probes keep their shell stubs and the real `codex --version` canary |
| `codex-ops/test_client.py::test_exec_argv_isolated_selects_the_profile_and_no_sandbox_level` | unchanged (codex-ops) | client unit tests; version probes keep their shell stubs and the real `codex --version` canary |
| `codex-ops/test_client.py::test_find_thread_names_the_rollout_holding_the_first_prompt` | unchanged (codex-ops) | client unit tests; version probes keep their shell stubs and the real `codex --version` canary |
| `codex-ops/test_client.py::test_find_thread_ignores_rollouts_older_than_since` | unchanged (codex-ops) | client unit tests; version probes keep their shell stubs and the real `codex --version` canary |
| `codex-ops/test_client.py::test_find_thread_refuses_an_ambiguous_needle` | unchanged (codex-ops) | client unit tests; version probes keep their shell stubs and the real `codex --version` canary |
| `codex-ops/test_client.py::test_queue_argv_targets_the_thread` | unchanged (codex-ops) | client unit tests; version probes keep their shell stubs and the real `codex --version` canary |
