---- MODULE Investigation ----
\* Items 3, 5 and 6 of docs/specs/formal-spec.md: `state ... checking`, the
\* model check (TLC), the bare check and `/adopt`.
\*
\* Assumptions where the Spec is silent:
\* - "Content" is the Spec and its model together, identified by hash; an
\*   agent's edit may return to content it had before (a revert), so content
\*   is a value from a small set, not a counter.
\* - Whether a content's model passes TLC is fixed by the content (Good).
\* - A bare check always completes; failed bare checks are left out.
\* - The Spec does not say whether TLC runs before or after the `unchanged`
\*   and `running` refusals. TlcFirst = TRUE: TLC runs first on every
\*   `checking`; FALSE: the refusals come first, as today's code orders the
\*   `form`, `unchanged` and `running` refusals before it starts anything.
EXTENDS Naturals

CONSTANTS Contents, Good, MaxEdits, TlcFirst

None == "none"

VARIABLES content, edits, modelRec, bare, adopted
vars == <<content, edits, modelRec, bare, adopted>>

Init ==
  /\ content \in Contents
  /\ edits = 0
  /\ modelRec = [c |-> None, ok |-> FALSE]   \* status.json: latest model check
  /\ bare = [st |-> "none", c |-> None]      \* status.json: latest bare check
  /\ adopted = None

\* The investigate agent edits the Spec or its model.
Edit ==
  /\ adopted = None
  /\ edits < MaxEdits
  /\ \E n \in Contents \ {content} : content' = n
  /\ edits' = edits + 1
  /\ UNCHANGED <<modelRec, bare, adopted>>

ReviewedNow == bare.st = "completed" /\ bare.c = content   \* `unchanged`
Running == bare.st = "running"                             \* `running`
TlcRecord == modelRec' = [c |-> content, ok |-> content \in Good]
StartBare == bare' = [st |-> "running", c |-> content]

\* `state --name NAME checking`, TLC before the refusals.
CheckTlcFirst ==
  /\ TlcRecord
  /\ IF content \in Good /\ ~ReviewedNow /\ ~Running
       THEN StartBare
       ELSE UNCHANGED bare

\* `state --name NAME checking`, the refusals before TLC.
CheckRefusalsFirst ==
  IF ReviewedNow \/ Running
    THEN UNCHANGED <<modelRec, bare>>
    ELSE /\ TlcRecord
         /\ IF content \in Good THEN StartBare ELSE UNCHANGED bare

Check ==
  /\ adopted = None
  /\ IF TlcFirst THEN CheckTlcFirst ELSE CheckRefusalsFirst
  /\ UNCHANGED <<content, edits, adopted>>

BareDone ==
  /\ bare.st = "running"
  /\ bare' = [bare EXCEPT !.st = "completed"]
  /\ UNCHANGED <<content, edits, modelRec, adopted>>

\* Item 6: adopt and admit refuse unless the review read this content and the
\* latest model check of this content passed.
Adoptable ==
  /\ bare.st = "completed" /\ bare.c = content
  /\ modelRec.c = content /\ modelRec.ok

Adopt ==
  /\ adopted = None
  /\ Adoptable
  /\ adopted' = content
  /\ UNCHANGED <<content, edits, modelRec, bare>>

\* After adoption nothing more happens.
Ended == adopted /= None /\ UNCHANGED vars

Next == Edit \/ Check \/ BareDone \/ Adopt \/ Ended

Spec == Init /\ [][Next]_vars
        /\ WF_vars(Check) /\ WF_vars(BareDone) /\ WF_vars(Adopt)

\* ---- Properties ----

\* Only content whose model passed TLC is adopted.
AdoptedModelPassed == adopted /= None => adopted \in Good

\* Only content the bare check read is adopted.
AdoptedWasReviewed == adopted /= None => bare.c = adopted

\* Progress: once the agent has stopped editing on content whose model
\* passes, the investigation becomes adoptable.
GoodContentBecomesAdoptable ==
  [](edits = MaxEdits /\ content \in Good => <>(Adoptable \/ adopted /= None))
====
