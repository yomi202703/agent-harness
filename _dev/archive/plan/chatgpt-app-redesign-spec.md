# chatgpt-app redesign specification

Source: ChatGPT reply of 2026-10-17, conversation 6ad266b8-8724-83ee-81a0-9cd7daa71771, sent through chatgpt-app for row t-ah-20261016-122804. The prompt is kept beside it at `_dev/plan/chatgpt-app-redesign-prompt.md`. The reply below is verbatim.

---

# ChatGPT App — Reviewed Redesign Specification

## 1. Scope and design decisions

This is a constrained refactor of `chatgpt-app`, not a rewrite.

The objective is to reduce implementation and documentation redundancy, turn procedural instructions into executable safeguards where possible, and remove tests that no longer satisfy the owner's testing policy.

The implementation must preserve the existing functionality, conversation-integrity guarantees, and command-line interface unless a change is explicitly required below.

### Decisions

1. **Consolidate duplicated implementations, not independent safety checks.** Two checks at different points in time may be necessary even when they execute identical logic.
2. **Make uncertain sends durable and non-repeatable without owner intervention.** Instructions in `NEXT:` messages are insufficient to prevent duplicate conversations.
3. **Remove automatic repeated send-clicks.** One logical send attempt must not issue multiple clicks when the outcome of the first click is unknown.
4. **Keep owner authority separate from agent authority.** Sign-in, revealing a conversation, and authorizing a resend after an uncertain outcome remain owner-controlled.
5. **Preserve existing tests only when they protect an owner-approved guarantee and exercise a distinct, reachable behavior.** A historical bug report alone does not justify a permanent test.
6. **Do not create permanent tests.** Do not introduce additional test frameworks, speculative regression cases, or coverage-completion work.
7. **Do not use live ChatGPT conversations for routine verification.** Existing end-to-end tests remain explicitly opt-in.
8. **Preserve compatibility for existing consumers.** Maintain command names, successful stdout output, exit-code meanings, the final `NEXT:` stderr line, and the client interface except where necessary to correct demonstrated unsafe behavior.

The existing defaults remain unchanged: four maximum managed instances, ports 9336–9339, a 1200-second default deadline, maximum reasoning effort by default, and the existing prompt-size limit.

The implementation must also preserve exact stored-prompt verification, conversation-history proof, the early issuance of conversation IDs, and the distinction between an issued but unsettled response and a completed response.

### What takes priority

The most consequential problems are not code duplication.

The described implementation has several reachable paths where a send can be repeated after an uncertain outcome, including repeated clicks within a single invocation and removal of a reply reservation following an ambiguous failure.

These must be corrected before consolidating the corresponding code.

A smaller implementation that weakens these guarantees is not an acceptable result.

## 2. Redundancy decisions

### 2.1 Code duplication

The main script should retain the existing command handlers, but move repeated operations into shared functions with narrowly defined responsibilities.

Do not create a general workflow framework or introduce a large collection of strategy objects. The current duplication does not justify that complexity.

**1. Repeated error classification — merge**

The same error sequence appears in `fetch`, `render-check`, and `send`.

Create one shared UI-error classifier that accepts the observed page state and execution phase and returns the appropriate error classification.

Preserve the current distinctions between unreadable state, refusal, sign-out, and incorrect mode, except for the post-click uncertainty correction specified later.

Callers remain responsible for determining what phase they are in. The classifier must not infer whether a click occurred merely from a missing UI element.

The classifier owns the mapping from observable UI conditions to error categories. Individual commands must not reimplement that mapping.

**2. Repeated deadline helper — merge all seven occurrences**

Replace the three nested definitions and four inline implementations with one function that computes time remaining from the original monotonic deadline.

The existing alarm and per-DevTools-call deadlines remain.

No helper may create a fresh deadline or extend the original one.

**3. Effort enforcement — share the implementation, retain the checks**

Use one `ensure_effort` operation for both `send` and `reply`.

It must verify that the requested effort was actually selected, not merely that the interaction returned successfully.

Retain the separate checks where they protect different execution boundaries. In particular, a verification immediately before sending must not disappear because an earlier verification already succeeded.

Failure to establish the requested effort must continue to return exit 7.

**4. Issued-ID printing — merge**

Create one issuance operation responsible for:

- Verifying the stored prompt.
- Registering the conversation ID in the existing issued-ID ledger.
- Ensuring registration is durable.
- Printing the ID exactly once and flushing stdout.

Use it at every point where a new ID becomes established.

The conversation ID must still be printed before the assistant finishes generating its answer.

Do not add explanatory output to successful stdout, because other programs may parse it.

**5. Reply failure cleanup — merge five copies**

Create one reply cleanup operation, but distinguish two conditions.

Before any possible click, when the absence of a send is positively established, it may take back text and release the reply reservation.

After a click might have occurred, it must preserve the unresolved reservation and must not attempt to undo the send.

The existing five cleanup blocks should become calls into this shared operation. No independent implementations should remain.

**6. Repeated reply pre-checks and guard-arming — merge code, not verification points**

Retain two distinct verification boundaries:

1. Initial validation when preparing the reply.
2. Fresh validation and guard-arming immediately before the send click.

Both should call the same history-validation and guard-arming functions.

Do not eliminate the second check as redundant. The conversation can change between the first check and the click.

A guard established against an older snapshot must not be treated as authorization to send against a newer, unverified state.

**7. Conversation-tree traversal — merge**

Replace the three implementations that walk from the current node to the root with one deterministic traversal function.

It should produce one canonical representation of the conversation path, including the node identities used by the existing proof logic.

Preserve the existing ordering and identity rules.

**8. Cutting a path at the next prompt — merge**

Create one path-slicing operation used by all three callers.

It must retain the distinction between the saved conversation prefix and the newly submitted prompt.

This is particularly important for `reply`, where the existing prefix must remain unchanged.

**9. Snapshot, turn verification, and proof saving — partially merge**

Extract the shared proof pipeline:

1. Obtain the bracketed conversation snapshot.
2. Validate the expected conversation structure.
3. Verify the relevant stored prompt.
4. Persist the verified history proof.

Keep separate `send` and `reply` policies.

For `send`, the relevant proof concerns the newly created conversation and its first stored user message.

For `reply`, the proof concerns the unchanged saved prefix and the next stored user node.

These are different correctness guarantees. Do not merge them into a generic comparison that weakens either.

