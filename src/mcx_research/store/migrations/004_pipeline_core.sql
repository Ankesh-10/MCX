-- Committed migrations are never edited. A fix is always a new numbered file.
-- Additive statements only (D-04). Pipeline core: the watchlist (D-06), the run and fetch
-- log (UPD-03), and the official-announcements archive (DATA-06).
-- D-10: watchlist_items and announcements get no-delete guard triggers like migration 002's
-- events guards; the identity columns of a watchlist item can never be rewritten. `enabled`
-- and `params` stay editable (a later phase edits them from the Tracking page).
-- Column name note: "trigger" is an SQL keyword, so the run table uses started_by.

CREATE TABLE watchlist_items (
    item_id    INTEGER PRIMARY KEY,
    item_key   TEXT NOT NULL UNIQUE,
    kind       TEXT NOT NULL CHECK (kind IN ('instrument', 'search', 'feed')),
    source     TEXT NOT NULL,
    params     TEXT NOT NULL DEFAULT '{}',
    enabled    INTEGER NOT NULL DEFAULT 1 CHECK (enabled IN (0, 1)),
    origin     TEXT NOT NULL DEFAULT 'seed',
    created_at TEXT NOT NULL
);

CREATE TRIGGER watchlist_items_no_delete
BEFORE DELETE ON watchlist_items
BEGIN
    SELECT RAISE(ABORT, 'watchlist items are never deleted');
END;

CREATE TRIGGER watchlist_items_identity_fixed
BEFORE UPDATE OF item_key, kind, source, origin, created_at ON watchlist_items
WHEN NEW.item_key   IS NOT OLD.item_key
  OR NEW.kind       IS NOT OLD.kind
  OR NEW.source     IS NOT OLD.source
  OR NEW.origin     IS NOT OLD.origin
  OR NEW.created_at IS NOT OLD.created_at
BEGIN
    SELECT RAISE(ABORT, 'watchlist item identity is never rewritten');
END;

CREATE TABLE fetch_runs (
    run_id      INTEGER PRIMARY KEY,
    started_at  TEXT NOT NULL,
    finished_at TEXT,
    started_by  TEXT NOT NULL DEFAULT 'cli' CHECK (started_by IN ('cli', 'scheduler', 'ui')),
    status      TEXT NOT NULL DEFAULT 'running' CHECK (status IN ('running', 'ok', 'partial', 'failed')),
    pid         INTEGER,
    note        TEXT
);

CREATE TABLE fetch_log (
    log_id        INTEGER PRIMARY KEY,
    run_id        INTEGER NOT NULL REFERENCES fetch_runs(run_id),
    item_id       INTEGER REFERENCES watchlist_items(item_id),
    source        TEXT NOT NULL,
    label         TEXT,
    started_at    TEXT NOT NULL,
    duration_ms   INTEGER,
    status        TEXT NOT NULL CHECK (status IN ('ok', 'empty', 'skipped', 'error', 'blocked')),
    reason        TEXT,
    message       TEXT,
    http_status   INTEGER,
    rows_fetched  INTEGER,
    rows_new      INTEGER,
    rows_changed  INTEGER,
    min_date      TEXT,
    max_date      TEXT,
    raw_file      TEXT
);

CREATE INDEX idx_fetch_log_run ON fetch_log(run_id);

CREATE INDEX idx_fetch_log_source ON fetch_log(source, started_at);

CREATE TABLE announcements (
    announcement_id INTEGER PRIMARY KEY,
    publisher       TEXT NOT NULL CHECK (publisher IN ('RBI', 'PIB', 'SEBI')),
    item_id         INTEGER REFERENCES watchlist_items(item_id),
    link_key        TEXT NOT NULL UNIQUE,
    link            TEXT NOT NULL,
    title           TEXT NOT NULL,
    summary_text    TEXT,
    published_raw   TEXT,
    published_at    TEXT,
    published_date  TEXT CHECK (published_date IS NULL
                                OR published_date GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'),
    date_precision  TEXT NOT NULL CHECK (date_precision IN ('time', 'date', 'none')),
    first_seen_at   TEXT NOT NULL,
    first_run_id    INTEGER REFERENCES fetch_runs(run_id)
);

CREATE INDEX idx_announcements_pub ON announcements(publisher, published_date);

CREATE TRIGGER announcements_no_delete
BEFORE DELETE ON announcements
BEGIN
    SELECT RAISE(ABORT, 'announcements are never deleted');
END;
