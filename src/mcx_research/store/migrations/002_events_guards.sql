-- Committed migrations are never edited. A fix is always a new numbered file.
-- Additive statements only (D-04). Guard triggers for the events table (N5).
-- Ankesh confirmed these guards and this migration on 2026-12-12.

CREATE TRIGGER events_no_delete
BEFORE DELETE ON events
BEGIN
    SELECT RAISE(ABORT, 'events are never deleted');
END;

CREATE TRIGGER events_no_blank
BEFORE UPDATE ON events
WHEN (OLD.category   IS NOT NULL AND OLD.category   <> '' AND (NEW.category   IS NULL OR NEW.category   = ''))
  OR (OLD.source_url IS NOT NULL AND OLD.source_url <> '' AND (NEW.source_url IS NULL OR NEW.source_url = ''))
  OR (OLD.notes      IS NOT NULL AND OLD.notes      <> '' AND (NEW.notes      IS NULL OR NEW.notes      = ''))
BEGIN
    SELECT RAISE(ABORT, 'stored event values are never blanked');
END;

CREATE TRIGGER events_identity_fixed
BEFORE UPDATE OF event_key, date, title, origin, recorded_at ON events
WHEN NEW.event_key   IS NOT OLD.event_key
  OR NEW.date        IS NOT OLD.date
  OR NEW.title       IS NOT OLD.title
  OR NEW.origin      IS NOT OLD.origin
  OR NEW.recorded_at IS NOT OLD.recorded_at
BEGIN
    SELECT RAISE(ABORT, 'event identity is never rewritten');
END;