**10. Exact stored-text verification — merge**

Create one exact comparison implementation.

It must compare the stored message with the prompt after the existing JavaScript-equivalent trimming.

Do not introduce additional normalization, case folding, whitespace substitution, or fuzzy matching.

The shared implementation must support both first-message verification and reply-message verification.

**11. Token arm/parse/disarm — merge**

Create one guard-token lifecycle implementation.

It must preserve the existing restrictions on where tokens can be armed, what state they bind to, and how they are validated.

Disarm on safe terminal paths. Do not erase an unresolved guard merely because an exception occurred.

The send and reply paths may supply different guard conditions, but must not duplicate the token protocol.

**12. One-line wrapper — delete**

Inline the wrapper if it merely forwards arguments or returns another function's result.

Keep it only if removing it would destroy a genuine public interface or necessary abstraction boundary.

A wrapper that exists solely to give another function a second name is not useful here.

**13. Issued-file parsing — merge**

Use one parser for the append-only issued-ID ledger.

Preserve compatibility with its existing on-disk representation.

Both callers must use the same parsing and corruption-handling rules.

**14. Window-ID prefix matching — merge**

Use one matching operation.

Define the intended matching semantics once. It must distinguish a valid window identifier from another identifier that merely begins with the same characters.

Do not change unrelated window allocation behavior.

**15. `NEXT:` construction — consolidate completely**

The 59 custom `NEXT:` construction sites, 15 named constants, and ten-entry default table should no longer independently own user-facing recovery instructions.

Create a single outcome registry and formatter, with a small shared module only if needed to avoid importing the CLI's executable code into the client.

The formatter receives structured information about the failure, including:

- Exit code.
- Execution phase.
- Whether a click definitely did not occur, might have occurred, or was proven to occur.
- Whether an ID has been issued.
- The ID, when known.
- Whether the conversation proof is settled, incomplete, or contradicted.
- Whether owner action is required.
- Whether text might remain in the composer.

The outcome registry determines the final recovery instruction.

Keep context-specific information, but eliminate separately authored recovery prose.

Every nonzero command must still end stderr with exactly one actionable `NEXT:` line.

A single fixed message per exit code is **not sufficient**. The same exit code can arise before or after an ID has been issued.

### 2.2 What should not be consolidated

Do not merge operations merely because they have similar control flow.

In particular, preserve the distinctions between:

- Send and reply history invariants.
- Pre-click refusal and post-click uncertainty.
- An unknown send outcome and a known ID with an unsettled response.
- A temporarily unreadable UI and a positively contradicted history proof.
- Initial state verification and immediate pre-click verification.
- Instance reservation and conversation-history ownership.

These distinctions are more important than minimizing function count.

The preferred result is a smaller number of shared primitives with explicit callers, not one generic procedure controlled by many boolean options.

### 2.3 Documentation duplication

Use three sources of truth:

**Runtime configuration and outcome registry** own executable facts.

**`SKILL.md`** owns the caller-facing behavioral contract and operating procedure.

**The UI-contract document** owns the actual desktop UI assumptions, selectors, states, and proof-relevant UI behavior.

All remaining documents are explanatory material. They must link to these sources rather than maintain independent versions of their contents.

Apply these specific decisions:

**Managed ports and instance limits**

The executable configuration owns ports 9336–9339 and the default maximum of four managed instances.

`SKILL.md` is the only document that should explain their operational meaning, including the isolation from the owner's personal desktop window.

The UI contract must not contain a separate instance-limit default.

Remove its incorrect default of two.

**Per-port sign-in**

`SKILL.md` owns the fact that each managed instance requires its own sign-in and that sign-in is an owner action.

The owner-view guide may describe the visual steps, but must not restate the full sign-in policy or maintain another list of ports.

**Exit codes**

The shared runtime outcome registry owns numeric definitions and machine-readable recovery decisions.

`SKILL.md` owns the human explanation of how callers should respond, particularly to exits 5, 9, and 11.

The full exit-code table must not remain copied into the main script's docstring, the client, and the NEXT table.

CLI help should derive its definitions from the runtime registry. The client should consume or import the shared definitions rather than maintain a second numeric table.

**Exit 11**

Explain its meaning once in `SKILL.md`:

An ID was issued, but the assistant response was not proven settled. Fetch the existing conversation later; do not resend the prompt.

The other documents should link to that rule rather than repeat it.

**Owner authority**

`SKILL.md` owns the caller restrictions for sign-in, show, and uncertain resends.

The owner-view page should contain only owner-specific UI instructions.

**Parallel execution**

The parallel-runs document should describe scheduling and resource usage, not repeat command definitions, port ranges, recovery rules, or instance defaults.

Reference the canonical sections for those facts.

**FAQ**

Retain only genuinely explanatory answers.

If an FAQ entry simply restates a command's behavior or an exit code, replace it with a reference to the canonical definition or remove it.

**UI contract**

Keep the actual UI assumptions and observable invariants. Remove unrelated operating instructions and the two references to test files that no longer exist.

**Script docstring**

Keep a short description and entrypoint information. Do not maintain another copy of the command reference or exit-code table.

**Client module**

Keep documentation of its own API and return values. Remove duplicated CLI policy text and error-code definitions.

**Reaper**

Keep `reap` as an internal maintenance operation unless it already has a supported external use. Its lifecycle responsibility should be documented in one place within the maintenance section of `SKILL.md`.

Do not create additional documentation merely to describe the reaper.

### Documentation acceptance

At completion, every duplicated operational fact must have exactly one authoritative definition and no conflicting copies.

In particular:

- Default instance cap is four everywhere.
- No reference to nonexistent test files remains.
- No recovery instruction says an ID was not issued when one has already been printed.
- No document instructs agents to resend automatically after an uncertain outcome.
- No document presents owner-only operations as ordinary agent operations.

Documentation size should decrease, but line count is not the acceptance criterion. Consistency and clear ownership are.

## 3. Stricter scripting

The governing principle is:

**If the program can determine whether an operation is safe, enforce that decision in code. If it cannot determine that fact, do not replace uncertainty with an optimistic default.**

Caller instructions should describe what happened and how to proceed. They should not be the only mechanism protecting conversation integrity.

### 3.1 Background execution — enforce in the agent entrypoint

The caller's foreground shell terminates at approximately ten minutes, while `send` has a default deadline of twenty minutes.

