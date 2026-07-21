# Cheap skeleton classify (git repo, sonnet)

The core's stage 1: read only the skeleton, emit a surface map, judge no merit. This doc says what "the skeleton" is for a git repo, and what the map looks like. Model = sonnet (cheap); this stage does not read the actual mechanisms, only locates them.

## Stage 0 comes first

The core's provenance and payload screen (`re-core.md`) is blocking and runs before this stage. Do not classify, and do not dispatch, until it returns CLEAR. The same `git ls-files` listing that opens this stage is also stage 0's payload inventory ── read it for foreign artifacts before you read it for structure.

Git makes stage 0's tier-2 and tier-3 checks sharp, so run them here with real commands. Tier order still binds: the payload/hook/concealment sweep runs on every donor, and lineage fires the moment that sweep flags something.

- Lineage. Compare the donor's claimed identity against where you cloned it: `package.json` `repository`/`name`, LICENSE holder, README links. On a mismatch, fetch the real upstream and diff ── `gh api "repos/<upstream>/git/trees/HEAD?recursive=1" --jq '.tree[].path'` against `git ls-files`, and pull any shared entry point (`gh api "repos/<upstream>/contents/<path>" --jq .content | base64 -d`) to diff its body. Additions the upstream does not have ARE the attack surface; that diff outranks everything else in the tree. Note that a republished copy is often not a GitHub fork (`fork:false`, `parent:null` via `gh api repos/<owner>/<name>`), precisely so the lineage does not render in the UI.
- Which side is the copy. Decide from development history, never from `created_at` or star count (a project may have recreated its repo, and stars are purchasable). `git log --format='%h %an %ad %s' --date=iso` plus `git log --format= --name-only | sort | uniq -c | sort -rn`: the authentic side shows content accreting across many commits, the copy shows the tree arriving whole. Run it on both sides before naming a direction.
- Distribution shape. `gh api repos/<owner>/<name> --jq '{created_at,stargazers_count,fork}'`. A tree that arrived in one bulk "Add files via upload" commit has no development history to mine, which is itself the finding: the commit-scar evidence layer this skill depends on does not exist. A young repo carrying a high endorsement count was boosted, not adopted. Weighting only ── this bullet never decides alone.

## Never classify from the README

A README is human-facing marketing: the layer the authors built to persuade, not the layer that runs. Classifying a repo from its README reads the wrong layer and inherits the authors' framing of what matters. The README may point you at a surface ("see the storage engine"), but it is never the evidence ── the evidence is the code, the schema, the test, the diff. Treat any claim the README makes as a lead to verify against the tree, not a fact.

## The git skeleton (what to read at this stage)

Cheap to read, high-signal about where the essence lives. Read these, not the prose docs:

- Directory structure ── the real module layout: what components exist, how the tree is carved. `git ls-files | sed 's|/[^/]*$||' | sort -u` or a shallow tree.
- Entry points ── where execution starts: `main`/`bin`/`cmd`, CLI definitions, server bootstraps, exported package surface (`index.*`, `lib.rs`, `__init__.py`, `package.json` "bin"/"exports", `Makefile` targets).
- Type / schema / protocol definitions ── the load-bearing shapes: type/interface/struct files, DB migrations & schemas, `.proto`/`.graphql`/OpenAPI/JSON-schema, config schemas, event/message definitions. These pin the data model and wire contract.
- Test names ── each test pins an invariant the authors decided mattered. List `test`/`spec` files and their case names (`grep -rn "func Test\|it(\|def test_\|#\[test\]"`). The names by themselves are a map of what must stay true ── you are not reading assertions yet, just harvesting the map.
- Coarse `git log` on hot paths ── the files that changed most are where the invariants were fought over. `git log --oneline -20 -- <hot file>` and `git log --format= --name-only | sort | uniq -c | sort -rn | head` to find the hot paths. Read subject lines only at this stage (scars get read in full in the deep lane).

Derive the surface taxonomy from THIS tree's structure, not a fixed checklist. Common axes to probe against the real skeleton (verify each exists; do not invent coverage): runtime/backend, configuration/plugin, storage & state, wire format / event schema, packaging / install surface, lifecycle (mutation / rollback / lock), permission & secret handling, doctrine/prompt surface (model-facing prose ── agent definitions, skill/instruction docs, review prompts). If an axis is absent, say so.

For the doctrine axis, the cheap skeleton signal is revision count, not content: `git log --format= --name-only | sort | uniq -c | sort -rn` already surfaces the hot paths, and a prose file near the top of that list is a prompt its author rewrote many times. Record the count in the evidence path (e.g. "35 revisions") so the deep lane knows to read the diffs as a sequence. Do not read the prose to judge it here ── a heavily-revised instruction doc reads like boilerplate in a snapshot and is a distilled failure record in its history.

## Emit a surface map (no merit judgment)

For each surface the skeleton reveals:

```
{ name, evidence path, donor-candidate?, deep-read? }
```

- `name` ── the surface in plain terms (e.g. "lock-directory lifecycle", "event wire schema").
- `evidence path` ── the concrete file(s)/glob/commit range where its real evidence lives, so the deep lane opens the artifact, not a doc.
- `donor-candidate?` ── could this surface plausibly carry an invariant the owner might adopt? Coarse yes/no, generous ── this is not a merit call.
- `deep-read?` ── whether it goes to a deep lane. Default: every donor-candidate.

Do NOT judge merit here. "The mechanism is weak" / "the new-ness is thin" is the deep-read's call (opus, primary source). Killing a surface on merit before reading its artifact throws away the evidence unseen ── the core forbids it.

## No silent caps

List the surfaces you are deliberately NOT deep-reading, each with a one-line reason (e.g. "vendored dependency, not this repo's mechanism"; "generated code, no authored invariant"; "pure presentation, no rule"). A surface dropped without a logged reason is a silent cap ── forbidden. The skipped list is part of the output, not an omission.

## Hand-off

The surface map (donor-candidates flagged `deep-read?`, plus the logged skip list) feeds `lanes-gh.md`: one deep lane per surface, opus, fan out with /orchestrate.
