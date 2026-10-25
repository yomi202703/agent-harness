# investigate: inventory record so 160326 can land

## Scope

The non-grill skill inventory accounts for the investigate skill, so the default inventory command no longer refuses the tree and the unchanged lane 160326-1 can pass its acceptance on an integration candidate (owner 2026-10-25: 「investigate スキルの script_ownership.json を足して 160326 を landing できるようにして」).

Two files change, and no other.

1. Create `skills/investigate/scripts/script_ownership.json`: the record of a manual review of the investigate skill's SKILL.md as it stands, made by the method under Review method. It holds `skill` `investigate`, the `reviewed_sha256` of the SKILL.md reviewed, `caller_choices`, `remaining_rules`, and the `status` the inventory derives from them: `prose-remains` when `remaining_rules` is nonempty, otherwise `reviewed-clear`. Either status is an acceptable outcome; the status follows from the review and is not chosen to suit the inventory. The record comes from reading the skill against its code, not from computing a fingerprint.
2. Change `skills/herdr-ops/scripts/non_grill_inventory.py` so that `investigate` is one of the names in `SPEC_SKILLS`, and rewrite the comment above that tuple, which still says the adopted Spec names nine skills: keep that historical fact and say that investigate was added later. Refusal semantics, `EXCLUDED`, and the record checks stay as they are.

`SPEC_SKILLS`, not `EXCLUDED`. The inventory refuses any skill in neither set before it reads any record, and reads records only for `SPEC_SKILLS` names, so a record alone is never read. Adding investigate to `EXCLUDED` would only silence the refusal: the record would go unread, a stale review would go undetected, and the skill would drop out of the report. The owner asked for the skill's ownership record, that is, for accounting, not exemption; the inventory's principle covers every skill outside the grill family.

Finished behaviour, at two levels that are kept apart:

- Local (this row): on a tree holding both changes, the default inventory exits 0 and lists exactly one `investigate` entry whose record passes the inventory's fingerprint, status, excerpt and anchor checks. This is the row's Acceptance below.
- Integration (not this row): the candidate that integration builds as main plus lane 160326-1 passes that lane's acceptance, the row acceptance of t-ah-20261025-160326 (command under Integration check). Landing this row unblocks that prerequisite; it does not land 160326-1. Lane 160326-1 is landed only when the owner orders it and integration accepts the candidate.

`--check-complete` is not used at either level. It exits 1 while any record keeps `remaining_rules`, and other skills keep some legitimately, so it would turn unrelated unfinished migration work into a blocker.

## Integration check