This is a real mismatch.

The supported agent invocation path must run `send` as a detached process.

Implement one small agent-facing launcher that:

1. Creates a durable invocation record and private output files.
2. Starts the existing `send` implementation in a detached process that survives termination of the invoking shell.
3. Returns an invocation reference without waiting for generation to finish.
4. Preserves the child's stdout, stderr, exit status, and issued ID.
5. Allows the caller to inspect the invocation's recorded outcome.
6. Directs the caller to `fetch` when an ID exists and the response remains unsettled.

The launcher must not create a second conversation when checking progress.

The ordinary CLI may retain synchronous operation for direct use. Do not introduce a second implementation of the sending logic.

For `fetch`, the agent-facing workflow must use bounded foreground calls shorter than the shell's limit—for example, 300 seconds—and repeat fetching the same ID when appropriate.

No individual agent-facing foreground operation should depend on surviving the ten-minute shell termination.

**Done:** Sending no longer depends on an agent manually remembering to background the process.

### 3.2 Preventing uncertain resends — enforce durably

Currently, `NEXT:` tells the caller not to resend after exits 5, 9, and 11, but the tool accepts the same prompt again.

That must change.

Add a minimal durable attempt ledger alongside the existing issued-ID state.

Use the existing state directory and locking conventions. Do not introduce a database, external service, or new state-management framework.

Each attempt record must identify:

- A unique attempt ID.
- Operation type: `send` or `reply`.
- A digest and length of the trimmed prompt.
- The target conversation ID for replies.
- The relevant saved-history identity for replies.
- The managed instance/window involved, when assigned.
- Whether a click may have occurred.
- The issued conversation ID, when established.
- Current outcome and any owner-resolution record.

The ledger need not store the complete prompt. Avoid duplicating sensitive prompt contents.

Use append-only state transitions or atomic updates with equivalent crash safety. The unresolved state must be durable **before** the first possible send click.

Use one lock protecting attempt-state decisions across all managed instances, not separate instance-local checks that can race.

#### Required states

The implementation must distinguish at least these logical conditions:

**Safe before click:** No send occurred, and this is positively established.

**Click outcome unknown:** The click may have happened, but the application has not supplied adequate proof.

**Issued:** The exact stored prompt was proven and the conversation ID registered.

**Issued but unsettled:** An ID exists, but the response has not passed completion verification.

**Contradicted:** The stored prompt or required history proof failed verification.

**Settled:** The expected conversation history and response passed verification.

**Owner resolved:** The owner inspected a previously uncertain attempt and explicitly recorded what operation is permitted next.

These can be represented by a smaller number of stored states and attributes. They do not require a large state-machine library.

#### Resend rule

Before any new send click:

1. Check the durable attempt ledger.
2. If an unresolved or owner-hold attempt exists for the same exact trimmed prompt, refuse the new send.
3. For a reply, also refuse any new reply to a conversation with an unresolved previous reply, even when the proposed prompt differs.
4. Never treat a process restart, instance change, expired timeout, or disappeared window as proof that the previous attempt failed.
5. Permit a new attempt only when the previous state proves that no click occurred, or when the owner has explicitly resolved the uncertainty and authorized the operation.

For a known issued ID, `fetch` and other non-mutating inspection operations remain allowed.

A successful fetch may establish that the original response is settled. It must not silently authorize a second submission of the same prompt after an owner-hold outcome.

The hold applies to unresolved attempts, not every historical occurrence of identical text. An ordinary completed send must not create a permanent prohibition against ever using the same prompt again.

Use exact normalized-prompt identity, not semantic similarity. Do not introduce an LLM to decide whether two prompts mean the same thing.

#### Exit-specific behavior

**Exit 5:** Retain the uncertain attempt. No ID is available for ordinary fetching. Require owner inspection before retrying.

**Exit 9:** Retain the contradictory attempt, including any already issued ID. Require owner inspection. Do not automatically classify the outcome as a failed send.

**Exit 11:** Retain the issued ID and the owner-hold state. Allow fetching that ID, never automatically resending.

All three conditions must remain visible after process termination.

#### Crash safety

A process may terminate after recording its intention to click but before the click actually happens.

That must be treated conservatively as uncertain until reconciled. It is acceptable to require unnecessary owner inspection in this narrow case; it is not acceptable to risk an unrecognized duplicate send.

The existing issued-ID file must retain its current format. Do not change it in a way that breaks existing consumers.

Coordinate the issued ledger and attempt ledger under the same locking discipline. If the process terminates between their updates, recovery must preserve uncertainty rather than erase it.

**Done:** An agent cannot repeat a known uncertain attempt through the supported invocation path merely by running `send` again, changing instances, or restarting the process.

### 3.3 Send-click retrying — replace with one-click semantics

The current procedure permits up to ten send clicks while the composer still equals the prompt.

Replace that behavior.

A logical attempt may execute at most **one send click**.

After that click, the implementation may poll, inspect, and verify the application state as often as permitted by the deadline.

It must not click again solely because the composer remains unchanged.

If the click is positively proven not to have occurred, the operation may return the existing pre-click refusal outcome.

If a click occurred or its delivery cannot be ruled out, treat the result as uncertain until positive evidence establishes what happened.

Preserve the existing insertion retries and 4,000-character chunk verification. These occur before the send click and are a different kind of retry.

Do not conflate safe text insertion retries with potentially non-idempotent send clicks.

**Done:** One logical attempt contains no automatic second send click.

### 3.4 Reply reservations — enforce durable ownership

The existing `replied` mark is written before clicking and removed again on failure.

That rollback is safe only when the program can prove the click did not happen.

Change the reservation lifecycle:

1. Verify the saved history and its final assistant turn.
2. Establish the reply reservation.
3. Perform the immediate pre-click history validation.
4. Persist that the operation is entering the potentially irreversible click phase.
5. Execute at most one click.
6. Prove the next user node and unchanged history prefix.
7. Commit the reply as completed.

If execution fails before a possible click, the reservation may be released after safe cleanup.

If execution fails after the click becomes possible, the reservation remains unresolved. Do not remove it merely because a local operation failed.

A later invocation must refuse another reply to that conversation until the previous attempt is reconciled.

Do not attempt to remove text or navigate away from an uncertain reply as though that could undo a send.

**Done:** No ambiguous post-click failure can release a reply reservation and permit automatic resubmission.

