-- Committed migrations are never edited. A fix is always a new numbered file.
-- Additive statements only (D-04). Append-only trail of replaced values (N1).
-- Ankesh confirmed policy rec and this migration on 2026-12-12.

CREATE TABLE value_revisions (
    revision_id INTEGER PRIMARY KEY,
    table_name  TEXT NOT NULL,
    row_key     TEXT NOT NULL,
    column_name TEXT NOT NULL,
    old_value,
    new_value,
    changed_at  TEXT NOT NULL,
    run_id      TEXT
);

CREATE INDEX idx_value_revisions_row ON value_revisions(table_name, row_key);

CREATE TRIGGER value_revisions_no_delete
BEFORE DELETE ON value_revisions
BEGIN
    SELECT RAISE(ABORT, 'value revisions are append-only');
END;

CREATE TRIGGER value_revisions_no_update
BEFORE UPDATE ON value_revisions
BEGIN
    SELECT RAISE(ABORT, 'value revisions are append-only');
END;
