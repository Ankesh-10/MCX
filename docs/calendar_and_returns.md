# Calendar and returns rule

Research tool for personal use, not investment advice.

This note fixes how every series is lined up by date and how a daily return is computed. The code lives in `src/mcx_research/analysis/calendar.py` and `returns.py`; every page and the model go through these two modules.

## The calendar

The calendar is the MCX spot dates plus the stored bhavcopy days, as a sorted unique list. It includes weekend sessions (Saturdays, the Diwali and Budget sessions). It is never Monday to Friday arithmetic. A date that is in neither source is an exchange holiday, not a gap.

## How an observation lands

An observation lands on the first MCX day on or after its date. So an INR row dated Saturday 2026-12-12 lands on Monday 2026-12-14, and an NSE Budget Saturday lands on the next MCX day. No date is shifted by more than the wait for the next session. When two observations land on one day, the latest observation wins. Observations after the last calendar day are dropped; before the first calendar day nothing exists yet.

## Carry-forward limit

A value is carried forward at most **2 MCX trading days**. Each carried value is marked `filled` with a `fill_age` (1 or 2). On the third missing day the value is blank. Evidence: in 20 years of spike data, exchange-holiday runs are 1 or 2 days, never longer, while a genuine data hole (the 2008 INR=X hole from 2008-08-01) stays a visible gap. Filled values are never used as return observations.

## Return definition

Simple return between two fresh consecutive MCX calendar days:

`r = (Close_t + dividend_t) / Close_{t-1} - 1`

It is blank across a filled or missing day and on the day after it. No 0% day is invented and no multi-day catch-up return is paired with a one-day aluminium return. Multi-day moves come from levels. Log returns, when needed, are `log1p(r)`.

## Dividends and splits

For stocks the dividend with an ex-date in the day's window is added to the numerator. Yahoo `Close` is already split-consistent after a re-base, so splits need no extra term. Dividends come from the stored dividends, not from `Adj Close` (D-05).

## Known breaks

A return is blanked only on a known break date; the price itself stays. Seeded breaks (D-02, D-06):

| Date | Series | Why |
|------|--------|-----|
| 2019-03-01 | MCX spot | reference location moved Mumbai to Thane |
| 2021-03-01 | MCX spot | reference location moved Thane to Raipur |
| 2026-04-30 | VEDL | -64.9% step, likely a corporate restructuring (cause not confirmed) |

Large moves beyond the thresholds below are only flagged for review (D-07), computed with the same return definition on the series' own dates; they are not blanked automatically.

## Recorded assumptions

| Assumption | Value |
|------------|-------|
| Carry limit | 2 MCX trading days |
| Review threshold, stocks | 20% |
| Review threshold, indices | 10% |
| Review threshold, FX | 3% |
| Review threshold, MCX spot | 10% |

## INR=X time note

The INR=X daily value is struck about 04:30 IST the next day, so a later phase must lag it by one day before relating it to MCX moves.
