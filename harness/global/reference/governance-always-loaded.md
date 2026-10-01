# Splitting the always-loaded layer

Read this when a repository's always-loaded knowledge layer is at its cap, when splitting it, or when adding a conditional-read pointer. What belongs in the layer at all, and whether a new rule belongs in prose or in a script, are in the index and not here.

## the always-loaded layer

- Either cap is a ceiling: the checker refuses a file or a bullet over it, and accepts one exactly at it. So the split is the author's move, made while there is still room, not something the cap performs — a layer that only splits when a commit is refused has already spent the context the cap exists to protect. Split into a conditional-read reference file and leave one `- Read` pointer in `AGENTS.md` saying when to read it. (d-ah-20261001-220350)

`scripts/check_always_loaded.py` enforces the two byte caps, the bullet boundary, the decision-pointer form, and target existence. `scripts/check_doc_pointers.py` enforces the conditional-read pointers: one per reference file, each written from the home directory so it resolves whatever the reader's working directory is, each resolving to a file that exists, and each naming the job that sends a reader there.

## which enforcer owns which rule

`scripts/check_doc_script_gate.py` enforces the consequence of the authoring gate the index states: an enforcer it knows about is named in exactly one place per document, is registered in the route, and its rule is not also written as prose.

`scripts/check_doc_roles.py` enforces documentation roles: no retired role on a role line in any governance document, and the index's role table carrying exactly its three rows.
