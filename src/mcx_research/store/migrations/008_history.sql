-- Committed migrations are never edited. A fix is always a new numbered file.
-- Additive statements only. Phase 3 history schema: series metadata, every raw MCX spot
-- session (the daily value is a view over them, D-01), generic daily bars and corporate
-- actions for Yahoo series (Close plus dividends and splits, no Adj Close, D-05), the known
-- return-break list (D-06), the review-flag list (D-07) and the chunk backfill ledger.
-- first_fetched_at is a column default only; the upsert never writes it, so a nightly
-- refetch of the same values cannot register a revision of a timestamp. For the same reason
-- mcx_spot_sessions has no raw_file column: a per-fetch value would be revised every night.
-- Rows are never deleted: every new table has a no-delete guard trigger.
-- Research tool for personal use, not investment advice.

CREATE TABLE series (
    series_key      TEXT PRIMARY KEY,
    display_name    TEXT NOT NULL,
    unit            TEXT NOT NULL,
    kind            TEXT NOT NULL CHECK (kind IN ('spot', 'stock', 'index', 'fx', 'futures')),
    source          TEXT NOT NULL,
    symbol          TEXT NOT NULL,
    exchange_tz     TEXT,
    return_basis    TEXT NOT NULL CHECK (return_basis IN ('close', 'close_plus_dividends')),
    review_move_pct REAL NOT NULL,
    obs_time_note   TEXT,
    created_at      TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);

CREATE TRIGGER series_no_delete
BEFORE DELETE ON series
BEGIN
    SELECT RAISE(ABORT, 'series rows are never deleted');
END;

CREATE TRIGGER series_identity_fixed
BEFORE UPDATE OF series_key, source, symbol ON series
WHEN NEW.series_key IS NOT OLD.series_key
  OR NEW.source IS NOT OLD.source
  OR NEW.symbol IS NOT OLD.symbol
BEGIN
    SELECT RAISE(ABORT, 'series key, source and symbol are fixed once written');
END;