### 3.5 Owner-only operations — enforce at the supported agent boundary

The owner has reserved three decisions:

- Signing in.
- Revealing a conversation.
- Authorizing a resend after an uncertain outcome.

These must not become ordinary automated agent decisions.

Use the agent-facing launcher as the supported execution boundary.

**Sign-in**

The agent-facing launcher must refuse `signin`.

The direct owner-operated CLI retains the existing sign-in command.

No background process, repair routine, or automatic recovery operation may initiate sign-in.

**Showing conversations**

The agent-facing launcher must reject `--show` and `show` unless there is explicit, action-specific owner authorization.

Authorization must identify the actual conversation or send invocation, not merely enable showing any conversation.

Without an available trusted authorization mechanism, the owner must invoke the operation directly.

Do not interpret the existence of a `--show` flag as evidence that the owner requested it.

**Resending**

Provide one narrow owner-operated resolution action for an uncertain attempt.

It must identify the attempt, display its known state and any issued ID, and record the owner's decision.

The agent-facing launcher must not be able to create its own clearance record.

Clearance is specific to an attempt and the next permitted action. Do not introduce a global `--force` or `--ignore-safety` option.

#### Important limitation

An unrestricted AI process running under the same OS identity as the owner cannot be securely distinguished from that owner by checking a CLI flag or environment variable.

Likewise, a pseudo-terminal is not proof of human presence.

Therefore, **do not implement `--owner-approved` as a self-asserted bypass**.

The supported agent entrypoint can enforce these restrictions for normal automated operation. Absolute protection against an agent deliberately bypassing that entrypoint would require an existing trusted approval channel or an OS-level permission boundary.

Neither is established in the supplied description, so do not invent an authentication system as part of this refactor.

Keep the direct owner-operation boundary explicit, and do not claim stronger identity verification than the implementation provides.

**Done:** Normal agent execution refuses owner-reserved operations, and no automatic recovery path manufactures owner approval.

### 3.6 Prompt language and JSON formatting — partially script, partially prose

The rule is that prompts should be written in English while retaining the owner's words as quotations.

A generic CLI cannot reliably establish that a natural-language prompt follows this instruction.

Do not introduce language detection, automatic translation, or prompt rewriting.

Instead:

- Put the prompt-construction instructions and canonical example in `SKILL.md`.
- Where the skill constructs prompts programmatically, use one English-language template.
- Preserve the owner's quoted words verbatim.
- Do not rewrite a caller-provided `--prompt-file`.
- Request JSON only when a program actually consumes the response as structured data.

The programmatic client may declare that it expects structured output and use the corresponding prompt template.

For ordinary human-readable responses, no JSON instruction should be added automatically.

The choice of response format belongs to the consuming workflow. It is not something the desktop transport should guess from the prompt's language.

**Done:** Program-generated prompts follow one canonical procedure, while arbitrary natural-language prompt quality remains an instruction rather than an unreliable runtime validator.

### 3.7 Port and window selection — refuse during normal agent operation

For routine `send`, the allocator should choose the managed instance and window.

The agent-facing launcher must reject caller-supplied `--port` and `--window`.

Retain these options for explicitly designated repair operations, where choosing a specific managed instance is necessary.

Record repair-mode use, including the selected instance and window.

Do not allow repair mode to bypass the managed-port range or access the owner's personal app.

The existing `reply` restriction against port and window selectors remains.

No automatic send/reply operation should select the owner's personal window under any circumstances.

**Done:** Ordinary agents cannot influence instance selection by supplying ports or window IDs.

### 3.8 Exit 8 and leftover composer text — enforce recording and reporting

Exit 8 may leave text in the composer.

The command must report this condition as structured outcome information, not only as free-form advice.

Record whether the composer is known clean, known dirty, or uncertain.

When its state is not clean, prevent that window from being reused as though it were an empty composer.

The agent-facing launcher must surface an explicit owner-action-required outcome when cleanup cannot be proven safe.

Do not automatically erase text from an unverified conversation.

The final `NEXT:` line must accurately distinguish a safe refusal from a refusal that may have left content behind.

**Done:** An exit 8 with possible leftover text produces a persistent, actionable indication and cannot silently contaminate the next send.

### 3.9 Instance growth, waiting, and cleanup — enforce through the existing allocator

Retain the current four-instance limit and managed ports.

Make the allocation order deterministic:

1. Prefer an available, ready managed instance.
2. If none exists, use an already running second instance when available.
3. If capacity permits and growth is enabled, start another managed instance.
4. Otherwise follow the existing wait/busy behavior.

Do not repeatedly retry an uncertain send merely because another instance becomes available.

Keep the existing `--no-grow` and `--wait` semantics.

The reaper should own routine cleanup of unused spare instances.

An instance is eligible for shutdown only when it has no active reservation or operation and shutdown will not destroy evidence required to reconcile an uncertain attempt.

Do not introduce a new background cleanup service.

An unresolved instance may be retired from allocation without immediately destroying the application state needed for inspection.

**Done:** Instance selection and cleanup require no discretionary caller instructions in the normal workflow.

### 3.10 Outcome messages — make them depend on proven state

The outcome formatter defined earlier must generate recovery instructions from the actual state of the operation.

Required distinctions include:

| Situation | Required recovery |
|---|---|
| Exit 5, no issued ID | Owner inspection; no automatic resend |
| Exit 9, no issued ID | Owner inspection of contradictory state |
| Exit 9, ID already issued | Report the ID and contradiction; no resend |
| Exit 11, issued ID | Fetch that ID later; no resend |
| Exit 8, clean composer | Safe pre-click refusal |
| Exit 8, possible leftover text | Report possible leftover text; prevent unsafe reuse |
| Exit 7 | Requested effort was not established; do not send |
| Exit 10 | Refuse use of an ID not issued by this tool |
| Exit 6 | Report lock contention without claiming a send occurred |

Preserve the existing numeric codes except where current behavior incorrectly reports a post-click unknown outcome as an ordinary failure.

The formatter must not recommend `fetch` when no ID is known.

It must not recommend resending after exits 5, 9, or 11.

The issued ID, when known, must be included in the recovery context regardless of whether the command ultimately succeeded.

**Done:** The same operation state always produces the same recovery instruction, and that instruction cannot contradict the durable attempt record.

## 4. Test reduction

The owner's testing policy is a constraint on this refactor, not a problem to solve by adding better tests.

