---- MODULE I_Added ----
EXTENDS I, TLC
ASSUME TLCSet(9000, FALSE) /\ TLCSet(9001, FALSE) /\ TLCSet(9002, FALSE)
Met_Good == TLCGet(9000) \/ ~(\E p \in P : Good_When(p)) \/ (PrintT("MET Good") /\ TLCSet(9000, TRUE))
Met_Empty == TLCGet(9001) \/ ~(Empty_When) \/ (PrintT("MET Empty") /\ TLCSet(9001, TRUE))
Met_Const == TLCGet(9002) \/ ~(\E p \in P : \E q \in P : Const_When(p, q)) \/ (PrintT("MET Const") /\ TLCSet(9002, TRUE))
====
