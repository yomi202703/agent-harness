# Current status

- Exact Claude global guidance, seven typed agents, and twenty-seven skills are shared with Codex through generated adapters.
- One secret-free hook schema renders Claude and Codex lifecycle hooks with machine-specific paths at install time.
- Claude settings are managed by scoped merge; unrelated hooks and settings survive install and rollback.
- Skill `_dev/` state remains protected by the pre-install hash gate.
- Full isolated-HOME install, probe, and rollback pass as part of the sixteen-test suite.
- The mac-main live runtime is ready for transactional cutover.
