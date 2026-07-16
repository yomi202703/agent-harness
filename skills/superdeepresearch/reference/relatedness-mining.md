# relatedness-mining

Read the wiki and raise new queries from the relatedness of existing edges/clusters. The wiki is a sink for results and simultaneously a source of query ideas. Run it every P0. A generative fuel raised from existing connections, a different kind from gap-fuel (what is missing).

## Four patterns
- bridge/analogy: find where nodes of different families share the same mechanism or property. If a bundle can cross family lines, raise "what other donor mechanisms could cross over". Cross-field analogy is the strongest idea source.
- dense-cluster adjacency: raise the unexplored subtopics adjacent to a well-filled cluster. "This lineage is thick but has never been viewed from angle X."
- shared-baseline lineage: walk the lineage of sources that share the same baseline node; make their common parents or rivals search targets. With citation data, `cite_graph.py` (reference/citation-graph.md) gives the shared baselines mechanically and directly (top external in-degree = the common parent everyone cites).
- concept-pair combination: pick concept pairs not yet linked and search "does this combination exist". Probe untrodden intersections of existing multiplications.

## How to produce
main or an opus subagent reads index, concepts, and methods, and enumerates candidate queries via the four patterns. ideas/ is not read here either (answer-leak prevention). Add the candidates to the frontier and turn them into queries at P1.
