# Scenario map: herdr-ops and codex-ops tests (t-ah-20261010-145705)

Every case collected at base 3e7e7674 (370) and where its scenario is covered now,
under d-ah-20261011-020316. Regenerate the table from the base collection when a test
moves; a case may leave only as an exact duplicate of a test named here.

Each test is classified by what it asserts:

- **direct-call unit**: a test of logic. It calls the code directly: `F.call(script, args, env)` runs
  the script's `main(args)` in the test process, or the test calls a function itself. herdr is answered
  by `tests/fake_core.py` through the `_common._herdr_process` seam (`F.runner`), and round.py's children
  are direct calls through the `round.run_child` seam. A direct call asserts only what `main` decides:
  the exit code it raises, the text it writes and the files it leaves. Its stdout is the text `main`
  wrote, not process bytes, so a byte bound checked this way is `output_line`'s UTF-8 bound on that
  text. Its timeouts are `subprocess.TimeoutExpired` raised by `F.runner` once the fake's cumulative
  sleep reaches the caller's timeout, which shows how the script handles a timeout and not that a child
  is killed. No direct call claims a process-boundary property.
  `F.call` promises only the inputs it is given (d-ah-20261011-111225): argv, the env passed as
  `os.environ`, the fake's files, the injected runner and, where a test injects one, its clock. Beyond
  those it resets by name only the state the scripts own per invocation, `_common`'s trace, run, sleep
  and socket counters (`F.RESET_COMMON`) and `_start`'s import-time deadlines read from the env passed
  (`F.RESET_START`), and gives the caller's values back afterwards.
  `test_common.py::DirectCallStateTests` checks that each named item is reset and given back, and
  that the names match the `global`s the scripts assign and the values they read from the environment
  at import. `F.call` makes no claim that the interpreter is as fresh as a new process: other module,
  class, stdlib and library state an earlier call left is still there (for example
  `codex_client._VERSIONS`, the version cache codex-ops keeps for a process's life). A test whose
  assertion depends on two CLI invocations being independent processes runs those invocations through
  `F.run`.
  A recovery test that runs through `F.call` asserts what the recovering `main` decides
  from the files on disk, never that a fresh process recovers; each such process claim below has its
  recovering run as a real process.
  DeferredStartTests' direct calls run under `F.virtual_clock()`: launch observation polls only the fake,
  so a sleep advances `_start`'s monotonic clock instead of waiting.
- **real-process test**: the assertion depends on the process boundary. The script, and the fake herdr
  as an external binary (`tests/fake_herdr.py` writes a small executable around `fake_core.main`), run
  as real processes through `F.run` or `subprocess`. The column names the boundary property asserted.
- **removed: exact duplicate**: the named test asserts a superset on the same fixture.

codex-ops client tests are unchanged from the base; they were already direct calls with an injected
runner.

The in-process router (`tests/inproc.py`, its `conftest.py` routing and `tests/test_inproc.py`) is
retired. There is no emulated process: a test either calls code or starts a process.

Production seams (behaviour unchanged):

- `skills/herdr-ops/scripts/_common.py:378` `_herdr_process(argv, timeout_s)`: the `subprocess.run`
  that `_run_herdr` made inline, moved verbatim into a function that `_run_herdr` calls. Same argv,
  capture, text mode, timeout and `check=False`; the `TimeoutExpired`/`OSError` handling stays in
  `_run_herdr`.
- `skills/herdr-ops/scripts/round.py:70` `run_child(script, args)`: the child `subprocess.run` that
  `call` made inline, now returning `(returncode, stdout)`, the only two fields `call` read
  (`round.py:77`).
- `skills/herdr-ops/scripts/_start.py:189,205` `observe(..., bound_s=None)` and
  `_start.py:273,275` `find_codex_thread(..., deadline_s=None)`: the default is read from the module
  constant when called rather than bound at definition. In a process the constant is set once at import
  from the same environment variable and never changes, so every call sees the same value as before;
  a caller passing a bound is unaffected.

Subtest cells removed as exact duplicates in an earlier commit (no case id changed): in
`test_worker_failure.py::FailureRoundTests::test_disappearance_at_every_round_pane_entry_and_replacement`
the `start` site refused the same `pane run` submission as `prompt`, and `wait_any_get` injected the
same launch-confirmation `agent get` failure as `confirm_get`. Both roles of every remaining site still run.

Counts: direct-call unit 334, real-process test 35, removed: exact duplicate 1; total 370.

| base case | destination | where / boundary property |
| --- | --- | --- |
| `codex-ops/test_client.py::test_a_codex_fact_with_no_peer_still_fires` | direct-call unit | unchanged codex-ops client test; calls the client with an injected runner |
| `codex-ops/test_client.py::test_a_failed_brew_upgrade_is_an_update_error` | direct-call unit | unchanged codex-ops client test; calls the client with an injected runner |
| `codex-ops/test_client.py::test_a_failed_suite_leaves_the_new_build_refused` | direct-call unit | unchanged codex-ops client test; calls the client with an injected runner |
| `codex-ops/test_client.py::test_a_hand_upgraded_build_is_admitted_without_brew_upgrading` | direct-call unit | unchanged codex-ops client test; calls the client with an injected runner |
| `codex-ops/test_client.py::test_a_line_comparing_three_agents_is_not_a_restatement` | direct-call unit | unchanged codex-ops client test; calls the client with an injected runner |
| `codex-ops/test_client.py::test_a_relative_cwd_is_made_absolute` | direct-call unit | unchanged codex-ops client test; calls the client with an injected runner |
| `codex-ops/test_client.py::test_an_admitted_build_passes_check_version` | direct-call unit | unchanged codex-ops client test; calls the client with an injected runner |
| `codex-ops/test_client.py::test_auth_env_pins_codex_home` | direct-call unit | unchanged codex-ops client test; calls the client with an injected runner |
| `codex-ops/test_client.py::test_builders_check_the_version` | direct-call unit | unchanged codex-ops client test; calls the client with an injected runner |
| `codex-ops/test_client.py::test_callers_do_not_restate_codex_facts` | direct-call unit | unchanged codex-ops client test; calls the client with an injected runner |
| `codex-ops/test_client.py::test_check_version_refuses_broken_and_missing_binaries` | direct-call unit | unchanged codex-ops client test; calls the client with an injected runner |
| `codex-ops/test_client.py::test_check_version_reprobes_a_replaced_binary` | direct-call unit | unchanged codex-ops client test; calls the client with an injected runner |
| `codex-ops/test_client.py::test_check_version_wants_the_exact_tested_build` | direct-call unit | unchanged codex-ops client test; calls the client with an injected runner |
| `codex-ops/test_client.py::test_every_kind_has_a_next_move` | direct-call unit | unchanged codex-ops client test; calls the client with an injected runner |
| `codex-ops/test_client.py::test_exec_argv_bypass` | direct-call unit | unchanged codex-ops client test; calls the client with an injected runner |
| `codex-ops/test_client.py::test_exec_argv_fresh_form` | direct-call unit | unchanged codex-ops client test; calls the client with an injected runner |
| `codex-ops/test_client.py::test_exec_argv_isolated_selects_the_profile_and_no_sandbox_level` | direct-call unit | unchanged codex-ops client test; calls the client with an injected runner |
| `codex-ops/test_client.py::test_exec_argv_reads_node_repl_from_the_home_it_is_given` | direct-call unit | unchanged codex-ops client test; calls the client with an injected runner |
| `codex-ops/test_client.py::test_exec_argv_refuses_a_bad_call[kwargs0-access]` | direct-call unit | unchanged codex-ops client test; calls the client with an injected runner |
| `codex-ops/test_client.py::test_exec_argv_refuses_a_bad_call[kwargs1-prompt]` | direct-call unit | unchanged codex-ops client test; calls the client with an injected runner |
| `codex-ops/test_client.py::test_exec_argv_refuses_a_bad_call[kwargs2-cwd]` | direct-call unit | unchanged codex-ops client test; calls the client with an injected runner |
| `codex-ops/test_client.py::test_exec_argv_refuses_a_bad_call[kwargs3-resume]` | direct-call unit | unchanged codex-ops client test; calls the client with an injected runner |
| `codex-ops/test_client.py::test_exec_argv_refuses_a_bad_call[kwargs4-schema_path]` | direct-call unit | unchanged codex-ops client test; calls the client with an injected runner |
| `codex-ops/test_client.py::test_exec_argv_refuses_a_bad_call[kwargs5-last_message_path]` | direct-call unit | unchanged codex-ops client test; calls the client with an injected runner |
| `codex-ops/test_client.py::test_exec_argv_resume_form_has_no_sandbox_flag_and_no_cd` | direct-call unit | unchanged codex-ops client test; calls the client with an injected runner |
| `codex-ops/test_client.py::test_exec_argv_takes_no_model_or_effort` | direct-call unit | unchanged codex-ops client test; calls the client with an injected runner |
| `codex-ops/test_client.py::test_exec_pins` | direct-call unit | unchanged codex-ops client test; calls the client with an injected runner |
| `codex-ops/test_client.py::test_find_thread_ignores_rollouts_older_than_since` | direct-call unit | unchanged codex-ops client test; calls the client with an injected runner |
| `codex-ops/test_client.py::test_find_thread_names_the_rollout_holding_the_first_prompt` | direct-call unit | unchanged codex-ops client test; calls the client with an injected runner |
| `codex-ops/test_client.py::test_find_thread_refuses_an_ambiguous_needle` | direct-call unit | unchanged codex-ops client test; calls the client with an injected runner |
| `codex-ops/test_client.py::test_isolated_profile_closes_reads_to_the_named_paths` | direct-call unit | unchanged codex-ops client test; calls the client with an injected runner |
| `codex-ops/test_client.py::test_isolated_profile_refuses_a_bad_call[kwargs0-profile name]` | direct-call unit | unchanged codex-ops client test; calls the client with an injected runner |
| `codex-ops/test_client.py::test_isolated_profile_refuses_a_bad_call[kwargs1-profile name]` | direct-call unit | unchanged codex-ops client test; calls the client with an injected runner |
| `codex-ops/test_client.py::test_isolated_profile_refuses_a_bad_call[kwargs2-writable]` | direct-call unit | unchanged codex-ops client test; calls the client with an injected runner |
| `codex-ops/test_client.py::test_isolated_profile_refuses_a_bad_call[kwargs3-absolute]` | direct-call unit | unchanged codex-ops client test; calls the client with an injected runner |
| `codex-ops/test_client.py::test_isolated_profile_refuses_a_bad_call[kwargs4-home]` | direct-call unit | unchanged codex-ops client test; calls the client with an injected runner |
| `codex-ops/test_client.py::test_live_codex_is_admitted` | direct-call unit | unchanged codex-ops client test; calls the client with an injected runner |
| `codex-ops/test_client.py::test_node_repl_is_switched_off_only_while_configured` | direct-call unit | unchanged codex-ops client test; calls the client with an injected runner |
| `codex-ops/test_client.py::test_one_peer_is_still_a_restatement` | direct-call unit | unchanged codex-ops client test; calls the client with an injected runner |
| `codex-ops/test_client.py::test_other_modes_do_not_acquire_network_policy_or_search[None-bypass]` | direct-call unit | unchanged codex-ops client test; calls the client with an injected runner |
| `codex-ops/test_client.py::test_other_modes_do_not_acquire_network_policy_or_search[None-isolated]` | direct-call unit | unchanged codex-ops client test; calls the client with an injected runner |
| `codex-ops/test_client.py::test_other_modes_do_not_acquire_network_policy_or_search[None-read-only]` | direct-call unit | unchanged codex-ops client test; calls the client with an injected runner |
| `codex-ops/test_client.py::test_other_modes_do_not_acquire_network_policy_or_search[None-workspace-write]` | direct-call unit | unchanged codex-ops client test; calls the client with an injected runner |
| `codex-ops/test_client.py::test_other_modes_do_not_acquire_network_policy_or_search[t-1-bypass]` | direct-call unit | unchanged codex-ops client test; calls the client with an injected runner |
| `codex-ops/test_client.py::test_other_modes_do_not_acquire_network_policy_or_search[t-1-isolated]` | direct-call unit | unchanged codex-ops client test; calls the client with an injected runner |
| `codex-ops/test_client.py::test_other_modes_do_not_acquire_network_policy_or_search[t-1-read-only]` | direct-call unit | unchanged codex-ops client test; calls the client with an injected runner |
| `codex-ops/test_client.py::test_other_modes_do_not_acquire_network_policy_or_search[t-1-workspace-write]` | direct-call unit | unchanged codex-ops client test; calls the client with an injected runner |
| `codex-ops/test_client.py::test_outcome_fails_closed_on_the_stream` | direct-call unit | unchanged codex-ops client test; calls the client with an injected runner |
| `codex-ops/test_client.py::test_outcome_names_each_failure` | direct-call unit | unchanged codex-ops client test; calls the client with an injected runner |
| `codex-ops/test_client.py::test_outcome_payload_failures_keep_the_run` | direct-call unit | unchanged codex-ops client test; calls the client with an injected runner |
| `codex-ops/test_client.py::test_outcome_reads_thread_usage_and_payload` | direct-call unit | unchanged codex-ops client test; calls the client with an injected runner |
| `codex-ops/test_client.py::test_outcome_retry_error_then_completion_is_not_a_failure` | direct-call unit | unchanged codex-ops client test; calls the client with an injected runner |
| `codex-ops/test_client.py::test_queue_argv_targets_the_thread` | direct-call unit | unchanged codex-ops client test; calls the client with an injected runner |
| `codex-ops/test_client.py::test_read_only_network_grants_search_and_network_without_writable_roots[None]` | direct-call unit | unchanged codex-ops client test; calls the client with an injected runner |
| `codex-ops/test_client.py::test_read_only_network_grants_search_and_network_without_writable_roots[t-1]` | direct-call unit | unchanged codex-ops client test; calls the client with an injected runner |
| `codex-ops/test_client.py::test_report_is_an_error_line_and_a_next_line` | direct-call unit | unchanged codex-ops client test; calls the client with an injected runner |
| `codex-ops/test_client.py::test_run_exec_owns_the_process` | direct-call unit | unchanged codex-ops client test; calls the client with an injected runner |
| `codex-ops/test_client.py::test_run_exec_resume_runs_in_cwd` | direct-call unit | unchanged codex-ops client test; calls the client with an injected runner |
| `codex-ops/test_client.py::test_run_exec_timeout_is_a_kind` | direct-call unit | unchanged codex-ops client test; calls the client with an injected runner |
| `codex-ops/test_client.py::test_strict_schema_hardens_every_object_without_mutating` | direct-call unit | unchanged codex-ops client test; calls the client with an injected runner |
| `codex-ops/test_client.py::test_strict_schema_makes_optional_fields_nullable_and_walks_defs` | direct-call unit | unchanged codex-ops client test; calls the client with an injected runner |
| `codex-ops/test_client.py::test_strict_schema_refuses_what_structured_outputs_refuses` | direct-call unit | unchanged codex-ops client test; calls the client with an injected runner |
| `codex-ops/test_client.py::test_the_compaction_pin_sits_under_the_reachable_ceiling` | direct-call unit | unchanged codex-ops client test; calls the client with an injected runner |
| `codex-ops/test_client.py::test_tui_args_bypass_with_depth0` | direct-call unit | unchanged codex-ops client test; calls the client with an injected runner |
| `codex-ops/test_client.py::test_tui_args_turn_the_update_prompt_off` | direct-call unit | unchanged codex-ops client test; calls the client with an injected runner |
| `codex-ops/test_client.py::test_tui_effort_is_high_while_exec_stays_medium` | direct-call unit | unchanged codex-ops client test; calls the client with an injected runner |
| `codex-ops/test_client.py::test_update_does_nothing_when_current_and_admitted` | direct-call unit | unchanged codex-ops client test; calls the client with an injected runner |
| `codex-ops/test_client.py::test_update_skips_a_codex_brew_did_not_install` | direct-call unit | unchanged codex-ops client test; calls the client with an injected runner |
| `codex-ops/test_client.py::test_update_upgrades_then_admits_through_the_live_suite` | direct-call unit | unchanged codex-ops client test; calls the client with an injected runner |
| `test_cleanup.py::CleanupTests::test_cleanup_close_failed` | direct-call unit | `F.call` / direct function call |
| `test_cleanup.py::CleanupTests::test_cleanup_dry_run_closes_nothing` | direct-call unit | `F.call` / direct function call |
| `test_cleanup.py::CleanupTests::test_cleanup_one_gone_one_closed` | direct-call unit | `F.call` / direct function call |
| `test_cleanup.py::CleanupTests::test_cleanup_refuses_self_tab` | direct-call unit | `F.call` / direct function call |
| `test_common.py::CommonTests::test_common_help_without_env` | direct-call unit | `F.call` / direct function call |
| `test_common.py::CommonTests::test_common_not_in_herdr` | real-process test | exit status 1 and one stdout JSON line of each of five CLIs started with HERDR_ENV unset |
| `test_common.py::OutputCapTests::test_detail_oserror_does_not_crash_emit` | direct-call unit | `F.call` / direct function call |
| `test_common.py::OutputCapTests::test_fallback_detail_and_adversarial_many_fields` | direct-call unit | `F.call` / direct function call |
| `test_common.py::OutputCapTests::test_hook_self_contained_and_bounded` | real-process test | the hook starts under `python3 -I` with no package path, and its stdout stays within the byte cap |
| `test_common.py::OutputCapTests::test_huge_writer_and_explain_preserve_recipe_fields` | direct-call unit | `F.call` / direct function call |
| `test_deliver.py::DeferredStartTests::test_an_existing_launch_script_is_never_overwritten` | direct-call unit | `F.call` / direct function call |
| `test_deliver.py::DeferredStartTests::test_blocked_launch_is_reported_blocked_and_not_renamed` | direct-call unit | `F.call` / direct function call |
| `test_deliver.py::DeferredStartTests::test_blocked_launch_stays_blocked_with_a_fresh_report` | direct-call unit | `F.call` / direct function call |
| `test_deliver.py::DeferredStartTests::test_codex_queue_launch_oserror_is_transient` | direct-call unit | `F.call` / direct function call |
| `test_deliver.py::DeferredStartTests::test_codex_start_is_recorded_before_the_thread_lookup` | real-process test | a real SIGINT interrupts a deliver process in the thread lookup; a fresh process then reads what was persisted |
| `test_deliver.py::DeferredStartTests::test_codex_thread_is_recorded_and_later_prompts_are_queued_not_typed` | direct-call unit | `F.call` / direct function call |
| `test_deliver.py::DeferredStartTests::test_failed_codex_queue_keeps_the_counted_recovery_path` | direct-call unit | `F.call` / direct function call |
| `test_deliver.py::DeferredStartTests::test_fake_herdr_refuses_what_herdr_refuses` | direct-call unit | `F.call` / direct function call |
| `test_deliver.py::DeferredStartTests::test_gone_pane_with_a_fresh_report_confirms_the_launch_by_its_report` | direct-call unit | `F.call` / direct function call |
| `test_deliver.py::DeferredStartTests::test_herdr_transport_failure_after_the_launch_yields_to_a_fresh_report` | direct-call unit | `F.call` / direct function call |
| `test_deliver.py::DeferredStartTests::test_identity_lost_across_the_rename_is_confirmed_by_a_fresh_report` | direct-call unit | `F.call` / direct function call |
| `test_deliver.py::DeferredStartTests::test_intent_is_recorded_before_the_launch_is_typed` | direct-call unit | `F.call` / direct function call |
| `test_deliver.py::DeferredStartTests::test_launch_herdr_does_not_recognise_is_launched_unregistered` | direct-call unit | `F.call` / direct function call |
| `test_deliver.py::DeferredStartTests::test_launch_into_a_gone_pane_reports_the_worker_gone` | direct-call unit | `F.call` / direct function call |
| `test_deliver.py::DeferredStartTests::test_launch_runs_a_private_script_and_is_confirmed_by_its_process` | real-process test | deliver.py and the fake herdr run as real processes; the fake reads the launch script from the path in the `pane run` argv deliver sent and shlex-parses its `exec` line, without executing it, then answers process-info with that argv as pid 4242 |
| `test_deliver.py::DeferredStartTests::test_launch_whose_identity_changes_across_the_rename_is_launched_unregistered` | direct-call unit | `F.call` / direct function call |
| `test_deliver.py::DeferredStartTests::test_launch_whose_pane_goes_away_is_confirmed_by_a_fresh_report_and_died_without_one` | direct-call unit | `F.call` / direct function call |
| `test_deliver.py::DeferredStartTests::test_launched_agent_already_idle_is_never_prompted_again` | direct-call unit | `F.call` / direct function call |
| `test_deliver.py::DeferredStartTests::test_multiline_brief_reaches_the_worker_through_a_launch_line_herdr_accepts` | direct-call unit | `F.call` / direct function call |
| `test_deliver.py::DeferredStartTests::test_older_same_kind_agent_is_not_this_launch` | direct-call unit | `F.call` / direct function call |
| `test_deliver.py::DeferredStartTests::test_refused_pane_run_keeps_herdrs_verdict_and_is_never_sent_again` | direct-call unit | `F.call` / direct function call |
| `test_deliver.py::DeferredStartTests::test_report_written_since_the_launch_confirms_it_without_a_process` | direct-call unit | `F.call` / direct function call |
| `test_deliver.py::DeferredStartTests::test_rerun_after_a_rejected_identity_never_launches_again` | real-process test | each rerun is a fresh deliver process that knows only the ledger on disk (no carried state) |
| `test_deliver.py::DeferredStartTests::test_rerun_after_submitted_never_runs_the_launch_again` | real-process test | each rerun is a fresh deliver process that knows only the ledger on disk (no carried state) |
| `test_deliver.py::DeferredStartTests::test_rerun_on_a_submitted_entry_in_a_gone_pane_is_confirmed_by_a_fresh_report` | direct-call unit | `F.call` / direct function call |
| `test_deliver.py::DeferredStartTests::test_script_quotes_every_element_and_refuses_nul` | real-process test | /bin/sh executes the generated script and the exec'd argv matches element for element |
| `test_deliver.py::DeferredStartTests::test_status_only_change_with_an_old_report_is_refused` | direct-call unit | `F.call` / direct function call |
| `test_deliver.py::DeferredStartTests::test_unregistered_launch_whose_process_is_gone_is_confirmed_by_a_fresh_report` | direct-call unit | `F.call` / direct function call |
| `test_deliver.py::DeliverTests::test_deliver_blocked` | direct-call unit | `F.call` / direct function call |
| `test_deliver.py::DeliverTests::test_deliver_never_passes_wait_flag` | direct-call unit | `F.call` / direct function call |
| `test_deliver.py::DeliverTests::test_deliver_ok_single_prompt` | direct-call unit | `F.call` / direct function call |
| `test_deliver.py::DeliverTests::test_deliver_stalled_after_two_prompts` | direct-call unit | `F.call` / direct function call |
| `test_deliver.py::DeliverTests::test_finished_pane_confirms_new_attempt_status_without_leaving_done` | direct-call unit | `F.call` / direct function call |
| `test_deliver.py::DeliverTests::test_finished_pane_old_status_cannot_confirm_delivery` | direct-call unit | `F.call` / direct function call |
| `test_deliver.py::DeliverTests::test_get_branches_never_duplicate_an_active_task` | direct-call unit | `F.call` / direct function call |
| `test_deliver.py::DeliverTests::test_get_failure_does_not_resend` | direct-call unit | `F.call` / direct function call |
| `test_deliver.py::DeliverTests::test_idle_or_ready_allows_one_resend` | direct-call unit | `F.call` / direct function call |
| `test_deliver.py::DeliverTests::test_prior_done_get_observes_status_change` | direct-call unit | `F.call` / direct function call |
| `test_deliver.py::DeliverTests::test_prior_done_still_done_is_unconfirmed_without_resend` | direct-call unit | `F.call` / direct function call |
| `test_deliver.py::DeliverTests::test_prior_done_then_working_is_delivered` | direct-call unit | `F.call` / direct function call |
| `test_deliver.py::DeliverTests::test_prior_get_failure_sends_nothing` | direct-call unit | `F.call` / direct function call |
| `test_deliver.py::DeliverTests::test_prior_reports_require_writer_task_before_any_herdr_call` | direct-call unit | `F.call` / direct function call |
| `test_deliver.py::DeliverTests::test_prompt_refusal_recoverability_is_declared_by_delivery` | direct-call unit | `F.call` / direct function call |
| `test_deliver.py::DeliverTests::test_prompt_timeout_bounds_the_prompt_call_only` | real-process test | a real herdr child is killed at the prompt timeout (subprocess.run timeout), not the whole deliver |
| `test_deliver.py::DeliverTests::test_prompt_timeout_default_and_measurement` | direct-call unit | `F.call` / direct function call |
| `test_deliver.py::DeliverTests::test_prompt_timeout_refuses_non_positive` | direct-call unit | `F.call` / direct function call |
| `test_deliver.py::DeliverTests::test_task_envelope_and_raw_file` | direct-call unit | `F.call` / direct function call |
| `test_deliver.py::DeliverTests::test_task_requires_absolute_report_before_prompt` | direct-call unit | `F.call` / direct function call |
| `test_deliver.py::DeliverTests::test_terminal_ledger_refusals_are_marked_nonrecoverable_before_send` | direct-call unit | `F.call` / direct function call |
| `test_deliver.py::DeliverTests::test_wait_done_confirms_delivery` | direct-call unit | `F.call` / direct function call |
| `test_deliver.py::DeliverTests::test_writer_prior_reports_are_saved_and_sent_in_order` | direct-call unit | `F.call` / direct function call |
| `test_deliver.py::ReviewerDeliveryTests::test_argument_rules` | direct-call unit | `F.call` / direct function call |
| `test_deliver.py::ReviewerDeliveryTests::test_brief` | direct-call unit | `F.call` / direct function call |
| `test_deliver.py::ReviewerDeliveryTests::test_delivers_reviewer_task` | direct-call unit | `F.call` / direct function call |
| `test_deny_herdr_commands.py::DenyHerdrCommandsTests::test_everything_else_passes` | direct-call unit | `F.call` / direct function call |
| `test_deny_herdr_commands.py::DenyHerdrCommandsTests::test_malformed_input_passes` | real-process test | the hook process given non-JSON stdin exits 0 with no output |
| `test_deny_herdr_commands.py::DenyHerdrCommandsTests::test_the_hook_output_is_a_deny_decision_with_the_move` | real-process test | the hook as Claude Code runs it: JSON on stdin, decision bytes on stdout, exit status |
| `test_deny_herdr_commands.py::DenyHerdrCommandsTests::test_the_never_list_is_refused` | direct-call unit | `F.call` / direct function call |
| `test_flags.py::FlagsTests::test_flags_claude_args_empty` | direct-call unit | `F.call` / direct function call |
| `test_flags.py::FlagsTests::test_flags_codex_args_depth0_and_bypass` | direct-call unit | `F.call` / direct function call |
| `test_flags.py::FlagsTests::test_flags_codex_refusal_propagates` | direct-call unit | `F.call` / direct function call |
| `test_flags.py::FlagsTests::test_flags_codex_rejects_model_or_effort_changes` | direct-call unit | `F.call` / direct function call |
| `test_flags.py::FlagsTests::test_flags_codex_tui_effort_pinned` | direct-call unit | `F.call` / direct function call |
| `test_flags.py::FlagsTests::test_flags_codex_tui_effort_refuses_other_levels` | direct-call unit | `F.call` / direct function call |
| `test_flags.py::FlagsTests::test_flags_other_kind` | direct-call unit | `F.call` / direct function call |
| `test_next.py::NextTests::test_a_refusal_outside_herdr_carries_next` | real-process test | a CLI process outside herdr: exit status and the `next` field of its stdout line |
| `test_next.py::NextTests::test_a_usage_refusal_carries_next_at_exit_2` | real-process test | argparse usage refusal of a process: exit status 2 and its stdout line |
| `test_next.py::NextTests::test_an_unknown_code_gets_the_default_and_the_cap_keeps_next` | direct-call unit | `F.call` / direct function call |
| `test_next.py::NextTests::test_every_emitted_code_has_a_move` | direct-call unit | `F.call` / direct function call |
| `test_next.py::NextTests::test_every_move_fits_the_line_unshortened` | direct-call unit | `F.call` / direct function call |
| `test_pending.py::DenyDelegationTests::test_denies_and_names_tool` | real-process test | the deny_delegation hook process: stdin JSON in, deny decision on stdout |
| `test_pending.py::DenyDelegationTests::test_denies_on_unreadable_input` | real-process test | the deny_delegation hook process on unreadable stdin |
| `test_pending.py::DenyDelegationTests::test_skill_frontmatter_declares_the_hook` | direct-call unit | `F.call` / direct function call |
| `test_pending.py::PendingTests::test_cleanup_dry_run_leaves_no_mark` | direct-call unit | `F.call` / direct function call |
| `test_pending.py::PendingTests::test_cleanup_marks_ledger_cleaned` | direct-call unit | `F.call` / direct function call |
| `test_pending.py::PendingTests::test_lists_uncleaned_runs_with_status` | direct-call unit | `F.call` / direct function call |
| `test_pending.py::PendingTests::test_outside_herdr_skips_tab_check` | direct-call unit | `F.call` / direct function call |
| `test_pending.py::SpawnReportTests::test_relative_report_refused` | direct-call unit | `F.call` / direct function call |
| `test_pending.py::SpawnReportTests::test_report_recorded` | direct-call unit | `F.call` / direct function call |
| `test_pin_check.py::PinCheckTests::test_pin_check_generation_mismatch` | direct-call unit | `F.call` / direct function call |
| `test_pin_check.py::PinCheckTests::test_pin_check_match` | real-process test | pin_check as a process calls the fake herdr binary and the AF_UNIX socket from its own process |
| `test_pin_check.py::PinCheckTests::test_pin_check_server_down` | direct-call unit | `F.call` / direct function call |
| `test_pin_check.py::PinCheckTests::test_pin_check_version_mismatch` | direct-call unit | `F.call` / direct function call |
| `test_review_summary.py::RefusedSampleTests::test_checks_with_parenthesised_qualifiers` | direct-call unit | `F.call` / direct function call |
| `test_review_summary.py::RefusedSampleTests::test_checks_with_qualifier_on_first_token` | direct-call unit | `F.call` / direct function call |
| `test_review_summary.py::RefusedSampleTests::test_finding_citing_a_bare_commit` | direct-call unit | `F.call` / direct function call |
| `test_review_summary.py::RefusedSampleTests::test_finding_with_colon_severity` | direct-call unit | `F.call` / direct function call |
| `test_review_summary.py::RefusedSampleTests::test_finding_without_brackets_or_line` | direct-call unit | `F.call` / direct function call |
| `test_review_summary.py::RefusedSampleTests::test_protocol_example_parses` | direct-call unit | `F.call` / direct function call |
| `test_review_summary.py::RefusedSampleTests::test_still_malformed_after_protocol_change` | direct-call unit | `F.call` / direct function call |
| `test_review_summary.py::RefusedSampleTests::test_writer_report_given_as_review` | direct-call unit | `F.call` / direct function call |
| `test_review_summary.py::ReviewSummaryTests::test_byte_boundary_and_complete_large_envelope` | real-process test | the 4096-byte bound holds on the bytes the process writes to stdout |
| `test_review_summary.py::ReviewSummaryTests::test_malformed` | direct-call unit | `F.call` / direct function call |
| `test_review_summary.py::ReviewSummaryTests::test_oversized_does_not_echo_body` | direct-call unit | `F.call` / direct function call |
| `test_review_summary.py::ReviewSummaryTests::test_unreadable` | direct-call unit | `F.call` / direct function call |
| `test_review_summary.py::ReviewSummaryTests::test_valid` | real-process test | the envelope is exactly one line on the process's stdout |
| `test_review_summary.py::ReviewSummaryTests::test_verdicts_and_no_checks_or_findings` | direct-call unit | `F.call` / direct function call |
| `test_review_summary.py::ThemeTests::test_cli_validates_against_registry` | direct-call unit | `F.call` / direct function call |
| `test_review_summary.py::ThemeTests::test_missing_unknown_malformed_and_duplicate_links_refused` | direct-call unit | `F.call` / direct function call |
| `test_review_summary.py::ThemeTests::test_valid_link_and_absent_link` | direct-call unit | `F.call` / direct function call |
| `test_round.py::RoundTests::test_answer_record_allows_resume_with_zero_receipts_at_both_crash_boundaries` | real-process test | a deliver process exits abruptly (os._exit) at each answer crash boundary; round.py then resumes as a fresh process from what is on disk |
| `test_round.py::RoundTests::test_branch_refusal_before_any_spawn` | direct-call unit | `F.call` / direct function call |
| `test_round.py::RoundTests::test_changes_then_revision_task_fresh_attempts_and_prior` | direct-call unit | `F.call` / direct function call |
| `test_round.py::RoundTests::test_claude_writer_codex_reviewer_and_no_same_family_flag` | direct-call unit | `F.call` / direct function call |
| `test_round.py::RoundTests::test_completed_review_recovery_never_replays_either_worker` | direct-call unit | `F.call` / direct function call |
| `test_round.py::RoundTests::test_completed_worker_never_replayed_at_any_recovery_entry` | direct-call unit | `F.call` / direct function call |
| `test_round.py::RoundTests::test_controller_lost_after_send_waits_without_redelivery` | direct-call unit | `F.call` / direct function call |
| `test_round.py::RoundTests::test_died_round_retry_resends_recorded_answer_same_id_without_receipts` | direct-call unit | `F.call` / direct function call |
| `test_round.py::RoundTests::test_died_state_refuses_resume_even_with_exit_twelve_and_counts_retry` | direct-call unit | `F.call` / direct function call |
| `test_round.py::RoundTests::test_died_writer_gets_one_fresh_attempt_on_same_round` | direct-call unit | `F.call` / direct function call |
| `test_round.py::RoundTests::test_failed_retry_is_exhausted_and_accepts_neither_recovery_flag` | direct-call unit | `F.call` / direct function call |
| `test_round.py::RoundTests::test_failure_after_answered_resume_has_the_counted_retry_path` | direct-call unit | `F.call` / direct function call |
| `test_round.py::RoundTests::test_gone_unfinished_worker_dies_on_resume_then_gets_counted_replacement` | direct-call unit | `F.call` / direct function call |
| `test_round.py::RoundTests::test_interrupted_round_never_resumes_and_second_interruption_exhausts` | direct-call unit | `F.call` / direct function call |
| `test_round.py::RoundTests::test_living_unfinished_worker_replays_from_each_retry_stage` | direct-call unit | `F.call` / direct function call |
| `test_round.py::RoundTests::test_malformed_legacy_history_is_json_refusal_before_spawn` | direct-call unit | `F.call` / direct function call |
| `test_round.py::RoundTests::test_missing_or_corrupt_round_record_has_persistent_terminal_stop` | direct-call unit | `F.call` / direct function call |
| `test_round.py::RoundTests::test_names_differ_across_lanes` | direct-call unit | `F.call` / direct function call |
| `test_round.py::RoundTests::test_needs_decision_requires_matching_answer_record_not_receipt_or_exit_code` | direct-call unit | `F.call` / direct function call |
| `test_round.py::RoundTests::test_ok_round_and_opposite_reviewer` | real-process test | the spine: round.py and every child script (spawn, deliver, wait_any, cleanup) and the fake herdr as real processes |
| `test_round.py::RoundTests::test_process_died_at_reviewer_retries_same_record_and_retains_writer` | direct-call unit | `F.call` / direct function call |
| `test_round.py::RoundTests::test_question_surfaces_without_reviewer_or_cleanup_or_answer` | direct-call unit | `F.call` / direct function call |
| `test_round.py::RoundTests::test_recovery_reads_new_question_revision_before_replaying_old_answer` | direct-call unit | `F.call` / direct function call |
| `test_round.py::RoundTests::test_replacement_retry_includes_original_answer_id_and_exact_text` | direct-call unit | `F.call` / direct function call |
| `test_round.py::RoundTests::test_resume_question_reuses_attempt_and_retains_chain` | direct-call unit | `F.call` / direct function call |
| `test_round.py::RoundTests::test_retry_allocated_round_before_ledger_exists` | direct-call unit | `F.call` / direct function call |
| `test_round.py::RoundTests::test_retry_from_spawn_closes_all_recorded_tabs_before_respawn` | direct-call unit | `F.call` / direct function call |
| `test_round.py::RoundTests::test_reviewer_kind_flag_is_refused_with_json_exit_two` | direct-call unit | `F.call` / direct function call |
| `test_round.py::RoundTests::test_reviewer_question_and_malformed_review` | direct-call unit | `F.call` / direct function call |
| `test_round.py::RoundTests::test_reviewer_wait_uses_writer_cutoff_and_ignores_writer_terminal_event` | direct-call unit | `F.call` / direct function call |
| `test_round.py::RoundTests::test_row_briefs_and_missing_nonopen_or_wrong_unit_refused` | direct-call unit | `F.call` / direct function call |
| `test_round.py::RoundTests::test_semantic_repeat_at_different_location_and_all_earlier_ids` | direct-call unit | `F.call` / direct function call |
| `test_round.py::RoundTests::test_terminal_delivery_refusals_are_not_exit_twelve` | direct-call unit | `F.call` / direct function call |
| `test_round.py::RoundTests::test_terminal_ledger_refusals_are_persisted_and_cannot_recover` | direct-call unit | `F.call` / direct function call |
| `test_round.py::RoundTests::test_timeout_retries_once_without_spending_round` | direct-call unit | `F.call` / direct function call |
| `test_round.py::RoundTests::test_unconfirmed_answer_closes_question_and_reaches_next_brief` | direct-call unit | `F.call` / direct function call |
| `test_round.py::RoundTests::test_unconfirmed_brief_uses_counted_retry_without_resending` | direct-call unit | `F.call` / direct function call |
| `test_round.py::RoundTests::test_unknown_repeat_id_refused` | direct-call unit | `F.call` / direct function call |
| `test_round.py::RoundTests::test_worker_blocked_question_can_retry_without_replaying_retired_questions` | direct-call unit | `F.call` / direct function call |
| `test_smoke_live.py::CheckWriterTests::test_base_repo_ignores_data` | direct-call unit | `F.call` / direct function call |
| `test_smoke_live.py::CheckWriterTests::test_committed_input_passes` | direct-call unit | `F.call` / direct function call |
| `test_smoke_live.py::CheckWriterTests::test_main_tree_touched_fails` | direct-call unit | `F.call` / direct function call |
| `test_smoke_live.py::CheckWriterTests::test_no_commit_fails` | direct-call unit | `F.call` / direct function call |
| `test_smoke_live.py::CheckWriterTests::test_wrong_content_and_missing_link_fail` | direct-call unit | `F.call` / direct function call |
| `test_smoke_live.py::FixedSmokeRepoTests::test_default_created_once_and_reused` | direct-call unit | `F.call` / direct function call |
| `test_smoke_live.py::FixedSmokeRepoTests::test_env_override_and_flag_wins` | direct-call unit | `F.call` / direct function call |
| `test_smoke_live.py::FixedSmokeRepoTests::test_refuses_leftover_branches_and_names_them` | direct-call unit | `F.call` / direct function call |
| `test_smoke_live.py::FixedSmokeRepoTests::test_refuses_non_git_path` | direct-call unit | `F.call` / direct function call |
| `test_smoke_live.py::FixedSmokeRepoTests::test_refuses_repo_inside_output_before_cleanup` | direct-call unit | `F.call` / direct function call |
| `test_smoke_live.py::FixedSmokeRepoTests::test_refuses_unmarked_git_root_without_touching_it` | direct-call unit | `F.call` / direct function call |
| `test_smoke_live.py::FixedSmokeRepoTests::test_requires_clean_main` | direct-call unit | `F.call` / direct function call |
| `test_smoke_live.py::FixedSmokeRepoTests::test_requires_root_even_with_nested_marker` | direct-call unit | `F.call` / direct function call |
| `test_smoke_live.py::FixedSmokeRepoTests::test_trust_setup_leaves_one_reader_and_never_sends_keys` | real-process test | the tool's stdout is one line, read from outside the process |
| `test_smoke_live.py::FixedSmokeRepoTests::test_trust_setup_requires_live_opt_in` | direct-call unit | `F.call` / direct function call |
| `test_smoke_live.py::FixedSmokeRepoTests::test_writer_startup_blocks_report_trust_and_clean_up` | direct-call unit | `F.call` / direct function call |
| `test_smoke_live.py::SmokeDiagnosticsTests::test_blocked_diagnostics_include_visible_when_recent_refused` | direct-call unit | `F.call` / direct function call |
| `test_smoke_live.py::SmokeDiagnosticsTests::test_smoke_defaults_and_optional_model_forwarding` | direct-call unit | `F.call` / direct function call |
| `test_smoke_live.py::SmokeDiagnosticsTests::test_smoke_reads_full_overflow_record` | direct-call unit | `F.call` / direct function call |
| `test_smoke_live.py::SmokeDiagnosticsTests::test_step_sets_trace_for_deliver_and_pin_check` | real-process test | smoke_live.step starts each script as a process with HERDR_OPS_TRACE in its env, and the child writes the trace |
| `test_smoke_live.py::SmokeDiagnosticsTests::test_trust_setup_names_are_valid_and_unique_with_uppercase_temp_suffixes` | direct-call unit | `F.call` / direct function call |
| `test_spawn.py::SpawnTests::test_argv_prompt_kinds_defer_the_start_to_deliver` | direct-call unit | `F.call` / direct function call |
| `test_spawn.py::SpawnTests::test_environment_confirmed_before_start_and_values_never_recorded` | real-process test | env values cross argv into a real shell's environment; neither process stdout nor stderr carries them |
| `test_spawn.py::SpawnTests::test_environment_refuses_credentials_and_bad_keys_before_allocation` | direct-call unit | `F.call` / direct function call |
| `test_spawn.py::SpawnTests::test_export_ack_without_marker_never_starts` | direct-call unit | `F.call` / direct function call |
| `test_spawn.py::SpawnTests::test_failed_start_leaves_only_ledger_tab_for_cleanup` | direct-call unit | `F.call` / direct function call |
| `test_spawn.py::SpawnTests::test_name_not_found_is_normalized_without_hidden_tab_retry` | direct-call unit | `F.call` / direct function call |
| `test_spawn.py::SpawnTests::test_spawn_argument_refusals_create_nothing` | direct-call unit | `F.call` / direct function call |
| `test_spawn.py::SpawnTests::test_spawn_busy_eight_times_timeout` | direct-call unit | `F.call` / direct function call |
| `test_spawn.py::SpawnTests::test_spawn_busy_twice_then_ok` | direct-call unit | `F.call` / direct function call |
| `test_spawn.py::SpawnTests::test_spawn_codex_lands_on_the_pin` | direct-call unit | `F.call` / direct function call |
| `test_spawn.py::SpawnTests::test_spawn_codex_refusal_is_clean` | direct-call unit | `F.call` / direct function call |
| `test_spawn.py::SpawnTests::test_spawn_creates_ledger` | direct-call unit | `F.call` / direct function call |
| `test_spawn.py::SpawnTests::test_spawn_defaults_to_claude_without_model` | direct-call unit | `F.call` / direct function call |
| `test_spawn.py::SpawnTests::test_spawn_focus_rejected` | direct-call unit | `F.call` / direct function call |
| `test_spawn.py::SpawnTests::test_spawn_from_pane_rejected` | direct-call unit | `F.call` / direct function call |
| `test_spawn.py::SpawnTests::test_spawn_occupied` | direct-call unit | `F.call` / direct function call |
| `test_spawn.py::SpawnTests::test_spawn_raw_argv_is_unchanged` | direct-call unit | `F.call` / direct function call |
| `test_spawn.py::SpawnTests::test_spawn_shell_foreground_keeps_retrying` | direct-call unit | `F.call` / direct function call |
| `test_spawn.py::SpawnTests::test_start_failure_marks_failed_for_waiter` | direct-call unit | `F.call` / direct function call |
| `test_spawn.py::SpawnTests::test_unconfirmed_environment_does_not_start_and_marks_failed` | direct-call unit | `F.call` / direct function call |
| `test_trace_measure.py::MeasureTests::test_aggregation_distributions` | direct-call unit | `F.call` / direct function call |
| `test_trace_measure.py::MeasureTests::test_large_trace_cap_cli` | real-process test | measure.py as a process: exit status and capped stdout on a large trace |
| `test_trace_measure.py::MeasureTests::test_percentiles` | direct-call unit | `F.call` / direct function call |
| `test_trace_measure.py::MeasureTests::test_runs_since_and_default_root` | direct-call unit | `F.call` / direct function call |
| `test_trace_measure.py::MeasureTests::test_skill_size` | direct-call unit | `F.call` / direct function call |
| `test_trace_measure.py::TraceTests::test_absent_env_and_no_anchor_produce_no_trace` | direct-call unit | `F.call` / direct function call |
| `test_trace_measure.py::TraceTests::test_busy_retry_sleep_and_name_not_found` | real-process test | sleep and retry rows recorded by a traced script process, including atexit flush |
| `test_trace_measure.py::TraceTests::test_oserror_is_silent` | direct-call unit | `F.call` / direct function call |
| `test_trace_measure.py::TraceTests::test_spawn_deliver_round_trace` | real-process test | trace rows written by script processes started with HERDR_OPS_TRACE |
| `test_trace_measure.py::TraceTests::test_stdout_bytes_and_exit_unchanged` | real-process test | tracing leaves a process's stdout bytes and exit status unchanged |
| `test_wait_any.py::AllocationTests::test_admission_skips_unrelated_unreadable_and_large_files` | direct-call unit | `F.call` / direct function call |
| `test_wait_any.py::AllocationTests::test_allocates_unique_attempt_report_status_and_brief_identity` | direct-call unit | `F.call` / direct function call |
| `test_wait_any.py::AllocationTests::test_authoritative_admission_failures_name_path` | direct-call unit | `F.call` / direct function call |
| `test_wait_any.py::AllocationTests::test_existing_final_report_refused_even_without_ledger` | direct-call unit | `F.call` / direct function call |
| `test_wait_any.py::AllocationTests::test_failed_tab_allocation_can_retry_with_reserved_ledger` | direct-call unit | `F.call` / direct function call |
| `test_wait_any.py::AllocationTests::test_git_failure_after_worktree_creation_keeps_writer` | direct-call unit | `F.call` / direct function call |
| `test_wait_any.py::AllocationTests::test_git_launch_failure_in_writer_and_reader_is_git_failed` | direct-call unit | `F.call` / direct function call |
| `test_wait_any.py::AllocationTests::test_legacy_marker_discovery_and_unreadable_named_ledger` | direct-call unit | `F.call` / direct function call |
| `test_wait_any.py::AllocationTests::test_local_failures_after_creation_keep_resources` | direct-call unit | `F.call` / direct function call |
| `test_wait_any.py::AllocationTests::test_marker_brief_invalid_utf8_and_wrong_shape_do_not_veto_spawn` | direct-call unit | `F.call` / direct function call |
| `test_wait_any.py::AllocationTests::test_marker_only_full_read_failure_is_skipped` | direct-call unit | `F.call` / direct function call |
| `test_wait_any.py::AllocationTests::test_owner_record_protects_non_json_ledger_names` | direct-call unit | `F.call` / direct function call |
| `test_wait_any.py::AllocationTests::test_second_ledger_refused_before_wait_and_legacy_directory_adopted` | direct-call unit | `F.call` / direct function call |
| `test_wait_any.py::AllocationTests::test_shared_report_and_cross_channel_alias_refused_before_tab` | direct-call unit | `F.call` / direct function call |
| `test_wait_any.py::AllocationTests::test_start_launch_oserror_keeps_created_pane_and_writer` | real-process test | the fake binary loses its execute bit between two real execs in one spawn process |
| `test_wait_any.py::AllocationTests::test_tab_launch_oserror_is_herdr_error` | real-process test | a non-executable fake binary makes the real exec fail at tab creation |
| `test_wait_any.py::AllocationTests::test_writer_wait_ack_then_reviewer_ledger_refused_at_spawn` | direct-call unit | `F.call` / direct function call |
| `test_wait_any.py::RunTests::test_abandoned_start_expires_after_created_at` | direct-call unit | `F.call` / direct function call |
| `test_wait_any.py::RunTests::test_acked_open_question_is_immediately_reconciled_without_timeout` | direct-call unit | `F.call` / direct function call |
| `test_wait_any.py::RunTests::test_backend_error_does_not_hide_other_worker` | direct-call unit | `F.call` / direct function call |
| `test_wait_any.py::RunTests::test_bad_ack_cannot_consume_future_events` | direct-call unit | `F.call` / direct function call |
| `test_wait_any.py::RunTests::test_compaction_fresh_process_replays_questions_after_ack_and_report` | real-process test | every wait is a fresh process holding nothing but the files |
| `test_wait_any.py::RunTests::test_controller_death_before_send_or_before_receipt_recovers_with_zero_receipts` | real-process test | a controller process dies (os._exit) before send or before receipt; the replaying deliver is a fresh process that knows only the files |
| `test_wait_any.py::RunTests::test_event_during_handling_replays_old_and_new_ack_only_old` | direct-call unit | `F.call` / direct function call |
| `test_wait_any.py::RunTests::test_failed_overflow_keeps_events_unacked` | direct-call unit | `F.call` / direct function call |
| `test_wait_any.py::RunTests::test_failed_spawn_emits_once_and_completes` | direct-call unit | `F.call` / direct function call |
| `test_wait_any.py::RunTests::test_identity_mismatch_is_usage_in_spawn_wait_and_deliver` | direct-call unit | `F.call` / direct function call |
| `test_wait_any.py::RunTests::test_invalid_key_refused_before_send_and_newer_revision_not_closed` | direct-call unit | `F.call` / direct function call |
| `test_wait_any.py::RunTests::test_journal_crash_recovery_at_each_publication_boundary` | real-process test | a waiter process dies (os._exit) at each publication boundary; a fresh waiter process replays exactly one id |
| `test_wait_any.py::RunTests::test_legacy_second_ledger_refuses_without_recovering_journal` | direct-call unit | `F.call` / direct function call |
| `test_wait_any.py::RunTests::test_missing_corrupt_and_unsupported_state_are_local_failures` | direct-call unit | `F.call` / direct function call |
| `test_wait_any.py::RunTests::test_new_status_precedes_pane_gone` | direct-call unit | `F.call` / direct function call |
| `test_wait_any.py::RunTests::test_old_answer_does_not_close_new_question_revision` | direct-call unit | `F.call` / direct function call |
| `test_wait_any.py::RunTests::test_overflow_retains_all_events_and_detail_not_overwritten` | direct-call unit | `F.call` / direct function call |
| `test_wait_any.py::RunTests::test_pane_observation_oserror_is_herdr_error` | real-process test | a non-executable fake binary makes the real exec fail (OSError from subprocess.run) |
| `test_wait_any.py::RunTests::test_partial_utf8_lines_and_replacement_cursor` | direct-call unit | `F.call` / direct function call |
| `test_wait_any.py::RunTests::test_pause_clears_on_positive_working` | direct-call unit | `F.call` / direct function call |
| `test_wait_any.py::RunTests::test_paused_suppresses_stall_until_activity` | direct-call unit | `F.call` / direct function call |
| `test_wait_any.py::RunTests::test_pending_disk_only_includes_cleaned_open_work_and_live_lock` | direct-call unit | `F.call` / direct function call |
| `test_wait_any.py::RunTests::test_pre_lifecycle_started_false_keeps_original_death_reading` | direct-call unit | `F.call` / direct function call |
| `test_wait_any.py::RunTests::test_receipt_write_failure_once_or_forever_never_reopens_answer` | direct-call unit | `F.call` / direct function call |
| `test_wait_any.py::RunTests::test_record_write_failure_sends_nothing` | direct-call unit | `F.call` / direct function call |
| `test_wait_any.py::RunTests::test_rejected_send_still_leaves_durable_answer` | direct-call unit | `F.call` / direct function call |
| `test_wait_any.py::RunTests::test_replay_keeps_id_and_exact_text_and_worker_acknowledges_once` | direct-call unit | `F.call` / direct function call |
| `test_wait_any.py::RunTests::test_replay_with_completed_report_never_observes_or_prompts_pane` | direct-call unit | `F.call` / direct function call |
| `test_wait_any.py::RunTests::test_replay_worker_disappearing_before_or_during_send_is_recoverable` | direct-call unit | `F.call` / direct function call |
| `test_wait_any.py::RunTests::test_replay_worker_reporting_during_get_or_send_finishes_without_confirmation_wait` | direct-call unit | `F.call` / direct function call |
| `test_wait_any.py::RunTests::test_report_precedes_status_and_never_drops_question` | direct-call unit | `F.call` / direct function call |
| `test_wait_any.py::RunTests::test_resolve_key_closes_only_one_and_ack_is_independent` | direct-call unit | `F.call` / direct function call |
| `test_wait_any.py::RunTests::test_resolve_key_reconciles_status_before_first_wait` | direct-call unit | `F.call` / direct function call |
| `test_wait_any.py::RunTests::test_running_agent_disappears` | direct-call unit | `F.call` / direct function call |
| `test_wait_any.py::RunTests::test_same_second_revisions_use_sequence_and_latest_text_is_idempotent` | direct-call unit | `F.call` / direct function call |
| `test_wait_any.py::RunTests::test_shrink_restarts_cursor_and_unkeyed_lines_have_distinct_keys` | direct-call unit | `F.call` / direct function call |
| `test_wait_any.py::RunTests::test_singleton_kill_reclaims_and_keeps_unacked_event` | real-process test | the waiter lock is held by another live process; SIGKILL of it releases the lock |
| `test_wait_any.py::RunTests::test_stall_nonterminal_once_per_episode_then_report` | direct-call unit | `F.call` / direct function call |
| `test_wait_any.py::RunTests::test_starting_not_found_then_running_report` | real-process test | spawn runs as its own process while the waiter reads the starting entry it published (cross-process visibility) |
| `test_wait_any.py::RunTests::test_two_reports_one_batch` | direct-call unit | `F.call` / direct function call |
| `test_wait_report.py::WaitReportTests::test_large_blocked_explain_saved_outside_stdout` | direct-call unit | `F.call` / direct function call |
| `test_wait_report.py::WaitReportTests::test_wait_report_blocked` | direct-call unit | `F.call` / direct function call |
| `test_wait_report.py::WaitReportTests::test_wait_report_created_file_is_unknown` | direct-call unit | `F.call` / direct function call |
| `test_wait_report.py::WaitReportTests::test_wait_report_died` | direct-call unit | `F.call` / direct function call |
| `test_wait_report.py::WaitReportTests::test_wait_report_done_held_is_protocol_violation` | removed: exact duplicate | subsumed by `test_wait_report.py::WaitReportTests::test_wait_report_protocol_violation_names_the_hold` (same fixture, same call, same two assertions, plus the hold-name assertion) |
| `test_wait_report.py::WaitReportTests::test_wait_report_file_appears` | direct-call unit | `F.call` / direct function call |
| `test_wait_report.py::WaitReportTests::test_wait_report_needs_decision_before_violation` | direct-call unit | `F.call` / direct function call |
| `test_wait_report.py::WaitReportTests::test_wait_report_no_deadline_keeps_waiting` | real-process test | only a caller's kill at its own timeout can show that the wait never ends |
| `test_wait_report.py::WaitReportTests::test_wait_report_no_deadline_still_returns_on_file` | direct-call unit | `F.call` / direct function call |
| `test_wait_report.py::WaitReportTests::test_wait_report_other_get_error` | direct-call unit | `F.call` / direct function call |
| `test_wait_report.py::WaitReportTests::test_wait_report_paused_only_is_still_violation` | direct-call unit | `F.call` / direct function call |
| `test_wait_report.py::WaitReportTests::test_wait_report_protocol_violation_names_the_hold` | direct-call unit | `F.call` / direct function call |
| `test_wait_report.py::WaitReportTests::test_wait_report_relative_path_rejected` | direct-call unit | `F.call` / direct function call |
| `test_wait_report.py::WaitReportTests::test_wait_report_report_wins_over_status` | direct-call unit | `F.call` / direct function call |
| `test_wait_report.py::WaitReportTests::test_wait_report_status_from_skips_answered` | direct-call unit | `F.call` / direct function call |
| `test_wait_report.py::WaitReportTests::test_wait_report_tmp_only_times_out` | direct-call unit | `F.call` / direct function call |
| `test_wait_report.py::WaitReportTests::test_wait_report_worker_blocked_line` | direct-call unit | `F.call` / direct function call |
| `test_worker_failure.py::AuxiliaryFailureTests::test_cleanup_failure_sites_preserve_normalized_observation` | direct-call unit | `F.call` / direct function call |
| `test_worker_failure.py::AuxiliaryFailureTests::test_diagnostic_get_disappearance_and_dead_status_share_normalization` | direct-call unit | `F.call` / direct function call |
| `test_worker_failure.py::AuxiliaryFailureTests::test_environment_send_and_read_disappearance_use_round_policy` | direct-call unit | `F.call` / direct function call |
| `test_worker_failure.py::AuxiliaryFailureTests::test_failed_start_and_start_deadline_events_share_policy` | direct-call unit | `F.call` / direct function call |
| `test_worker_failure.py::FailureRoundTests::test_disappearance_at_every_round_pane_entry_and_replacement` | direct-call unit | `F.call` / direct function call |
| `test_worker_failure.py::FailureRoundTests::test_recorded_answer_replacement_disappears_before_brief_for_both_roles` | direct-call unit | `F.call` / direct function call |
| `test_worker_failure.py::NormalizationTests::test_caller_bad_target_and_owned_worker_are_distinct` | direct-call unit | `F.call` / direct function call |
| `test_worker_failure.py::NormalizationTests::test_no_other_module_classifies_low_level_pane_failures_or_owns_stop_policy` | direct-call unit | `F.call` / direct function call |
| `test_worker_failure.py::NormalizationTests::test_transport_and_process_exit_normalize_before_policy` | direct-call unit | `F.call` / direct function call |
| `test_worktree.py::CleanupReviewTests::test_reader_wrote_is_reported` | direct-call unit | `F.call` / direct function call |
| `test_worktree.py::CleanupReviewTests::test_writer_reported_and_worktree_kept` | direct-call unit | `F.call` / direct function call |
| `test_worktree.py::SpawnWriteTests::test_allowlist_gitignore` | direct-call unit | `F.call` / direct function call |
| `test_worktree.py::SpawnWriteTests::test_farm_lane_adopted` | direct-call unit | `F.call` / direct function call |
| `test_worktree.py::SpawnWriteTests::test_farm_needs_lane` | direct-call unit | `F.call` / direct function call |
| `test_worktree.py::SpawnWriteTests::test_not_ignored_is_not_linked` | direct-call unit | `F.call` / direct function call |
| `test_worktree.py::SpawnWriteTests::test_reader_records_original_tree` | direct-call unit | `F.call` / direct function call |
| `test_worktree.py::SpawnWriteTests::test_tracked_marker_stays_and_children_link` | direct-call unit | `F.call` / direct function call |
| `test_worktree.py::SpawnWriteTests::test_vanished_start_keeps_writer_worktree_without_hidden_replacement` | direct-call unit | `F.call` / direct function call |
| `test_worktree.py::SpawnWriteTests::test_worktree_must_be_a_linked_worktree_of_this_repo` | direct-call unit | `F.call` / direct function call |
| `test_worktree.py::SpawnWriteTests::test_worktree_without_write` | direct-call unit | `F.call` / direct function call |
| `test_worktree.py::SpawnWriteTests::test_write_cuts_worktree_and_links_inputs` | direct-call unit | `F.call` / direct function call |
| `test_worktree.py::SpawnWriteTests::test_write_outside_git_refused_before_herdr` | direct-call unit | `F.call` / direct function call |
| `test_worktree.py::WorktreesTests::test_close_after_merge_keeps_inputs` | direct-call unit | `F.call` / direct function call |
| `test_worktree.py::WorktreesTests::test_close_refuses_non_deleg` | direct-call unit | `F.call` / direct function call |
| `test_worktree.py::WorktreesTests::test_discard_and_dirty` | direct-call unit | `F.call` / direct function call |
| `test_worktree.py::WorktreesTests::test_git_launch_failure_list_and_close_have_envelope` | direct-call unit | `F.call` / direct function call |
| `test_worktree.py::WorktreesTests::test_list_and_unmerged_refused` | direct-call unit | `F.call` / direct function call |

Cases added after the base:

| case | destination | where / boundary property |
| --- | --- | --- |
| `test_common.py::CommonTests::test_entry_points_outside_herdr_checks` | real-process test | pending.py and worktrees.py start as scripts: exit status and exactly one stdout line |
| `test_common.py::DirectCallStateTests::test_named_reset_matches_the_scripts_globals_and_import_time_settings` | direct-call unit | scans the scripts' `global`s and import-time environment reads against `F.RESET_COMMON` and `F.RESET_START` |
| `test_common.py::DirectCallStateTests::test_each_named_item_is_reset_for_the_call_and_given_back` | direct-call unit | `F.call` with a stubbed `main` that records each named item |
| `test_spawn.py::SpawnTests::test_revoked_codex_build_is_refused_on_the_next_call` | real-process test | two spawns as two processes: codex-ops caches an admitted build for a process's life, so only a new process probes the build revoked between them and refuses it (review 3:1, d-ah-20261011-111225) |
| `test_review_summary.py::ThemeTests::test_each_label_is_carried_beside_the_mark` | direct-call unit | `parse_report` carries left_behind, introduced and moved beside `same_theme_as`, and `left_behind` only for that label (t-ah-20261010-131009, d-ah-20261010-130955) |
| `test_review_summary.py::ThemeTests::test_a_mark_without_a_label_or_with_another_label_is_refused` | direct-call unit | `parse_report` refuses an unlabelled mark and any other label as malformed |
| `test_round.py::RoundTests::test_unlabelled_repeat_refused` | direct-call unit | `F.call`: round.py stops on review_summary's refusal of an unlabelled mark |
| `test_round.py::RoundTests::test_introduced_or_moved_repeat_goes_to_the_next_round` | direct-call unit | `F.call`: introduced and moved repeats keep their verdict exits and the next round starts |
| `test_round.py::RoundTests::test_first_left_behind_goes_to_orchestrator_second_to_owner` | direct-call unit | `F.call`: a first left_behind exits 14 and the next round is refused until `--approach-brief`; a second on the same item exits 13 and the next round is refused until `--owner-continue` (d-ah-20261013-124703) |
| `test_round.py::RoundLoopTests::test_no_round_after_the_first_spawns_a_writer` | direct-call unit | `F.call`: loop round 1 spawns a writer, closes its pane, then a fixing reviewer with `--write`; rounds after it (and a later directory under `--round-offset`) spawn only the reviewer |
| `test_round.py::RoundLoopTests::test_outside_check_order_material_and_tools` | direct-call unit | `F.call` with outside_check.py through the fake claude and ask binaries: bare Opus, then ChatGPT, alternating; the material carries row, decision, diff, changed files in full and calling and called files; the bare agent's argv grants web search and arXiv only and withholds GitHub |
| `test_round.py::RoundLoopTests::test_open_items_are_handed_to_the_next_reviewer_and_repeat_as_left_behind` | direct-call unit | `F.call`: outside findings, failing acceptance tests with output and unfixed findings reach the next reviewer's task; a handed test still failing is left_behind |
| `test_round.py::RoundLoopTests::test_incomplete_or_unreadable_outside_check_stops_without_spending_a_round` | direct-call unit | `F.call`: each incomplete or unreadable answer from either client stops the round as died, never as no findings, and `--retry` reruns only the check |
| `test_round.py::RoundLoopTests::test_done_only_on_one_clean_commit_with_no_finding_and_passing_acceptance` | direct-call unit | `F.call`: done needs one commit with a complete check, no finding, passing acceptance and no open item |
| `test_round.py::RoundLoopTests::test_round_state_persists_across_a_resumed_process` | real-process test | round.py runs as fresh processes (`F.run`); loop round, handed items and escalation are read back from disk |
| `test_round.py::RoundTests::test_row_quotation_and_reviewer_duty_reach_both_briefs` | direct-call unit | `F.call`: a row's `quote` (file and text) and the reviewer's duty to raise every change whose basis is not in it and every too-vague citation reach the writer's and reviewer's briefs; a row without one carries neither (d-ah-20261007-111159, row t-ah-20261011-130756) |
| `test_reviewer_fixes.py::ClientTransportTests::test_both_client_shapes_measure_the_returned_argv_and_environment` | direct-call unit | fake client modules for argv-prompt and prompt-file sends: the same oversized UTF-8 material fails with byte counts and NEXT under the explicitly injected argv shape, and reaches the fake runner whole under the file shape |
| `test_reviewer_fixes.py::ClientTransportTests::test_environment_can_exceed_the_limit_even_with_a_prompt_file` | direct-call unit | inherited environment bytes still count when the material is carried in a file; no process starts on overflow |
| `test_reviewer_fixes.py::ClientTransportTests::test_prompt_file_write_failure_is_an_incomplete_check` | direct-call unit | a refused prompt-file write is an incomplete outside check, never an uncaught filesystem exception |
| `test_reviewer_fixes.py::CompleteMaterialTests::test_changed_generic_client_collects_its_qualified_path_caller` | direct-call unit | changing a generic client.py collects an unchanged caller mentioning its qualified path and includes that caller in full |
| `test_reviewer_fixes.py::TransportTests::test_oversized_chatgpt_prompt_stops_with_counts_and_prompt_file_next` | direct-call unit | explicitly injected argv-prompt client: oversized material stops before send with counts and recovery guidance, independent of the installed client |
| `test_reviewer_fixes.py::TransportTests::test_real_shared_client_oversized_material_follows_its_transport` | direct-call unit | installed shared client through the fake ask process: oversized material blocks under legacy argv; under prompt-file it reaches the fake ask whole in a mode 0600 file and completes the round |

The fake ask reads `--prompt-file` when present and otherwise reads the argv
prompt. The material/order test verifies the resulting text in either shape.
Prompt-file environment overflow still stops before process start; NEXT directs
inspection of the returned argv and environment rather than waiting for a
shared-client change to land.

The direct-call reset scanner checks AST environment accesses, so recovery
guidance mentioning the environment is not mistaken for an import-time read.
