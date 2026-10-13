# grill-run suite scenarios

Every test id collected at b7b118af (`pytest --collect-only -q
skills/grill-run/scripts/tests tests/test_run_todo_done.py`) mapped to the test
that now holds its scenario and assertions (rows t-ah-20261010-185107 and
t-ah-20261010-122341, decision d-ah-20261009-144302). No base id was dropped or
merged: each is still collected under its own id, so the "now held by" column
reads "same id" throughout. The mode column says what changed in how the test
reaches its scenario; the assertions it makes about that scenario are the base
assertions, strengthened in places (noted).

## What changed, and what still proves the real wiring

- Template copy. `conftest.py` builds one template repository per session
  (`grill_harness.build_template`) and every Case copies it into its own
  directory; nothing mutable (repository, `.git`, receipts, locks, runtime
  state) is shared. The session fixture fingerprints the template and fails
  if any test wrote into it.
- In-process fakes (`case`). The scripted fakes have one source
  (`grill_harness.FAKE`). Under the `case` fixture they are answered through
  Runner's executor seam with invoke's ledger and cleanup contract, and the
  real `check_todo.py` and `new_todo.py` run their `main` in process. Git,
  the completion adapter, acceptance commands and every wrapper script stay
  real processes. A scripted sleep always runs as a real process under the
  real invoke, so no deadline is simulated or lowered.
- Process spines (`spine`). The same fakes as processes through the real
  invoke boundary, with process queue tools:
  `test_more_than_three_rounds_history_all_rules_and_ready` (seated, six
  rounds, both six-seat passes, READY),
  `test_owner_answer_allocates_new_round_preserves_stopped_records_and_findings`
  (owner wait, first pass, answered resume to READY),
  `test_prerequisite_admitted_by_reviewer_and_dependency_written_by_queue_script`,
  `test_stale_ready_exit_three_reaches_ready_with_stale_handoff`,
  `test_seat_checkpoint_matches_a_real_spine` (the emitting side),
  `test_whole_attempt_includes_malformed_output_parse_and_validation[False-round]`
  and `[True-subject]`, and the queue-integrity group
  (`test_any_queue_commit_fails_even_edit_then_revert`,
  `test_only_controller_committed_writes_move_queue_hash`,
  `test_queue_changed_during_owner_wait_never_becomes_baseline`,
  `test_queue_noop_write_does_not_move_committed_hash`,
  `test_committed_queue_hash_uses_exact_blob_bytes`,
  `test_invalid_queue_and_multiple_initial_rows_refused`).
  The two CLI tests and every `*_bounded` test run `run.py`'s `main` or a
  `run.py` child, whose Runner uses the real invoke, so their fakes and queue
  tools are processes too.
- Direct steps. A test whose scenario is one boundary (a round, a seat, a
  derivation, a completion) drives the controller step `run()` would take for
  it (`work_row`, `grill_harness.work`, `next_seat`) and asserts the state
  that step leaves (the row's status for the base's exit code), instead of
  running on through unrelated seats and readiness.
- Generated checkpoints. `grill_harness.seat_checkpoint` stores empty seat
  passes with the production `next_seat` (only the dispatch is answered in
  process and repeated read-only git queries observed once), so a seat test
  starts at its seat and a readiness test starts at its final head.
  `test_seat_checkpoint_matches_a_real_spine` proves it: state, runtime files
  and the twelve seat requests equal those a process spine emits, rebound for
  repository path, commit ids and the ledger's run id and clock. `[legacy]`
  runs a unit with no spec_ref; `[spec]` admits a spec_ref unit and resumes
  the process spine from a stored contract, and both sides must hold the
  admitted-spec bytes at the referenced hash.
- Deadlines. The role-deadline tests' descendants acknowledge their PID
  before their late write and a bounded poll proves every one gone, instead
  of sleeping past the late write; the marker-based descendant tests remain
  (`test_subprocess_deadline_kills_its_child_group`,
  `test_deadlines_leave_no_acceptance_or_adapter_descendants`,
  `test_chatgpt_inner_deadline_also_closes_cli_grandchildren`,
  `test_adapter_sigterm_unwind_is_never_an_outcome`). Budgets are unchanged.
- Inherited alarm. The contract acceptance bounds the run with an alarm
  inherited through `exec`. The autouse `grill_harness.inherited_alarm`
  fails any test here that cancels, re-arms, extends or catches SIGALRM, and
  puts the bound back; the timer must stay at or below its starting value less
  monotonic elapsed time. New tests, no base id:
  `test_alarm_guard_measures_the_timer_against_remaining_less_elapsed`
  checks that comparison, and
  `test_alarm_guard_fails_a_test_that_cancels_rearms_extends_or_catches_the_inherited_alarm`
  runs the guard under a real perl alarm. `conftest.py` reports a run in which
  the wall clock ran ahead of the monotonic clock: the machine slept, which
  stops the alarm and pytest's clock on macOS, and lets production's
  wall-clock step deadlines expire inside a step that slept.

<!-- table -->

Modes:

| mode | meaning |
| --- | --- |
| U | unchanged; no controller fakes |
| C | same body; template copy; fakes answered in process |
| S | process spine; same body; template copy |
| B | bounded run.py child; same body; template copy |
| D | drives the step that calls the boundary (work_row / work / next_seat) instead of run() to a stop |
| K | D plus a generated checkpoint (seat_checkpoint) for the stored seat passes |
| R | readiness from a generated checkpoint (rows worked, empty first pass and sweep) instead of replaying them |
| L | checkout fixture with code.txt instead of a Git Case |
| A | descendants acknowledge their PID; bounded poll proves them gone instead of a fixed sleep |

Base ids: 326 (collected at b7b118af). Every one is still collected under the same id; tests added: `test_seat_checkpoint_matches_a_real_spine[legacy]` and `[spec]`, `test_alarm_guard_fails_a_test_that_cancels_rearms_extends_or_catches_the_inherited_alarm`, `test_alarm_guard_measures_the_timer_against_remaining_less_elapsed` (four cases).

Tests added for the recurrence label (row t-ah-20261010-131009, decision
d-ah-20261010-130955), all mode D or a direct `Runner` method and no process
spine, each at most a few seconds:
`test_introduced_or_moved_repeat_goes_to_the_next_round[introduced]` and
`[moved]` (`work_row` to done over three in-process rounds),
`test_a_round_repeat_without_a_consistent_label_is_refused[unlabelled]`,
`[unknown-label]`, `[left-behind-without-exit-13]` and
`[exit-13-without-left-behind]` (`work_row`, one retry, then the owner),
`test_a_seat_finding_on_a_done_row_waits_only_when_left_behind[left_behind-waiting_owner]`,
`[introduced-open]` and `[moved-open]` (`derive_attempt`, one in-process derive),
`test_a_seat_theme_without_exactly_one_label_is_refused` (three cases,
`normalise_finding`). `test_semantic_repeat_stops_on_first_occurrence` (renamed for
row t-ah-20261013-124717, below),
`test_final_sweep_returning_defect_stops_immediately`,
`test_open_matching_finding_linked_not_duplicated` and
`test_acceptance_failure_output_is_carried_in_full` keep their ids; their marks
now carry `label="left_behind"`.

Test added for row t-ah-20261013-005623 (decision d-ah-20261011-135836):
`test_inspect_unit_does_not_read_its_callers_frame` (direct `inspect_unit`
calls, one scratch git repository, under a second): a caller holding a `queue`
in a repository that closes the lane lends nothing to inspect_unit, and
`lanes_at` on that queue's directory meets it.
`test_a_runner_judges_a_lane_dependency_in_the_repository_it_was_given` keeps
its id and now passes through `Runner.inspect`'s explicit `lanes=`.

