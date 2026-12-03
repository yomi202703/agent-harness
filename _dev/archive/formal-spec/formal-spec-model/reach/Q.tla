---- MODULE Q ----
EXTENDS Naturals
CONSTANT P
VARIABLE x
Init == x = [p \in P |-> 0]
Step(p) == x[p] < 2 /\ x' = [x EXCEPT ![p] = @ + 1]
Done == (\A p \in P : x[p] = 2) /\ UNCHANGED x
Next == (\E p \in P : Step(p)) \/ Done
Spec == Init /\ [][Next]_x /\ \A p \in P : WF_x(Step(p))
Good_When(p, k) == x[p] >= k
Good_Then(p) == x[p] = 2
Good ==
  \A p \in P : \A k \in 1..1 :
    Good_When(p, k) ~> Good_Then(p)
Empty_When == \E p \in P : x[p] = 9
Empty_Then == FALSE
Empty == Empty_When ~> Empty_Then
Ends_Then == \A p \in P : x[p] = 2
Ends == <>Ends_Then
Each_Then(p) == x[p] = 2
Each == \A p \in P : <>Each_Then(p)
Up == [][\A p \in P : x'[p] >= x[p]]_x
Bad == [](Empty_When => <>Empty_Then)
Trick_When == TRUE
Trick_Then == FALSE
Trick == Trick_When ~> Trick_Then
           => TRUE
Alone == <>[]Ends_Then
NoNext_Then == FALSE
====
