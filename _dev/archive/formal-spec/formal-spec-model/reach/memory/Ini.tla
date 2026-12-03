---- MODULE Ini ----
EXTENDS Naturals
VARIABLE s
Init == s \in [1..9 -> 1..9]
Next == UNCHANGED s
Spec == Init /\ [][Next]_s
End == [][TRUE]_s
====
