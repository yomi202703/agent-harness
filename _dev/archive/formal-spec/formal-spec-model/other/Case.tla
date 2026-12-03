---- MODULE Case ----
EXTENDS Naturals
Inputs == {"a", "b", "Other"}
VARIABLES pending, done, ticks
vars == <<pending, done, ticks>>
TypeOK == pending \in Inputs \cup {"none"} /\ done \in Nat /\ ticks \in 0..2
Init == pending = "none" /\ done = 0 /\ ticks = 0
Arrive == pending = "none" /\ done < 2 /\ \E x \in Inputs : pending' = x /\ UNCHANGED <<done, ticks>>
Tick == ticks' = (ticks + 1) % 3 /\ UNCHANGED <<pending, done>>
Handle == pending /= "none" /\ CASE pending = "a" -> pending' = "none" /\ done' = done + 1 /\ UNCHANGED ticks
 [] pending = "b" -> pending' = "none" /\ done' = done + 1 /\ UNCHANGED ticks
Next == Arrive \/ Handle \/ Tick
Spec == Init /\ [][Next]_vars /\ WF_vars(Handle) /\ WF_vars(Arrive)
Handled == [](pending /= "none" => <>(pending = "none"))
====
