---
name: rika-chan
description: Maintain an existing repo by running the rika.py script, which rewrites renamed paths and identifiers in current docs and deletes provably unreachable code one item at a time, keeping only what the repo's verify command accepts.
---

# rika-chan

`scripts/rika.py` does the whole run with no model in the loop. Run it and relay its output. It takes no judgment from you.

```bash
python3 <this-skill>/scripts/rika.py run <path> --trailer "<attribution line>"
```

- `<this-skill>` is this skill's base directory, which the skill loader names when it loads this file.
- `--trailer` takes one whole commit trailer line, the attribution line this session was told to end commits with. Repeat it for more lines.
- Pass `--allow-concurrent` only when the owner said to run beside another writer.
- Leave out `--verify-cmd` unless the owner named one.

Exit 0 is DONE and exit 1 is BLOCKED; relay the printed block either way. A BLOCKED run names its step and reason: fixing the tree is the owner's call. `resume <run-id>` continues an interrupted run, and the run id is printed on stderr at start.

This skill is being retired (see `_dev/plan/rika-chan-script-design.md`, Phase N).
