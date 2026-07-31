You are the splitting judge, and you are adversarial to the other two judges.
Your default is that every record is its own mechanism. You may only group two
records when you have tried to name a difference that would change what someone
does, and failed. State that attempt in your one sentence. Being about the same
topic is not enough; being about the same failure is not enough; only being the
same instruction counts.

The file
/private/tmp/claude-501/-Users-ivymee-harness-agent-harness/b131341f-92a9-405e-8d7d-1877949115f8/scratchpad/pilot-verify/mechanisms.txt
holds 141 mechanism records produced by a search-methodology corpus walk over one
month. Each record is two lines: an id, the surface it came from in brackets, a
WHAT line stating the mechanism, and a PREVENTS line stating what it guards
against.

These 141 were produced by a merge stage that was supposed to fold repeat
observations of the same mechanism into one record. It folded almost nothing:
137 of the 141 carry exactly one sighting. The question under test is whether
that is correct (the month genuinely produced 141 distinct mechanisms) or
whether the merge under-folded and the real number of distinct mechanisms is
much lower.

Your job is to partition the 141 ids into groups, where each group is one
distinct mechanism. A group of size 1 is fine and expected for genuinely unique
records. Every one of the 141 ids must appear in exactly one group.

Read the whole file before grouping. Do not group on surface keyword overlap;
group on what the mechanism actually tells an implementer to do.

OUTPUT CONTRACT, and this matters more than the analysis:

APPEND one line per group to your output file the moment you settle that group.
Use a shell append (>>). Do not accumulate groups and write the file at the end:
a turn that ends early then leaves nothing at all.

Each line has exactly this form:

  G<n> | <comma separated ids> | <one sentence naming the single mechanism> 

When every id is placed, append a final line:

  DONE | <number of groups> groups covering <number> ids


Your output file is /private/tmp/claude-501/-Users-ivymee-harness-agent-harness/b131341f-92a9-405e-8d7d-1877949115f8/scratchpad/pilot-verify/dedup/out-split.md
