# Panel lenses

Each lens is a separate grok process with no shared context. Never send the same
prompt to two members: redundancy is not independence. Every member is
grok-4.5, so the panel has no vendor diversity, which is why the refute lens
carries a default of refuted and why a unanimous panel triggers the single
second-vendor reader.

## attest

Check whether the quoted span exists in the cited source and says what the claim
says it says. Report `same: false` if the span cannot be found or has been
trimmed in a way that changes its meaning.

## refute

Find a condition under which this method does not work. Default to refuted: if
you cannot establish that the method holds, say so. Naming a plausible-sounding
method that fails in practice is the worst outcome available to you.

## primacy

Decide whether the cited source is the origin of the method or is repeating it.
Follow the chain back as far as the source itself allows. Second-hand is not a
disqualification; an unmarked second-hand source is.

## scope

State the surfaces, periods, and premises under which this method holds. If the
method only works on one surface or only before a dated change, say which.
