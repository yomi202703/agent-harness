---- MODULE Big ----
EXTENDS Naturals, Sequences, FiniteSets
VARIABLE s
Init == s = <<>>
Add == \E a \in SUBSET (1..12) : s' = Append(s, a)
Next == Add
Spec == Init /\ [][Next]_s /\ WF_s(Next)
End == <>(Len(s) = 900)
====
