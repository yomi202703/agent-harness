---- MODULE Set ----
EXTENDS Naturals, FiniteSets
VARIABLE s
Init == s = 0
Next == s < 3 /\ s' = s + Cardinality({x \cup {99} : x \in SUBSET (1..28)}) 
Spec == Init /\ [][Next]_s
End == [][TRUE]_s
====
