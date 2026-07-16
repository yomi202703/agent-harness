# gleaning-resolution

The core of P4 ingest. Single-pass extraction drops coverage. Gleaning raises the coverage of mentioned methods; entity resolution avoids duplicate nodes.

## Gleaning
After writing a source page, run 1-2 follow-up extractions: "List every method/system/naming technique this material names. What did the previous extraction miss?" Especially: baselines compared against, related-work mentions, ablation variant names, and what it builds on / beats / refutes. Attach the pickups to a `## 関連手法` section as lateral links, each annotated with one word: compared-against / builds-on / supersedes / refutes. The manual version of GraphRAG's gleaning (the YES/NO loop that adds missed entities).

## Entity resolution
Normalize mentions to the controlled vocabulary (existing nodes) before linking. If a mention matches an existing node (method slug or a source's common name), link to that node. If it matches nothing but multiple materials (3+) name it, create `methods/<slug>` (status: baseline) and drop the edges there. Single mentions stay as body text and are not made into nodes. Freeze the controlled vocabulary (the list of existing nodes) before fan-out and hand it to subagents as a nodemap. Never create two nodes for the same entity under different slugs (skipping this structuralizes hallucination).

## Aggregation
When one entity is mentioned by multiple materials, its method node integrates all mentions: one node bundles all citations.

## Fan-out
At scale, run sonnet subagents in parallel batches. Each subagent gets the nodemap, raw/source, and the gleaning discipline. main reads the diff and adopts. Verdict and supersession judgments stay with main; extraction goes to sonnet.
