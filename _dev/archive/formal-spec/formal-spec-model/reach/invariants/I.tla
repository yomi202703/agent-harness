---- MODULE I ----
EXTENDS Naturals
VARIABLE x
P == {1, 2}
Init == x = [p \in P |-> 0]
Step(p) == x[p] < 2 /\ x' = [x EXCEPT ![p] = @ + 1]
Next == (\E p \in P : Step(p)) \/ (x = [p \in P |-> 2] /\ UNCHANGED x)
Spec == Init /\ [][Next]_x /\ \A p \in P : WF_x(Step(p))
Good_When(p) == x[p] = 2
Good_Then(p) == x[p] > 0
Good == \A p \in P : Good_When(p) => Good_Then(p)
Empty_When == x[1] = 9
Empty_Then == FALSE
Empty == Empty_When => Empty_Then
Const_When(p, q) == p # q
Const_Then(p, q) == x[p] + x[q] < 5
Const == \A p \in P : \A q \in P : Const_When(p, q) => Const_Then(p, q)
====
