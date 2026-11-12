# explainer judge backends

## Scope

The explainer's judgments (claims and page sentences, `skills/explainer/scripts/judge.py`)
can be made by one of four backends, chosen per project in `explainer.json`
`judge`. Everything else about judgments stays as it is: what is judged, the
system texts (`FACT_PROMPT`, `HYPOTHESIS_PROMPT`, `SENTENCE_PROMPT`) and the
judged input, the verdict shapes (`CLAIM_TOOL`, `SENTENCE_TOOL`), the cache files and
their keys, the parallel judging, and how `check` and `build` read the caches.

### Choosing the backend

- `explainer.json` `judge.backend` is one of `api`, `opencode`, `codex`,
  `claude`; omitted, it is `api`. `skills/explainer/scripts/project.py`
  and `skills/explainer/scripts/schemas/config.schema.json` admit the key,
  and the `model` default `claude-sonnet-5-5` that `project.py` supplies
  applies to `api` only.
- `api` is the existing Messages-format call (`POST <base_url>/v1/messages`
  with a forced tool), with `model`, `base_url`, `api_key_env`, `auth` and
  `max_tokens` as today; its `model` default stays `claude-sonnet-5-5`.
- The other three call a command-line agent headless, one call per judgment,
  through that agent's shared client. `base_url`, `api_key_env`, `auth` and
  `max_tokens` belong to `api` only, and the other backends do not read them;
  whatever login a CLI needs is its client's concern.
- `model` names the model for `api`, `opencode` and `claude`. Omitted, `api`
  uses `claude-sonnet-5-5`, and `opencode` and `claude` leave the choice to
  their client's prompt-only call; a model that call does not take is its
  refusal. `codex` does not use
  `model`: it runs on the codex-ops model pin.
- Changing `backend` or `model` does not by itself make a claim or sentence be
  judged again: the cache keys stay as they are.
- `skills/explainer/scripts` reaches the three clients through relative
  symlinks, as herdr-ops reaches codex-ops:
  `skills/explainer/scripts/codex_client.py -> ../../codex-ops/scripts/client.py`,
  `skills/explainer/scripts/opencode_client.py -> ../../opencode-ops/scripts/client.py`
  and `skills/explainer/scripts/claude_client.py -> ../../claude-ops/scripts/client.py`
  will be created.

### Each CLI backend

A CLI judgment reads nothing outside its prompt: the evidence, the compared
claims and the sentence are all in the prompt, as they are for `api`. Each
CLI backend calls its client's prompt-only call with a prompt that is the
system text the `api` call sends followed by the input it sends, and with the
tool's `input_schema` as the call's schema (`opencode` and `claude` also with
`model` when it is set). The verdict is the parsed answer object; a field answered `null`
is read as absent, so a claim's cached `contradicts` is `""` when the verdict
names none, as it is for `api`.

A refusal or failure of a client (an answer not of the schema is one, as
the clients report it) is that one judgment's failure, reported as `api` failures are today
(`claim <id>: not judged: <reason>`, or the sentence's `not judged` line);
verdicts already received are still cached. For a client's error, `<reason>`
is that client's report, its ERROR and its NEXT, kept on one line.

### The ops clients this relies on

This work changes no ops client and no ops entry in `registry.toml`. It
relies on the ops work of `docs/specs/ops-clients.md`, done before it:
`skills/codex-ops`, `skills/opencode-ops` (enabled) and the new
`skills/claude-ops` (enabled) each offer a prompt-only call that takes the
prompt and an optional JSON Schema and returns the parsed answer object, the
opencode-ops and claude-ops calls also taking an optional model. The backends above call it.

### The explainer skill

- `registry.toml` `skills.explainer` gains
  `requires = ["codex-ops", "opencode-ops", "claude-ops"]`.
- `skills/explainer/scripts/explainer.py` `judge` help says it judges through
  the configured backend rather than "the judge API", and the `judge.py`
  docstring names the four backends and their `explainer.json` keys.
- `skills/explainer/SKILL.md` keeps its caller-choice table unchanged; only
  its generated command-help block follows the new `judge` help.
  `skills/explainer/scripts/script_ownership.json` `reviewed_sha256` is the
  SHA-256 of the resulting `SKILL.md`, its status staying `reviewed-clear`.

## Owned paths

- `README.md`
- `docs/failures/collected.jsonl`
- `docs/failures/failures.jsonl`
- `docs/human-input.jsonl`
- `docs/specs/branch-lanes.md`
- `docs/specs/check-skill.md`
- `docs/specs/controller-no-main.md`
- `docs/specs/direct-fix.md`
- `docs/specs/explainer-skill.md`
- `docs/specs/idea-merge.md`
- `docs/specs/investigate-tool.md`
- `docs/specs/lane-owned-not-forbidden.md`
- `docs/specs/local-main-pr-only.md`
- `docs/specs/ops-clients.md`
- `docs/specs/review-recheck.md`
- `docs/specs/script-owned-opencode-ops.md`
- `docs/specs/todo-v3.md`
- `docs/specs/work-placement.md`
- `harness/global/reference/HARNESS.md`
- `harness/global/reference/absorbed-agency-agents.md`
- `registry.toml`
- `scripts/check_skill_lifecycle.py`
- `scripts/check_skill_policy.py`
- `scripts/harnessctl.py`
- `scripts/seams.py`
- `scripts/skill_policy.py`
- `scripts/skillctl.py`
- `scripts/todo_v3.py`
- `skills/claude-ops/reference/claude-manual.md`
- `skills/codex-ops/reference/codex-manual.md`
- `skills/codex-ops/scripts/client.py`
- `skills/codex-ops/scripts/remeasure.py`
- `skills/explainer/SKILL.md`
- `skills/explainer/scripts/assets/deck.css`
- `skills/explainer/scripts/assets/deck.js`
- `skills/explainer/scripts/build_docs.py`
- `skills/explainer/scripts/build_pages.py`
- `skills/explainer/scripts/build_sources.py`
- `skills/explainer/scripts/cms_server.py`
- `skills/explainer/scripts/compose.py`
- `skills/explainer/scripts/drawio_figs.py`
- `skills/explainer/scripts/explainer.py`
- `skills/explainer/scripts/importer.py`
- `skills/explainer/scripts/judge.py`
- `skills/explainer/scripts/ledger.py`
- `skills/explainer/scripts/ops.py`
- `skills/explainer/scripts/project.py`
- `skills/explainer/scripts/schemas/config.schema.json`
- `skills/explainer/scripts/script_ownership.json`
- `skills/explainer/scripts/workspace.py`
- `skills/herdr-ops/scripts/non_grill_inventory.py`
- `skills/opencode-ops/reference/opencode-manual.md`
- `tests/test_harnessctl.py`
- `tests/test_skill_lifecycle.py`

