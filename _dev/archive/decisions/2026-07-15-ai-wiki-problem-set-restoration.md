# ai-wiki problem-set restoration

## 2026-07-15

Problem-set generation remains a child workflow of `ai-wiki`, not a standalone skill. It consumes narrative trees, immutable sources, optional homework or exams, and verified derivation spines, then emits separate problem, answer, and provenance artifacts.

The first implementation was written directly to the former Codex runtime path. The later harness migration correctly established `agent-harness/skills/ai-wiki` as canonical but did not adopt those uncommitted runtime changes, so the problem-set reference, validators, dispatcher routes, and expanded discovery-drill contract disappeared. The canonical skill now contains the recovered implementation. Future skill changes must be made in this repository, with runtime surfaces treated as one-way install targets.

Foundation and application remain profiles within one workflow. Foundation problems train necessity, mechanism, assumptions, boundaries, derivations, and contrasts. Application problems change the decision burden through mapping, method selection, integration, and criticism. Cards remain for memorization, while derivation spines supply verified ordered steps to problem generation rather than owning a separate drill mode.
