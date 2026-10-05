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