| base test id | now held by | mode | process-level test proving the real wiring | note |
| --- | --- | --- | --- | --- |
| `test_run.py::test_each_unit_state_and_exit[BUSY-rows0-kw0]` | same id | U | — |  |
| `test_run.py::test_each_unit_state_and_exit[RUNNABLE-rows1-kw1]` | same id | U | — |  |
| `test_run.py::test_each_unit_state_and_exit[NEEDS_SEATS-rows2-kw2]` | same id | U | — |  |
| `test_run.py::test_each_unit_state_and_exit[WAITING_OWNER-rows3-kw3]` | same id | U | — |  |
| `test_run.py::test_each_unit_state_and_exit[BLOCKED-rows4-kw4]` | same id | U | — |  |
| `test_run.py::test_each_unit_state_and_exit[READY_TO_LAND-rows5-kw5]` | same id | U | — |  |
| `test_run.py::test_each_unit_state_and_exit[BLOCKED-rows6-kw6]` | same id | U | — |  |
| `test_run.py::test_all_colliding_precedence_pairs[rows0-kw0-BUSY]` | same id | U | — |  |
| `test_run.py::test_all_colliding_precedence_pairs[rows1-kw1-BUSY]` | same id | U | — |  |
| `test_run.py::test_all_colliding_precedence_pairs[rows2-kw2-BUSY]` | same id | U | — |  |
| `test_run.py::test_all_colliding_precedence_pairs[rows3-kw3-BUSY]` | same id | U | — |  |
| `test_run.py::test_all_colliding_precedence_pairs[rows4-kw4-BUSY]` | same id | U | — |  |
| `test_run.py::test_all_colliding_precedence_pairs[rows5-kw5-RUNNABLE]` | same id | U | — |  |
| `test_run.py::test_all_colliding_precedence_pairs[rows6-kw6-RUNNABLE]` | same id | U | — |  |
| `test_run.py::test_all_colliding_precedence_pairs[rows7-kw7-RUNNABLE]` | same id | U | — |  |
| `test_run.py::test_all_colliding_precedence_pairs[rows8-kw8-NEEDS_SEATS]` | same id | U | — |  |
| `test_run.py::test_all_colliding_precedence_pairs[rows9-kw9-WAITING_OWNER]` | same id | U | — |  |
| `test_run.py::test_all_colliding_precedence_pairs[rows10-kw10-BLOCKED]` | same id | U | — |  |
| `test_run.py::test_all_colliding_precedence_pairs[rows11-kw11-NEEDS_SEATS]` | same id | U | — |  |
| `test_run.py::test_wait_lists_every_question_and_block` | same id | U | — |  |
| `test_run.py::test_structural_dependencies_suppress_seats[rows0-unknown]` | same id | U | — |  |
| `test_run.py::test_structural_dependencies_suppress_seats[rows1-cycle]` | same id | U | — |  |
| `test_run.py::test_live_row_not_operable_and_priority_inherits_without_mutation` | same id | U | — |  |
| `test_run.py::test_readiness_requires_both_proofs[proof0]` | same id | U | — |  |
| `test_run.py::test_readiness_requires_both_proofs[proof1]` | same id | U | — |  |
| `test_run.py::test_stale_final_head_needs_a_new_sweep` | same id | U | — |  |
| `test_run.py::test_no_seats_inspection_preserves_state_and_readiness_proofs[rows0-proof0-RUNNABLE]` | same id | U | — |  |
| `test_run.py::test_no_seats_inspection_preserves_state_and_readiness_proofs[rows1-proof1-WAITING_OWNER]` | same id | U | — |  |
| `test_run.py::test_no_seats_inspection_preserves_state_and_readiness_proofs[rows2-proof2-BLOCKED]` | same id | U | — |  |
| `test_run.py::test_no_seats_inspection_preserves_state_and_readiness_proofs[rows3-proof3-BLOCKED]` | same id | U | — |  |
| `test_run.py::test_no_seats_inspection_preserves_state_and_readiness_proofs[rows4-proof4-BLOCKED]` | same id | U | — |  |
| `test_run.py::test_no_seats_inspection_preserves_state_and_readiness_proofs[rows5-proof5-BLOCKED]` | same id | U | — |  |
| `test_run.py::test_no_seats_inspection_preserves_state_and_readiness_proofs[rows6-proof6-READY_TO_LAND]` | same id | U | — |  |
| `test_run.py::test_more_than_three_rounds_history_all_rules_and_ready` | same id | S | — |  |
| `test_run.py::test_semantic_repeat_stops_on_first_occurrence` | renamed `test_semantic_repeat_goes_to_the_controller_then_the_owner` (t-ah-20261013-124717) | D | test_more_than_three_rounds_history_all_rules_and_ready (spine); test_owner_answer_allocates_new_round_preserves_stopped_records_and_findings (spine) |  |
| `test_run.py::test_worker_failure_death_timeout_retries_once_spends_no_round[failure0]` | same id | D | test_more_than_three_rounds_history_all_rules_and_ready (spine); test_owner_answer_allocates_new_round_preserves_stopped_records_and_findings (spine) |  |
| `test_run.py::test_worker_failure_death_timeout_retries_once_spends_no_round[failure1]` | same id | D | test_more_than_three_rounds_history_all_rules_and_ready (spine); test_owner_answer_allocates_new_round_preserves_stopped_records_and_findings (spine) |  |
| `test_run.py::test_worker_failure_death_timeout_retries_once_spends_no_round[failure2]` | same id | D | test_more_than_three_rounds_history_all_rules_and_ready (spine); test_owner_answer_allocates_new_round_preserves_stopped_records_and_findings (spine) |  |
| `test_run.py::test_second_worker_failure_waits_without_spending` | same id | D | test_more_than_three_rounds_history_all_rules_and_ready (spine); test_owner_answer_allocates_new_round_preserves_stopped_records_and_findings (spine) |  |
| `test_run.py::test_owner_answer_allocates_new_round_preserves_stopped_records_and_findings` | same id | S | — |  |
| `test_run.py::test_any_queue_commit_fails_even_edit_then_revert[worker-False]` | same id | S | — | queue integrity: process queue tools |
| `test_run.py::test_any_queue_commit_fails_even_edit_then_revert[reviewer-False]` | same id | S | — | queue integrity: process queue tools |
| `test_run.py::test_any_queue_commit_fails_even_edit_then_revert[reviewer-True]` | same id | S | — | queue integrity: process queue tools |
| `test_run.py::test_seats_run_beside_waiting_owner_in_first_pass` | same id | C | test_more_than_three_rounds_history_all_rules_and_ready (spine) |  |
| `test_run.py::test_final_sweep_returning_defect_stops_immediately` | same id | C | test_more_than_three_rounds_history_all_rules_and_ready (spine) |  |
| `test_run.py::test_open_matching_finding_linked_not_duplicated` | same id | C | test_more_than_three_rounds_history_all_rules_and_ready (spine) |  |
| `test_run.py::test_outside_normalised_findings_independently_reviewed_and_underived_waits` | same id | C | test_more_than_three_rounds_history_all_rules_and_ready (spine) |  |
| `test_run.py::test_new_seat_rows_worked_and_final_sweep_restarts_without_cap` | same id | C | test_more_than_three_rounds_history_all_rules_and_ready (spine) |  |
| `test_run.py::test_current_main_integrate_failure_refuses_ready` | same id | R | test_stale_ready_exit_three_reaches_ready_with_stale_handoff (spine); test_seat_checkpoint_matches_a_real_spine (builder parity against a process spine) |  |
| `test_run.py::test_stale_main_merge_conflict_refuses_ready_even_with_integrate_success` | same id | R | test_stale_ready_exit_three_reaches_ready_with_stale_handoff (spine); test_seat_checkpoint_matches_a_real_spine (builder parity against a process spine) |  |
| `test_run.py::test_busy_live_lock_wins_over_everything_without_external_calls` | same id | C | test_more_than_three_rounds_history_all_rules_and_ready (spine) |  |
| `test_run.py::test_cli_exit_zero_only_at_ready_and_inspector_runnable_nonzero` | same id | C | — | CLI: main() builds its own Runner, so its fakes run as processes |
| `test_run.py::test_no_seats_cli_reaches_ready_without_dispatch_and_inspects_recorded_choice` | same id | C | — | CLI: main() builds its own Runner, so its fakes run as processes |
| `test_run.py::test_no_seats_resume_keeps_choice_through_owner_wait_and_answer` | same id | C | test_more_than_three_rounds_history_all_rules_and_ready (spine) |  |
| `test_run.py::test_resume_refuses_explicit_seat_mode_change_without_mutation[False]` | same id | C | test_more_than_three_rounds_history_all_rules_and_ready (spine) |  |
| `test_run.py::test_resume_refuses_explicit_seat_mode_change_without_mutation[True]` | same id | C | test_more_than_three_rounds_history_all_rules_and_ready (spine) |  |
| `test_run.py::test_seated_run_retains_both_six_seat_passes[None]` | same id | C | test_more_than_three_rounds_history_all_rules_and_ready (spine) |  |
| `test_run.py::test_seated_run_retains_both_six_seat_passes[False]` | same id | C | test_more_than_three_rounds_history_all_rules_and_ready (spine) |  |
| `test_run.py::test_legacy_checkpoint_keeps_seats_and_refuses_no_seats` | same id | C | test_more_than_three_rounds_history_all_rules_and_ready (spine) |  |
| `test_run.py::test_no_seats_still_requires_acceptance_and_current_main_integration[acceptance]` | same id | C | test_more_than_three_rounds_history_all_rules_and_ready (spine) |  |
| `test_run.py::test_no_seats_still_requires_acceptance_and_current_main_integration[integration]` | same id | C | test_more_than_three_rounds_history_all_rules_and_ready (spine) |  |
| `test_run.py::test_no_seats_still_requires_acceptance_and_current_main_integration[merge-conflict]` | same id | C | test_more_than_three_rounds_history_all_rules_and_ready (spine) |  |
| `test_run.py::test_invalid_queue_and_multiple_initial_rows_refused` | same id | S | — | queue integrity: process queue tools |
| `test_run.py::test_deadline_values_pinned` | same id | U | — |  |
| `test_run.py::test_every_external_deadline_enforced_one_retry_then_owner[round-round]` | same id | K | test_more_than_three_rounds_history_all_rules_and_ready (spine); test_seat_checkpoint_matches_a_real_spine (builder parity against a process spine) |  |
| `test_run.py::test_every_external_deadline_enforced_one_retry_then_owner[subject-seat]` | same id | K | test_more_than_three_rounds_history_all_rules_and_ready (spine); test_seat_checkpoint_matches_a_real_spine (builder parity against a process spine) |  |
| `test_run.py::test_every_external_deadline_enforced_one_retry_then_owner[naked-agent-seat]` | same id | K | test_more_than_three_rounds_history_all_rules_and_ready (spine); test_seat_checkpoint_matches_a_real_spine (builder parity against a process spine) |  |
| `test_run.py::test_every_external_deadline_enforced_one_retry_then_owner[chatgpt-app-chatgpt-app]` | same id | K | test_more_than_three_rounds_history_all_rules_and_ready (spine); test_seat_checkpoint_matches_a_real_spine (builder parity against a process spine) |  |
| `test_run.py::test_every_external_deadline_enforced_one_retry_then_owner[derive-seat]` | same id | K | test_more_than_three_rounds_history_all_rules_and_ready (spine); test_seat_checkpoint_matches_a_real_spine (builder parity against a process spine) |  |
| `test_run.py::test_acceptance_deadline_one_retry_then_owner_without_round_spend` | same id | D | test_more_than_three_rounds_history_all_rules_and_ready (spine); test_owner_answer_allocates_new_round_preserves_stopped_records_and_findings (spine) |  |
| `test_run.py::test_acceptance_failure_after_ok_spends_round_and_carries_finding` | same id | D | test_more_than_three_rounds_history_all_rules_and_ready (spine); test_owner_answer_allocates_new_round_preserves_stopped_records_and_findings (spine) |  |
| `test_run.py::test_seat_hole_retries_once_not_an_empty_seat` | same id | K | test_more_than_three_rounds_history_all_rules_and_ready (spine); test_seat_checkpoint_matches_a_real_spine (builder parity against a process spine) |  |
| `test_run.py::test_subprocess_deadline_kills_its_child_group` | same id | U | — |  |
| `test_run.py::test_final_kill_eperm_on_a_dead_group_is_confirmed_bounded` | same id | U | — |  |
| `test_run.py::test_final_kill_eperm_on_a_live_group_is_a_machinery_error_bounded` | same id | U | — |  |
| `test_run.py::test_loop_prompt_carries_all_findings_without_loss` | same id | U | — |  |
| `test_run.py::test_prerequisite_admitted_by_reviewer_and_dependency_written_by_queue_script` | same id | S | — |  |
| `test_run.py::test_real_round_adapter_extends_generated_prompt_and_extracts_report_protocol` | same id | U | — |  |
| `test_run.py::test_acceptance_failure_output_is_carried_in_full` | same id | D | test_more_than_three_rounds_history_all_rules_and_ready (spine); test_owner_answer_allocates_new_round_preserves_stopped_records_and_findings (spine) |  |
| `test_run.py::test_deadline_retry_can_recover_without_an_owner_hold[round-round]` | same id | K | test_more_than_three_rounds_history_all_rules_and_ready (spine); test_seat_checkpoint_matches_a_real_spine (builder parity against a process spine) |  |
| `test_run.py::test_deadline_retry_can_recover_without_an_owner_hold[subject-seat]` | same id | K | test_more_than_three_rounds_history_all_rules_and_ready (spine); test_seat_checkpoint_matches_a_real_spine (builder parity against a process spine) |  |
| `test_run.py::test_deadline_retry_can_recover_without_an_owner_hold[naked-agent-seat]` | same id | K | test_more_than_three_rounds_history_all_rules_and_ready (spine); test_seat_checkpoint_matches_a_real_spine (builder parity against a process spine) |  |
| `test_run.py::test_deadline_retry_can_recover_without_an_owner_hold[chatgpt-app-chatgpt-app]` | same id | K | test_more_than_three_rounds_history_all_rules_and_ready (spine); test_seat_checkpoint_matches_a_real_spine (builder parity against a process spine) |  |
| `test_run.py::test_deadline_retry_can_recover_without_an_owner_hold[derive-seat]` | same id | K | test_more_than_three_rounds_history_all_rules_and_ready (spine); test_seat_checkpoint_matches_a_real_spine (builder parity against a process spine) |  |
| `test_run.py::test_final_acceptance_deadline_creates_new_owner_row_preserves_done` | same id | R | test_stale_ready_exit_three_reaches_ready_with_stale_handoff (spine); test_seat_checkpoint_matches_a_real_spine (builder parity against a process spine) |  |
| `test_run.py::test_main_move_during_readiness_refused` | same id | R | test_stale_ready_exit_three_reaches_ready_with_stale_handoff (spine); test_seat_checkpoint_matches_a_real_spine (builder parity against a process spine) |  |
| `test_run.py::test_outside_bridge_naked_has_web_only_no_tree` | same id | U | — |  |
| `test_run.py::test_outside_bridge_chatgpt_sends_then_fetches_by_the_issued_id` | same id | U | — |  |
| `test_run.py::test_outside_bridge_chatgpt_without_an_issued_id_never_fetches` | same id | U | — |  |
| `test_run.py::test_inspector_cannot_write_an_owner_answer` | same id | C | test_more_than_three_rounds_history_all_rules_and_ready (spine) |  |
| `test_run.py::test_blocking_review_and_changes_needed_share_next_round_path` | same id | D | test_more_than_three_rounds_history_all_rules_and_ready (spine); test_owner_answer_allocates_new_round_preserves_stopped_records_and_findings (spine) |  |
| `test_run.py::test_worktree_change_during_integrate_check_refuses_ready` | same id | R | test_stale_ready_exit_three_reaches_ready_with_stale_handoff (spine); test_seat_checkpoint_matches_a_real_spine (builder parity against a process spine) |  |
| `test_run.py::test_only_controller_committed_writes_move_queue_hash[waiting_owner]` | same id | S | — | queue integrity: process queue tools |
| `test_run.py::test_only_controller_committed_writes_move_queue_hash[depends_on]` | same id | S | — | queue integrity: process queue tools |
| `test_run.py::test_only_controller_committed_writes_move_queue_hash[reason]` | same id | S | — | queue integrity: process queue tools |
| `test_run.py::test_only_controller_committed_writes_move_queue_hash[done]` | same id | S | — | queue integrity: process queue tools |
| `test_run.py::test_only_controller_committed_writes_move_queue_hash[added_row]` | same id | S | — | queue integrity: process queue tools |
| `test_run.py::test_only_controller_committed_writes_move_queue_hash[answer]` | same id | S | — | queue integrity: process queue tools |
| `test_run.py::test_queue_changed_during_owner_wait_never_becomes_baseline[answer]` | same id | S | — | queue integrity: process queue tools |
| `test_run.py::test_queue_changed_during_owner_wait_never_becomes_baseline[update]` | same id | S | — | queue integrity: process queue tools |
| `test_run.py::test_queue_changed_during_owner_wait_never_becomes_baseline[add]` | same id | S | — | queue integrity: process queue tools |
| `test_run.py::test_queue_changed_during_owner_wait_never_becomes_baseline[complete]` | same id | S | — | queue integrity: process queue tools |
| `test_run.py::test_owner_answer_after_exhausted_worker_retry_can_reach_ready` | same id | K | test_owner_answer_allocates_new_round_preserves_stopped_records_and_findings (spine); test_seat_checkpoint_matches_a_real_spine (builder parity against a process spine) |  |
| `test_run.py::test_every_seat_receives_admitted_unit_and_each_rows_acceptance[subject]` | same id | K | test_more_than_three_rounds_history_all_rules_and_ready (spine); test_seat_checkpoint_matches_a_real_spine (builder parity against a process spine) |  |
| `test_run.py::test_every_seat_receives_admitted_unit_and_each_rows_acceptance[verifier]` | same id | K | test_more_than_three_rounds_history_all_rules_and_ready (spine); test_seat_checkpoint_matches_a_real_spine (builder parity against a process spine) |  |
| `test_run.py::test_every_seat_receives_admitted_unit_and_each_rows_acceptance[contract]` | same id | K | test_more_than_three_rounds_history_all_rules_and_ready (spine); test_seat_checkpoint_matches_a_real_spine (builder parity against a process spine) |  |
| `test_run.py::test_every_seat_receives_admitted_unit_and_each_rows_acceptance[composition]` | same id | K | test_more_than_three_rounds_history_all_rules_and_ready (spine); test_seat_checkpoint_matches_a_real_spine (builder parity against a process spine) |  |
| `test_run.py::test_every_seat_receives_admitted_unit_and_each_rows_acceptance[naked-agent]` | same id | K | test_more_than_three_rounds_history_all_rules_and_ready (spine); test_seat_checkpoint_matches_a_real_spine (builder parity against a process spine) |  |
| `test_run.py::test_every_seat_receives_admitted_unit_and_each_rows_acceptance[chatgpt-app]` | same id | K | test_more_than_three_rounds_history_all_rules_and_ready (spine); test_seat_checkpoint_matches_a_real_spine (builder parity against a process spine) |  |
| `test_run.py::test_real_seats_adapter_delivers_context_to_the_dispatched_brief[subject]` | same id | U | — |  |
| `test_run.py::test_real_seats_adapter_delivers_context_to_the_dispatched_brief[verifier]` | same id | U | — |  |
| `test_run.py::test_real_seats_adapter_delivers_context_to_the_dispatched_brief[contract]` | same id | U | — |  |
| `test_run.py::test_real_seats_adapter_delivers_context_to_the_dispatched_brief[composition]` | same id | U | — |  |
| `test_run.py::test_writer_reviewer_each_get_separate_deadline_and_timeout_cleanup[durations0-True]` | same id | A | test_subprocess_deadline_kills_its_child_group and test_chatgpt_inner_deadline_also_closes_cli_grandchildren (marker-based) |  |
| `test_run.py::test_writer_reviewer_each_get_separate_deadline_and_timeout_cleanup[durations1-False]` | same id | A | test_subprocess_deadline_kills_its_child_group and test_chatgpt_inner_deadline_also_closes_cli_grandchildren (marker-based) |  |
| `test_run.py::test_writer_reviewer_each_get_separate_deadline_and_timeout_cleanup[durations2-False]` | same id | A | test_subprocess_deadline_kills_its_child_group and test_chatgpt_inner_deadline_also_closes_cli_grandchildren (marker-based) |  |
| `test_run.py::test_deadlines_leave_no_acceptance_or_adapter_descendants[complete]` | same id | D | test_more_than_three_rounds_history_all_rules_and_ready (spine) | complete: work() to the owner wait; final-acceptance: readiness checkpoint; adapter boundaries unchanged |
| `test_run.py::test_deadlines_leave_no_acceptance_or_adapter_descendants[final-acceptance]` | same id | D | test_more_than_three_rounds_history_all_rules_and_ready (spine) | complete: work() to the owner wait; final-acceptance: readiness checkpoint; adapter boundaries unchanged |
| `test_run.py::test_deadlines_leave_no_acceptance_or_adapter_descendants[seats]` | same id | D | test_more_than_three_rounds_history_all_rules_and_ready (spine) | complete: work() to the owner wait; final-acceptance: readiness checkpoint; adapter boundaries unchanged |
| `test_run.py::test_deadlines_leave_no_acceptance_or_adapter_descendants[naked-agent]` | same id | D | test_more_than_three_rounds_history_all_rules_and_ready (spine) | complete: work() to the owner wait; final-acceptance: readiness checkpoint; adapter boundaries unchanged |
| `test_run.py::test_deadlines_leave_no_acceptance_or_adapter_descendants[chatgpt-app]` | same id | D | test_more_than_three_rounds_history_all_rules_and_ready (spine) | complete: work() to the owner wait; final-acceptance: readiness checkpoint; adapter boundaries unchanged |
| `test_run.py::test_deadlines_leave_no_acceptance_or_adapter_descendants[derive]` | same id | D | test_more_than_three_rounds_history_all_rules_and_ready (spine) | complete: work() to the owner wait; final-acceptance: readiness checkpoint; adapter boundaries unchanged |
| `test_run.py::test_each_role_deadline_retries_once_then_waits_without_round_spend[writer]` | same id | A | test_subprocess_deadline_kills_its_child_group (marker-based); test_more_than_three_rounds_history_all_rules_and_ready (spine) | also D: work() to the owner wait |
| `test_run.py::test_each_role_deadline_retries_once_then_waits_without_round_spend[reviewer]` | same id | A | test_subprocess_deadline_kills_its_child_group (marker-based); test_more_than_three_rounds_history_all_rules_and_ready (spine) | also D: work() to the owner wait |
| `test_run.py::test_full_round_can_exceed_one_role_deadline_and_still_reach_ready` | same id | D | test_more_than_three_rounds_history_all_rules_and_ready (spine); test_owner_answer_allocates_new_round_preserves_stopped_records_and_findings (spine) |  |
| `test_run.py::test_chatgpt_inner_deadline_also_closes_cli_grandchildren` | same id | U | — |  |
| `test_run.py::test_whole_attempt_includes_malformed_output_parse_and_validation[True-round]` | same id | K | test_whole_attempt_includes_malformed_output_parse_and_validation[False-round] and [True-subject] (spines); test_seat_checkpoint_matches_a_real_spine (builder parity against a process spine) |  |
| `test_run.py::test_whole_attempt_includes_malformed_output_parse_and_validation[True-subject]` | same id | K | test_whole_attempt_includes_malformed_output_parse_and_validation[False-round] and [True-subject] (spines); test_seat_checkpoint_matches_a_real_spine (builder parity against a process spine) |  |
| `test_run.py::test_whole_attempt_includes_malformed_output_parse_and_validation[True-naked-agent]` | same id | K | test_whole_attempt_includes_malformed_output_parse_and_validation[False-round] and [True-subject] (spines); test_seat_checkpoint_matches_a_real_spine (builder parity against a process spine) |  |
| `test_run.py::test_whole_attempt_includes_malformed_output_parse_and_validation[True-chatgpt-app]` | same id | K | test_whole_attempt_includes_malformed_output_parse_and_validation[False-round] and [True-subject] (spines); test_seat_checkpoint_matches_a_real_spine (builder parity against a process spine) |  |
| `test_run.py::test_whole_attempt_includes_malformed_output_parse_and_validation[True-derive]` | same id | K | test_whole_attempt_includes_malformed_output_parse_and_validation[False-round] and [True-subject] (spines); test_seat_checkpoint_matches_a_real_spine (builder parity against a process spine) |  |
| `test_run.py::test_whole_attempt_includes_malformed_output_parse_and_validation[False-round]` | same id | K | test_whole_attempt_includes_malformed_output_parse_and_validation[False-round] and [True-subject] (spines); test_seat_checkpoint_matches_a_real_spine (builder parity against a process spine) |  |
| `test_run.py::test_whole_attempt_includes_malformed_output_parse_and_validation[False-subject]` | same id | K | test_whole_attempt_includes_malformed_output_parse_and_validation[False-round] and [True-subject] (spines); test_seat_checkpoint_matches_a_real_spine (builder parity against a process spine) |  |
| `test_run.py::test_whole_attempt_includes_malformed_output_parse_and_validation[False-naked-agent]` | same id | K | test_whole_attempt_includes_malformed_output_parse_and_validation[False-round] and [True-subject] (spines); test_seat_checkpoint_matches_a_real_spine (builder parity against a process spine) |  |
| `test_run.py::test_whole_attempt_includes_malformed_output_parse_and_validation[False-chatgpt-app]` | same id | K | test_whole_attempt_includes_malformed_output_parse_and_validation[False-round] and [True-subject] (spines); test_seat_checkpoint_matches_a_real_spine (builder parity against a process spine) |  |
| `test_run.py::test_whole_attempt_includes_malformed_output_parse_and_validation[False-derive]` | same id | K | test_whole_attempt_includes_malformed_output_parse_and_validation[False-round] and [True-subject] (spines); test_seat_checkpoint_matches_a_real_spine (builder parity against a process spine) |  |
| `test_run.py::test_all_child_start_calls_live_in_one_spawning_function` | same id | U | — |  |
| `test_run.py::test_ledger_owned_before_spawn_and_pre_wait_timeout_cleanup[spawn]` | same id | D | test_more_than_three_rounds_history_all_rules_and_ready (spine); test_owner_answer_allocates_new_round_preserves_stopped_records_and_findings (spine) |  |
| `test_run.py::test_ledger_owned_before_spawn_and_pre_wait_timeout_cleanup[delivery]` | same id | D | test_more_than_three_rounds_history_all_rules_and_ready (spine); test_owner_answer_allocates_new_round_preserves_stopped_records_and_findings (spine) |  |
| `test_run.py::test_owner_answer_after_real_round_exhaustion_uses_fresh_directory` | same id | K | test_owner_answer_allocates_new_round_preserves_stopped_records_and_findings (spine); test_seat_checkpoint_matches_a_real_spine (builder parity against a process spine) |  |
| `test_run.py::test_cleanup_failure_blocks_instead_of_waiting_with_owned_worker` | same id | C | test_more_than_three_rounds_history_all_rules_and_ready (spine) |  |
| `test_run.py::test_malformed_result_object_retries_before_owner_wait[bad0]` | same id | D | test_more_than_three_rounds_history_all_rules_and_ready (spine); test_owner_answer_allocates_new_round_preserves_stopped_records_and_findings (spine) |  |
| `test_run.py::test_malformed_result_object_retries_before_owner_wait[None]` | same id | D | test_more_than_three_rounds_history_all_rules_and_ready (spine); test_owner_answer_allocates_new_round_preserves_stopped_records_and_findings (spine) |  |
| `test_run.py::test_malformed_result_object_retries_before_owner_wait[not a result]` | same id | D | test_more_than_three_rounds_history_all_rules_and_ready (spine); test_owner_answer_allocates_new_round_preserves_stopped_records_and_findings (spine) |  |
| `test_run.py::test_queue_noop_write_does_not_move_committed_hash` | same id | S | — | queue integrity: process queue tools |
| `test_run.py::test_native_round_controller_accepts_preowned_ledger_and_cross_directory_history` | same id | D | test_more_than_three_rounds_history_all_rules_and_ready (spine); test_owner_answer_allocates_new_round_preserves_stopped_records_and_findings (spine) |  |
| `test_run.py::test_seats_blob_and_sandbox_bridges_share_owned_invocation` | same id | C | test_more_than_three_rounds_history_all_rules_and_ready (spine) |  |
| `test_run.py::test_owner_answer_after_acceptance_exhaustion_gets_new_attempt_budget` | same id | K | test_owner_answer_allocates_new_round_preserves_stopped_records_and_findings (spine); test_seat_checkpoint_matches_a_real_spine (builder parity against a process spine) |  |
| `test_run.py::test_committed_queue_hash_uses_exact_blob_bytes` | same id | S | — | queue integrity: process queue tools |
| `test_run.py::test_derive_attempt_last_queue_field_check_retries_whole_call[seat]` | same id | K | test_more_than_three_rounds_history_all_rules_and_ready (spine); test_seat_checkpoint_matches_a_real_spine (builder parity against a process spine) |  |
| `test_run.py::test_derive_attempt_last_queue_field_check_retries_whole_call[prerequisite]` | same id | K | test_more_than_three_rounds_history_all_rules_and_ready (spine); test_seat_checkpoint_matches_a_real_spine (builder parity against a process spine) |  |
| `test_run.py::test_derive_attempt_validates_every_written_field_before_return[fields0]` | same id | K | test_more_than_three_rounds_history_all_rules_and_ready (spine); test_seat_checkpoint_matches_a_real_spine (builder parity against a process spine) |  |
| `test_run.py::test_derive_attempt_validates_every_written_field_before_return[fields1]` | same id | K | test_more_than_three_rounds_history_all_rules_and_ready (spine); test_seat_checkpoint_matches_a_real_spine (builder parity against a process spine) |  |
| `test_run.py::test_derive_attempt_validates_every_written_field_before_return[fields2]` | same id | K | test_more_than_three_rounds_history_all_rules_and_ready (spine); test_seat_checkpoint_matches_a_real_spine (builder parity against a process spine) |  |
| `test_run.py::test_derive_attempt_validates_every_written_field_before_return[fields3]` | same id | K | test_more_than_three_rounds_history_all_rules_and_ready (spine); test_seat_checkpoint_matches_a_real_spine (builder parity against a process spine) |  |
| `test_run.py::test_derive_attempt_last_check_can_recover_without_partial_rows` | same id | K | test_more_than_three_rounds_history_all_rules_and_ready (spine); test_seat_checkpoint_matches_a_real_spine (builder parity against a process spine) |  |
| `test_run.py::test_underived_attempt_normalises_empty_ownership_before_row_validation` | same id | K | test_more_than_three_rounds_history_all_rules_and_ready (spine); test_seat_checkpoint_matches_a_real_spine (builder parity against a process spine) |  |
| `test_run.py::test_round_attempt_last_role_check_retries_whole_round[writer]` | same id | D | test_more_than_three_rounds_history_all_rules_and_ready (spine); test_owner_answer_allocates_new_round_preserves_stopped_records_and_findings (spine) |  |
| `test_run.py::test_round_attempt_last_role_check_retries_whole_round[reviewer]` | same id | D | test_more_than_three_rounds_history_all_rules_and_ready (spine); test_owner_answer_allocates_new_round_preserves_stopped_records_and_findings (spine) |  |
| `test_run.py::test_seat_attempt_last_theme_check_retries_whole_call[subject]` | same id | K | test_more_than_three_rounds_history_all_rules_and_ready (spine); test_seat_checkpoint_matches_a_real_spine (builder parity against a process spine) |  |
| `test_run.py::test_seat_attempt_last_theme_check_retries_whole_call[verifier]` | same id | K | test_more_than_three_rounds_history_all_rules_and_ready (spine); test_seat_checkpoint_matches_a_real_spine (builder parity against a process spine) |  |
| `test_run.py::test_seat_attempt_last_theme_check_retries_whole_call[contract]` | same id | K | test_more_than_three_rounds_history_all_rules_and_ready (spine); test_seat_checkpoint_matches_a_real_spine (builder parity against a process spine) |  |
| `test_run.py::test_seat_attempt_last_theme_check_retries_whole_call[composition]` | same id | K | test_more_than_three_rounds_history_all_rules_and_ready (spine); test_seat_checkpoint_matches_a_real_spine (builder parity against a process spine) |  |
| `test_run.py::test_seat_attempt_last_theme_check_retries_whole_call[naked-agent]` | same id | K | test_more_than_three_rounds_history_all_rules_and_ready (spine); test_seat_checkpoint_matches_a_real_spine (builder parity against a process spine) |  |
| `test_run.py::test_seat_attempt_last_theme_check_retries_whole_call[chatgpt-app]` | same id | K | test_more_than_three_rounds_history_all_rules_and_ready (spine); test_seat_checkpoint_matches_a_real_spine (builder parity against a process spine) |  |
| `test_run.py::test_completion_attempt_last_done_check_blocks_after_one_attempt` | same id | C | test_more_than_three_rounds_history_all_rules_and_ready (spine) |  |
| `test_run.py::test_final_acceptance_attempt_last_worktree_check_retries_whole_command` | same id | R | test_stale_ready_exit_three_reaches_ready_with_stale_handoff (spine); test_seat_checkpoint_matches_a_real_spine (builder parity against a process spine) |  |
| `test_run.py::test_real_queue_completion_through_adapter_reaches_ready_bounded` | same id | B | — |  |
| `test_run.py::test_completion_machinery_error_blocks_after_one_attempt_bounded[queue-script-raises]` | same id | B | — |  |
| `test_run.py::test_completion_machinery_error_blocks_after_one_attempt_bounded[adapter-process-traceback]` | same id | B | — |  |
| `test_run.py::test_acceptance_exit_one_through_real_queue_script_still_spends_round_bounded` | same id | B | — |  |
| `test_run.py::test_missing_result_or_queue_refusal_blocks_once_bounded[exit-zero-not-done]` | same id | B | — |  |
| `test_run.py::test_missing_result_or_queue_refusal_blocks_once_bounded[queue-script-refusal]` | same id | B | — |  |
| `test_run.py::test_traceback_quoting_acceptance_open_blocks_once_bounded` | same id | B | — |  |
| `test_run.py::test_adapter_exits_internal_on_every_machinery_failure[raise-before-evaluate]` | same id | U | — |  |
| `test_run.py::test_adapter_exits_internal_on_every_machinery_failure[raise-after-open]` | same id | U | — |  |
| `test_run.py::test_adapter_exits_internal_on_every_machinery_failure[raise-after-unevaluated]` | same id | U | — |  |
| `test_run.py::test_adapter_exits_internal_on_every_machinery_failure[no-evaluation-return-1]` | same id | U | — |  |
| `test_run.py::test_adapter_exits_internal_on_every_machinery_failure[no-evaluation-return-2]` | same id | U | — |  |
| `test_run.py::test_adapter_exits_internal_on_every_machinery_failure[two-evaluations-open]` | same id | U | — |  |
| `test_run.py::test_adapter_exits_internal_on_every_machinery_failure[two-evaluations-unevaluated]` | same id | U | — |  |
| `test_run.py::test_adapter_exits_internal_on_every_machinery_failure[open-then-unevaluated]` | same id | U | — |  |
| `test_run.py::test_adapter_exits_internal_on_every_machinery_failure[evaluate-binding-error]` | same id | U | — |  |
| `test_run.py::test_adapter_exits_internal_on_every_machinery_failure[swallowed-evaluate-body-error-return-0]` | same id | U | — |  |
| `test_run.py::test_adapter_exits_internal_on_every_machinery_failure[swallowed-evaluate-body-error-then-open]` | same id | U | — |  |
| `test_run.py::test_adapter_exits_internal_on_every_machinery_failure[open-return-2]` | same id | U | — |  |
| `test_run.py::test_adapter_exits_internal_on_every_machinery_failure[open-return-0]` | same id | U | — |  |
| `test_run.py::test_adapter_exits_internal_on_every_machinery_failure[open-return-true]` | same id | U | — |  |
| `test_run.py::test_adapter_exits_internal_on_every_machinery_failure[unevaluated-return-1]` | same id | U | — |  |
| `test_run.py::test_adapter_exits_internal_on_every_machinery_failure[unevaluated-return-0]` | same id | U | — |  |
| `test_run.py::test_adapter_exits_internal_on_every_machinery_failure[unevaluated-return-float]` | same id | U | — |  |
| `test_run.py::test_adapter_exits_internal_on_every_machinery_failure[satisfied-return-1]` | same id | U | — |  |
| `test_run.py::test_adapter_exits_internal_on_every_machinery_failure[satisfied-return-2]` | same id | U | — |  |
| `test_run.py::test_adapter_exits_internal_on_every_machinery_failure[no-evaluation-system-exit-0]` | same id | U | — |  |
| `test_run.py::test_adapter_exits_internal_on_every_machinery_failure[no-evaluation-system-exit-1]` | same id | U | — |  |
| `test_run.py::test_adapter_exits_internal_on_every_machinery_failure[no-evaluation-system-exit-2]` | same id | U | — |  |
| `test_run.py::test_adapter_exits_internal_on_every_machinery_failure[no-evaluation-system-exit-70]` | same id | U | — |  |
| `test_run.py::test_adapter_exits_internal_on_every_machinery_failure[no-evaluation-system-exit-71]` | same id | U | — |  |
| `test_run.py::test_adapter_exits_internal_on_every_machinery_failure[no-evaluation-system-exit-72]` | same id | U | — |  |
| `test_run.py::test_adapter_exits_internal_on_every_machinery_failure[no-evaluation-system-exit-str]` | same id | U | — |  |
| `test_run.py::test_adapter_exits_internal_on_every_machinery_failure[open-system-exit-0]` | same id | U | — |  |
| `test_run.py::test_adapter_exits_internal_on_every_machinery_failure[open-system-exit-1]` | same id | U | — |  |
| `test_run.py::test_adapter_exits_internal_on_every_machinery_failure[open-system-exit-2]` | same id | U | — |  |
| `test_run.py::test_adapter_exits_internal_on_every_machinery_failure[open-system-exit-70]` | same id | U | — |  |
| `test_run.py::test_adapter_exits_internal_on_every_machinery_failure[open-system-exit-71]` | same id | U | — |  |
| `test_run.py::test_adapter_exits_internal_on_every_machinery_failure[open-system-exit-72]` | same id | U | — |  |
| `test_run.py::test_adapter_exits_internal_on_every_machinery_failure[open-system-exit-str]` | same id | U | — |  |
| `test_run.py::test_adapter_exits_internal_on_every_machinery_failure[unevaluated-system-exit-0]` | same id | U | — |  |
| `test_run.py::test_adapter_exits_internal_on_every_machinery_failure[unevaluated-system-exit-1]` | same id | U | — |  |
| `test_run.py::test_adapter_exits_internal_on_every_machinery_failure[unevaluated-system-exit-2]` | same id | U | — |  |
| `test_run.py::test_adapter_exits_internal_on_every_machinery_failure[unevaluated-system-exit-70]` | same id | U | — |  |
| `test_run.py::test_adapter_exits_internal_on_every_machinery_failure[unevaluated-system-exit-71]` | same id | U | — |  |
| `test_run.py::test_adapter_exits_internal_on_every_machinery_failure[unevaluated-system-exit-72]` | same id | U | — |  |
| `test_run.py::test_adapter_exits_internal_on_every_machinery_failure[unevaluated-system-exit-str]` | same id | U | — |  |
| `test_run.py::test_adapter_reports_only_recorded_outcomes[open]` | same id | U | — |  |
| `test_run.py::test_adapter_reports_only_recorded_outcomes[unevaluated]` | same id | U | — |  |
| `test_run.py::test_adapter_reports_only_recorded_outcomes[satisfied]` | same id | U | — |  |
| `test_run.py::test_adapter_reports_only_recorded_outcomes[no-acceptance]` | same id | U | — |  |
| `test_run.py::test_adapter_reports_only_recorded_outcomes[swallowed-binding-error-then-open]` | same id | U | — |  |
| `test_run.py::test_adapter_installs_evaluator_with_explicit_signature` | same id | U | — |  |
| `test_run.py::test_adapter_bad_evaluator_keyword_exits_internal[extra-keyword]` | same id | U | — |  |
| `test_run.py::test_adapter_bad_evaluator_keyword_exits_internal[missing-timeout]` | same id | U | — |  |
| `test_run.py::test_adapter_interrupt_after_recorded_state_exits_internal` | same id | U | — |  |
| `test_run.py::test_real_queue_script_interrupt_after_recorded_outcome_exits_internal_bounded` | same id | B | — |  |
| `test_run.py::test_adapter_sigterm_unwind_is_never_an_outcome` | same id | U | — |  |
| `test_run.py::test_completion_machinery_failure_blocks_once_without_round_bounded[raise-before-evaluate]` | same id | B | — |  |
| `test_run.py::test_completion_machinery_failure_blocks_once_without_round_bounded[raise-after-unevaluated]` | same id | B | — |  |
| `test_run.py::test_completion_machinery_failure_blocks_once_without_round_bounded[two-evaluations-open]` | same id | B | — |  |
| `test_run.py::test_completion_machinery_failure_blocks_once_without_round_bounded[swallowed-evaluate-body-error-then-open]` | same id | B | — |  |
| `test_run.py::test_completion_machinery_failure_blocks_once_without_round_bounded[open-return-true]` | same id | B | — |  |
| `test_run.py::test_completion_machinery_failure_blocks_once_without_round_bounded[unevaluated-return-float]` | same id | B | — |  |
| `test_run.py::test_completion_machinery_failure_blocks_once_without_round_bounded[no-evaluation-system-exit-71]` | same id | B | — |  |
| `test_run.py::test_completion_machinery_failure_blocks_once_without_round_bounded[open-system-exit-71]` | same id | B | — |  |
| `test_run.py::test_completion_machinery_failure_blocks_once_without_round_bounded[unevaluated-system-exit-72]` | same id | B | — |  |
| `test_run.py::test_completion_machinery_failure_blocks_once_without_round_bounded[open-system-exit-str]` | same id | B | — |  |
| `test_run.py::test_recorded_open_spends_one_round_bounded` | same id | B | — |  |
| `test_run.py::test_recorded_unevaluated_retries_once_then_waits_bounded` | same id | B | — |  |
| `test_run.py::test_stale_ready_exit_three_reaches_ready_with_stale_handoff` | same id | S | — |  |
| `test_run.py::test_stale_ready_handoff_absent_when_check_only_exits_zero` | same id | R | test_stale_ready_exit_three_reaches_ready_with_stale_handoff (spine); test_seat_checkpoint_matches_a_real_spine (builder parity against a process spine) |  |
| `test_run.py::test_stale_ready_exit_one_is_not_ready` | same id | R | test_stale_ready_exit_three_reaches_ready_with_stale_handoff (spine); test_seat_checkpoint_matches_a_real_spine (builder parity against a process spine) |  |
| `test_run.py::test_stale_ready_exit_three_with_merge_conflict_is_not_ready` | same id | R | test_stale_ready_exit_three_reaches_ready_with_stale_handoff (spine); test_seat_checkpoint_matches_a_real_spine (builder parity against a process spine) |  |
| `test_run.py::test_stale_ready_exit_three_with_main_moving_during_check_is_not_ready` | same id | R | test_stale_ready_exit_three_reaches_ready_with_stale_handoff (spine); test_seat_checkpoint_matches_a_real_spine (builder parity against a process spine) |  |
| `test_run.py::test_stale_ready_exit_three_with_branch_moving_during_check_is_not_ready` | same id | R | test_stale_ready_exit_three_reaches_ready_with_stale_handoff (spine); test_seat_checkpoint_matches_a_real_spine (builder parity against a process spine) |  |
| `test_spec.py::test_valid_spec_and_documented_linter` | same id | U | — |  |
| `test_spec.py::test_linter_rejections[duplicate-duplicate]` | same id | L | — |  |
| `test_spec.py::test_linter_rejections[dangling-dangling]` | same id | L | — |  |
| `test_spec.py::test_linter_rejections[uncovered-uncovered]` | same id | L | — |  |
| `test_spec.py::test_linter_rejections[condition-empty text]` | same id | L | — |  |
| `test_spec.py::test_linter_rejections[missing-existing-missing declared-existing]` | same id | L | — |  |
| `test_spec.py::test_linter_rejections[new-outside-outside scope]` | same id | L | — |  |
| `test_spec.py::test_linter_rejections[version-expected 1]` | same id | L | — |  |
| `test_spec.py::test_linter_rejections[field-missing]` | same id | L | — |  |
| `test_spec.py::test_linter_rejections[existing-outside-outside scope]` | same id | L | — |  |
| `test_spec.py::test_linter_rejections[escape-relative path]` | same id | L | — |  |
| `test_spec.py::test_bad_spec_stops_before_dispatch_without_unit_fallback[missing]` | same id | C | test_more_than_three_rounds_history_all_rules_and_ready (spine) |  |
| `test_spec.py::test_bad_spec_stops_before_dispatch_without_unit_fallback[invalid]` | same id | C | test_more_than_three_rounds_history_all_rules_and_ready (spine) |  |
| `test_spec.py::test_bad_spec_stops_before_dispatch_without_unit_fallback[out-of-root]` | same id | C | test_more_than_three_rounds_history_all_rules_and_ready (spine) |  |
| `test_spec.py::test_bad_spec_stops_before_dispatch_without_unit_fallback[symlink]` | same id | C | test_more_than_three_rounds_history_all_rules_and_ready (spine) |  |
| `test_spec.py::test_bad_spec_stops_before_dispatch_without_unit_fallback[hash]` | same id | C | test_more_than_three_rounds_history_all_rules_and_ready (spine) |  |
| `test_spec.py::test_bad_spec_stops_before_dispatch_without_unit_fallback[invalid-ref]` | same id | C | test_more_than_three_rounds_history_all_rules_and_ready (spine) |  |
| `test_spec.py::test_spec_read_once_and_lint_same_hash_verified_bytes` | same id | C | test_more_than_three_rounds_history_all_rules_and_ready (spine) |  |
| `test_spec.py::test_changed_admitted_hash_prevents_completion[complete]` | same id | C | test_more_than_three_rounds_history_all_rules_and_ready (spine) |  |
| `test_spec.py::test_changed_admitted_hash_prevents_completion[readiness]` | same id | C | test_more_than_three_rounds_history_all_rules_and_ready (spine) |  |
| `test_spec.py::test_reference_cannot_be_removed_on_resume` | same id | C | test_more_than_three_rounds_history_all_rules_and_ready (spine) |  |
| `test_spec.py::test_final_changed_paths_reject_scope_violation[addition]` | same id | C | test_more_than_three_rounds_history_all_rules_and_ready (spine) |  |
| `test_spec.py::test_final_changed_paths_reject_scope_violation[rename]` | same id | C | test_more_than_three_rounds_history_all_rules_and_ready (spine) |  |
| `test_spec.py::test_final_changed_paths_reject_scope_violation[deletion]` | same id | C | test_more_than_three_rounds_history_all_rules_and_ready (spine) |  |
| `test_spec.py::test_legacy_unit_keeps_current_path` | same id | C | test_more_than_three_rounds_history_all_rules_and_ready (spine) |  |
| `test_spec.py::test_spec_writer_and_independent_reviewer_inputs[LF]` | same id | D | test_more_than_three_rounds_history_all_rules_and_ready (spine) |  |
| `test_spec.py::test_spec_writer_and_independent_reviewer_inputs[CRLF]` | same id | D | test_more_than_three_rounds_history_all_rules_and_ready (spine) |  |
| `test_spec.py::test_validator_fresh_read_only_exact_draft_full_report` | same id | U | — |  |
| `test_spec.py::test_validator_real_client_invocation_has_only_investigation_access` | same id | U | — |  |
| `test_spec.py::test_validator_rejects_incomplete_report[hash]` | same id | U | — |  |
| `test_spec.py::test_validator_rejects_incomplete_report[question]` | same id | U | — |  |
| `test_spec.py::test_validator_rejects_incomplete_report[evidence]` | same id | U | — |  |
| `test_spec.py::test_validator_rejects_incomplete_report[requests]` | same id | U | — |  |
| `test_spec.py::test_scope_categories_are_enforced_inside_enclosing_paths[new]` | same id | C | test_more_than_three_rounds_history_all_rules_and_ready (spine) |  |
| `test_spec.py::test_scope_categories_are_enforced_inside_enclosing_paths[existing]` | same id | C | test_more_than_three_rounds_history_all_rules_and_ready (spine) |  |
| `test_spec.py::test_declared_new_and_existing_changes_pass_scope` | same id | C | test_more_than_three_rounds_history_all_rules_and_ready (spine) |  |
| `test_spec.py::test_untracked_lasting_scope_violation_is_refused` | same id | C | test_more_than_three_rounds_history_all_rules_and_ready (spine) |  |
| `test_spec.py::test_scope_failure_is_a_repair_round_not_an_owner_decision` | same id | C | test_more_than_three_rounds_history_all_rules_and_ready (spine) |  |
| `test_spec.py::test_direct_resumed_work_row_cannot_bypass_spec_gate` | same id | C | test_more_than_three_rounds_history_all_rules_and_ready (spine) |  |
| `test_spec.py::test_direct_completion_cannot_bypass_spec_gate` | same id | C | test_more_than_three_rounds_history_all_rules_and_ready (spine) |  |
| `test_spec.py::test_derivability_reviewer_uses_exact_spec_instead_of_conflicting_unit[round-prerequisite]` | same id | C | test_more_than_three_rounds_history_all_rules_and_ready (spine) |  |
| `test_spec.py::test_derivability_reviewer_uses_exact_spec_instead_of_conflicting_unit[naked-agent]` | same id | C | test_more_than_three_rounds_history_all_rules_and_ready (spine) |  |
| `test_spec.py::test_direct_derivability_review_cannot_bypass_spec_gate` | same id | C | test_more_than_three_rounds_history_all_rules_and_ready (spine) |  |
| `test_spec.py::test_resumed_spec_checks_existing_scope_at_admitted_base[False-deletion]` | same id | K | test_more_than_three_rounds_history_all_rules_and_ready (spine); test_seat_checkpoint_matches_a_real_spine (builder parity against a process spine) |  |
| `test_spec.py::test_resumed_spec_checks_existing_scope_at_admitted_base[False-rename]` | same id | K | test_more_than_three_rounds_history_all_rules_and_ready (spine); test_seat_checkpoint_matches_a_real_spine (builder parity against a process spine) |  |
| `test_spec.py::test_resumed_spec_checks_existing_scope_at_admitted_base[True-deletion]` | same id | K | test_more_than_three_rounds_history_all_rules_and_ready (spine); test_seat_checkpoint_matches_a_real_spine (builder parity against a process spine) |  |
| `test_spec.py::test_resumed_spec_checks_existing_scope_at_admitted_base[True-rename]` | same id | K | test_more_than_three_rounds_history_all_rules_and_ready (spine); test_seat_checkpoint_matches_a_real_spine (builder parity against a process spine) |  |
| `test_spec.py::test_resume_rejects_existing_path_absent_at_admitted_base` | same id | C | test_more_than_three_rounds_history_all_rules_and_ready (spine) |  |
| `tests/test_run_todo_done.py::RunTodoDoneTests::test_a_needle_that_times_out_is_unevaluated_and_not_open` | same id | U | — | not in owned paths; unchanged |
| `tests/test_run_todo_done.py::RunTodoDoneTests::test_a_satisfied_needle_is_also_named_by_its_id` | same id | U | — | not in owned paths; unchanged |
| `tests/test_run_todo_done.py::RunTodoDoneTests::test_a_satisfied_needle_is_named_with_its_row_number` | same id | U | — | not in owned paths; unchanged |
| `tests/test_run_todo_done.py::RunTodoDoneTests::test_an_open_needle_prints_no_line_of_its_own` | same id | U | — | not in owned paths; unchanged |
| `tests/test_run_todo_done.py::RunTodoDoneTests::test_an_oserror_is_unevaluated_too` | same id | U | — | not in owned paths; unchanged |
| `tests/test_run_todo_done.py::RunTodoDoneTests::test_evaluate_reports_a_nonzero_exit_as_open_not_as_an_error` | same id | U | — | not in owned paths; unchanged |
| `tests/test_run_todo_done.py::RunTodoDoneTests::test_exit_on_satisfied_turns_a_stale_row_into_a_failure` | same id | U | — | not in owned paths; unchanged |
| `tests/test_run_todo_done.py::RunTodoDoneTests::test_external_legacy_queue_keeps_installation_root_for_audits` | same id | U | — | not in owned paths; unchanged |
| `tests/test_run_todo_done.py::RunTodoDoneTests::test_it_refuses_a_file_check_todo_would_reject` | same id | U | — | not in owned paths; unchanged |
| `tests/test_run_todo_done.py::RunTodoDoneTests::test_needles_run_from_the_repository_root` | same id | U | — | not in owned paths; unchanged |
| `tests/test_run_todo_done.py::RunTodoDoneTests::test_the_real_queue_is_validated_and_every_row_is_evaluable` | same id | U | — | not in owned paths; unchanged |
| `tests/test_run_todo_done.py::V2CompletionTests::test_acceptance_that_changes_queue_cannot_complete_stale_row` | same id | U | — | not in owned paths; unchanged |
| `tests/test_run_todo_done.py::V2CompletionTests::test_completed_rows_are_not_reported_as_stale` | same id | U | — | not in owned paths; unchanged |
| `tests/test_run_todo_done.py::V2CompletionTests::test_external_repo_acceptance_runs_from_its_root` | same id | U | — | not in owned paths; unchanged |
| `tests/test_run_todo_done.py::V2CompletionTests::test_external_v2_audit_uses_queue_root_without_completing` | same id | U | — | not in owned paths; unchanged |
| `tests/test_run_todo_done.py::V2CompletionTests::test_failed_or_unevaluated_acceptance_leaves_row_open` | same id | U | — | not in owned paths; unchanged |
| `tests/test_run_todo_done.py::V2CompletionTests::test_passing_audit_does_not_complete` | same id | U | — | not in owned paths; unchanged |
| `tests/test_run_todo_done.py::V2CompletionTests::test_reviewer_completion_accepts_slower_than_audit_within_deadline` | same id | U | — | not in owned paths; unchanged |
| `tests/test_run_todo_done.py::V2CompletionTests::test_reviewer_completion_past_deadline_leaves_row_open` | same id | U | — | not in owned paths; unchanged |
| `tests/test_run_todo_done.py::V2CompletionTests::test_reviewer_completion_restores_priority_and_id_order` | same id | U | — | not in owned paths; unchanged |
| `tests/test_run_todo_done.py::V2CompletionTests::test_reviewer_ok_retains_row_with_optional_acceptance` | same id | U | — | not in owned paths; unchanged |
| `tests/test_run_todo_done.py::V2CompletionTests::test_slow_v2_audit_is_named_and_does_not_fail_or_complete` | same id | U | — | not in owned paths; unchanged |
| `tests/test_run_todo_done.py::V2CompletionTests::test_v2_audit_launch_error_remains_unevaluated` | same id | U | — | not in owned paths; unchanged |
| `tests/test_run_todo_done.py::V2CompletionTests::test_waiting_blocked_done_and_unfinished_dependency_cannot_complete` | same id | U | — | not in owned paths; unchanged |
| `tests/test_run_todo_done.py::LaneDependencyTests::test_a_closed_lane_whose_branch_is_gone_lets_the_row_complete` | same id | U | — | not in owned paths; unchanged |
| `tests/test_run_todo_done.py::LaneDependencyTests::test_a_gone_lane_without_closed_at_refuses` | same id | U | — | not in owned paths; unchanged |
| `tests/test_run_todo_done.py::LaneDependencyTests::test_a_lane_merged_into_head_lets_the_row_complete` | same id | U | — | not in owned paths; unchanged |
| `tests/test_run_todo_done.py::LaneDependencyTests::test_an_unmerged_lane_refuses_and_says_why` | same id | U | — | not in owned paths; unchanged |
| `tests/test_run_todo_done.py::LaneDependencyTests::test_the_refusal_names_every_unmet_entry` | same id | U | — | not in owned paths; unchanged |
| `tests/test_run_todo_done.py::ProcessGroupTimeoutTests::test_a_child_holding_the_output_briefly_is_waited_for` | same id | U | — | not in owned paths; unchanged |
| `tests/test_run_todo_done.py::ProcessGroupTimeoutTests::test_a_child_holding_the_output_past_the_deadline_is_timed_out` | same id | U | — | not in owned paths; unchanged |
| `tests/test_run_todo_done.py::ProcessGroupTimeoutTests::test_a_command_within_its_deadline_keeps_its_exit_status` | same id | U | — | not in owned paths; unchanged |
| `tests/test_run_todo_done.py::ProcessGroupTimeoutTests::test_a_grandchild_past_the_deadline_is_killed_and_does_not_hold_the_call` | same id | U | — | not in owned paths; unchanged |
| `tests/test_run_todo_done.py::ProcessGroupTimeoutTests::test_a_group_that_ignores_sigterm_is_killed_after_the_grace` | same id | U | — | not in owned paths; unchanged |
| `tests/test_run_todo_done.py::ProcessGroupTimeoutTests::test_the_audit_path_reports_a_real_runaway_as_slow` | same id | U | — | not in owned paths; unchanged |

