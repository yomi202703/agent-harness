# Mutation policy

The harness may write observations, counters, and proposals automatically. It may not edit a skill automatically.

A proposal contains one exact `old_text` to `new_text` replacement, target path, baseline hash, evidence count, rationale, and replay result. Explicit `apply` creates a local backup, verifies the hash, replaces, validates, and restores the backup on failure. `rollback` restores only when the current target still matches the applied hash.

Generated changes are initially limited to trigger descriptions and routing vocabulary. Workflow invariants, storage schemas, deletion policy, external writes, and clinical or personality claims require manual review outside the harness.