Do not add permanent tests for the new state handling, the client parsers, the renderer, or the DevTools transport.

Use existing retained tests, source inspection, static checks, and temporary non-persistent experiments when necessary.

A temporary experiment must not be promoted into a permanent test without a separate, explicit delegation from the owner.

### 4.1 Selection rule for the 74 ledger entries

The 74 entries have two types of justification:

- 26 entries grounded in owner-approved contracts.
- 48 entries grounded in historical findings.

These numbers describe the current ledger, not the required final test count.

**Contract-grounded entries**

Treat the 26 entries as the first retention candidates.

For every entry, verify that its referenced guarantee is still owner-approved, its execution path remains reachable, and it adds an independently observable behavior not already covered by another retained test.

Keep one representative for each distinct behavior.

Merge redundant cases when they check the same outcome through the same logical path.

Delete a contract-grounded case if the guarantee is obsolete, its behavior is no longer reachable, or another retained test already establishes the same invariant.

**Finding-grounded entries**

Do not treat the fact that a defect was once found as independent authorization for a permanent test.

For each of the 48 entries, identify the owner-approved guarantee violated by the historical finding.

Keep the case only if it protects that guarantee through a reachable execution path not already represented by a retained test.

Otherwise delete it.

A finding-grounded case that qualifies for retention should be reclassified under the relevant owner-approved guarantee. Preserve a reference to the historical finding as supporting context, not as its sole justification.

Do not infer new owner approval merely because a historical finding was serious.

### 4.2 Decisions by behavior group

The following decisions apply to the existing test inventory. They do not authorize creating missing cases.

#### A. Command-line and prompt validation

**Keep:** One representative for each distinct owner-approved input invariant already covered, such as invalid arguments, empty prompts after trimming, and rejection of an oversized prompt.

A genuine boundary invariant can justify a distinct case. Repeated variations that establish the same input rejection cannot.

**Merge:** Equivalent invalid-input cases and repeated assertions about the same exit-2 behavior.

**Delete:** Historical malformed-input cases that no longer establish an additional reachable behavior.

Do not preserve a large input matrix merely because it previously existed.

#### B. Unissued conversation IDs

**Keep:** One existing contract-grounded case establishing that an ID not issued by this tool is refused.

**Merge:** Equivalent ID-rejection variations.

**Delete:** Duplicate malformed-ID cases unless they exercise independently required parsing behavior.

Preserve the ownership restriction itself.

#### C. Managed instance isolation

**Keep:** Existing contract-grounded cases that establish the boundary between managed instances and the owner's app.

The managed-port restriction and refusal to operate on an incorrect instance are distinct if they exercise different entry paths.

**Merge:** Repeated variants of the same wrong-window or unavailable-instance refusal.

**Delete:** Historical UI-shape cases whose only justification is a speculative future layout change.

Do not delete the owner-window isolation guarantee merely to make the test file shorter.

#### D. Reasoning effort

**Keep:** Existing tests proving that a requested effort is established or that failure to establish it returns exit 7.

Retain separate send and reply cases only when they exercise genuinely different enforcement paths after consolidation.

**Merge:** Duplicated assertions about the same effort-setting operation.

**Delete:** Permutations of effort values that add no distinct contractual guarantee.

The two runtime verification points do not automatically require two permanent tests.

#### E. Wrong page or composer

**Keep:** An existing test establishing pre-click refusal without sending.

Keep an existing leftover-composer case only if it is grounded in an approved guarantee and exercises a distinct reachable path.

**Merge:** Equivalent wrong-page refusals.

**Delete:** Hypothetical UI failure cases unsupported by a reachable path.

#### F. Stored prompt mismatch or reused conversation

**Keep:** Existing tests protecting exact stored-prompt equality.

Send and reply may retain separate representatives because they verify different message positions and history conditions.

Retain a reused-conversation case only if it establishes an independent contract rather than repeating the exact-text mismatch check.

**Merge:** Multiple tests that merely establish that unequal stored text cannot be accepted as successful.

**Delete:** Duplicated historical mismatch variants.

Do not weaken exact equality to reduce test count.

#### G. Unsettled or contradicted completion

**Keep:** Existing contract-grounded tests establishing that an unfinished response cannot be reported as completed.

Retain separate cases for an unsettled issued response and a contradicted history proof where both already exist and protect distinct guarantees.

The existing stable-read and bracketed-snapshot guarantees should remain represented only to the extent justified by the owner-approved contract.

**Merge:** Cases that establish the same final classification through equivalent conditions.

**Delete:** Repeated simulated generation interruptions that do not cover a distinct reachable path.

#### H. Changed conversation during reply

This group contains particularly important safety behavior, but its size alone does not justify retaining every test.

**Keep:** Existing contract-grounded representatives for distinct invariants:

- The saved conversation prefix must be unchanged.
- The expected preceding assistant turn must exist.
- The pre-click guard must refer to the current verified history.
- A potentially issued reply must not be treated as safely unsent.
- A reply must not append to a conversation whose required history proof is no longer valid.

Where several tests exercise the same invariant at the same boundary, retain one.

Where the same invariant must be checked at different execution boundaries because the conversation can change between them, separate existing cases may be justified.

**Merge:** Duplicated refusal and rollback scenarios.

**Delete:** Historical variations that merely change injected failure locations without changing the observable guarantee.

Do not preserve 15 separate recovery-message scenarios solely because this area has 15 `NEXT:` sites.

#### I. Changed or unreadable saved proof

**Keep:** Existing contract-grounded cases for refusing a changed proof and for handling an unreadable proof, if both represent distinct reachable conditions.

**Merge:** Equivalent file-corruption or proof-mismatch variants.

**Delete:** Repeated simulations that cannot occur through the current proof-loading path or do not add another contractual behavior.

Do not turn the entire file-I/O error space into a permanent test matrix.

#### J. Deadlines and unknown outcomes

**Keep:** Existing cases that distinguish the two essential boundaries:

1. Unknown outcome before ID issuance: exit 5.
2. Issued ID with unsettled completion: exit 11.

These are distinct guarantees and must not be merged into one generic timeout case.

Also retain one existing case distinguishing a server rate-limit/deadline outcome from a history contradiction if it is grounded in the approved error-classification contract.

**Merge:** The three described cases asserting that a deadline during rate limiting gives exit 5 rather than exit 9 into one representative.

