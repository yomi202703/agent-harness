CREATE TABLE IF NOT EXISTS backlog (
  id              INTEGER PRIMARY KEY AUTOINCREMENT,
  source          TEXT    NOT NULL,
  kind            TEXT    NOT NULL,
  evidence        TEXT    NOT NULL,                  -- JSON
  score           REAL    NOT NULL DEFAULT 0.0,      -- unified final score
  status          TEXT    NOT NULL DEFAULT 'open',   -- open|in_progress|done|rejected|snoozed
  dedup_key       TEXT    NOT NULL UNIQUE,
  why_surfaced    TEXT,                              -- recent_focus|neglected|high_impact|depends_blocked
  next_surface_at REAL,                              -- epoch; NULL = always eligible
  surface_count   INTEGER NOT NULL DEFAULT 0,        -- how many times shown to CEO
  created_at      REAL    NOT NULL,
  updated_at      REAL    NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_backlog_status_score ON backlog(status, score DESC);
CREATE INDEX IF NOT EXISTS idx_backlog_next_surface ON backlog(status, next_surface_at);

CREATE TABLE IF NOT EXISTS plans (
  id           INTEGER PRIMARY KEY AUTOINCREMENT,
  backlog_id   INTEGER NOT NULL REFERENCES backlog(id),
  proposal     TEXT    NOT NULL,
  accepted_at  REAL    NOT NULL,
  human_notes  TEXT
);

CREATE INDEX IF NOT EXISTS idx_plans_backlog ON plans(backlog_id);

CREATE TABLE IF NOT EXISTS runs (
  id               INTEGER PRIMARY KEY AUTOINCREMENT,
  plan_id          INTEGER NOT NULL REFERENCES plans(id),
  phase            TEXT    NOT NULL,    -- execute|verify
  verdict          TEXT,
  metrics          TEXT,                -- JSON
  gemma_trace_ids  TEXT,                -- JSON array of trace_ids
  started_at       REAL    NOT NULL,
  ended_at         REAL
);

CREATE INDEX IF NOT EXISTS idx_runs_plan ON runs(plan_id);

CREATE TABLE IF NOT EXISTS decisions (
  id          INTEGER PRIMARY KEY AUTOINCREMENT,
  backlog_id  INTEGER NOT NULL REFERENCES backlog(id),
  decision    TEXT    NOT NULL,         -- accepted|rejected|snoozed
  reason      TEXT,
  ts          REAL    NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_decisions_backlog ON decisions(backlog_id);
