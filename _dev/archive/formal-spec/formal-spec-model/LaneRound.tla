---- MODULE LaneRound ----
\* Items 9 to 11 of docs/specs/formal-spec.md: a lane whose Spec has a model.
\* Writer, then the model-test author, then fixing reviewer rounds judged by
\* acceptance (scripts/check.py, which runs the model tests), with no outside
\* check.
\*
\* Assumptions where the Spec is silent:
\* - codeOK: the code keeps the model's properties. testOK: the model tests
\*   translate the model faithfully. A faithful test fails on bad code and
\*   passes good code; an unfaithful one may pass or fail either way.
\* - The writer, the author and the reviewer may each fail at their task.
\* - ReviewerSeesBadTest: TRUE means a reviewer always reports an unfaithful
\*   model test; FALSE means it may miss it, as any reader may.
\* - The Spec does not say what ends a disagreement over a model test; the
\*   lane review of harness/supervisor/farm.py stops the lane every
\*   REVIEW_PERIOD cycles, modelled as MaxRounds, after which the lane is
\*   escalated.
EXTENDS Naturals

CONSTANTS MaxRounds, ReviewerSeesBadTest

VARIABLES round, stage, codeOK, testOK, testTouched, item
vars == <<round, stage, codeOK, testOK, testTouched, item>>

Init ==
  /\ round = 1
  /\ stage = "writer"
  /\ codeOK \in BOOLEAN
  /\ testOK = FALSE
  /\ testTouched = FALSE
  /\ item = "none"          \* the open item handed to the next step

Writer ==
  /\ stage = "writer"
  /\ codeOK' \in BOOLEAN
  /\ stage' = "modeltest"
  /\ UNCHANGED <<round, testOK, testTouched, item>>

\* Item 10: the author writes (or, on a reported finding, rewrites) only
\* test files; item 11: only the author changes them.
ModelTest ==
  /\ stage = "modeltest"
  /\ testOK' \in BOOLEAN
  /\ testTouched' = FALSE
  /\ item' = "none"
  /\ stage' = "reviewer"
  /\ UNCHANGED <<round, codeOK>>

\* The fixing reviewer: fixes code (or fails to), reports a model test it
\* judges wrong, or edits a model test, which item 11 forbids.
Reviewer ==
  /\ stage = "reviewer"
  /\ \/ /\ codeOK' \in BOOLEAN
        /\ UNCHANGED testTouched
        /\ item' = IF ~testOK /\ ReviewerSeesBadTest THEN "test" ELSE "none"
     \/ /\ item' = "test"                     \* reports a model test
        /\ UNCHANGED <<codeOK, testTouched>>
     \/ /\ testTouched' = TRUE                \* edits a model test
        /\ item' = "none"
        /\ UNCHANGED codeOK
  /\ stage' = "judge"
  /\ UNCHANGED <<round, testOK>>

\* Whether the model tests pass on the judged commit.
TestsPass(pass) == IF testOK THEN pass = codeOK ELSE pass \in BOOLEAN

\* Item 9: done when acceptance passed and no item is open; item 11: a
\* reviewer's change to a model test fails the round as an open item.
Judge ==
  /\ stage = "judge"
  /\ \E pass \in BOOLEAN :
       /\ TestsPass(pass)
       /\ IF pass /\ ~testTouched /\ item = "none"
            THEN /\ stage' = "done"
                 /\ UNCHANGED <<round, item>>
            ELSE IF round = MaxRounds
                   THEN /\ stage' = "escalated"
                        /\ UNCHANGED <<round, item>>
                   ELSE /\ round' = round + 1
                        /\ stage' = IF item = "test" THEN "modeltest" ELSE "reviewer"
                        /\ item' = IF item = "test" THEN "test" ELSE "none"
  /\ UNCHANGED <<codeOK, testOK, testTouched>>

Ended == stage \in {"done", "escalated"} /\ UNCHANGED vars

Next == Writer \/ ModelTest \/ Reviewer \/ Judge \/ Ended

Spec == Init /\ [][Next]_vars /\ WF_vars(Writer \/ ModelTest \/ Reviewer \/ Judge)

\* ---- Properties ----

\* A lane is done only with code that keeps the model's properties.
DoneMeansCodeKeepsModel == stage = "done" => codeOK

\* A lane is done only with the model tests as their author left them.
DoneWithUntouchedTests == stage = "done" => ~testTouched

\* Every lane ends, done or escalated.
LaneEnds == <>(stage \in {"done", "escalated"})
====
