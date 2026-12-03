---- MODULE L ----
EXTENDS Naturals, TLC
VARIABLE x
Init == x \in {0, 10}
Next == x < 13 /\ x /= 3 /\ x' = x + 1
Spec == Init /\ [][Next]_x /\ WF_x(Next)
Show == PrintT(<<"state", x, "level", TLCGet("level")>>)
Start == (Init) => PrintT(<<"initial", x>>)
====