## Row quotation and per-phase admission (row t-ah-20261011-130756)

New tests, no base id (d-ah-20261007-111159). They run under the `case`
fixture and drive one Runner step directly; no new process spine.

| test | scenario |
|---|---|
| `test_run.py::test_a_unit_is_admitted_with_one_row_per_phase_in_depends_on_order` | three initial rows chained by `depends_on` are admitted and the first is runnable; a third depending on the first instead of the second, and a unit whose only row has `origin`, are BLOCKED before any external call |
| `test_run.py::test_a_derived_row_inherits_its_origin_rows_quotation` | with `quote_from` on, a row derived from a row inherits that row's `quote`, a seat's row inherits the unit's first quoting initial row's, the disposable validation resolves the quotation from the repository root and refuses one not found, and the queue writer records the inherited quote |
| `test_run.py::test_a_contract_brief_still_carries_the_row_quotation` | with round.py's `assignment` replaced as `install_contract` does, the task text still carries the row's quotation and the reviewer's duty |

## Writer once, fixing reviewer, outside check (row t-ah-20261013-124717)

Decision d-ah-20261010-161500 as amended by d-ah-20261013-124703. One test
changed its id; two are new and drive the real run.py, round_adapter.py and
round.py. Only the herdr worker operations (spawn, deliver, wait, pane close)
are fakes in the round tool. review_summary.py and outside_check.py run for
real against fake claude and ChatGPT ask binaries. No real ChatGPT send and no
claude or codex spawn.