**Merge:** The five described cases asserting that a local file failure after registration gives exit 11 rather than exit 9 into one representative of that behavior.

For either set, retain additional cases only if inspection reveals a genuinely independent reachable path with a distinct approved guarantee. The supplied description treats them as duplicate behavior, so the default decision is one each.

**Delete:** All redundant injected-failure permutations after that reduction.

#### K. Resending after uncertainty

**Keep:** Any existing contract-grounded test that genuinely protects the owner's no-resend guarantee through a reachable path.

**Merge:** Tests that duplicate the outcome guarantees already retained under F, G, H, or J.

**Delete:** Tests whose only assertion is that a `NEXT:` message contains advisory wording, when an equivalent contract-grounded assertion already establishes the required observable result.

A message telling an agent not to resend is not equivalent to enforcing that rule.

Do not add a new test for the attempt ledger without explicit owner delegation. The new implementation must instead be reviewed against the specified state transitions and existing guarantees.

### 4.3 Duplicate test infrastructure

The copied test helper and two verbatim harness blocks should be consolidated if their remaining callers survive the reduction.

Prefer one local helper in the existing guard-test file.

Do not create a new reusable testing package, fixtures directory, or abstraction layer merely to support a smaller number of retained tests.

If only one caller survives, inline the helper instead.

### 4.4 Missing coverage

The following are explicitly **not defects** under the owner's policy:

- No tests for the client's JSON-repair parsers.
- No tests for the render-check module.
- No tests for the DevTools transport module.
- Low or uneven test coverage.
- Hypothetical failures without a demonstrated reachable execution path.

Do not add tests for these areas.

Do not remove functioning production logic merely because it lacks a test.

### 4.5 Existing end-to-end tests

The two live-app end-to-end tests are handled separately from the ledger triage unless they already have corresponding ledger entries.

Retain either test only if it already satisfies the owner-approved-guarantee rule.

Otherwise delete it.

Any retained live-app test must remain explicitly opt-in and disabled during ordinary verification.

Do not execute a test that creates a real conversation merely to validate this refactor.

### 4.6 Evidence ledger

The evidence ledger should become smaller and more meaningful.

Each retained test entry should contain only what is necessary to establish:

- The retained test's identity.
- The owner-approved guarantee it protects.
- The distinct reachable behavior it exercises.
- An optional reference to the historical finding that demonstrated the path.

Remove orphaned entries and duplicated historical narratives.

The final ledger must correspond to the final retained tests.

Do not invent an exact target such as 20 or 30 tests. The correct count follows from the approved guarantees and genuinely distinct paths.

There is insufficient information in the supplied aggregate statistics to identify all 74 entries individually by name. The 71 functions, 132 parameterized cases, and 74 ledger lines also use different counting units.

The implementer must apply the decisions above to the actual ledger entries. No further design judgment is required: **retain an entry only when it satisfies the explicit retention rule; otherwise merge or delete it.**

## 5. Demonstrable defects and failure paths

The following are defects or enforcement gaps supported by the described implementation.

They are not inferred from missing test coverage.

### Defect 1 — Multiple clicks can submit the same prompt more than once

**Severity: Critical**

Path:

1. The composer contains the verified prompt.
2. The script clicks Send.
3. The application accepts the click, but the composer has not yet visibly changed.
4. The script observes that the composer still equals the prompt.
5. The retry loop permits another click.
6. The application may process both clicks.

The program has no proof that the first click failed before permitting the second.

This is a reachable duplicate-send path if the UI accepts both clicks.

**Required correction:** One click per logical attempt, followed by observation rather than another click.

### Defect 2 — The same uncertain send can be repeated in a new invocation

**Severity: Critical**

Path:

1. The script clicks Send.
2. The result is uncertain.
3. The command exits 5, 9, or 11.
4. The caller starts another `send` with the same prompt.
5. The tool has no durable pending-attempt restriction.
6. A second conversation can be created.

The recovery text says not to resend, but the program does not enforce it.

**Required correction:** Durable attempt tracking and refusal of unresolved duplicate submissions.

### Defect 3 — A failed reply can lose its duplicate-prevention mark after the click

**Severity: Critical**

Path:

1. A reply operation writes its `replied` reservation.
2. The send click occurs.
3. The application may have accepted the reply.
4. A later verification or local operation fails.
5. The failure handler removes the reservation.
6. A subsequent invocation can attempt the reply again.

The rollback is unsafe whenever the script cannot prove the click did not happen.

**Required correction:** Preserve unresolved reply reservations after any potentially executed click.

### Defect 4 — No visible registration after ten seconds is not proof of failure

**Severity: High**

Path:

1. The send click executes.
2. The application is slow to register or expose the new message.
3. No registration evidence appears within ten seconds.
4. The described procedure allows exit 1 for the no-sign outcome.
5. The caller may interpret that as an ordinary failed operation and retry.
6. The original click may nevertheless produce a stored message.

The observed absence of registration is insufficient to establish that no send occurred.

**Required correction:** If a click might have occurred, a registration timeout without negative proof must be classified as an unknown outcome, using exit 5 before issuance or exit 11 after issuance.

Reserve an ordinary failure outcome for conditions that do not conceal a possible send.

### Defect 5 — Foreground execution can terminate before the tool's own deadline

**Severity: High**

Path:

1. The agent starts a synchronous send.
2. The tool is permitted to wait 1200 seconds.
3. The foreground shell terminates at approximately 600 seconds.
4. The tool may be interrupted without completing its normal recovery reporting.
5. The caller may not know whether a conversation was issued.
6. A retry can produce a duplicate.

This is an integration defect between the supported caller environment and the tool's execution contract.

**Required correction:** Detached execution for agent-initiated sends, combined with durable attempt tracking.

Backgrounding alone is insufficient because it does not prevent an agent from repeating an unknown attempt.

### Defect 6 — Exit 9 can give a factually incorrect recovery instruction

**Severity: High**

The description establishes that two exit-9 paths occur after an ID has been printed, while the default `NEXT:` text says no ID was issued.

Path:

1. The script proves the stored prompt.
2. It records and prints the conversation ID.
3. Later history verification fails.
4. The command exits 9.
5. The default recovery text claims no ID was issued.

This directly contradicts the established state.

The caller may fail to preserve the issued ID or incorrectly treat the attempt as unregistered.

**Required correction:** Generate `NEXT:` from both the exit code and the recorded issuance state.

