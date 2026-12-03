---- MODULE Q ----
EXTENDS Naturals
CONSTANT P
VARIABLE x
Init == x = [p \in P |-> 0]
Step(p) == x[p] < 2 /\ x' = [x EXCEPT ![p] = @ + 1]
Done == (\A p \in P : x[p] = 2) /\ UNCHANGED x
Next == (\E p \in P : Step(p)) \/ Done
Spec == Init /\ [][Next]_x /\ \A p \in P : WF_x(Step(p))
Good_When(p, k) == x[p] >= k
Good == \A p \in P : \A k \in 1..1 : Good_When(p, k) ~> (x[p] = 2)
Empty_When == \E p \in P : x[p] = 9
Empty == Empty_When ~> (\A p \in P : x[p] = 99)
====
