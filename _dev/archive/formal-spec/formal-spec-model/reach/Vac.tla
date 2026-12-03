---- MODULE Vac ----
EXTENDS Naturals
VARIABLE x
Init == x = 0 /\ FALSE
Next == x' = x + 1 /\ x < 3
Spec == Init /\ [][Next]_x /\ WF_x(Next)
Inv == x < 0
Prog == <>(x = 3)
====
