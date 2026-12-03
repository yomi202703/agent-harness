---- MODULE Inv ----
EXTENDS Naturals, FiniteSets, TLC
Lanes == {"l1", "l2"}
Rows == {"r1", "r2"}
\* every abstract state within the bounds: which row each lane holds
States == [Lanes -> Rows \cup {"none"}]
\* the model's invariant: no row is held by two lanes
OneLanePerRow(s) == \A a, b \in Lanes : a /= b /\ s[a] /= "none" => s[a] /= s[b]
ASSUME \A s \in States : PrintT(<<s, OneLanePerRow(s)>>)
====
