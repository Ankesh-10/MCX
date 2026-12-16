-- Committed migrations are never edited. A fix is always a new numbered file.
-- Additive statements only (D-04). WR-08 of the phase 01 review.
--
-- 002's events_no_blank refuses NULL and '' but accepts ' ' or a tab, while the
-- application treats whitespace-only as blank everywhere (is_blank, clean_value).
-- This trigger mirrors 002 for the same three columns (category, source_url, notes)
-- with the same old condition (stored value non-blank), but trims whitespace
-- (space, tab, LF, VT, FF, CR) before comparing. A stored whitespace-only value
-- counts as blank, so it can still be filled with a real value.

CREATE TRIGGER events_no_blank_trim
BEFORE UPDATE ON events
WHEN (OLD.category   IS NOT NULL AND trim(OLD.category,   ' ' || char(9, 10, 11, 12, 13)) <> '' AND (NEW.category   IS NULL OR trim(NEW.category,   ' ' || char(9, 10, 11, 12, 13)) = ''))
  OR (OLD.source_url IS NOT NULL AND trim(OLD.source_url, ' ' || char(9, 10, 11, 12, 13)) <> '' AND (NEW.source_url IS NULL OR trim(NEW.source_url, ' ' || char(9, 10, 11, 12, 13)) = ''))
  OR (OLD.notes      IS NOT NULL AND trim(OLD.notes,      ' ' || char(9, 10, 11, 12, 13)) <> '' AND (NEW.notes      IS NULL OR trim(NEW.notes,      ' ' || char(9, 10, 11, 12, 13)) = ''))
BEGIN
    SELECT RAISE(ABORT, 'stored event values are never blanked');
END;
