# citation-graph

The fact-edge layer. Raise edges mechanically from primary data: the citations/references/lineage of sources. A separate system from hand-written wikilinks (interpretive edges of LLM judgment); it makes the vault's topology stand without waiting for interpretation. In Zettelkasten terms, the links themselves are knowledge, and half of them are available automatically.

## Two edge kinds, two uses
- citation edge (source→source): paper references. `scripts/cite_graph.py` walks them via Semantic Scholar batch (up to 500 per request, `references.externalIds`). OpenAlex tends to return empty referenced_works for arxiv preprints, so it is unsuitable for the citation graph (fine as a DOI-resolution aid).
- lineage edge (entity→base): the "based on this" relation of non-paper sources (model-hub models, packages, datasets): model hub `base_model`, package-manager dependencies, dataset derived-from. Acquisition APIs differ per kind (scripting belongs to the topic side).
- Use 1, relationship map: corpus-internal edges. Nodes with high internal citations = the corpus foundation (close-reading priority). You can audit whether families/clusters match the hand classification, and a cited pair with no wikilink is a gleaning miss.
- Use 2, gap frontier: external in-degree (works the corpus cites but has not ingested) = missing foundational literature. The top of the list becomes a frontier generation source (below).

## The 5th frontier generation source: citation-frontier
`cite_graph.py --vault <v> analyze` emits `missing_refs_frontier` (works cited by multiple corpus materials but not ingested): a candidate list with firmer footing than gap-fuel. Ingest the top items (P3 close reading of primaries). But substrate (a field's foundational infrastructure that is not itself a lever of the topic) is out of corpus scope, so a human/main filters it. This is also the mechanical version of relatedness-mining's shared-baseline lineage (citation data gives the shared baseline directly).

## Inject into existing surfaces (no separate renderer)
The vault is opened in Obsidian/ivy, whose graph views draw wikilinks natively. So inject fact-edges as wikilinks into the vault and delegate visualization to the existing surfaces. Never build HTML force-directed etc. (wheel reinvention, double maintenance).
- `cite_graph.py --vault <v> inject` writes each source page's references into a marked block (`<!-- AUTO:CITES:START/END -->`), in two groups. Marked means regeneration/removal is reversible and it never mixes with the hand-written `## 関連` section.
  - In-corpus (the referenced work exists as a wiki page): `[[sources/<id>]]` wikilink; shows in the graph. The title comes from the target page's frontmatter (reliable, no S2 dependency).
  - Not ingested / to-investigate (no wiki page for the referenced work): list the top `--max-unresolved` (default 6; 0 disables) by external in-degree as plain text. = the owner's "if the link target does not exist, at least have it looked into". Once investigated and ingested, the next inject automatically moves it to the linked group (not-ingested → investigate → linked, self-driving).
- Lineage edges are injected the same way into model/entity pages via marked blocks. Upstream parents outside the corpus get a light stub node (type: *-upstream) so the graph can show the edge.
- gc interaction: an injected plain-text not-ingested candidate mention makes that id count as "referenced" for `trawl gc` (gc treats any id appearing in a source page as referenced), so gc under-reports un-ingested primaries that surface as citation candidates. The two tools' notions of "referenced" differ by design: cite_graph tracks visibility of not-yet-ingested works, gc tracks whether a raw artifact is cited by a node.
- General rule: when a human surface already exists, pour data into it. No display-only deliverables. Keep the data layer (fetched JSON) and the injection script; rendering belongs to existing tools.
- Two cautions on not-ingested candidates: (1) candidate titles are empty unless `references.title` is fetched, which makes substrate filtering impossible; include references.title in the fetch fields. (2) The more mature the corpus, the more the top external in-degree candidates skew toward substrate (eval sets, foundational infrastructure). In a young vault the candidates are topic-relevant and useful; in a mature vault set `--max-unresolved 0` and invest in the global missing_refs frontier (the ranked queue with substrate removed by a human). Per-page candidates are "visibility just in case"; systematic ingest belongs to the global frontier.

## Homogeneous shares one vault; heterogeneous gets its own layer
Papers and model-hub models form an "academia-artifact continuum": citation and lineage can be fused into one vault (the model→paper bridge = the paper tag on the model card). "References" in code ecosystems like GitHub (forks/dependencies/README citations/based-on) have no single structured field and mix heterogeneous relations (code dependency ≠ academic citation ≠ implementation port) at different granularity, so keep them in a separate vault/layer. Fuse only when the endpoints form a same-kind continuum.

## Operations
- At P0 run `cite_graph.py analyze` and add missing_refs_frontier to the frontier (the 5th source alongside gap/relatedness/freshness/donor).
- After ingest adds nodes, re-analyze: previously external citations become internal and the hubs update (one loop of "walk citations → find misses → fill → reshape").
- Rate limits (S2 429s easily without auth): crush request counts with batch, do not let results rot, carry over to the next cycle. With an API key, raise the limits alongside --mailto.
