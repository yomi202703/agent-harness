---- MODULE Vac ----
EXTENDS Naturals
VARIABLES x, y
vars == <<x, y>>
TypeOK == x \in 0..3 /\ y \in 0..1
Init == x = 0 /\ y = 0
Step == x < 3 /\ x' = x + 1 /\ UNCHANGED y
\* written wrongly: guard can never hold, so Flip is never taken
Flip == x > 5 /\ y' = 1 - y /\ UNCHANGED x
\* taken, but changes nothing
Idle == x = 3 /\ UNCHANGED vars
Next == Step \/ Flip \/ Idle
Spec == Init /\ [][Next]_vars /\ WF_vars(Step)
NeverFlipsTwice == y \in 0..1
Reaches3 == <>(x = 3)
====
