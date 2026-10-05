# rs3 — partial report (worker stopped)

The rs3 reader (adversarial verification and proof-of-concept reproduction, GitHub) did not finish. Its status file ended with this line, and the report file below is the partial `report-rs3.md.tmp` it had written when it stopped (one entry of a planned 25):

```text
blocked: [key=rs3-report] report writing was stopped by a safety classifier mid-write; report-rs3.md was not produced; a partial report-rs3.md.tmp may exist
```

---

# rs3 — Adversarial verification and proof-of-concept reproduction (GitHub)

Worker attempt f6018e3bd1c64a0986eaee37f2ebf497, 2026-10-05. Reader only: nothing was edited, nothing was cloned. Each entry was checked against both hard filters with `gh api` (stars from `repos/<r>`, and the date of the latest commit on the default branch from `commits?per_page=1`). Mechanism and artefact claims come from the README, or from files the README links in the same repo (fetched with `gh api .../contents`). Where a claim comes from my own knowledge of the project rather than from text I read in this session, the cell says so with *(prior knowledge)*.

Method note: `gh search repos` here has no `--pushed` flag, so the filter went into the query as `pushed:>=2026-09-05`. The search API matches mostly name and description, so multi-word technical phrases ("proof of vulnerability", "exploit reproduction") returned 0. A large share of the entries were found by naming known projects directly and then verifying them through the API; the search table at the end shows this.

## Entries (25)

### A. Cyber-reasoning systems and fuzz-based proof of vulnerability

| # | Name / URL | Stars | Last commit | Subject | Mechanism (pass/fail) | Artefact shape | Isolation and copy of the tree | Who / when | Frame |
|---|---|---|---|---|---|---|---|---|---|
| 1 | [trailofbits/buttercup](https://github.com/trailofbits/buttercup) | 1716 | 2026-09-28 | AIxCC CRS: finds a vulnerability in an OSS-Fuzz-compatible C or Java repo and patches it | A finding is a fuzzer crash under a sanitizer. The patcher state machine is CreatePatch → BuildPatch → **RunPOV** (it loops back if the "POV still crashes") → **RunTests** (it loops back if the tests fail) → PatchValidation | A PoV is a crashing input plus its stack trace. A patch is a diff that passes "PoV no longer crashes" and "existing tests pass" | Kubernetes pods (minikube or AKS); Docker or Colima on macOS. Task = the CRS pulls the challenge repo; builds run in OSS-Fuzz base images | Operator sends a task (`make send-libpng-task`); run
