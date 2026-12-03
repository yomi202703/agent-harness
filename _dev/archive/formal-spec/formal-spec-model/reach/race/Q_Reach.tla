---- MODULE Q_Reach ----
EXTENDS Q, TLC
ASSUME TLCSet(9000, FALSE)
Reach_Good == (\E p \in P : \E k \in 1..1 : Good_When(p, k)) => (TLCGet(9000) \/ (PrintT("REACHED Good") /\ TLCSet(9000, TRUE)))
ASSUME TLCSet(9001, FALSE)
Reach_Empty == (Empty_When) => (TLCGet(9001) \/ (PrintT("REACHED Empty") /\ TLCSet(9001, TRUE)))
====
