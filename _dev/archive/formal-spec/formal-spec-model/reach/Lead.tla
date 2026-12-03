---- MODULE Lead ----
EXTENDS Naturals
VARIABLE x
Init == x = 0
A == x < 3 /\ x' = x + 1
Done == x = 3 /\ UNCHANGED x
Next == A \/ Done
Spec == Init /\ [][Next]_x /\ WF_x(Next)
Prog == (x = 7) ~> (x = 99)
NoTrigger == x /= 7
====
