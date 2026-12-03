---- MODULE Dead ----
EXTENDS Naturals
VARIABLE x
Init == x = 0
A == x < 3 /\ x' = x + 1
B == x > 10 /\ x' = 0
Next == A \/ B \/ (x = 3 /\ UNCHANGED x)
Spec == Init /\ [][Next]_x /\ WF_x(Next)
Prog == <>(x = 3)
====
