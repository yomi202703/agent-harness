---- MODULE RowEnd ----
\* Item 12 of docs/specs/formal-spec.md: what each round handed its workers
\* and returned is kept under the main checkout's _dev/farm/kept/ROW/ when
\* the row ends, while harness/farm/row_material.py removes the rest.
\*
\* Assumptions where the Spec is silent:
\* - Two runs remove a lane's round directories: `row_material.py remove`
\*   at the row's end (and `retry`), and `row_material.py closed-lanes`; they
\*   may run in either order, and either may crash at any point and run again.
\* - A run that keeps material copies it before it removes anything, and
\*   treats a kept copy that already exists as done (it does not copy again).
\* - CopyAtomic: TRUE writes the copy beside its place and renames it in, so
\*   the kept copy is absent or whole; FALSE copies in place, so a crash can
\*   leave a partial copy.
\* - ClosedLanesCopies: TRUE when `closed-lanes` keeps the material before it
\*   removes round directories, as `remove` does; FALSE when only `remove`
\*   keeps it.
EXTENDS Naturals

CONSTANTS MaxCrashes, CopyAtomic, ClosedLanesCopies

Runs == {"remove", "closed"}
Phases == {"idle", "copying", "removing", "finished"}

VARIABLES mat, kept, phase, crashes
vars == <<mat, kept, phase, crashes>>

TypeOK ==
  /\ mat \in {"present", "gone"}
  /\ kept \in {"none", "partial", "full"}
  /\ phase \in [Runs -> Phases]
  /\ crashes \in 0..MaxCrashes

Init ==
  /\ mat = "present"
  /\ kept = "none"
  /\ phase = [r \in Runs |-> "idle"]
  /\ crashes = 0

Copies(r) == r = "remove" \/ ClosedLanesCopies

Start(r) ==
  /\ phase[r] = "idle"
  /\ phase' = [phase EXCEPT ![r] = IF Copies(r) THEN "copying" ELSE "removing"]
  /\ UNCHANGED <<mat, kept, crashes>>

\* One step of copying; an existing copy counts as done.
Copy(r) ==
  /\ phase[r] = "copying"
  /\ IF kept /= "none" \/ mat = "gone"
       THEN /\ phase' = [phase EXCEPT ![r] = "removing"]
            /\ UNCHANGED kept
       ELSE /\ kept' = IF CopyAtomic THEN "full" ELSE "partial"
            /\ UNCHANGED phase
  /\ UNCHANGED <<mat, crashes>>

\* A non-atomic copy in progress finishes its files.
CopyRest(r) ==
  /\ phase[r] = "copying"
  /\ ~CopyAtomic
  /\ kept = "partial"
  /\ kept' = "full"
  /\ UNCHANGED <<mat, phase, crashes>>

Remove(r) ==
  /\ phase[r] = "removing"
  /\ mat' = "gone"
  /\ phase' = [phase EXCEPT ![r] = "finished"]
  /\ UNCHANGED <<kept, crashes>>

\* A run dies; `retry` or the next `closed-lanes` runs it again.
Crash(r) ==
  /\ phase[r] \in {"copying", "removing"}
  /\ crashes < MaxCrashes
  /\ phase' = [phase EXCEPT ![r] = "idle"]
  /\ crashes' = crashes + 1
  /\ UNCHANGED <<mat, kept>>

Ended == \A r \in Runs : phase[r] = "finished" /\ UNCHANGED vars

Next ==
  \/ \E r \in Runs : Start(r)
  \/ \E r \in Runs : Copy(r)
  \/ \E r \in Runs : CopyRest(r)
  \/ \E r \in Runs : Remove(r)
  \/ \E r \in Runs : Crash(r)
  \/ Ended

\* A run that has begun goes on unless it crashes; the copying step that
\* finishes a partial copy is taken before the run moves on.
Spec == Init /\ [][Next]_vars
        /\ \A r \in Runs : WF_vars(Start(r)) /\ WF_vars(CopyRest(r))
                            /\ WF_vars(Copy(r)) /\ WF_vars(Remove(r))

\* ---- Properties ----

\* Round material is never gone without a whole kept copy.
KeptBeforeGone == mat = "gone" => kept = "full"
\* The row's end finishes: the material is gone and the kept copy is whole.
RowEndFinishes == <>(mat = "gone" /\ kept = "full")
====
