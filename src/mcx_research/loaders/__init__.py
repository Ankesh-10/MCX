"""Source loaders for the India-only v1 sources (free, no account).

Planned loader modules (Phase 2):
- mcx: MCX spot archive and the daily bhavcopy, read through mcx-data and the page JSON.
- yahoo: daily prices for USD/INR, Indian aluminium and metal stocks and the indices, via yfinance.
- news: Google News RSS searches and the official RBI, PIB and SEBI feeds.
- events: the curated events list (the import itself lives in mcx_research.store.events).

Helpers that already exist:
- rate_guard: per-source throttle, daily cap and block cooldown shared across runs.
- mcx_quirks: MCX date, symbol and traded-row rules (IST date, MM/DD/YYYY, padded symbols).

How each source behaves today is written down in docs/sources/.
"""
