---- MODULE N ----
EXTENDS Naturals
VARIABLE x
Init == x = 0
Up == x < 3 /\ x' = x + 1
Back == x = 2 /\ x' = 1
Next == Up \/ Back \/ (x = 3 /\ UNCHANGED x)
Ghost == x < 3 /\ x' = 99
Spec == Init /\ [][Next]_x /\ WF_x(Ghost)
Good == Init /\ [][Next]_x /\ SF_x(Up /\ x = 2) /\ WF_x(Up)
End_Then == x = 3
End == <>End_Then
Fair_1 == ENABLED <<Ghost>>_x => ENABLED <<Ghost /\ Next>>_x
Fair_2 == ENABLED <<Up /\ x = 2>>_x => ENABLED <<(Up /\ x = 2) /\ Next>>_x
Fair_3 == ENABLED <<Up>>_x => ENABLED <<Up /\ Next>>_x
Never == <>(x = 77)
====
