---- MODULE Investigation ----
\* Items 3 and 6 of docs/specs/formal-spec.md: `state ... checking` runs the
\* model check, then starts the bare check; /adopt and admit.
\*
\* Assumptions where the Spec is silent:
\* - "Content" is the Spec and its model together, identified by hash; an
\*   edit may return to earlier content, so content is a value of a small set.
\* - Whether a content's model passes TLC is fixed by the content (Good).
\* - The investigate agent's edits may happen while a `checking` call runs
\*   (the call may run for minutes; the agent's shell may move on).
\* - A `checking` call may be killed before it records anything: a crash, or
\*   the agent's shell timing out. UnboundedKills: TRUE when the shell's
\*   timeout is below TLC's 5-minute limit, so kills can recur forever;
\*   FALSE when only finitely many crashes happen (MaxKills).
\* - The bare check always completes (a failed one is the same as no run,
\*   and the agent's next `checking` starts another).
\* - RecordSnapshot: the model check's record names the content TLC read
\*   (TRUE) or the content on disk when TLC ends (FALSE).
\*   BareGetsSnapshot: the bare check reviews the content TLC checked
\*   (TRUE) or reads the Spec from disk again when it starts (FALSE, as
\*   scripts/investigate.py `bare` does today).
EXTENDS Naturals

CONSTANTS Contents, Good, MaxEdits, MaxKills, UnboundedKills,
          RecordSnapshot, BareGetsSnapshot

None == "none"

VARIABLES content, edits, run, kills, modelRec, bare, adopted
vars == <<content, edits, run, kills, modelRec, bare, adopted>>

TypeOK ==
  /\ content \in Contents
  /\ edits \in 0..MaxEdits
  /\ run \in Contents \cup {None}
  /\ kills \in 0..MaxKills
  /\ modelRec \in [c : Contents \cup {None}, ok : BOOLEAN]
  /\ bare \in [st : {"none", "running", "completed"}, c : Contents \cup {None}]
  /\ adopted \in Contents \cup {None}

Init ==
  /\ content \in Contents
  /\ edits = 0
  /\ run = None
  /\ kills = 0
  /\ modelRec = [c |-> None, ok |-> FALSE]
  /\ bare = [st |-> "none", c |-> None]
  /\ adopted = None

\* The investigate agent edits the Spec or its model.
Edit ==
  /\ adopted = None
  /\ edits < MaxEdits
  /\ \E n \in Contents \ {content} : content' = n
  /\ edits' = edits + 1
  /\ UNCHANGED <<run, kills, modelRec, bare, adopted>>

\* `state --name NAME checking` begins: TLC reads the content.
CheckStart ==
  /\ adopted = None
  /\ run = None
  /\ run' = content
  /\ UNCHANGED <<content, edits, kills, modelRec, bare, adopted>>

\* TLC ends; the call records the result and, when the model passed and the
\* `unchanged` and `running` refusals do not apply, starts the bare check.
CheckEnd ==
  /\ run /= None
  /\ LET rec == IF RecordSnapshot THEN run ELSE content
         rev == IF BareGetsSnapshot THEN run ELSE content
     IN /\ modelRec' = [c |-> rec, ok |-> run \in Good]
        /\ IF /\ run \in Good
              /\ ~(bare.st = "completed" /\ bare.c = rev)
              /\ bare.st /= "running"
             THEN bare' = [st |-> "running", c |-> rev]
             ELSE UNCHANGED bare
  /\ run' = None
  /\ UNCHANGED <<content, edits, kills, adopted>>

\* The call is killed before it records anything.
CheckKilled ==
  /\ run /= None
  /\ UnboundedKills \/ kills < MaxKills
  /\ run' = None
  /\ kills' = IF UnboundedKills THEN kills ELSE kills + 1
  /\ UNCHANGED <<content, edits, modelRec, bare, adopted>>

BareDone ==
  /\ bare.st = "running"
  /\ bare' = [bare EXCEPT !.st = "completed"]
  /\ UNCHANGED <<content, edits, run, kills, modelRec, adopted>>

\* Item 6: adopt and admit refuse unless the review read the current content
\* and the latest model check of the current content passed.
Adoptable ==
  /\ bare.st = "completed" /\ bare.c = content
  /\ modelRec.c = content /\ modelRec.ok

Adopt ==
  /\ adopted = None
  /\ Adoptable
  /\ adopted' = content
  /\ UNCHANGED <<content, edits, run, kills, modelRec, bare>>

Ended == adopted /= None /\ UNCHANGED vars

Next ==
  \/ Edit
  \/ CheckStart
  \/ CheckEnd
  \/ CheckKilled
  \/ BareDone
  \/ Adopt
  \/ Ended

\* The agent runs `checking` whenever no call runs; a call not killed ends;
\* a started bare check completes; an adoptable investigation is adopted.
Spec == Init /\ [][Next]_vars
        /\ WF_vars(CheckStart) /\ WF_vars(CheckEnd)
        /\ WF_vars(BareDone) /\ WF_vars(Adopt)

\* ---- Properties ----

\* Only content whose model passed TLC is adopted.
AdoptedModelPassed == adopted /= None => adopted \in Good
\* Only content the bare check read is adopted.
AdoptedWasReviewed == adopted /= None => bare.c = adopted
\* The bare check never reviews content whose model fails.
BareReviewsPassingModel == bare.st /= "none" => bare.c \in Good
\* Once the agent stops editing on content whose model passes, the
\* investigation is adopted.
GoodContentIsAdopted ==
  [](edits = MaxEdits /\ content \in Good => <>(adopted /= None))
====
