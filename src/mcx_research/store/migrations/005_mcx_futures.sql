-- Committed migrations are never edited. A fix is always a new numbered file.
-- Additive statements only (D-04). MCX futures: every FUTCOM contract row of the bhavcopy
-- page (D-04), a ledger with one row per trade date, and the near-month view (DATA-03).
-- The contract key (trade_date, symbol, expiry_date) and its columns become the stored
-- history; reshaping them later means a new table and a copy.
-- Per D-10, mcx_futures_contracts and mcx_bhavcopy_days get no-delete guard triggers,
-- like migration 002's events guards.
-- first_fetched_at is a column default only; the upsert never writes it, so a re-fetch of
-- the same snapshot cannot register a revision of a timestamp.

CREATE TABLE mcx_futures_contracts (
    trade_date         TEXT NOT NULL CHECK (trade_date  GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'),
    symbol             TEXT NOT NULL,
    expiry_date        TEXT NOT NULL CHECK (expiry_date GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'),
    open               REAL,
    high               REAL,
    low                REAL,
    close              REAL,
    previous_close     REAL,
    volume             INTEGER,
    quantity_thousands REAL,
    value              REAL,
    open_interest      INTEGER,
    traded             INTEGER NOT NULL CHECK (traded IN (0, 1)),
    instrument_name    TEXT NOT NULL DEFAULT 'FUTCOM',
    raw_symbol         TEXT,
    raw_date           TEXT,
    raw_expiry         TEXT,
    raw_volume_text    TEXT,
    date_display       TEXT,
    sltt               TEXT,
    strike_price       REAL,
    option_type        TEXT,
    first_fetched_at   TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    PRIMARY KEY (trade_date, symbol, expiry_date)
) WITHOUT ROWID;

CREATE INDEX idx_mcx_contracts_symbol ON mcx_futures_contracts(symbol, trade_date);

CREATE TRIGGER mcx_futures_contracts_no_delete
BEFORE DELETE ON mcx_futures_contracts
BEGIN
    SELECT RAISE(ABORT, 'futures contract rows are never deleted');
END;

CREATE TABLE mcx_bhavcopy_days (
    trade_date       TEXT PRIMARY KEY CHECK (trade_date GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'),
    status           TEXT NOT NULL CHECK (status IN ('stored', 'no_data', 'unusable')),
    source           TEXT NOT NULL CHECK (source IN ('page', 'past_date', 'manual_csv')),
    futcom_rows      INTEGER NOT NULL DEFAULT 0,
    raw_file         TEXT,
    raw_sha256       TEXT,
    note             TEXT,
    first_fetched_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);

CREATE TRIGGER mcx_bhavcopy_days_no_delete
BEFORE DELETE ON mcx_bhavcopy_days
BEGIN
    SELECT RAISE(ABORT, 'bhavcopy ledger rows are never deleted');
END;

CREATE VIEW v_mcx_near_month AS
SELECT trade_date, symbol, expiry_date, open, high, low, close, previous_close,
       volume, open_interest, value
FROM (
    SELECT c.*,
           ROW_NUMBER() OVER (PARTITION BY c.trade_date, c.symbol ORDER BY c.expiry_date) AS rn
    FROM mcx_futures_contracts c
    WHERE c.volume > 0 AND c.open_interest > 0 AND c.expiry_date >= c.trade_date
)
WHERE rn = 1;
