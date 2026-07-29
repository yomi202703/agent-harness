# Targeting and stop conditions: where mining pays, when to stop

Read this when scoping a mechanism or scars run: before choosing what to grep, and at each subsystem boundary when deciding whether to continue. Measured yield sets the priority: external binary runs promoted 3, 4, 3 and 1 per run, all at weight <=0.5, while one own-repo bugfix capture promoted 12 at weight 1.0. Scope toward own-repo bugfix events.

## Anchor greps to first-party namespaces

In a binary, search first-party module namespaces (`<app>_::<module>::`) and self-authored reject/abort/recover/timeout strings first. Exclude vendored namespaces before reading: `tauri_plugin_*`, cargo/registry paths, validator libs (ajv/zod), transport libs (rustls/hyper). Generic-verb greps return vendored noise, not the app's own scars.

## Stop on a numeric condition

Track new promotions per subsystem as the run proceeds. After two consecutive subsystems yield 0 new entries post-dedup, stop mining that target and disclose coverage in the run summary. First-touch subsystems yield; re-sweeps and vendored-heavy subsystems do not.

## Dedup before authoring

Before writing a candidate, check whether it merely corroborates an existing entry's guard invariant (the dedup rule in `schema.md`). If it does, merge it as an occurrence on the existing entry; do not author a new candidate: authoring first and letting the reviewer catch the duplicate wastes a review cycle.

## Spend effort by evidence-type ROI

own_bugfix 1.0 > first-party guard comments 0.5–0.8 > first-party binary strings 0.1–0.5 > binary comment net 0.1 (weights per the `schema.md` supply tiers). External mining is capped at weight 0.5 and its yield curve flattens fast, so the highest-ROI work is own_bugfix capture plus audit-against-own-diff, not another teardown. Reach for external mining for bootstrap, vocabulary, and diversity only.
