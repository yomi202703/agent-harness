---- MODULE Review ----
\* Items 5, 6 and 8 of docs/specs/formal-spec.md as revised on 2026-12-02
\* (adoption checks the reviewed snapshot and its blocking findings only):
\* `state ... checking` refuses `undisposed`, runs the model check on one
\* snapshot (reusing a recorded result for a model already checked), refuses
\* `unchanged`, and starts a review of that snapshot; the review records its
\* findings; `dispose` records a disposition; adoption needs the latest
\* review to have read the current snapshot, its blocking finding (if any) to
\* be `kept`, and a passing model check of the snapshot's model.
\*
\* Assumptions where the Spec is silent:
\* - A snapshot is a pair of a Spec text and a model; editing changes either.
\* - One `checking` call is one step under the directory lock (the snapshot
\*   race is [M4] of the Spec, not repeated here); `dispose` and the review's
\*   record each take the lock, so each is one step.
\* - Only a blocking finding needs a disposition before the next review; a
\*   review's findings are abstracted to: open or disposed, whether one
\*   blocks, and whether the blocking one was kept. Which findings block is
\*   left to the review's nondeterministic choice.
\* - A TLC run can fail for the environment (java missing, jar mismatch,
\*   time limit on a loaded machine) at most MaxEnv times in all.
\*   CacheEnv: TRUE when such a failure is recorded as the model's result
\*   and reused; FALSE when only TLC's own verdicts are reused.
\* - ChangedNeedsEdit: TRUE when `dispose` refuses `changed` (and
\*   `excluded`, `deferred`) while the Spec is the snapshot the review read;
\*   FALSE when any word is accepted.
\* - ReviewWhenBlocked: TRUE when the `unchanged` refusal does not apply
\*   while a blocking finding of the latest review is not `kept`; FALSE when it
\*   always applies to the snapshot the latest review read.
\* - The owner may keep a blocking finding or have the Spec changed; edits are
\*   finite (MaxEdits).
EXTENDS Naturals

CONSTANTS Texts, Models, Good, MaxEdits, MaxEnv, CacheEnv, ChangedNeedsEdit, ReviewWhenBlocked

None == <<>>
Snaps == Texts \X Models
Results == {"none", "pass", "fail", "env"}
Rec == [s : Snaps \cup {None}, open : BOOLEAN, blocks : BOOLEAN, kept : BOOLEAN]

VARIABLES snap, edits, envs, results, review, latest, adopted, atAdopt
vars == <<snap, edits, envs, results, review, latest, adopted, atAdopt>>

TypeOK ==
  /\ snap \in Snaps
  /\ edits \in 0..MaxEdits
  /\ envs \in 0..MaxEnv
  /\ results \in [Models -> Results]
  /\ review \in Snaps \cup {None}
  /\ latest \in Rec
  /\ atAdopt \in Rec

Init ==
  /\ snap \in Snaps
  /\ edits = 0
  /\ envs = 0
  /\ results = [m \in Models |-> "none"]
  /\ review = None
  /\ latest = [s |-> None, open |-> FALSE, blocks |-> FALSE, kept |-> FALSE]
  /\ adopted = None
  /\ atAdopt = [s |-> None, open |-> FALSE, blocks |-> FALSE, kept |-> FALSE]

Edit ==
  /\ adopted = None
  /\ edits < MaxEdits
  /\ \E n \in Snaps \ {snap} : snap' = n
  /\ edits' = edits + 1
  /\ UNCHANGED <<envs, results, review, latest, adopted, atAdopt>>

Reusable(m) ==
  \/ results[m] \in {"pass", "fail"}
  \/ CacheEnv /\ results[m] = "env"

\* `state --name NAME checking`, in the order form, undisposed, running,
\* model check, unchanged.
Checking ==
  /\ adopted = None
  /\ ~(latest.open /\ latest.blocks)
  /\ review = None
  /\ LET m == snap[2] IN
       \E outcome \in IF Reusable(m) THEN {results[m]}
                      ELSE (IF envs < MaxEnv THEN {"env"} ELSE {})
                           \cup {IF m \in Good THEN "pass" ELSE "fail"} :
         /\ results' = [results EXCEPT ![m] = outcome]
         /\ envs' = IF outcome = "env" /\ ~Reusable(m) THEN envs + 1 ELSE envs
         /\ review' = IF /\ outcome = "pass"
                         /\ \/ latest.s /= snap
                            \/ ReviewWhenBlocked /\ latest.blocks /\ ~latest.kept
                       THEN snap ELSE review
  /\ UNCHANGED <<snap, edits, latest, adopted, atAdopt>>

\* The review ends and records its findings for the snapshot it read.
Record ==
  /\ review /= None
  /\ \E blocks \in BOOLEAN :
       latest' = [s |-> review, open |-> TRUE, blocks |-> blocks, kept |-> FALSE]
  /\ review' = None
  /\ UNCHANGED <<snap, edits, envs, results, adopted, atAdopt>>

\* `dispose`: kept on the owner's word, or changed (or excluded, deferred).
Dispose ==
  /\ latest.open
  /\ \E keep \in BOOLEAN :
       /\ (~keep /\ ChangedNeedsEdit) => snap /= latest.s
       /\ latest' = [latest EXCEPT !.open = FALSE, !.kept = keep]
  /\ UNCHANGED <<snap, edits, envs, results, review, adopted, atAdopt>>

Adoptable ==
  /\ latest.s = snap
  /\ latest.blocks => (~latest.open /\ latest.kept)

Adopt ==
  /\ adopted = None
  /\ Adoptable
  /\ adopted' = snap
  /\ atAdopt' = latest
  /\ UNCHANGED <<snap, edits, envs, results, review, latest>>

Ended == adopted /= None /\ UNCHANGED vars

Next == Edit \/ Checking \/ Record \/ Dispose \/ Adopt \/ Ended

Spec == Init /\ [][Next]_vars
        /\ WF_vars(Checking) /\ WF_vars(Record) /\ WF_vars(Dispose)
        /\ WF_vars(Adopt)

\* ---- Properties ----

AdoptedModelPassed == adopted /= None => adopted[2] \in Good
\* `atAdopt` is the latest review's record when adoption happened; a review
\* still running then may record later.
AdoptedWasReviewed == adopted /= None => atAdopt.s = adopted
AdoptedBlockingKept == adopted /= None => (atAdopt.blocks => atAdopt.kept)
NoReviewOverOpenFindings == review /= None => ~(latest.open /\ latest.blocks)
\* Once the agent stops editing on a snapshot whose model passes, the
\* investigation is adopted.
GoodIsAdopted ==
  [](edits = MaxEdits /\ snap[2] \in Good => <>(adopted /= None))
====