| test | scenario |
|---|---|
| `test_run.py::test_semantic_repeat_goes_to_the_controller_then_the_owner` | mode D: the first left_behind (exit 14) is the controller's approach-change reviewer brief; the second on the same root waits for the owner |
| `test_run.py::test_real_round_writer_once_left_behind_to_controller_then_owner` | real round.py over three loop rounds: one writer in round 1 only, a fixing reviewer spawned as a writer every round, outside check order opus, chatgpt, opus, the controller's brief reaches round 3's task, round 3's left_behind on the same item waits for the owner |
| `test_run.py::test_real_round_incomplete_outside_check_blocks_without_spending_then_done` | real round.py: a failed bare Opus check marks the row blocked with no round spent and is never read as no findings; after the owner unblocks it, loop round 1 is done on one commit |
| `test_run.py::test_real_round_adapter_extends_generated_prompt_and_extracts_report_protocol` | process adapter, parameterized for writer only, reviewer only, and both reports: every prerequisite request is returned in worker order |
| `test_run.py::test_real_round_later_reviewer_can_request_a_prerequisite` | real run.py and round.py in loop round 2: a reviewer request survives bounded review validation, reaches the derivability check and becomes a dependency; the full report and request remain recorded |
| `test_run.py::test_real_round_transport_limit_blocks_without_spending_a_round` | real run.py and round.py with an explicitly injected argv-prompt send: oversized material blocks before the fake ask, preserves the spent count, and records byte counts and recovery guidance |
| `test_run.py::test_real_round_shared_client_oversized_material_follows_its_transport` | real run.py and round.py with the installed shared client and fake ask: legacy argv blocks without spending a round; prompt-file delivers the whole material in a mode 0600 file, completes the outside check and marks the row done |