Do not change a genuine history contradiction into exit 11 merely because an ID exists. Exit 9 and exit 11 represent different problems.

### Defect 7 — Owner-only operations are accessible through the ordinary command surface

**Severity: Policy enforcement gap**

Path:

1. An automated agent invokes `signin`, `show`, or `send --show`.
2. The CLI accepts the command without verifying owner authorization.
3. The command performs an operation reserved for the owner.

This is an authorization gap in the described command surface, even if existing agents normally follow the written instructions.

**Required correction:** Restrict these operations at the supported agent entrypoint and require an owner-controlled action for exceptions.

As explained above, this does not constitute secure identity separation if the agent and owner have unrestricted access under the same OS identity.

### Confirmed documentation defects

The following are also defects, but not evidence of incorrect conversation processing:

- The UI contract says the default instance cap is two; the implementation uses four.
- The UI contract references two nonexistent test files.
- Exit-code and recovery documentation is duplicated sufficiently to have produced contradictory instructions.

Fix these during documentation consolidation.

### What is not established as a defect

Do not open separate defect work for the following without additional evidence:

- Repeated verification that may be protecting different execution times.
- The absence of transport or JSON-repair tests.
- A possible DOM change that has not occurred.
- A possible window-ID collision without evidence of a reachable incorrect selection.
- The size of the main script by itself.
- The number of historical test findings by itself.
- The lack of automatic recovery from a condition deliberately classified as uncertain.

The objective is to correct demonstrated unsafe paths, not to manufacture a comprehensive failure model for every component.

---

## 6. Implementation order

Use the following order. One implementer should complete it as a single refactor without delegating separate design work.

The stages are implementation checkpoints, not invitations to expand the scope.

### Step 0 — Inventory and baseline

Before editing, identify the existing files and command entrypoints.

Record:

- Main script and client module.
- Guard-test file and test runner.
- Evidence ledger.
- Skill page and associated documentation.
- Shared state directory and locking mechanism.
- Existing issued-ID file format.
- The environment flag controlling live-app tests.
- Current command behavior and exit codes.

Resolve the actual repository paths once. In the commands below, `$SKILL_DIR`, `$MAIN`, `$GUARD_TEST`, `$LEDGER`, and `$APP` refer to those discovered paths.

Useful baseline commands:

```bash
git status --short

wc -l "$MAIN" "$GUARD_TEST" "$LEDGER"

rg -n '9336|9337|9338|9339|NEXT:|--max-instances' "$SKILL_DIR"
```

Run the current guard-test suite using its existing runner, with live-app testing disabled.

Do not use `send` as a baseline verification command.

**Done when:** The implementer knows the current interfaces, state files, and existing test inventory, and has a baseline against which to compare the refactor.

### Step 1 — Correct irreversible-operation handling

Implement the safety changes before code deduplication:

1. Durable attempt records.
2. Cross-instance unresolved-attempt checks.
3. One-click send behavior.
4. Correct post-click uncertainty classification.
5. Durable reply reservations.
6. Safe handling of ambiguous cleanup.
7. State-aware recovery instructions.

Preserve the existing issued-ID format and early-print behavior.

This stage must not introduce automatic recovery that resends prompts.

**Done when:** Source-path review establishes all of the following:

- Every possible send click is preceded by durable attempt state.
- A logical attempt cannot click twice.
- No uncertain reply reservation can be removed automatically.
- No post-click unknown result is treated as a proven non-send.
- An issued ID cannot be forgotten by the recovery formatter.
- Retrying an unresolved attempt is refused across process restarts and managed instances.

Use the existing guard tests where applicable. Do not create new permanent tests for these changes.

### Step 2 — Consolidate the main script

Perform the code consolidation described in Section 2.

Recommended internal order:

1. Deadline helper.
2. UI failure classifier.
3. Outcome registry and formatter.
4. Issued-ID parser and issuance operation.
5. Conversation traversal and path slicing.
6. Exact stored-text verification.
7. Token lifecycle.
8. Shared proof pipeline.
9. Effort enforcement.
10. Reply cleanup.
11. Window-ID matching.
12. Removal of redundant wrappers.

Complete each consolidation across all call sites before moving to the next. Do not leave old and new implementations active simultaneously.

A shared function must have one responsibility and a clearly defined failure contract.

Do not replace the existing send and reply command handlers with one generic handler.

Useful checks:

```bash
python -m compileall -q "$SKILL_DIR"

git diff --check
```

Inspect the remaining definitions and call sites to confirm that the identified duplicated implementations no longer exist.

**Done when:** Each repeated behavior has one implementation owner, while all necessary verification boundaries remain in place.

### Step 3 — Script the caller procedure

Implement the supported agent-facing launcher and restrictions.

It must:

- Dispatch sends as detached operations.
- Preserve invocation results.
- Bound foreground fetching.
- Consult the durable attempt ledger.
- Refuse ordinary port/window selection.
- Refuse unauthorized owner-only operations.
- Surface owner-action-required states.
- Delegate instance selection to the existing allocator.

Keep the launcher small. It is an orchestration boundary, not an alternative desktop automation implementation.

Keep owner-operated maintenance commands available through their existing direct interface.

**Done when:** An agent following the skill's supported entrypoint has no discretionary decisions about backgrounding, instance choice, uncertain resends, or safe cleanup.

Prompt wording remains governed by the canonical written procedure.

### Step 4 — Consolidate documentation

Make `SKILL.md` the canonical caller procedure.

Update the UI contract so that it contains only the relevant UI assumptions and verified interaction rules.

Reduce the FAQ, owner-view, and parallel-runs documents to their distinct purposes.

Remove copied exit-code tables and duplicated recovery instructions.

Make the client refer to the shared outcome definitions.

Correct the known documentation drift.

Useful review command:

```bash
rg -n \
  '9336|9337|9338|9339|exit 11|NEXT:|--max-instances' \
  "$SKILL_DIR"
```

Inspect the remaining occurrences. Operational examples and references may legitimately remain, but they must not establish separate authoritative definitions.

**Done when:** Each operational fact has one authoritative source, the stale references are gone, and the documents contain no contradictory caller instructions.

### Step 5 — Reduce the tests and ledger

Apply the test decisions from Section 4.

Process contract-grounded entries first, then finding-grounded entries.

For each retained guarantee:

