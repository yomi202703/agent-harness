---- MODULE S ----
EXTENDS Naturals, FiniteSets
VARIABLES s, x
Init == s = {1,2} /\ x = 0
Next == x < 2 /\ x' = x + 1 /\ UNCHANGED s
Spec == Init /\ [][Next]_x
ASSUME Cardinality(s) >= 2
====
