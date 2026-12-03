---- MODULE A ----
EXTENDS Naturals
VARIABLE x
P == {1,2}
Init == x = [p \in P |-> 0]
Next == \E p \in P : x[p] < 2 /\ x' = [x EXCEPT ![p] = @ + 1]
Spec == Init /\ [][Next]_x /\ WF_x(Next)
Out == \A p \in P : [][x'[p] >= x[p]]_x
In == [][\A p \in P : x'[p] >= x[p]]_x
Bad == [][\A p \in P : x'[p] = x[p]]_x
====