CREATE TABLE mcx_spot_sessions (
    product          TEXT NOT NULL,
    session_ms       INTEGER NOT NULL,
    ist_date         TEXT NOT NULL CHECK (ist_date GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'),
    ist_time         TEXT NOT NULL,
    location         TEXT NOT NULL,
    unit             TEXT NOT NULL,
    price            REAL NOT NULL CHECK (price > 0),
    change_raw       REAL,
    change_sign      TEXT,
    formatted_date   TEXT,
    formatted_time   TEXT,
    first_fetched_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    PRIMARY KEY (product, session_ms)
) WITHOUT ROWID;

CREATE INDEX idx_spot_sessions_date ON mcx_spot_sessions(product, ist_date);

CREATE TRIGGER mcx_spot_sessions_no_delete
BEFORE DELETE ON mcx_spot_sessions
BEGIN
    SELECT RAISE(ABORT, 'spot session rows are never deleted');
END;

CREATE VIEW v_mcx_spot_daily AS
SELECT product, ist_date AS trade_date, price, location, ist_time, session_ms
FROM (
    SELECT s.*,
           ROW_NUMBER() OVER (PARTITION BY s.product, s.ist_date ORDER BY s.session_ms DESC) AS rn
    FROM mcx_spot_sessions s
)
WHERE rn = 1;

CREATE TABLE series_daily (
    series_key       TEXT NOT NULL REFERENCES series(series_key),
    trade_date       TEXT NOT NULL CHECK (trade_date GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'),
    open             REAL,
    high             REAL,
    low              REAL,
    close            REAL,
    volume           INTEGER,
    first_fetched_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    PRIMARY KEY (series_key, trade_date)
) WITHOUT ROWID;

CREATE TRIGGER series_daily_no_delete
BEFORE DELETE ON series_daily
BEGIN
    SELECT RAISE(ABORT, 'daily bar rows are never deleted');
END;

CREATE TABLE corporate_actions (
    series_key       TEXT NOT NULL REFERENCES series(series_key),
    action_date      TEXT NOT NULL CHECK (action_date GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'),
    kind             TEXT NOT NULL CHECK (kind IN ('dividend', 'split')),
    value            REAL,
    first_fetched_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    PRIMARY KEY (series_key, action_date, kind)
) WITHOUT ROWID;

CREATE TRIGGER corporate_actions_no_delete
BEFORE DELETE ON corporate_actions
BEGIN
    SELECT RAISE(ABORT, 'corporate action rows are never deleted');
END;

CREATE TABLE return_breaks (
    series_key TEXT NOT NULL REFERENCES series(series_key),
    break_date TEXT NOT NULL CHECK (break_date GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'),
    reason     TEXT NOT NULL,
    source     TEXT NOT NULL,
    origin     TEXT NOT NULL CHECK (origin IN ('seed', 'confirmed_flag')),
    active     INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0, 1)),
    added_at   TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    PRIMARY KEY (series_key, break_date)
) WITHOUT ROWID;

CREATE TRIGGER return_breaks_no_delete
BEFORE DELETE ON return_breaks
BEGIN
    SELECT RAISE(ABORT, 'return break rows are never deleted, switch them off instead');
END;

CREATE TABLE move_flags (
    series_key    TEXT NOT NULL REFERENCES series(series_key),
    flag_date     TEXT NOT NULL CHECK (flag_date GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'),
    move_pct      REAL NOT NULL,
    threshold_pct REAL NOT NULL,
    status        TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'confirmed_break', 'dismissed')),
    note          TEXT,
    first_seen_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    PRIMARY KEY (series_key, flag_date)
) WITHOUT ROWID;

CREATE TRIGGER move_flags_no_delete
BEFORE DELETE ON move_flags
BEGIN
    SELECT RAISE(ABORT, 'move flag rows are never deleted');
END;

CREATE TABLE history_backfill (
    series_key  TEXT NOT NULL,
    chunk_from  TEXT NOT NULL,
    chunk_to    TEXT NOT NULL,
    status      TEXT NOT NULL CHECK (status IN ('done')),
    rows_stored INTEGER NOT NULL,
    raw_file    TEXT,
    run_id      TEXT,
    finished_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    PRIMARY KEY (series_key, chunk_from)
) WITHOUT ROWID;

CREATE TRIGGER history_backfill_no_delete
BEFORE DELETE ON history_backfill
BEGIN
    SELECT RAISE(ABORT, 'backfill ledger rows are never deleted');
END;

INSERT INTO series (series_key, display_name, unit, kind, source, symbol, exchange_tz, return_basis, review_move_pct, obs_time_note) VALUES
    ('mcx_spot:ALUMINIUM', 'MCX aluminium spot (indicative)', 'Rs/kg', 'spot', 'mcx', 'ALUMINIUM', 'Asia/Kolkata', 'close', 10, NULL),
    ('yahoo:INR=X', 'USD/INR', 'Rs per USD', 'fx', 'yahoo', 'INR=X', 'Europe/London', 'close', 3, 'daily value is struck about 04:30 IST on the next day; a later phase must lag it one day'),
    ('yahoo:HINDALCO.NS', 'Hindalco', 'Rs/share', 'stock', 'yahoo', 'HINDALCO.NS', 'Asia/Kolkata', 'close_plus_dividends', 20, NULL),
    ('yahoo:NATIONALUM.NS', 'NALCO', 'Rs/share', 'stock', 'yahoo', 'NATIONALUM.NS', 'Asia/Kolkata', 'close_plus_dividends', 20, NULL),
    ('yahoo:VEDL.NS', 'Vedanta', 'Rs/share', 'stock', 'yahoo', 'VEDL.NS', 'Asia/Kolkata', 'close_plus_dividends', 20, NULL),
    ('yahoo:^CNXMETAL', 'Nifty Metal', 'index points', 'index', 'yahoo', '^CNXMETAL', 'Asia/Kolkata', 'close', 10, NULL),
    ('yahoo:^NSEI', 'Nifty 50', 'index points', 'index', 'yahoo', '^NSEI', 'Asia/Kolkata', 'close', 10, NULL);

INSERT INTO return_breaks (series_key, break_date, reason, source, origin, active) VALUES
    ('mcx_spot:ALUMINIUM', '2019-03-01', 'Spot price location switch from Mumbai to Thane: aluminium moved to compulsory delivery quoted Ex-Warehouse Thane district, so the step is not a market move', 'MCX/TRD/003/2019 of 2019-01-02, https://www.mcxindia.com/docs/default-source/circulars/english/2019/january/mcxtrd0032019---modifications-in-aluminium-zinc-futures-contractsgu8cbb88a3-0669-4061-a744-6ac1442b287b.pdf', 'seed', 1),
    ('mcx_spot:ALUMINIUM', '2021-03-01', 'Spot price location switch from Thane to Raipur: base delivery centre moved and the reference spot polling switched to Raipur, so the step is not a market move', 'MCX/MCXCCL/968/2020 of 2020-12-23, https://www.mcxindia.com/docs/default-source/circulars/english/2020/december/circular-968---2020gu9f85c108-b846-4bf5-b550-19cec1cd3538.pdf', 'seed', 1),
    ('yahoo:VEDL.NS', '2026-04-30', 'Close 773.60 on 2026-04-29 and 271.55 on 2026-04-30, a fall of 64.9% in both Close and Adj Close; cause not stated by the capture', 'docs/sources/yahoo.md', 'seed', 1);
