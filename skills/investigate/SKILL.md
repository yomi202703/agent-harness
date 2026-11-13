---
name: investigate
description: Investigate, write and refine a Spec with one live investigate agent the owner talks to in its own herdr tab, only when the owner starts /investigate NAME.
---

# investigate

| Caller choice | Selection |
| --- | --- |
| When to use | After the owner says in the main session what they want and then types `/investigate NAME`, the main session writes its understanding to a file and runs `python3 AGENT_HARNESS/scripts/investigate.py start --understanding FILE --transcript PATH --idea-row ID` from the investigated repository, ID being the idea row holding the owner's words on this topic (recorded first with `todo_v3.py idea` if there is none), which `/adopt` admits into, AGENT_HARNESS being the agent-harness checkout, which creates the investigation's own branch `investigate/NAME` from the remote's main in the worktree `investigate-NAME` beside the main checkout and starts one investigate agent in its own herdr tab, working in that worktree, and passes it only that understanding, which holds the owner's words on this topic and the facts they lean on and names no other row or topic and no proposal of the main session; the owner moves to that tab and talks to the agent directly, and the main session relays no question or finding. The owner's `/investigate NAME yolo` starts a yolo investigation, meant for work whose failure is already clear: the understanding then also holds a nonempty `## Goal` section, the work's completion condition as an observable result such as "this failure no longer occurs", which `start` requires and the Spec states as its completion condition; the agent writes the Spec and runs its bare checks itself until one finds nothing. |
| Owner authority | NAME comes only from the owner's own `/investigate NAME` in the transcript. The main session may message a running agent with `python3 AGENT_HARNESS/scripts/investigate.py tell --name NAME --text TEXT`, which prefixes TEXT with `[main session] `, and reads the newest bare-check summary with `investigate.py report --name NAME`; the agent's tab closes only on adoption. Adoption needs the owner's `/adopt NAME` in the main session. |
