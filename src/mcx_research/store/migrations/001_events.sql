-- Committed migrations are never edited. A fix is always a new numbered file.
-- Additive statements only (D-04).

CREATE TABLE events (
    event_id    INTEGER PRIMARY KEY,
    event_key   TEXT NOT NULL UNIQUE,
    date        TEXT NOT NULL CHECK (date GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'),
    category    TEXT,
    title       TEXT NOT NULL,
    source_url  TEXT,
    notes       TEXT,
    origin      TEXT NOT NULL DEFAULT 'seed',
    recorded_at TEXT NOT NULL
);

CREATE INDEX idx_events_date ON events(date, event_id);
