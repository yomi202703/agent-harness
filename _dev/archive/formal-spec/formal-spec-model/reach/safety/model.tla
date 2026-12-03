------------------------------ MODULE model   ------------------------------
(* controller.md item 2: one `run` at a time, no lost call.               *)
(* Each caller process calls `run` up to Calls times.  Assumptions:       *)
(*  R1 writing the rerun file, deleting it, the non-blocking flock and    *)
(*     release are each atomic; the file is a single boolean.             *)
(*  R2 a pass "sees" every call whose flag write happened before the pass *)
(*     started (the pass reads state committed before it begins).         *)
EXTENDS Naturals

CONSTANTS Procs, Calls

VARIABLES flag, lock, pc, writes, served, started

vars == <<flag, lock, pc, writes, served, started>>

Init == /\ flag = FALSE /\ lock = "none"
        /\ pc = [p \in Procs |-> "idle"]
        /\ writes = [p \in Procs |-> 0]      \* calls p has made (flag written)
        /\ served = [p \in Procs |-> 0]      \* calls of p seen by a pass that began after them
        /\ started = 0

Call(p) == /\ pc[p] = "idle" /\ writes[p] < Calls
           /\ flag' = TRUE /\ writes' = [writes EXCEPT ![p] = @ + 1]
           /\ pc' = [pc EXCEPT ![p] = "try"]
           /\ UNCHANGED <<lock, served, started>>

Try(p) == /\ pc[p] = "try"
          /\ IF TRUE
               THEN lock' = p /\ pc' = [pc EXCEPT ![p] = "del"]
               ELSE UNCHANGED lock /\ pc' = [pc EXCEPT ![p] = "idle"]  \* exit 0
          /\ UNCHANGED <<flag, writes, served, started>>

Del(p) == /\ pc[p] = "del" /\ flag' = FALSE
          /\ pc' = [pc EXCEPT ![p] = "pass"]
          /\ UNCHANGED <<lock, writes, served, started>>

\* the pass begins: every call written so far is seen
Pass(p) == /\ pc[p] = "pass"
           /\ served' = writes /\ started' = started + 1
           /\ pc' = [pc EXCEPT ![p] = "rel"]
           /\ UNCHANGED <<flag, lock, writes>>

Rel(p) == /\ pc[p] = "rel" /\ lock' = "none"
          /\ pc' = [pc EXCEPT ![p] = "check"]
          /\ UNCHANGED <<flag, writes, served, started>>

Check(p) == /\ pc[p] = "check"
            /\ IF flag
                 THEN IF lock = "none"
                        THEN lock' = p /\ pc' = [pc EXCEPT ![p] = "del"]
                        ELSE UNCHANGED lock /\ pc' = [pc EXCEPT ![p] = "idle"]
                 ELSE UNCHANGED lock /\ pc' = [pc EXCEPT ![p] = "idle"]
            /\ UNCHANGED <<flag, writes, served, started>>

Quiet == /\ \A p \in Procs : pc[p] = "idle" /\ writes[p] = Calls
Done == Quiet /\ UNCHANGED vars

Next == \/ \E p \in Procs : Call(p) \/ Try(p) \/ Del(p) \/ Pass(p) \/ Rel(p) \/ Check(p)
        \/ Done

Spec == Init /\ [][Next]_vars /\ \A p \in Procs : WF_vars(Try(p) \/ Del(p) \/ Pass(p) \/ Rel(p) \/ Check(p))

\* ADDED: mutual exclusion of passes
OnePass == \A p, q \in Procs : (pc[p] \in {"del", "pass", "rel"} /\ pc[q] \in {"del", "pass", "rel"}) => p = q
\* STATED "So a call that finds the lock held is always seen, either by the
\* holder's last check or by a later holder."  (safety form at quiescence)
NoLostCallAtEnd == Quiet => \A p \in Procs : served[p] = writes[p]
\* liveness form: every call is eventually seen
NoLostCall == \A p \in Procs : \A k \in 1..Calls : (writes[p] >= k) ~> (served[p] >= k)
=============================================================================
