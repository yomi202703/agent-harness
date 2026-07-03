# review-server template

Domain-agnostic skeleton of the single shared developer review server. Standard library only. Code is a template — adapt the two marked points, run, distribute. Developer-only: there is no blind GT-creation surface here (that is the factcheck skill, firewall by absence); blind GT flows back via `/ingest`.

## Adapt (only these)
- `contract.example.json` → your single contract source (S2): axes, vocabulary, cardinality, review unit, version stamps. Copy to `contract.json` if you want; the server loads `contract.example.json` by default — repoint in `server.py:CONTRACT` if renamed. Axis labels/vocabulary are the domain's own words — write them in the reviewers' language.
- `data.py` → replace `DemoAdapter` with a real read-only adapter over your judgment outputs (S8). Keep the `Adapter` method signatures; `server.py` stays unchanged.

## Language
The judgment vocabulary/axes come from the contract (above). The surface's fixed chrome (mode names, button text, footer) lives in ONE dict — `server.py:UI` — default Japanese. Translate the chrome by editing that dict only; gate codes (S3/S4 …) stay in code comments and never reach a reviewer's screen.

## Do NOT touch (the gates live here)
- `store.py` — append-only, tiers + provenance, `anchored ⇏ gold/holdout`, version stamps required, holdout reads logged (S4/S5/S6/S12).
- `server.py:ingest` (POST `/ingest`) — the ONE flow-back path for external GT (S9). Never add a second manual-import path.
- `server.py:make_package` — the distributable excludes the answer DB / inbox / caches (S10).

## Run
- `python3 server.py` → binds `--port` base (default 8030) and probes UPWARD on collision (8031, 8032, …); the actual port is printed and written to `.review-run.json` — never assume it equals the base. `/` redirects straight to `/diag` (no chooser page). No login: modes are routes; the anchoring firewall is not here at all — it is by absence, in factcheck.
- `python3 server.py --status` → discovery: cross-references live LISTEN sockets (lsof, identified by cwd) with the runfile. Use this — not a hand-kept ledger — to see what runs where.
- `.review-run.json` runfile: written at bind next to the DB (port/pid/cwd/db/contract_version/source/started_at), removed on normal exit, Ctrl-C, and SIGTERM. A leftover runfile means a crash; `doctor.py` warns on it.
- `python3 server.py --snapshot` → freeze a snapshot provenance marker; serve with `REVIEW_SOURCE=snapshot`.
- `python3 server.py --package` → distributable zip, excludes the answer DB / inbox / caches (S10).
- `REVIEW_DB=/path/to/db` env override → point the store elsewhere (selftest/doctor use this to avoid touching your real DB).
- Ingestion: drop reviewer CSVs (the factcheck return package) in `inbox/`, POST `/ingest` — the one path (S9).

## Verify
- `python3 doctor.py` → S10 receiver-side preflight: structural go/no-go run with the REAL parser (contract + data.py adapter shape + store gate). Run this before trusting a handoff.
- `python3 selftest.py` → developer smoke test: boots the server on an ephemeral port against a throwaway DB and exercises the whole loop (`/` lands on `/diag`; no `/review`/`/commit` routes exist — both 404; ingest → `/gt` promote → `/eval` gold rises). Run after adapting `data.py` to confirm you did not break the contract.

## Modes (chosen by route, no login)
- Diagnostic (`/diag`, also `/`): developer 3-pane SPA — unit list (search box + "divergent only" filter + divergence badges) / input+evidence / every judge per axis — plus a persistent Problems pane (the divergence queue) and `j`/`k` keyboard nav. Each judge's `[idx N]` evidence pointer is click-to-jump (scrolls + flashes the input line). Vanilla JS over read-only `/api/units` + `/api/diag/<unit>`. Judges ARE exposed here by design — this is a developer surface; the firewall is factcheck's, by absence. The DemoAdapter ships 6 units × 2 axes with agreement/divergence mixed.
- GT management (`/gt`): ingest (POST `/ingest` from `inbox/`, S9) + promote independent blind verdicts silver → gold (S6), so eval has gold to measure against. `anchored ⇏ gold` is enforced in `store.promote`. This closes the loop: factcheck (blind) → return CSV → `/ingest` → `/gt` promote → `/eval` measures gold vs the production judge.
- Evaluation (`/eval`): regression vs gold, stale-gold, holdout access log — measurement, not a target (S12).
- Reviewer attribution defaults to `anon`; auth + named reviewers are a later grill hook, added only when untrusted external blind reviewers arrive.
- (`/aggregate`: raw divergence list; unlinked from the nav — superseded by the `/diag` Problems pane, retained for now.)

## Not built (host adds per campaign)
- The anchored/ratify GT surface (fast silver path): `store.py` accepts `provenance="anchored"`; add a surface that shows the machine verdict + reason being ratified. It can never produce gold/holdout (enforced).
- Real auth, multi-reviewer aggregation, cross-unit cluster review unit (re-key via `contract.unit`).
