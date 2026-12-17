---
phase: 03-ten-year-history-on-one-calendar
review: 03-REVIEW.md
critical: 0
warning: 5
info: 4
---

# Phase 3 code review disposition

| Finding | Severity | File | Disposition | Note |
|---------|----------|------|-------------|------|
| WR-01 | warning | src/mcx_research/loaders/mcx_spot.py | fixed | Two rows with the same session_ms (different location/price) fail the whole spot batch, and the backfill retries the same failure every night |
| WR-02 | warning | src/mcx_research/loaders/mcx_spot.py | fixed | A row with empty unit/location fails the whole batch instead of being skipped |
| WR-03 | warning | src/mcx_research/store/series.py | fixed | dismiss_flag can dismiss an already-confirmed flag |
| WR-04 | warning | src/mcx_research/store/series.py | fixed | deactivate_break reports success for a break that does not exist |
| WR-05 | warning | src/mcx_research/store/breaks_cli.py | fixed | A mistyped --db path creates a new empty database |
| IN-01 | info | src/mcx_research/loaders/yahoo.py | open | Today's partial Yahoo bar is stored and later revised |
| IN-02 | info | src/mcx_research/store/series.py | open | Redundant .NS branch, bare assert |
| IN-03 | info | src/mcx_research/store/breaks_cli.py | open | Empty --reason accepted |
| IN-04 | info | src/mcx_research/pipeline/spot.py | open | Window refresh skipped on the night chunk 1 is fetched |
