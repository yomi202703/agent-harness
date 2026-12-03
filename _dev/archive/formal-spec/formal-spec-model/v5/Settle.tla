---- MODULE Settle ----
\* Items 4, 5 and 7 and the table "The review" of docs/specs/formal-spec.md as
\* review 21 read it, with `settled`, a failed review and a killed one.
\* - AcceptFirst: TRUE when `settled` accepts whenever `adopt` would, also
\*   after a failed review (item 7); FALSE when a failed review refuses first.
\* - RunningFirst: TRUE when `settled`, refusing, names waiting for a running
\*   review before anything else; FALSE when it names a failed review first.
\* - Nudge: TRUE when an agent waiting for a review that no longer runs gets to
\*   run `settled` again (the owner writes to it); FALSE when it waits on.
EXTENDS Naturals

CONSTANTS Texts, MaxEdits, MaxFails, MaxKills, AcceptFirst, RunningFirst, Nudge

None == "none"
VARIABLES snap, edits, fails, kills, review, latest, failed, agent
vars == <<snap, edits, fails, kills, review, latest, failed, agent>>

TypeOK ==
  /\ snap \in Texts
  /\ review \in Texts \cup {None}
  /\ latest \in [s : Texts \cup {None}, open : BOOLEAN, blocks : BOOLEAN, kept : BOOLEAN]
  /\ failed \in BOOLEAN
  /\ agent \in {"idle", "waiting", "ownerword", "settled"}

Init ==
  /\ snap \in Texts
  /\ edits = 0 /\ fails = 0 /\ kills = 0
  /\ review = None
  /\ latest = [s |-> None, open |-> FALSE, blocks |-> FALSE, kept |-> FALSE]
  /\ failed = FALSE
  /\ agent = "idle"

Adoptable == latest.s = snap /\ (latest.blocks => ~latest.open /\ latest.kept)
Undisposed == latest.open /\ latest.blocks
Unchanged == latest.s = snap /\ (latest.blocks => latest.kept)

Edit ==
  /\ edits < MaxEdits
  /\ \E n \in Texts \ {snap} : snap' = n
  /\ edits' = edits + 1
  /\ agent' = IF agent = "settled" THEN "idle" ELSE agent
  /\ UNCHANGED <<fails, kills, review, latest, failed>>

\* `checking`, when nothing is undisposed.
Start ==
  IF review /= None THEN agent' = "waiting" /\ UNCHANGED review
  ELSE IF Unchanged THEN agent' = "idle" /\ UNCHANGED review
  ELSE agent' = "waiting" /\ review' = snap

\* `settled`, and then the step it names.
Act ==
  /\ agent = "idle"
  /\ UNCHANGED <<snap, edits, fails, kills, latest, failed>>
  /\ IF Adoptable /\ (AcceptFirst \/ ~failed)
       THEN agent' = "settled" /\ UNCHANGED review
     ELSE IF RunningFirst /\ review /= None
       THEN agent' = "waiting" /\ UNCHANGED review
     ELSE IF failed
       THEN agent' = "ownerword" /\ UNCHANGED review
     ELSE ~Undisposed /\ Start

\* The owner has the failed review run again: `checking`, without `settled`.
Rerun ==
  /\ agent = "ownerword"
  /\ ~Undisposed
  /\ Start
  /\ UNCHANGED <<snap, edits, fails, kills, latest, failed>>

Record ==
  /\ review /= None
  /\ \E b \in BOOLEAN : latest' = [s |-> review, open |-> TRUE, blocks |-> b, kept |-> FALSE]
  /\ review' = None /\ failed' = FALSE /\ agent' = "idle"
  /\ UNCHANGED <<snap, edits, fails, kills>>

Fail ==
  /\ review /= None /\ fails < MaxFails
  /\ fails' = fails + 1
  /\ review' = None /\ failed' = TRUE /\ agent' = "ownerword"
  /\ UNCHANGED <<snap, edits, kills, latest>>

\* The review's processes end with nothing recorded and no message.
Kill ==
  /\ review /= None /\ kills < MaxKills
  /\ kills' = kills + 1
  /\ review' = None
  /\ UNCHANGED <<snap, edits, fails, latest, failed, agent>>

Asked ==
  /\ Nudge
  /\ agent = "waiting" /\ review = None
  /\ agent' = "idle"
  /\ UNCHANGED <<snap, edits, fails, kills, review, latest, failed>>

Dispose ==
  /\ Undisposed
  /\ \E keep \in BOOLEAN :
       /\ ~keep => snap /= latest.s
       /\ latest' = [latest EXCEPT !.open = FALSE, !.kept = keep]
  /\ UNCHANGED <<snap, edits, fails, kills, review, failed, agent>>

KeepAfter ==
  /\ ~latest.open /\ latest.blocks /\ ~latest.kept
  /\ latest' = [latest EXCEPT !.kept = TRUE]
  /\ UNCHANGED <<snap, edits, fails, kills, review, failed, agent>>

Next == Edit \/ Act \/ Rerun \/ Record \/ Fail \/ Kill \/ Asked \/ Dispose \/ KeepAfter

\* A kept finding set again before adoption is the owner's choice, so KeepAfter
\* and Edit, Fail and Kill are not fair.
Spec == Init /\ [][Next]_vars
        /\ WF_vars(Act) /\ WF_vars(Rerun) /\ WF_vars(Record) /\ WF_vars(Asked) /\ WF_vars(Dispose)

SettledIsAdoptable == agent = "settled" => Adoptable
NoOwnerWordWhileRunning == agent = "ownerword" => review = None
\* Once the edits stop, a settled investigation is reached for good, unless the
\* reviews keep blocking with findings the owner disposes `changed` each time,
\* which an unedited Spec refuses.
Settles == [](edits = MaxEdits => <>(agent = "settled"))
====
