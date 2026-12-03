---- MODULE LaneRound ----
\* Items 9 to 11 of docs/specs/formal-spec.md: a lane whose Spec has a model.
\* Writer, then the model-test author, then fixing-reviewer rounds judged by
\* acceptance (scripts/check.py, which runs the model tests); no outside check.
\*
\* Assumptions where the Spec is silent:
\* - codeOK: the code keeps the model's properties.
\* - A model test is faithful when its invariants agree with the model's
\*   (testInv, which scripts/check_model_tests.py checks) and its abstraction
\*   function and rules stand for the code's state and operations (testAbs,
\*   which no script checks). AbsCanBeWrong = FALSE assumes testAbs always.
\* - A faithful model test fails on code that breaks the model and passes
\*   code that keeps it; an unfaithful one may pass or fail either way. The
\*   author's random run behaves the same way.
\* - ReviewerSeesBadTest: TRUE means a reviewer reports every unfaithful
\*   model test; FALSE means it may miss one.
\* - The author may fail the translation check any number of times.
\*   BoundedTries: TRUE stops the lane as blocked after MaxTries failures in
\*   one run of the author; FALSE has the author try until the check passes.
\* - The lane review of harness/supervisor/farm.py, every REVIEW_PERIOD
\*   cycles, is modelled as MaxRounds, after which the lane is escalated.
EXTENDS Naturals

CONSTANTS MaxRounds, MaxTries, BoundedTries, AbsCanBeWrong, ReviewerSeesBadTest

Items == {"accept", "random", "edit", "testfinding", "finding"}
Stages == {"writer", "author", "reviewer", "judge", "done", "escalated", "blocked"}
Final == {"done", "escalated", "blocked"}

VARIABLES round, stage, codeOK, testInv, testAbs, tries, edited, items
vars == <<round, stage, codeOK, testInv, testAbs, tries, edited, items>>

TypeOK ==
  /\ round \in 1..MaxRounds
  /\ stage \in Stages
  /\ codeOK \in BOOLEAN
  /\ testInv \in BOOLEAN
  /\ testAbs \in BOOLEAN
  /\ tries \in 0..MaxTries
  /\ edited \in BOOLEAN
  /\ items \in SUBSET Items

Faithful == testInv /\ testAbs

Init ==
  /\ round = 1
  /\ stage = "writer"
  /\ codeOK = FALSE
  /\ testInv = FALSE
  /\ testAbs = FALSE
  /\ tries = 0
  /\ edited = FALSE
  /\ items = {}

Writer ==
  /\ stage = "writer"
  /\ codeOK' \in BOOLEAN
  /\ stage' = "author"
  /\ UNCHANGED <<round, testInv, testAbs, tries, edited, items>>

\* Item 10: the author writes the model tests (or, on a finding or a
\* reviewer's edit, takes or reverts the edit and rewrites them); the stage
\* ends once scripts/check_model_tests.py passes, then runs the random run.
AuthorWrites ==
  /\ stage = "author"
  /\ \E inv \in BOOLEAN, abs \in IF AbsCanBeWrong THEN BOOLEAN ELSE {TRUE} :
       /\ testInv' = inv
       /\ testAbs' = abs
       /\ edited' = FALSE
       /\ IF inv
            THEN \E caught \in BOOLEAN :
                   /\ (inv /\ abs) => (caught = ~codeOK)
                   /\ items' = IF caught THEN {"random"} ELSE {}
                   /\ stage' = "reviewer"
                   /\ tries' = 0
            ELSE /\ items' = {}
                 /\ IF BoundedTries
                      THEN /\ tries' = tries + 1
                           /\ stage' = IF tries + 1 = MaxTries THEN "blocked" ELSE "author"
                      ELSE /\ UNCHANGED tries
                           /\ stage' = "author"
  /\ UNCHANGED <<round, codeOK>>

\* The fixing reviewer works on the open items: fixes code (or fails to),
\* reports a model test it judges wrong, leaves findings unfixed, or edits a
\* model test.
Reviewer ==
  /\ stage = "reviewer"
  /\ codeOK' \in BOOLEAN
  /\ \E reportTest \in BOOLEAN, unfixed \in BOOLEAN, edit \in BOOLEAN :
       /\ (~Faithful /\ ReviewerSeesBadTest) => reportTest
       /\ edited' = (edited \/ edit)
       /\ items' = (IF reportTest THEN {"testfinding"} ELSE {})
                   \cup (IF unfixed THEN {"finding"} ELSE {})
  /\ stage' = "judge"
  /\ UNCHANGED <<round, testInv, testAbs, tries>>

\* Item 9: acceptance runs; a round is done when it passed and no item is
\* open; a model test the reviewer changed is an open item; a test finding
\* or an edit sends the next round to the author first.
Judge ==
  /\ stage = "judge"
  /\ \E pass \in BOOLEAN :
       /\ Faithful => (pass = codeOK)
       /\ LET open == items \cup (IF pass THEN {} ELSE {"accept"})
                            \cup (IF edited THEN {"edit"} ELSE {})
          IN IF open = {}
               THEN /\ stage' = "done"
                    /\ UNCHANGED <<round, items>>
               ELSE IF round = MaxRounds
                      THEN /\ stage' = "escalated"
                           /\ items' = open
                           /\ UNCHANGED round
                      ELSE /\ round' = round + 1
                           /\ items' = open
                           /\ stage' = IF open \cap {"edit", "testfinding"} /= {}
                                         THEN "author" ELSE "reviewer"
  /\ UNCHANGED <<codeOK, testInv, testAbs, tries, edited>>

Ended == stage \in Final /\ UNCHANGED vars

Next ==
  \/ Writer
  \/ AuthorWrites
  \/ Reviewer
  \/ Judge
  \/ Ended

Spec == Init /\ [][Next]_vars
        /\ WF_vars(Writer) /\ WF_vars(AuthorWrites) /\ WF_vars(Reviewer) /\ WF_vars(Judge)

\* ---- Properties ----

\* A lane is done only with code that keeps the model's properties.
DoneMeansCodeKeepsModel == stage = "done" => codeOK
\* A lane is done only with model tests whose translation check passed.
DoneWithCheckedTests == stage = "done" => testInv
\* A lane is done only with the model tests as their author left them.
DoneWithAuthorsTests == stage = "done" => ~edited
\* Every lane ends: done, escalated or blocked.
LaneEnds == <>(stage \in Final)
====
