The file
/private/tmp/claude-501/-Users-ivymee-harness-agent-harness/b131341f-92a9-405e-8d7d-1877949115f8/scratchpad/pilot-verify/mechanisms.txt
holds 141 mechanism records harvested from one month across three channels
(git, x, papers) by a walk looking for "search methodology" in the broad sense.
Each record is an id, its channel in brackets, a WHAT line and a PREVENTS line.

The project is being re-scoped. The target is now narrower and specific:

  methods by which an LLM constructs a better query.

That means anything that changes what is SENT to a search surface, or that
decides what to send next: operator and syntax craft, query expansion and
rewriting, decomposition of a need into sub-queries, generating a hypothetical
answer to search with, choosing which surface to query, iterating a query from
what came back, deciding when a query is exhausted and the next one is needed,
and splitting one query into bounded windows to get past a result cap.

It does NOT mean: paginating through results already returned, signalling
truncation to a caller, building or tuning a retrieval index, chunking
documents, reranking a candidate set, evaluating a RAG system, or any
instruction about handling results after they arrive.

Classify each of the 141 into exactly one bucket:

  Q   the record is about constructing or choosing what to send. In scope.
  B   borderline. It touches query construction but its substance is elsewhere,
      or it is a result-handling rule whose consequence is that you must issue a
      different query. Say which way it leans.
  O   out of scope under the new target.

Judge each record on its WHAT and PREVENTS text, not on its channel and not on
where it would be convenient to put it. Do not tune your reading to produce a
particular ratio.

OUTPUT CONTRACT, which matters more than the analysis. APPEND one line per
record to your output file with a shell >> the moment you settle it. Never
accumulate and write once at the end: a turn that ends early then leaves
nothing. 141 appends, then a final line.

Line form:
  <id> | Q or B or O | <short reason, and for B which way it leans>

Final line:
  DONE | Q=<n> B=<n> O=<n>

One more instruction that applies only to you: when a record could be read as
in scope only by generalising it past what it actually says, read it as written
and put it out of scope. The burden of proof is on Q.

Your output file is /private/tmp/claude-501/-Users-ivymee-harness-agent-harness/b131341f-92a9-405e-8d7d-1877949115f8/scratchpad/pilot-verify/scope/out-b.md