After this row has landed, and only on the candidate that integration builds as main plus lane 160326-1, run `python3 scripts/todo_v3.py acceptance --row t-ah-20261025-160326` (lane 160326-1's contracted acceptance). On main alone it still fails, because xlsx-router stays `prose-remains` there until that lane lands, so it is not this row's Acceptance. A pass shows the prerequisite is unblocked; the lane has landed only when integration accepts the candidate on the owner's order.

## Review method

Read the whole of `skills/investigate/SKILL.md` against the code that implements it: `scripts/investigate.py` (owner-word check, observation and command checks, run directory, two-reader run, report, verify) and the admission path in `scripts/todo_v3.py` (`completed_investigation`, `admit`). Take anchors from the committed code on the base of the lane, not from uncommitted working-tree edits.

Classify every rule group into exactly one of three places in the record:

- enforcement: the code already detects, enforces or refuses the whole rule. Name the code that does so in the review notes or an `enforcement` list, as the deadcode record does. The inventory does not read this list.
- `caller_choices`: a choice only the calling agent makes (a list of English sentences). The inventory does not read this list either.
- `remaining_rules`: prose that a script could detect, enforce or refuse but that no code fully does yet.

A code anchor is not proof of enforcement. The inventory checks only that an anchor string occurs in the named file; whether that code enforces the whole rule is the reviewer's finding, and a rule that code enforces only in part belongs in `remaining_rules` with the enforcing code as its candidate site.

These SKILL.md line ranges are the review subjects. They are candidates to classify, not a finding that any of them remains:

| SKILL.md lines | subject |
| --- | --- |
| 8-11 | only the owner starts; verbatim words; human-origin transcript evidence |
| 15-20 | observation shape; read-only command list; observations only |
| 21-27 | tool invocation; fresh single-component NAME; current transcript; refusal; `--dry-run` cannot satisfy admission |
| 28-32 | wait for `completed` or `failed`; two readers on separate clones; no Spec while pending; failure handling |
| 33-37 | reading the report; meaning of `source-match`; `looked_at` self-reported; keep investigator differences |
| 38-42 | who writes the Spec; admission command; adoption words separate from the investigation command |
| 44-46 | `verify` runs no commands; run it from the cited snapshot |

Each `remaining_rules` item has the shape the inventory reads:

- `id`: a string unique within the record.
- `lines`: `[start, end]`, 1-based and inclusive, within SKILL.md.
- `excerpt`: exactly SKILL.md lines `start` to `end` joined with a newline, with no trailing newline.
- `code_sites`: a nonempty list of objects `{"path": "<repository-relative file>", "anchor": "<literal substring present in that file>"}`. Plain strings are refused.

The existing records also give each item `rule` (one sentence), `disposition` (`already-in-code-or-interface`, `needs-enforcement-review` or `mixed-choice-and-mechanics`) and `next`; keep those for consistency, although the inventory does not read them. `reviewed_sha256` is the SHA-256 of the SKILL.md bytes reviewed.

## Non-goals

Do not edit the investigate skill's SKILL.md, its tool, the admission code, another skill, or another skill's record. Do not move any remaining rule into code. Do not change the inventory's refusal semantics or `EXCLUDED`. Do not touch lane 160326-1. Do not edit any Spec or failure record that the derived Owned paths list only because it names the inventory script. Do not resolve the Spec-authorship conflict here. No test is planned, so no test path is owned.

## Owned paths

The implementation writes only the first two paths. Admission re-derives this list from Scope (`todo_v3.py owned`): Scope names only the two files written, and the derivation adds every tracked file that names the inventory script, which brings in the other ten; they are owned for the derivation, not to be changed (Non-goals). The skill's SKILL.md is not owned. Both written files overlap lane fixall-misc-1's contract, and two of the referring Specs overlap lane 160326-1's contract; see Source text.

- `skills/herdr-ops/scripts/non_grill_inventory.py`
- `skills/investigate/scripts/script_ownership.json`
- `docs/failures/f-ah-20261025-175120.md`
- `docs/specs/script-owned-chatgpt-app.md`
- `docs/specs/script-owned-codex-ops.md`
- `docs/specs/script-owned-deadcode.md`
- `docs/specs/script-owned-herdr-ops.md`
- `docs/specs/script-owned-leak-check.md`
- `docs/specs/script-owned-opencode-ops.md`
- `docs/specs/script-owned-work-report.md`
- `docs/specs/script-owned-xlsx-router.md`
- `docs/specs/t-ah-20261015-213020.md`

## Acceptance

`python3 -c 'import json,subprocess,sys; r=subprocess.run([sys.executable,"skills/herdr-ops/scripts/non_grill_inventory.py"],capture_output=True,text=True); s=[x for x in json.loads(r.stdout or "{}").get("skills",[]) if x["skill"]=="investigate"]; print(r.stderr.strip(), "investigate entries:", len(s), "status:", s and s[0]["status"]); sys.exit(r.returncode or len(s)!=1 or s[0]["status"] not in ("reviewed-clear","prose-remains"))'`

## Source text

Owner, 2026-10-25, `/investigate` arguments: 「investigate スキルの script_ownership.json を足して 160326 を landing できるようにして」

Material: investigation inv-ledger-160326 (`_dev/explore/inv-ledger-160326/report.md`, Claude and Codex on snapshot 5842175b), and a ChatGPT review of the first draft of this Spec, which the owner approved revising. Observations checked against the tree at 3ab7fc4c:

- Row t-ah-20261025-160326 (docs/specs/script-owned-xlsx-router.md) is `waiting_owner` to land lane 160326-1 at 45388fb8. Lane 160326-1's acceptance is `todo_v3.py acceptance --row t-ah-20261025-160326` (contracts/160326-1.toml:10), and that Spec's Acceptance runs the inventory in default mode and exits with its return code (docs/specs/script-owned-xlsx-router.md:30). The same command run on main alone fails for reasons of the lane's own (xlsx-router is still `prose-remains` on main), so it is an integration-level check, not this row's Acceptance.
- integrate.sh refused 160326-1 with spec-acceptance exit 2; on main the inventory prints "unreviewed non-grill skills: investigate" (docs/failures/f-ah-20261025-175120.md:6). Integration builds the candidate as main plus the lane and runs acceptance on it (harness/farm/integrate.py `build_candidate`, `run_acceptance`). So the record has to be in the integration candidate. It could come in a revised lane instead; main-first is the route chosen here because it leaves lane 160326-1 unchanged.
- The inventory refuses an unlisted skill before reading records (skills/herdr-ops/scripts/non_grill_inventory.py:38-41), reads records only for `SPEC_SKILLS` (lines 43-45), and checks for each record the skill identity, the derived status, the SKILL.md SHA-256, unique rule ids, each excerpt against its line range, a nonempty `code_sites`, and each `ref["path"]` file containing `ref["anchor"]` (lines 53-77). It does not check that the review found every rule, nor that an anchor enforces anything (lines 9-12).
- `skills/investigate/` holds only `SKILL.md` on main (SHA-256 a3268bc7...6621a). The eight other present non-grill skills each have `scripts/script_ownership.json`; six are `reviewed-clear`, two `prose-remains` (chatgpt-app 10 rule groups, xlsx-router 5). Only deadcode keeps an `enforcement` list.
- The inventory Spec named nine skills before investigate existed (docs/specs/t-ah-20261015-213020.md:45); the skill came later, by t-ah-20261020-130217. The owner's principle covers every skill outside the grill family: 「同じ方針を当てはめましょう grill系以外の全てのskillで」. `EXCLUDED` holds only grill and grill-run.
- `--check-complete` exits 1 while any record keeps `remaining_rules` (non_grill_inventory.py:107-110).
- The investigators do not hold opposed recommendations on the inventory change. Claude named two ways to clear the refusal (`SPEC_SKILLS` or `EXCLUDED`); Codex showed the JSON alone does not clear it and named no alternative. The design choice is tracking the skill versus exempting it, decided above.
- Contract overlap, to resolve before execution: lane fixall-misc-1's contract owns `skills/investigate/**` and `skills/herdr-ops/scripts/non_grill_inventory.py` (contracts/fixall-misc-1.toml:3), both files of this Spec. Its lanes could not be opened from the hand-written contracts (docs/failures/f-ah-20261025-184744.md:6), but the work went ahead on branch fix/all-failures: commit d08f5bee there already adds `investigate` to `SPEC_SKILLS` and creates a `prose-remains` record for the same SKILL.md SHA-256 (rule groups owner-only-start, observation-shape, run-name, completed-before-spec, admission-command). That branch is not on main. Either that change lands, and this row is then done or dropped, or it is withdrawn from that branch before this row runs; two writers must not produce the two files.
- Separate open issue, not fixed here: SKILL.md step 5 says the main session writes the Spec (skills/investigate/SKILL.md:38-39), while d-ah-20261021-161654 says an investigation worker writes it; filed as docs/failures/f-ah-20261025-185440.md. A new admission also needs owner adoption words distinct from the `/investigate` arguments above (SKILL.md:40-41); `admit` refuses empty `--owner-words` for a new row but does not compare them with the investigation command, so the distinction rests on the session.
