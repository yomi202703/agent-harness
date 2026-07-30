# Problem-set generation

Generate source-grounded problem artifacts from ai-wiki narratives, immutable sources, verified derivation spines, and optional homework/exam exemplars. This layer owns questions, answer keys, rubrics, coverage, and minimal-diff revision. It does not own cards, interactive discovery, learner state, sessions, or spaced repetition.

節: Route / Build from evidence / Foundation profile / Application profile / Answers and rubrics / Existing-set revision / File contract。

## Route

- `foundation`: individual concepts and short dependency chains; advanced topics may still be foundation problems.
- `application`: unfamiliar settings that require mapping, method selection, integration, or criticism without announcing the method.
- `mixed`: both profiles in one set.
- revision: audit an existing set, preserve correct material, and patch demonstrated defects only.

One question versus a batch changes quantity, not workflow. "Find my gaps" means create diverse probes and report only weaknesses observed from answers; never certify that untested understanding has no gaps.

## Build from evidence

1. Read the selected narrative, relevant immutable sources, and verified derivation spines when ordered transforms matter.
2. If homework or past exams are supplied, extract their cognitive-operation signature, dependency depth, and amount of supplied information. Do not copy wording, entities, numbers, or surface stories.
3. Build an internal blueprint: source anchors, important tree edges, joins, assumptions, boundaries, confusables, skipped derivations, intended operations, and question roles.
4. Draft learner-facing problems and answer keys separately enough to catch leakage and circular wording.
5. Validate the artifact with `problem-set-validate` and fix every error. Review warnings semantically against the sources.
6. For revisions, produce a diff and preservation metrics with `problem-set-diff` before broad changes.

## Foundation profile

Prioritize:

- the obstacle-to-solution edge explaining why a concept exists;
- joins requiring several prior ideas;
- assumptions that do real work;
- estimand/explanandum versus estimator/mechanism;
- boundaries where a conclusion stops holding;
- siblings that look similar but answer different questions;
- derivation steps whose algebra is easy but meaning is easy to lose.

Use a varied subset of these operations:

| Operation | Function |
|---|---|
| `necessity` | explain the obstacle that made the concept necessary |
| `mechanism` | state what changes, remains, or is removed |
| `target-meaning` | identify what is actually being described or estimated |
| `assumption-use` | locate where an assumption enters the reasoning |
| `assumption-failure` | remove one assumption and trace the first broken step |
| `contrast` | distinguish neighbors using a decisive condition |
| `reverse-reconstruction` | infer required structure from a result |
| `error-diagnosis` | locate the first invalid step in a plausible solution |
| `boundary-example` | construct or analyze a minimal counterexample |
| `derivation` | reproduce consequential transforms and explain why each is needed |
| `interpretation` | translate a formula/result into concrete claims |

Definition recall alone belongs to cards. A definition may be one subpart only when later reasoning depends on its precision. Do not turn every tree node into one question. Give important targets non-equivalent views and avoid prompts whose answers differ only by terminology.

## Application profile

Application changes the decision burden, not merely the nouns. Privately define before writing the scenario:

1. target quantity or explanation;
2. observed and missing objects;
3. comparison, mechanism, or derivation that could recover it;
4. assumptions making the move valid;
5. most plausible failure path;
6. what remains learnable if the preferred approach fails.

Choose two to four covered tree edges for integrated exam-style work. Near transfer may reuse one edge if it genuinely requires structural mapping.

Application operations include `mapping`, `method-selection`, `integration`, `assumption-translation`, `design-critique`, `result-interpretation`, `robust-alternative`, `derivation`, and `external-validity`.

Supply all premises needed to solve the problem; omit the method name, not the evidence. Use distractors only when they test a known confusion. Order subparts to expose reasoning:

```text
target → missing object → strategy → assumptions → derivation → criticism → interpretation
```

Do not let later subparts mechanically reveal earlier answers. Accept multiple valid strategies when the case permits them and state the extra assumptions each route needs.

## Answers and rubrics

Every expected answer must expose reasoning and a boundary, not merely a result. Each rubric criterion must be observable, such as:

- identifies the missing counterfactual;
- states which equality uses independence;
- distinguishes the relevant populations;
- explains why a denominator approaches zero;
- names the first invalid transition.

Distinguish correct target with wrong method, correct method with missing assumption, valid derivation with wrong interpretation, and a sound answer to the wrong population/question.

## Existing-set revision

Audit source accuracy, solvability, target consistency, stated versus required assumptions, problem-answer-rubric alignment, leakage, duplication, missing major edges, profile separation, difficulty evidence, undefined symbols, and whether mechanical work is mistaken for understanding.

Classify findings as `must-fix`, `should-fix`, or `optional`. Preserve section order, numbering, question count, and correct prose by default. Patch the smallest span. When changing a question, update its answer and rubric together. Do not add topics solely for abstract completeness or silently change purpose/scope.

## File contract

When file output is requested and the user supplied no format:

```text
<set>/
├── PROBLEMS.md
├── ANSWERS.md
└── manifest.json
```

Write the set to the user-requested destination or the current workspace. Do not add a new canonical `problems/` layer to the ai-wiki vault unless the user explicitly chooses to store generated sets there; narratives and sources remain the truth layer.

`PROBLEMS.md` contains only premises and questions. `ANSWERS.md` contains matching `## Q...` sections with `### Expected answer` and `### Rubric`. `manifest.json` carries provenance:

```json
{
  "schema_version": 1,
  "title": "Problem set title",
  "profile": "foundation",
  "problem_file": "PROBLEMS.md",
  "answer_file": "ANSWERS.md",
  "sources": [
    {"id": "tree-1", "path": "/absolute/path/to/tree.md", "role": "tree"}
  ],
  "questions": [
    {
      "id": "Q1",
      "profile": "foundation",
      "anchors": ["tree-1#section"],
      "operations": ["necessity", "assumption-failure"],
      "difficulty": 3
    }
  ]
}
```

Allowed source roles are `tree`, `source`, `derivation`, `homework`, `exam`, and `existing-set`. Profiles are `foundation`, `application`, or set-level `mixed`; difficulty is 1-5.

Run:

```bash
python3 ~/.claude/skills/ai-wiki/scripts/dispatcher.py problem-set-validate SET_DIR
python3 ~/.claude/skills/ai-wiki/scripts/dispatcher.py problem-set-diff ORIGINAL REVISED \
  --min-line-retention 0.95 --max-abs-question-delta 0 --diff-output changes.diff
```

Structural validation does not replace source-grounded semantic review.
