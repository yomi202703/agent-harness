# Privacy boundary

Behavioral telemetry may expose credentials, private conversations, health information, client names, and browsing. Minimize collection before improving analysis.

- Prefer app name and browser domain over full window title and URL.
- Redact secrets before evidence enters the pack.
- Exclude password managers, private browsing, financial, health, and explicitly excluded apps by default.
- Keep raw data local and device-scoped.
- Apply a retention period to raw activity; retain reductions longer.
- Never upload or browse private telemetry to answer an analysis request.
- Do not quote sensitive text when a hash, category, or short paraphrase supports the claim.

CPU and process histories are weak proxies for human activity. Use coarse summaries to explain builds or background work, not to infer attention.