1. Identify the distinct reachable behaviors already represented.
2. Select the smallest set of existing cases that preserves those behaviors.
3. Merge duplicate cases.
4. Delete unnecessary cases.
5. Remove orphaned helpers.
6. Update the evidence ledger.

Do not add new test cases to replace deleted ones.

Do not add test cases for newly written production code without separate owner authorization.

Keep the existing live-app opt-in mechanism for any retained end-to-end tests.

Verify that the ledger is valid JSON Lines. For example:

```bash
python -c '
import json, sys
with open(sys.argv[1], encoding="utf-8") as f:
    for line in f:
        if line.strip():
            json.loads(line)
' "$LEDGER"
```

Run the retained guard tests using the existing runner, without enabling live-app tests. If the existing runner is pytest:

```bash
python -m pytest -q "$GUARD_TEST"
```

Confirm that the live-app test flag is unset before executing the command.

**Done when:** Every retained test has a current owner-approved guarantee and a distinct reachable purpose, every ledger entry matches a retained test, and no new permanent tests have been introduced.

### Step 6 — Final verification and handoff

Perform a final static and non-mutating runtime check.

Example command sequence:

```bash
python -m compileall -q "$SKILL_DIR"

python -m pytest -q "$GUARD_TEST"

git diff --check

"$APP" status

"$APP" instances

git diff --stat
```

As before, ensure live-app testing is disabled. Use the repository's existing test runner if it is not pytest.

Do not sign in, show private conversations, or send real prompts as part of routine verification.

Review the diff for new test files, duplicate configuration definitions, and accidental public-interface changes.

**Done when:** The changed code compiles, retained tests pass, status inspection works, and no unexplained changes remain.

---

## 7. Final acceptance criteria

The refactor is complete only when all of the following are true.

### Conversation integrity

- Exact stored-prompt equality remains mandatory.
- Conversation-history proof remains mandatory.
- The original deadline bounds the whole operation.
- Requested reasoning effort is verified.
- A send attempt performs at most one click.
- The issued ID is durably registered and printed exactly once.
- Exit 0 still means the response passed completion verification.
- Exit 11 still means an issued response remains unsettled.
- An uncertain attempt cannot be silently repeated.
- An uncertain reply cannot lose its duplicate-prevention reservation.
- History contradiction remains distinguishable from incomplete generation.

### Ownership and isolation

- Only managed instances are used.
- The owner's own app window remains outside the tool's operating scope.
- Sign-in is never initiated automatically.
- Showing a conversation requires owner authorization.
- Resending after uncertainty requires owner resolution.
- Ordinary agent execution cannot select arbitrary ports or windows.
- No self-asserted CLI flag is treated as proof of owner identity.

### Implementation structure

- Every identified duplicated code operation has one owner.
- Independent time-of-check safeguards remain.
- One runtime outcome registry determines recovery messages.
- No broad new workflow framework has been introduced.
- The client interface and issued-ID file format remain compatible.
- The total implementation is materially less repetitive without sacrificing proof requirements.

### Documentation

- The instance default is consistently four.
- Obsolete test-file references are removed.
- Exit-code descriptions are not independently maintained in multiple locations.
- `SKILL.md` is the sole caller-facing policy authority.
- UI-specific facts reside in the UI contract.
- No recovery instruction contradicts the operation's actual issuance state.

### Tests

- No permanent tests have been added.
- Redundant tests have been merged or deleted.
- Historical findings alone do not justify retention.
- Every remaining test has an owner-approved guarantee and a distinct reachable purpose.
- The evidence ledger matches the retained inventory.
- Live-app tests remain explicitly opt-in.
- Missing coverage is not reported as a defect.

### Completion report

The implementer should finish with a short report containing the following:

1. **Code:** Shared operations introduced and duplicate implementations removed.
2. **Safety:** Reachable failure paths corrected and any unresolved limitation.
3. **Procedure:** Caller decisions replaced by enforcement, and decisions deliberately left as instructions.
4. **Documentation:** Canonical sources established and drift removed.
5. **Tests:** Original and final function/case/ledger counts, with reasons for retaining any historical-finding cases.
6. **Verification:** Commands executed and their results.
7. **Compatibility:** Any deliberate change to previously observable behavior.

Do not report success based solely on a reduction in lines or passing tests.

The implementation must satisfy the behavioral acceptance criteria even in areas without permanent test coverage.

---

## 8. Explicit non-goals

Do not undertake the following as part of this work:

- Replacing Chrome DevTools Protocol.
- Switching desktop applications or automation frameworks.
- Supporting the owner's personal app window.
- Adding another managed instance beyond the existing four.
- Introducing a general job queue, database, or external scheduling service.
- Implementing a new authentication system.
- Redesigning the JSON-repair, rendering, or transport modules without a direct dependency on the specified refactor.
- Changing the response format or adding automatic prompt rewriting.
- Adding permanent tests or expanding coverage.
- Introducing automatic resends intended to improve reliability.
- Changing model selection or reasoning-effort policy.
- Replacing the current history-proof model with a less strict one.
- Optimizing for the smallest possible line count at the expense of safety.

The durable attempt ledger and small agent-facing launcher are permitted because they enforce explicit existing operating requirements. They must not grow into general-purpose infrastructure.

## 9. Final review judgment

The largest opportunity is not the repeated helper functions. Those are straightforward to consolidate.

The significant architectural problem is that **the tool has strong verification of what happened after a send, but insufficient durable control over what may have happened when verification fails.**

That distinction matters because ChatGPT sends are not safely retryable operations.

The intended execution model should therefore be:

**Before the click:** Verify, prepare, and durably reserve the operation.

**At the click:** Perform one potentially irreversible action.

**After the click:** Observe and prove the result without repeating the action.

**If proof fails:** Preserve uncertainty, retain any established ID, and stop automatic mutation.

**After owner inspection:** Permit only the specifically authorized recovery action.

This model also gives the refactor a useful boundary: shared functions can be consolidated aggressively inside each phase, while the phase transitions remain explicit.

For the tests, apply the opposite pressure. Retain only the cases that have a current contractual reason to exist. The 48 historical-finding entries are not entitled to permanent retention merely because they documented past engineering work.

**The desired result is not simply a smaller `chatgpt-app`. It is a smaller implementation with fewer independent decision points, a more reliable account of irreversible operations, and a procedure that no longer depends on the caller remembering safety-critical instructions.**