---
name: investigate
description: Investigate, write and refine a Spec with one live investigate agent the owner talks to in its own herdr tab, only when the owner starts /investigate NAME.
---

# investigate

| Caller choice | Selection |
| --- | --- |
| When to use | After the owner says in the main session what they want and then types `/investigate NAME`, the main session writes its understanding to a file and runs `python3 AGENT_HARNESS/scripts/investigate.py start --understanding FILE --args TEXT --idea-row ID` from the investigated repository, TEXT being the arguments of the owner's `/investigate` as typed and ID the idea row holding the session's summary of this topic (recorded first with `todo_v3.py idea --summary TEXT` if there is none), which `/adopt` admits into, and AGENT_HARNESS being the agent-harness checkout. Prepare the investigated repository with `scripts/setup_repo.py` before running `start`. The command creates branch `investigate/NAME` from the main selected by `.agent-harness.json` (local main or freshly fetched GitHub or Bitbucket main) in the worktree `investigate-NAME` beside the main checkout and starts one investigate agent in its own herdr tab, working in that worktree, and passes it only that understanding, which holds the owner's words on this topic and the facts they lean on and names no other row or topic and no proposal of the main session; the owner moves to that tab and talks to the agent directly, and the main session relays no question or finding. |
| Owner authority | Only the owner starts an investigation; never run `start` on the session's judgment. NAME is the first word of the arguments of the owner's own `/investigate NAME`, which the session passes as typed with `--args`; no tool checks that the owner typed them. The main session may message a running agent with `python3 AGENT_HARNESS/scripts/investigate.py tell --name NAME --text TEXT`, which prefixes TEXT with `[main session] `, and reads the newest review summary with `investigate.py report --name NAME`; the agent's tab closes only on adoption. Adoption needs the owner's `/adopt NAME` in the main session. |
