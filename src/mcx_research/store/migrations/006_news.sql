-- Committed migrations are never edited. A fix is always a new numbered file.
-- Additive statements only (D-04). The Google News headline archive (DATA-05).
-- D-10: per D-10, news_headlines and news_headline_hits get no-delete guard triggers like the
-- events guards of migration 002, so no code path can remove an archived headline or a hit.
-- A headline is keyed by Google's own entry id (story_key), never by its title: the same title
-- from the same outlet can be two different stories, so title_key is stored and indexed but is
-- not unique.

CREATE TABLE news_headlines (
    headline_id       INTEGER PRIMARY KEY,
    story_key         TEXT NOT NULL UNIQUE,
    title             TEXT NOT NULL,
    title_raw         TEXT NOT NULL,
    title_key         TEXT NOT NULL,
    outlet            TEXT,
    outlet_url        TEXT,
    link              TEXT NOT NULL,
    published_at      TEXT,
    published_date_ist TEXT CHECK (published_date_ist IS NULL
                                   OR published_date_ist GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'),
    first_fetched_at  TEXT NOT NULL,
    age_days_at_fetch INTEGER,
    first_run_id      INTEGER REFERENCES fetch_runs(run_id)
);

CREATE INDEX idx_news_headlines_published ON news_headlines(published_date_ist, headline_id);

CREATE INDEX idx_news_headlines_title_key ON news_headlines(title_key);

CREATE TABLE news_headline_hits (
    headline_id   INTEGER NOT NULL REFERENCES news_headlines(headline_id),
    item_id       INTEGER NOT NULL REFERENCES watchlist_items(item_id),
    first_seen_at TEXT NOT NULL,
    PRIMARY KEY (headline_id, item_id)
) WITHOUT ROWID;

CREATE TRIGGER news_headlines_no_delete
BEFORE DELETE ON news_headlines
BEGIN
    SELECT RAISE(ABORT, 'headlines are never deleted');
END;

CREATE TRIGGER news_headline_hits_no_delete
BEFORE DELETE ON news_headline_hits
BEGIN
    SELECT RAISE(ABORT, 'headline hits are never deleted');
END;
