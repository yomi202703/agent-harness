# Raw sources

Immutable. Distilled entries cite these; nothing rewrites them.

## Research lanes

Six grok lanes run 2026-08-09 against a window of 2026-05-09 to 2026-08-09.
Briefs are checked in at `reference/lanes/t1.txt` … `t6.txt`.

| file | lines | subject |
|---|---|---|
| `lanes/t1.md` | 559 | agent description format catalogue |
| `lanes/t2.md` | 347 | named gaps from the first pass |
| `lanes/t3.md` | 796 | practitioner prompt templates |
| `lanes/t4.md` | 477 | staleness-resistant knowledge |
| `lanes/t5.md` | 552 | the agent harness layer |
| `lanes/t6.md` | 316 | Karpathy's LLM Wiki |

## Local verification

| file | what |
|---|---|
| `local/2026-08-09-verified.md` | primary observations made on 2026-08-09, on this machine or in a clone read here, cited by facts that no lane carries or that a lane gets wrong |

## Cloned repositories

Read first-hand on 2026-08-09, outside this repository.

| repository | commit or state | what was read |
|---|---|---|
| `earendil-works/pi` | pushed 2026-08-08, MIT | `packages/agent/src/harness/tools/index.ts` exports exactly four tool factories |
| `NVIDIA-NeMo/labs-OO-Agents` | pushed 2026-08-07, Apache 2.0 by LICENSE body (API reports NOASSERTION) | package layout only |
| `anthropics/skills` | `f17010c9bb483898c1d9c9f42dde2b3a98889434` | `skills/skill-creator/` in full |

## Fetched documents

| document | retrieved | note |
|---|---|---|
| `karpathy/442a6bf555914893e9891c11519de94f` gist | 2026-08-09, 11,985 bytes | the LLM Wiki pattern, read in full |

## Read, nothing distilled

Three lanes were read in full and produced no distilled entry. Recorded here
rather than left uncited, so that `lint.py` reports an oversight and stays
quiet about a decision.

| file | why no entry |
|---|---|
| `lanes/t3.md` | practitioner prompt templates; shaped SKILL.md, no runtime fact |
| `lanes/t4.md` | staleness-resistant knowledge; shaped the TTL design, no entry |
| `lanes/t6.md` | Karpathy's LLM Wiki; shaped the dictionary's own shape |

## Redactions

One line was changed before check-in. Raw is otherwise immutable, and this is
recorded here rather than left for a reader to discover by diffing.

| file | line | what | why |
|---|---|---|---|
| `lanes/t1.md` | 402 | the example `Authorization` header value | leak-check fired on a documentation placeholder in a grok MCP config example (host `mcp.example.com`). The value was already fake, so no fact changed; the file is no longer byte-identical to the lane output, and a refresh diffing against it will see this one line. |
