# Sources

Origin index for outside material this repository has swept. One entry per sweep: when, what was asked, where the material is kept, and which decision read it. Nothing here is loaded with the always-read layer; open it when a decision cites a sweep and you want the material behind it.

## 2026-10-05 — how others verify AI agents and AI-edited repositories

- Asked by the owner on 2026-10-05 before redesigning seats as a verification instrument: 「github repoやwebから多くの人がどう言うものを作って検証しているのかを探してほしい」, GitHub limited to repositories pushed on or after 2026-09-05 with 10 or more stars, the arXiv API and the ChatGPT desktop app allowed.
- Run as five herdr reader workers (herdr-ops), one slice each; no worker edited anything. Every GitHub entry's stars and default-branch last-commit date were read from the API, not from search caches. ChatGPT URLs were kept only after a fetch confirmed the claim (49 of 59 kept).
- Material: `_dev/archive/survey-20261005-verification/`. `report-w1.md` GitHub, agent evaluation and red-teaming (25 entries). `report-w2.md` GitHub, code verification with an LLM as producer or checker (25). `report-w3.md` GitHub, multi-agent review and coding-agent guards (25). `report-w4.md` arXiv, submitted 2026-08-05 to 2026-10-05 (25 papers, 12 read in full). `report-w5.md` web and ChatGPT, vendors and practitioners (30 tabled, about 30 more confirmed). `task-w1.txt` to `task-w5.txt` are the briefs each worker received. Each report ends with the searches it ran and what each returned.
- Read by d-ah-20261005-153304 (a seat breaks, it does not judge; a finding is a two-faced command).

## 2026-10-05 — ChatGPT reading of the first seats design unit

- Asked by the owner on 2026-10-05 (「ここまででchatgptと議論してみて」) after d-ah-20261005-153304 was committed: the unit, its rejected options, its unknowns, the survey summary and six attack questions were sent to the ChatGPT desktop app at reasoning effort max, one conversation, not temporary.
- Material: `_dev/archive/survey-20261005-verification/chatgpt-20261005-critique.md`, prompt and reply verbatim. Its central objection, that a seat writing both the command and its expected outcome is stimulus, proof and oracle at once, is what the second unit answers.
- Read by d-ah-20261005-160448 (a seat delivers a reproducible break and nothing else; the oracle is the runner's).

## 2026-10-05 — ChatGPT reading of the copy-and-replay draft

- Asked by the owner on 2026-10-05 (「と相談して」) when the fourth seats cut, copy and replay, was drafted after d-ah-20261005-160448 and d-ah-20261005-160906: the draft, the three committed units and the open questions were sent to the ChatGPT desktop app at reasoning effort max, one conversation, not temporary.
- Material: `_dev/archive/survey-20261005-verification/chatgpt-20261005-copy-replay.md`, prompt and reply verbatim. Its main points: a tree image and a git image are different copies, a synthetic git repository with only the needed objects, a stimulus and envelope split for the recipe, dedicated launcher homes, Seatbelt around the child process, and a close-time subject that is a manifest hash of HEAD, index and worktree.
- Read by no decision yet. The owner put the fourth cut on hold and asked for the re-survey below before deciding whether the attack frame stands.

## 2026-10-05 — re-survey: how others isolate and reproduce an agent-produced break, and whether an attacker role is needed

- Asked by the owner on 2026-10-05 before the fourth seats cut: 「そもそも再検索して情報を得るべきではないだろうか？ちょっとスコープが変わりつつあるので..githubに必ずあるはずなんだよな.ないとおかしいし.そもそも攻撃にするべきか、堅牢な検証方法がある可能性もある」. Two driving questions: (A) how existing tools isolate and reproduce a break an agent produced, and (B) whether the adversarial frame is necessary or robust non-adversarial verification reaches the same reliability. GitHub limited to repositories pushed on or after 2026-09-05 with 10 or more stars, every star count and default-branch commit date read from the API; arXiv limited to v1 submissions on or after 2026-08-05; vendor documentation and the ChatGPT desktop app allowed for the web slice, ChatGPT leads kept only after the reader's own fetch.
- Run as five herdr reader workers (herdr-ops), one slice each; no worker edited anything. Four reported. The fifth, rs3 (adversarial verification and proof-of-concept reproduction on GitHub), was stopped by a safety classifier while writing its report and left one entry of a planned 25.
- Material: `_dev/archive/survey-20261005-resurvey/`. `report-rs1.md` GitHub, isolation and reproduction of agent-run commands (25 entries, 41 repositories verified). `report-rs2.md` GitHub, non-adversarial robust verification (23 entries). `report-rs3-partial.md` the stopped worker's status line and partial report. `report-rs4.md` arXiv (22 entries, 17 read in full or body). `report-rs5.md` web and vendor documentation (48 entries, 13 of them ChatGPT leads confirmed by fetch). `task-rs1.txt` to `task-rs5.txt` are the briefs. Each report answers (B) for its slice and ends with the searches it ran.
- Read by no decision yet. The four reports agree that reliability on a fixed oracle needs no attacker role, that an attacker role appears in the literature only to probe the oracle, guard or fence itself, to find test gaps rule-based mutation misses, and to generate fresh counterexamples after a candidate is fixed, and that no source compares the two frames on one subject.
