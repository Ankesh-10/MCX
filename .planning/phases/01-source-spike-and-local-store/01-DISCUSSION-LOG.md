# Phase 1: Source Spike and Local Store - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md. This log keeps the alternatives that were considered.

**Date:** 2026-12-12
**Phase:** 01-source-spike-and-local-store
**Areas discussed:** Database engine

---

## Database engine

| Option | Description | Selected |
|--------|-------------|----------|
| SQLite | Built in, one file, the app and the nightly job can both use it (WAL), FTS5 for news | ✓ |
| DuckDB | Faster analytics, but only one writing process at a time, so it clashes with the nightly job | |
| SQLite now, DuckDB later | DuckDB as a read-only add-on later if a need appears | |

**User's choice:** SQLite

| Option | Description | Selected |
|--------|-------------|----------|
| Keep frontend at Phase 4 | SQLite fits every frontend option, so nothing in Phases 1–3 depends on it | ✓ |
| Decide it now | Settle the frontend and chart library in this discussion | |

**User's choice:** Keep it at Phase 4

| Option | Description | Selected |
|--------|-------------|----------|
| Plain sqlite3 | Built-in module, hand-written SQL in one small module | ✓ |
| SQLAlchemy Core | Extra library, easier move to Postgres later | |
| You decide | Leave it to the researcher and planner | |

**User's choice:** Plain sqlite3

| Option | Description | Selected |
|--------|-------------|----------|
| Numbered upgrade scripts | Version recorded in the DB, missing steps run in order, history never dropped | ✓ |
| Create-if-missing only | Simpler, but changed columns need manual fixes | |
| You decide | Leave it to the planner, as long as no upgrade deletes history | |

**User's choice:** Numbered upgrade scripts

---

## Claude's Discretion

Areas offered and not chosen for discussion: curated events list (the seed file is empty), value corrections and raw files, spike output location and install tooling. Guidance for each is in CONTEXT.md.

## Deferred Ideas

- DuckDB read-only analytics add-on (only if needed)
- Frontend and chart library (Phase 4, as planned)
