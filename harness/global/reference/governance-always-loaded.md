# The always-loaded layer

Read this when adding to a repository's always-loaded knowledge layer, when splitting it, or when deciding whether a new rule belongs in prose or in a script.

## the always-loaded layer

The repository root `AGENTS.md` is the always-loaded knowledge layer. Put only facts that cannot be observed from the repository tree there: facts about people, printed forms, client conventions, and engine quirks. Do not copy facts that a command can reproduce, because only the copy can become stale.

- Either cap is a ceiling: the checker refuses a file or a bullet over it, and accepts one exactly at it. So the split is the author's move, made while there is still room, not something the cap performs — a layer that only splits when a commit is refused has already spent the context the cap exists to protect. Split into a conditional-read reference file and leave one `- Read` pointer in `AGENTS.md` saying when to read it.

`scripts/check_always_loaded.py` enforces the two byte caps, the bullet boundary, the decision-pointer form, and target existence. `scripts/check_doc_pointers.py` enforces the conditional-read pointers: one per reference file, each written from the home directory so it resolves whatever the reader's working directory is, each resolving to a file that exists, and each naming the job that sends a reader there.

## authoring a governance rule

Before adding or substantively rewriting a rule in either governance document, ask: does one command decide whether this rule holds? If it does, the answer is **script** together with the file name that will hold it. Otherwise, the answer is **prose**. No third answer exists, and nothing records the question having been asked.

`scripts/check_doc_script_gate.py` enforces the consequence of this authoring gate.

`scripts/check_doc_roles.py` enforces documentation roles.
