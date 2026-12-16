"""The past-date bhavcopy parser, the no-data and unusable ledger rows, and the 30-day catch-up (plan 02-12).

Offline. The D-02 gate was met (docs/sources/mcx_bhavcopy.md: "Past-date bhavcopy: works"), so the
catch-up exists. The parser tests read tests/fixtures/mcx_bhavcopy/past_date.json (17 rows cut from
the 2026-11-30 answer). That is below the 50-row floor on purpose, so the step-level tests pad the
fixture with synthetic FUTCOM rows (``past_body``) and re-date it for whichever day was asked. The
MCX session is a fake that serves the page or a past-date answer and counts requests; the database,
guard state and raw archive live in tmp_path; time is a fake clock.

Research tool for personal use, not investment advice.
"""

import json
import logging
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from mcx_research.loaders.guards import MCX_HARD_COOLDOWN_S, MCX_SOFT_COOLDOWN_S, make_guards
from mcx_research.loaders.mcx_bhavcopy import (
    EMPTY_FAILED_REASON,
    MIN_FUTCOM_ROWS,
    PER_DATE_REASONS,
    BhavcopyValidationError,
    json_data_rows,
    parse_past_response,
)
from mcx_research.pipeline import bhavcopy as step
from mcx_research.pipeline.bhavcopy import (
    BHAVCOPY_PAGE_URL,
    CATCHUP_MAX_PER_RUN,
    CATCHUP_RESERVE,
    CATCHUP_WINDOW_DAYS,
    PAST_URL,
    UNUSABLE_MAX_ATTEMPTS,
    catchup_candidates,
    retryable_unusable,
    run_bhavcopy,
    run_catchup,
)
from mcx_research.pipeline.common import RunContext
from mcx_research.store.futures import (
    latest_trade_date,
    record_no_data,
    record_unusable,
    store_snapshot,
    stored_days,
    unusable_attempts,
)
from mcx_research.store.runs import log_fetch, start_run
from mcx_research.store.timeutil import utc_text
from mcx_research.store.watchlist import sync_seed

IST = ZoneInfo("Asia/Kolkata")
FIXTURES = Path(__file__).parent / "fixtures" / "mcx_bhavcopy"
PAST_FIXTURE = (FIXTURES / "past_date.json").read_bytes()
PAGE = (FIXTURES / "page_trimmed.html").read_bytes()
D01_DATE = date(2026, 11, 30)  # the date the 2026-12-15 retry asked for (fixtures README entry)
JSON_TYPE = "application/json; charset=utf-8"
WARMUP_URL = "https://www.mcxindia.com/"  # what the real session factory's warm-up GET asks
WATCHLIST = {"instruments": {"mcx_aluminium": {"source": "mcx", "symbol": "ALUMINIUM", "enabled": True}}}


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #


def ist(year, month, day, hour=8, minute=0) -> datetime:
    return datetime(year, month, day, hour, minute, tzinfo=IST)


def past_body(day: date, *, pad: int = 40) -> bytes:
    """The fixture's envelope, re-dated to ``day`` and padded to clear the 50-row floor."""
    envelope = json.loads(PAST_FIXTURE)
    text, display = day.strftime("%m/%d/%Y"), day.strftime("%d %b %Y")
    rows = [{**r, "Date": text, "DateDisplay": display} for r in envelope["Data"]]
    template = rows[0]
    rows += [{**template, "Symbol": f"TST{i:03d}".ljust(13)} for i in range(pad)]
    envelope["Data"] = rows
    return json.dumps(envelope).encode()


def empty_envelope() -> bytes:
    return json.dumps(
        {"IsSuccess": True, "Message": "Request was successful", "Data": [], "Metadata": None}
    ).encode()


def page_for(day: date) -> bytes:
    """The trimmed page fixture re-dated: row Date month first, hdnUCDate day first."""
    return PAGE.replace(b"11/12/2026", day.strftime("%d/%m/%Y").encode()).replace(
        b"12/11/2026", day.strftime("%m/%d/%Y").encode()
    )


class FakeResponse:
    def __init__(self, status=200, body=b"", ctype="text/html"):
        self.status_code = status
        self.content = body
        self.headers = {"content-type": ctype}
        self.url = ""


# answers to a past-date request: each takes the requested day
def ok(day):
    return FakeResponse(200, past_body(day), JSON_TYPE)


def empty(day):
    return FakeResponse(200, empty_envelope(), JSON_TYPE)


def wrong_day(day):
    return FakeResponse(200, past_body(day - timedelta(days=1)), JSON_TYPE)


def too_short(day):
    return FakeResponse(200, past_body(day, pad=0), JSON_TYPE)


def code(status, body=b"", ctype="text/html"):
    return lambda day: FakeResponse(status, body, ctype)


def html_200(day):
    return FakeResponse(200, b"<!DOCTYPE html><html><body>challenge</body></html>", "text/html")


def not_json_200(day):
    return FakeResponse(200, b"this is not json at all", "text/plain")


FAILED_ENVELOPES = [
    b'{"IsSuccess": false, "Message": "Internal error", "Data": null}',
    b'{"IsSuccess": false, "Message": "Too many requests", "Data": []}',
    b'{"IsSuccess": null, "Data": null}',
    b'{"IsSuccess": "false", "Data": null}',
]


def failed_envelope(day):
    return FakeResponse(200, FAILED_ENVELOPES[0], JSON_TYPE)


# 02-REVIEW WR-R1: a failed envelope that is clean empty (no rows, no error-like message) may be how
# MCX answers a holiday; it gets the bounded retry instead of the hard block.
CLEAN_EMPTY_FAILED = [
    b'{"IsSuccess": false, "Message": null, "Data": null}',
    b'{"IsSuccess": false, "Data": null}',
    b'{"IsSuccess": false, "Message": "", "Data": []}',
    b'{"IsSuccess": false, "Message": "No record found", "Data": null, "Metadata": null}',
    b'{"IsSuccess": false, "Message": "No data", "Data": {}}',
    b'{"IsSuccess": false, "Message": "   ", "Data": null}',
]
# ... while anything that reads like a server problem, or is odd, keeps CR-01's hard block
STILL_BLOCKED_ENVELOPES = [
    b'{"IsSuccess": false, "Message": "Internal Server Error", "Data": null}',
    b'{"IsSuccess": false, "Message": "Rate limit exceeded", "Data": null}',
    b'{"IsSuccess": false, "Message": "Access denied", "Data": []}',
    b'{"IsSuccess": false, "Message": null, "Data": [{"Symbol": "X"}]}',  # rows with a failure flag
    b'{"IsSuccess": false, "Message": null}',  # no Data key at all
    b'{"IsSuccess": false, "Message": null, "Data": "oops"}',
    b'{"IsSuccess": null, "Message": null, "Data": null}',
    b'{"IsSuccess": 0, "Message": null, "Data": null}',
]


# 02-REVIEW WR-F1: only these whole-message phrases (or an empty Message) are a clean empty answer
NO_DATA_MESSAGES = [
    "no data", "No Data Found", "no record found", "No record(s) found", "no records", "No records found",
    "data not found", "Record not found", "  No data.  ", "NO DATA AVAILABLE",
]
# ... every other text is a refusal and stays the hard bad_envelope block
REFUSAL_MESSAGES = [
    "Request Rejected", "Please try after some time", "Bad Request", "Not Found",
    "Unable to process your request", "Slow down", "Quota reached",
    "No data, you are being throttled", "Holiday", "No data found for your plan", "none",
]


def clean_empty_failed(day):
    return FakeResponse(200, CLEAN_EMPTY_FAILED[0], JSON_TYPE)


class FakeSession:
    """Serves the page (one queued answer) and past-date answers (queued callables, then ok)."""

    def __init__(self, env):
        self.env = env

    def get(self, url, params=None, headers=None, timeout=None, allow_redirects=True):
        self.env.requests.append((url, dict(params) if params else None))
        if url == BHAVCOPY_PAGE_URL:
            return self.env.page_answers.pop(0)
        assert url == PAST_URL, url
        day = datetime.strptime(params["fromDate"], "%d/%m/%Y").date()
        item = self.env.past_answers.pop(0) if self.env.past_answers else ok
        if isinstance(item, Exception):
            raise item
        return item(day)

    def close(self):
        pass


class Env:
    def __init__(self, tmp_path, conn):
        self.tmp_path = tmp_path
        self.conn = conn
        self.now = ist(2026, 12, 15).timestamp()
        self.clock = lambda: self.now
        self.guards = make_guards(
            tmp_path / "rate_state.json", clock=self.clock, sleep=lambda s: None, carry_over=False
        )
        self.raw_root = tmp_path / "raw"
        self.requests: list[tuple[str, dict | None]] = []
        self.session_error: Exception | None = None  # makes the next session build fail
        self.page_answers: list = []
        self.past_answers: list = []
        self.ctx: RunContext | None = None

    @property
    def past_params(self) -> list[str]:
        """The fromDate values sent, in order (dd/mm/yyyy)."""
        return [p["fromDate"] for url, p in self.requests if url == PAST_URL]

    @property
    def warmups(self) -> int:
        """Warm-up GETs the fake session factory made (the real factory makes one per session)."""
        return sum(1 for url, _ in self.requests if url == WARMUP_URL)

    @property
    def real_requests(self) -> int:
        """Every request that would have reached MCX: warm-ups, page GETs and past-date GETs."""
        return len(self.requests)

    def build_session(self) -> FakeSession:
        """Like mcxdata's real factory: building the session sends a warm-up GET to MCX."""
        self.requests.append((WARMUP_URL, None))
        if self.session_error is not None:
            raise self.session_error
        return FakeSession(self)

    @property
    def page_gets(self) -> int:
        return sum(1 for url, _ in self.requests if url == BHAVCOPY_PAGE_URL)

    def mcx_state(self) -> dict:
        return json.loads((self.tmp_path / "rate_state.json").read_text(encoding="utf-8"))["mcx"]

    def make_ctx(self) -> RunContext:
        self.ctx = RunContext(
            conn=self.conn,
            run_id=start_run(self.conn, "cli"),
            session=None,
            guards=self.guards,
            started_by="cli",
            log=logging.getLogger("test"),
            clock=self.clock,
            raw_root=self.raw_root,
            mcx_session_factory=self.build_session,
        )
        return self.ctx

    def run(self, moment: datetime, page_day: date | None, *past, page_answer=None):
        """One bhavcopy step run (page, then the catch-up); every result is logged to fetch_log."""
        self.now = moment.timestamp()
        self.requests.clear()
        if page_answer is None and page_day is not None:
            page_answer = FakeResponse(200, page_for(page_day))
        self.page_answers = [] if page_answer is None else [page_answer]
        self.past_answers = list(past)
        ctx = self.make_ctx()
        results = run_bhavcopy(ctx)
        for r in results:
            log_fetch(
                self.conn, ctx.run_id, source=r.source, label=r.label, started_at=utc_text(moment),
                status=r.status, reason=r.reason, message=r.message, http_status=r.http_status,
                rows_fetched=r.rows_fetched, rows_new=r.rows_new, rows_changed=r.rows_changed,
                min_date=r.min_date, max_date=r.max_date, raw_file=r.raw_file,
            )
        return results

    def ledger(self, day: str):
        row = self.conn.execute(
            "SELECT status, source, note, futcom_rows, raw_file FROM mcx_bhavcopy_days WHERE trade_date = ?",
            (day,),
        ).fetchone()
        return None if row is None else dict(row)


@pytest.fixture
def env(tmp_path, tmp_db):
    sync_seed(tmp_db, WATCHLIST)
    return Env(tmp_path, tmp_db)


def count(conn, table: str) -> int:
    return conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]


def statuses(results):
    return [(r.label, r.status, r.reason) for r in results]


# --------------------------------------------------------------------------- #
# Task 1: the parser
# --------------------------------------------------------------------------- #


def test_json_data_rows_envelopes():
    assert json_data_rows([{"a": 1}]) == [{"a": 1}]
    assert json_data_rows({"Data": [{"a": 1}]}) == [{"a": 1}]
    assert json_data_rows({"Data": {"Data": [{"a": 1}]}}) == [{"a": 1}]
    assert json_data_rows({"IsSuccess": True, "Data": None}) == []
    assert json_data_rows({"something": "else"}) is None
    assert json_data_rows("text") is None


def test_parse_past_fixture():
    """The raw fixture is below the 50-row floor, so ask for a lower floor to read its rows."""
    snap = parse_past_response(PAST_FIXTURE, requested=D01_DATE, min_rows=10)
    assert snap.trade_date == "2026-11-30"
    assert snap.futcom_count == len(snap.rows) == 17 and snap.other_count == 0
    assert all(r["instrument_name"] == "FUTCOM" and r["trade_date"] == "2026-11-30" for r in snap.rows)
    assert all(r["symbol"] == r["symbol"].strip() for r in snap.rows)  # padding gone, raw kept
    assert any(r["raw_symbol"] != r["symbol"] for r in snap.rows)
    alu = [r for r in snap.rows if r["symbol"] == "ALUMINIUM"]
    assert len(alu) == 7
    assert sorted(r["expiry_date"] for r in alu) == [  # the expiring contract plus the six later ones
        "2026-11-30", "2026-12-31", "2027-01-29", "2027-02-26", "2027-03-31", "2027-06-30", "2027-09-30",
    ]


def test_parse_past_fixture_below_floor_by_default():
    with pytest.raises(BhavcopyValidationError) as exc:
        parse_past_response(PAST_FIXTURE, requested=D01_DATE)
    assert exc.value.reason == "too_few_rows"
    snap = parse_past_response(past_body(D01_DATE), requested=D01_DATE)  # padded: clears 50
    assert snap.futcom_count >= MIN_FUTCOM_ROWS


@pytest.mark.parametrize(
    "body",
    [empty_envelope(), b'{"IsSuccess": true, "Message": "none", "Data": null, "Metadata": null}', b'{"Data": []}'],
)
def test_parse_past_empty_is_no_data(body):
    assert parse_past_response(body, requested=D01_DATE) is None


@pytest.mark.parametrize("body", FAILED_ENVELOPES)
def test_parse_past_failed_envelope_is_not_a_holiday(body):
    """02-REVIEW CR-01: IsSuccess present and not true is a server failure, never 'no rows'."""
    with pytest.raises(BhavcopyValidationError) as exc:
        parse_past_response(body, requested=D01_DATE)
    assert exc.value.reason == "bad_envelope"
    assert exc.value.reason not in PER_DATE_REASONS  # so the catch-up writes no ledger row


@pytest.mark.parametrize("body", CLEAN_EMPTY_FAILED)
def test_parse_past_clean_empty_failed_envelope_is_retryable_not_a_block(body):
    """02-REVIEW WR-R1: IsSuccess false with no rows and no error-like message is its own reason."""
    with pytest.raises(BhavcopyValidationError) as exc:
        parse_past_response(body, requested=D01_DATE)
    assert exc.value.reason == EMPTY_FAILED_REASON == "empty_failed_envelope"
    assert exc.value.reason not in PER_DATE_REASONS and exc.value.reason != "bad_envelope"


@pytest.mark.parametrize("body", STILL_BLOCKED_ENVELOPES)
def test_parse_past_server_looking_failed_envelopes_stay_a_block(body):
    with pytest.raises(BhavcopyValidationError) as exc:
        parse_past_response(body, requested=D01_DATE)
    assert exc.value.reason == "bad_envelope"


@pytest.mark.parametrize("message", NO_DATA_MESSAGES + [None, "", " "])
@pytest.mark.parametrize("data", [None, [], {}])
def test_parse_past_known_no_data_message_is_clean_empty(message, data):
    """02-REVIEW WR-F1: an empty/None Message or a known no-data phrase is the clean empty answer."""
    body = json.dumps({"IsSuccess": False, "Message": message, "Data": data}).encode()
    with pytest.raises(BhavcopyValidationError) as exc:
        parse_past_response(body, requested=D01_DATE)
    assert exc.value.reason == EMPTY_FAILED_REASON


@pytest.mark.parametrize("message", REFUSAL_MESSAGES)
@pytest.mark.parametrize("data", [None, [], {}])
def test_parse_past_any_other_message_stays_a_block(message, data):
    """02-REVIEW WR-F1: a refusal text (deny-list misses) is bad_envelope, never a clean empty."""
    body = json.dumps({"IsSuccess": False, "Message": message, "Data": data}).encode()
    with pytest.raises(BhavcopyValidationError) as exc:
        parse_past_response(body, requested=D01_DATE)
    assert exc.value.reason == "bad_envelope"


def test_parse_past_wrong_date_refused():
    with pytest.raises(BhavcopyValidationError) as exc:
        parse_past_response(past_body(D01_DATE), requested=date(2026, 12, 1))
    assert exc.value.reason == "date_mismatch"
    # the same refusal for a short body: the date is checked before the row floor
    with pytest.raises(BhavcopyValidationError) as exc:
        parse_past_response(PAST_FIXTURE, requested=date(2026, 12, 1))
    assert exc.value.reason == "date_mismatch"
    # one stray row of another day is refused too
    envelope = json.loads(past_body(D01_DATE))
    envelope["Data"][3]["Date"] = "12/01/2026"
    with pytest.raises(BhavcopyValidationError) as exc:
        parse_past_response(json.dumps(envelope).encode(), requested=D01_DATE)
    assert exc.value.reason == "date_mismatch"
    # an unreadable Date cannot be this day either
    envelope["Data"][3]["Date"] = "yesterday"
    with pytest.raises(BhavcopyValidationError) as exc:
        parse_past_response(json.dumps(envelope).encode(), requested=D01_DATE)
    assert exc.value.reason == "date_mismatch"


def test_parse_past_per_date_reasons_exact():
    assert PER_DATE_REASONS == {"date_mismatch", "too_few_rows", "missing_columns", "duplicate_contract"}
    assert "html_instead_of_json" not in PER_DATE_REASONS and "not_json" not in PER_DATE_REASONS
    assert EMPTY_FAILED_REASON not in PER_DATE_REASONS and "bad_envelope" not in PER_DATE_REASONS


def test_parse_past_html_and_not_json_refused():
    for body, reason in [
        (b"<!DOCTYPE html><html><body>Access denied</body></html>", "html_instead_of_json"),
        (b"  \r\n<html lang='en'></html>", "html_instead_of_json"),
        (b"plain words", "not_json"),
        (b"\xff\xfe\x00 not utf-8", "not_json"),
        (b'{"unexpected": "shape"}', "not_json"),
        (b'{"Data": [1, 2, 3]}', "not_json"),
    ]:
        with pytest.raises(BhavcopyValidationError) as exc:
            parse_past_response(body, requested=D01_DATE)
        assert exc.value.reason == reason, body


def test_parse_past_missing_columns_and_duplicates():
    envelope = json.loads(past_body(D01_DATE))
    del envelope["Data"][2]["Close"]
    with pytest.raises(BhavcopyValidationError) as exc:
        parse_past_response(json.dumps(envelope).encode(), requested=D01_DATE)
    assert exc.value.reason == "missing_columns"

    envelope = json.loads(past_body(D01_DATE))
    envelope["Data"].append(dict(envelope["Data"][0]))
    with pytest.raises(BhavcopyValidationError) as exc:
        parse_past_response(json.dumps(envelope).encode(), requested=D01_DATE)
    assert exc.value.reason == "duplicate_contract"


def test_parse_past_utf8_bom_and_other_instruments():
    envelope = json.loads(past_body(D01_DATE))
    envelope["Data"].append({**envelope["Data"][0], "InstrumentName": "OPTFUT", "Symbol": "OPT"})
    snap = parse_past_response(b"\xef\xbb\xbf" + json.dumps(envelope).encode(), requested=D01_DATE)
    assert snap.other_count == 1 and all(r["symbol"] != "OPT" for r in snap.rows)


# --------------------------------------------------------------------------- #
# Task 1: the ledger rows
# --------------------------------------------------------------------------- #


def test_record_no_data(tmp_db):
    assert record_no_data(tmp_db, "2026-11-27", raw_file="mcx_bhavcopy/2026-12/x.json.gz", raw_sha256="a" * 64)
    assert not record_no_data(tmp_db, "2026-11-27", raw_file=None, raw_sha256=None)
    row = tmp_db.execute("SELECT * FROM mcx_bhavcopy_days WHERE trade_date = '2026-11-27'").fetchone()
    assert (row["status"], row["source"], row["futcom_rows"], row["note"]) == ("no_data", "past_date", 0, "empty answer")
    assert row["raw_file"] == "mcx_bhavcopy/2026-12/x.json.gz" and row["raw_sha256"] == "a" * 64
    assert "2026-11-27" in stored_days(tmp_db, "2026-11-01")
    assert latest_trade_date(tmp_db) is None  # no_data never counts as captured


def test_record_unusable(tmp_db):
    assert record_unusable(tmp_db, "2026-11-26", reason="date_mismatch", raw_file="r.json.gz", raw_sha256="b" * 64)
    row = tmp_db.execute("SELECT * FROM mcx_bhavcopy_days WHERE trade_date = '2026-11-26'").fetchone()
    assert (row["status"], row["source"], row["note"], row["futcom_rows"]) == (
        "unusable", "past_date", "date_mismatch", 0,
    )
    assert "2026-11-26" in stored_days(tmp_db, "2026-11-01")
    assert latest_trade_date(tmp_db) is None
    # a 404 with an empty body has no raw file
    assert record_unusable(tmp_db, "2026-11-25", reason="http_404", raw_file=None, raw_sha256=None)
    row = tmp_db.execute("SELECT * FROM mcx_bhavcopy_days WHERE trade_date = '2026-11-25'").fetchone()
    assert (row["status"], row["note"], row["raw_file"], row["raw_sha256"]) == ("unusable", "http_404", None, None)
    # a second call (either kind) changes nothing
    assert not record_unusable(tmp_db, "2026-11-26", reason="other", raw_file=None, raw_sha256=None)
    assert not record_no_data(tmp_db, "2026-11-26", raw_file=None, raw_sha256=None)
    assert tmp_db.execute("SELECT note FROM mcx_bhavcopy_days WHERE trade_date = '2026-11-26'").fetchone()[0] == "date_mismatch"


def test_stored_day_is_never_downgraded_and_real_rows_upgrade(tmp_db):
    snap = parse_past_response(past_body(D01_DATE), requested=D01_DATE)
    store_snapshot(tmp_db, snap, raw_file="r1", raw_sha256="c" * 64, source="past_date")
    assert not record_unusable(tmp_db, "2026-11-30", reason="date_mismatch", raw_file=None, raw_sha256=None)
    assert not record_no_data(tmp_db, "2026-11-30", raw_file=None, raw_sha256=None)
    assert tmp_db.execute("SELECT status, source FROM mcx_bhavcopy_days").fetchone()[:] == ("stored", "past_date")

    # an unusable day is upgraded by a later real snapshot (plan 02-09 ledger rule)
    other = parse_past_response(past_body(date(2026, 11, 27)), requested=date(2026, 11, 27))
    assert record_unusable(tmp_db, "2026-11-27", reason="http_404", raw_file=None, raw_sha256=None)
    store_snapshot(tmp_db, other, raw_file="r2", raw_sha256="d" * 64, source="past_date")
    row = tmp_db.execute("SELECT status, note FROM mcx_bhavcopy_days WHERE trade_date = '2026-11-27'").fetchone()
    assert (row["status"], row["note"]) == ("stored", "was unusable: http_404")


# --------------------------------------------------------------------------- #
# Task 2: candidates and budget
# --------------------------------------------------------------------------- #


def test_candidates_newest_first():
    today = date(2026, 12, 15)
    days = catchup_candidates(today, {"2026-12-11", "2026-12-14"})
    assert [d.isoformat() for d in days[:4]] == ["2026-12-10", "2026-12-09", "2026-12-08", "2026-12-07"]
    assert days == sorted(days, reverse=True)
    assert all(d.weekday() < 5 and d < today for d in days)
    assert days[-1] == date(2026, 11, 16)  # 2026-11-15 is a Sunday: the window starts there
    assert date(2026, 12, 11) not in days and date(2026, 12, 14) not in days
    # the window's first day counts when it is a weekday
    assert date(2026, 11, 16) in catchup_candidates(date(2026, 12, 16), set())
    assert len(catchup_candidates(today, set())) == 21


@pytest.mark.parametrize(("left", "expected"), [(12, 4), (7, 4), (6, 4), (5, 3), (4, 2), (3, 1), (2, 0), (1, 0), (0, 0)])
def test_budget(env, left, expected):
    for _ in range(12 - left):
        env.guards["mcx"].acquire()
    env.now = ist(2026, 12, 15).timestamp()
    env.requests.clear()
    env.past_answers = []
    ctx = env.make_ctx()
    ctx.mcx_session()  # the session (and its already counted warm-up) exists: see the warm-up tests
    env.requests.clear()
    results = run_catchup(ctx, date(2026, 12, 15))
    assert len(env.past_params) == expected
    assert len(env.past_params) <= CATCHUP_MAX_PER_RUN
    if expected == 0:
        assert [(r.status, r.reason) for r in results] == [("skipped", "catchup_budget")]
        assert not results[0].bad
        assert env.mcx_state()["count"] == 12 - left  # nothing was sent
    else:
        assert len(results) == expected
        assert env.mcx_state()["count"] == 12 - left + expected


@pytest.mark.parametrize(
    ("left", "past_expected"), [(12, 3), (7, 3), (6, 3), (5, 2), (4, 1), (3, 0), (2, 0), (0, 0)]
)
def test_budget_includes_the_warmup_when_no_session_exists(env, left, past_expected):
    """02-REVIEW CR-R1: no session yet means the first past request builds it, which is a real
    warm-up GET. It is counted by the guard first and comes out of the run's budget, so warm-up +
    past requests <= min(CATCHUP_MAX_PER_RUN, left - CATCHUP_RESERVE) and the guard count equals
    the number of requests really sent."""
    for _ in range(12 - left):
        env.guards["mcx"].acquire()
    env.requests.clear()
    results = run_catchup(env.make_ctx(), date(2026, 12, 15))
    assert len(env.past_params) == past_expected
    budget = max(0, min(CATCHUP_MAX_PER_RUN, left - CATCHUP_RESERVE))
    if past_expected == 0:
        assert env.real_requests == 0 and env.warmups == 0  # nothing built, nothing sent
        assert [(r.status, r.reason) for r in results] == [("skipped", "catchup_budget")]
        assert env.mcx_state()["count"] == 12 - left
    else:
        assert env.warmups == 1
        assert env.real_requests == 1 + past_expected <= budget
        assert env.mcx_state()["count"] == 12 - left + env.real_requests  # guard == real requests


def test_budget_request_spacing_goes_through_guard(env):
    run_catchup(env.make_ctx(), date(2026, 12, 15))
    # the warm-up and three past requests, each counted by the shared guard (four in all)
    assert env.real_requests == env.mcx_state()["count"] == 4
    assert env.warmups == 1 and len(env.past_params) == 3


# --------------------------------------------------------------------------- #
# Task 2: when the catch-up runs at all
# --------------------------------------------------------------------------- #


def store_expected_session(env, day: date = date(2026, 12, 14)) -> None:
    """A page snapshot for the expected session is stored, so the page step skips (snapshot_stored)."""
    snap = parse_past_response(past_body(day), requested=day)
    store_snapshot(env.conn, snap, raw_file=None, raw_sha256=None)


def test_later_run_with_stored_snapshot_continues_the_catchup(env):
    """02-REVIEW WR-06 (Ankesh, 2026-12-16): replaces the old rule that a skipped page step runs
    no catch-up. The page is not asked; up to 4 missing past dates are, newest first."""
    store_expected_session(env)
    results = env.run(ist(2026, 12, 15), None)
    assert statuses(results) == [
        (None, "skipped", "snapshot_stored"),
        ("2026-12-11", "ok", None),
        ("2026-12-10", "ok", None),
        ("2026-12-09", "ok", None),
    ]
    assert env.page_gets == 0
    assert env.past_params == ["11/12/2026", "10/12/2026", "09/12/2026"]
    # 02-REVIEW CR-R1: the warm-up is a real request, so warm-up + past dates stay within the
    # per-run budget of 4, and the guard counted every request that was really sent
    assert env.warmups == 1
    assert env.real_requests == 1 + len(env.past_params) <= CATCHUP_MAX_PER_RUN
    assert env.mcx_state()["count"] == env.real_requests == 4
    assert not any(r.bad for r in results)


def test_day_total_never_exceeds_the_cap_across_runs(env):
    """The 08:00 run (page + 4 past), the 14:00 run (4 past) and the 20:30 and log-on runs share
    the one 12-request IST-day cap; the catch-up keeps CATCHUP_RESERVE back."""
    first = env.run(ist(2026, 12, 15, 8, 0), date(2026, 12, 14))
    assert first[0].reason is None and len(env.past_params) == 4
    used_after_first = env.mcx_state()["count"]
    assert used_after_first == 2 + 4  # warm-up, page, four past dates

    env.run(ist(2026, 12, 15, 14, 0), None)
    # CR-R1: left 6 - reserve 2 = 4 requests for the run, one of them the new session's warm-up
    assert env.page_gets == 0 and env.warmups == 1 and len(env.past_params) == 3
    assert env.real_requests == 4
    assert env.mcx_state()["count"] == 10

    # 2 requests left, the reserve is 2: nothing more is asked by the later runs
    for moment in (ist(2026, 12, 15, 20, 30), ist(2026, 12, 15, 23, 0)):
        results = env.run(moment, None)
        assert env.requests == []
        assert [(r.status, r.reason) for r in results[1:]] == [("skipped", "catchup_budget")]
        assert not any(r.bad for r in results)
        assert env.mcx_state()["count"] == 10
    assert env.mcx_state()["count"] <= 12
    assert env.guards["mcx"].remaining_today() == CATCHUP_RESERVE

    # seven distinct past dates over the day (4 + 3), none asked twice
    asked = [r["label"] for r in env.conn.execute(
        "SELECT label FROM fetch_log WHERE source = 'mcx_bhavcopy_catchup' AND label IS NOT NULL"
    ).fetchall()]
    assert len(asked) == 7 and len(set(asked)) == 7

    # a new IST day starts a new count
    env.run(ist(2026, 12, 16, 8, 0), None)
    assert env.mcx_state()["count"] <= 12


def test_later_run_never_exceeds_the_cap_when_the_day_is_nearly_used(env):
    store_expected_session(env)
    for _ in range(8):  # 8 requests used today: 4 left, reserve 2, one for the warm-up, so one past date
        env.guards["mcx"].acquire()
    env.run(ist(2026, 12, 15), None)
    assert env.past_params == ["11/12/2026"]
    assert env.warmups == 1 and env.real_requests == 2
    assert env.mcx_state()["count"] == 10


def test_later_run_with_three_left_asks_nothing(env):
    """3 left - reserve 2 - warm-up 1 = 0: no session is built, no request is sent (CR-R1)."""
    store_expected_session(env)
    for _ in range(9):
        env.guards["mcx"].acquire()
    results = env.run(ist(2026, 12, 15), None)
    assert env.requests == [] and env.warmups == 0
    assert [(r.status, r.reason) for r in results[1:]] == [("skipped", "catchup_budget")]
    assert env.mcx_state()["count"] == 9


def test_runs_across_a_full_ist_day_never_exceed_twelve_real_requests(env):
    """CR-R1: the old hole sent one uncounted warm-up per later run. Whatever the number of runs,
    the requests really sent in one IST day stay within the cap and equal the guard's count."""
    sent = 0
    first = env.run(ist(2026, 12, 15, 8, 0), date(2026, 12, 14))
    assert first[0].reason is None
    sent += env.real_requests
    for hour, minute in [(9, 0), (11, 0), (14, 0), (17, 0), (20, 30), (22, 0), (23, 30)]:
        env.run(ist(2026, 12, 15, hour, minute), None)
        sent += env.real_requests
        assert env.mcx_state()["count"] == sent  # the guard counted every real request
        assert sent <= 12
    assert env.guards["mcx"].remaining_today() >= CATCHUP_RESERVE


def test_later_run_session_build_failure_is_session_failed_with_a_cooldown(env):
    """CR-R1: a failing session build was catchup_crashed with no cooldown; now it is the same
    soft-cooldown session_failed as the page step, and no past date is asked."""
    store_expected_session(env)
    env.session_error = ConnectionError("network is down")
    results = env.run(ist(2026, 12, 15), None)
    assert [(r.source, r.status, r.reason) for r in results] == [
        ("mcx_bhavcopy", "skipped", "snapshot_stored"),
        ("mcx_bhavcopy_catchup", "error", "session_failed"),
    ]
    assert "ConnectionError" in results[1].message
    assert env.past_params == [] and env.warmups == 1
    assert env.mcx_state()["blocked_until"] == env.now + MCX_SOFT_COOLDOWN_S
    assert env.mcx_state()["count"] == 1  # the attempted warm-up was counted
    assert env.ctx.mcx_stopped

    # a minute later the cooldown holds: nothing is asked, no second session build
    env.session_error = None
    env.run(ist(2026, 12, 15, 8, 1), None)
    assert env.requests == []


def test_later_run_after_a_block_does_no_catchup(env):
    """A cooldown from an earlier run (the guard persists it) stops the later-run catch-up."""
    store_expected_session(env)
    env.guards["mcx"].record_block("http_403")
    results = env.run(ist(2026, 12, 15), None)
    assert [(r.source, r.status, r.reason) for r in results] == [("mcx_bhavcopy", "skipped", "snapshot_stored")]
    assert env.requests == []


def test_run_with_mcx_stopped_does_no_catchup_even_with_a_stored_snapshot(env):
    store_expected_session(env)
    ctx = env.make_ctx()
    ctx.mcx_stopped = True
    results = run_bhavcopy(ctx)
    assert [(r.status, r.reason) for r in results] == [("skipped", "snapshot_stored")]
    assert env.requests == []


def test_page_step_skipped_for_another_reason_runs_no_catchup(env):
    """Only snapshot_stored lets a skipped page step catch up: a missing watchlist item or the
    no-new-date cap does not."""
    env.conn.execute("UPDATE watchlist_items SET enabled = 0")
    env.conn.commit()
    results = env.run(ist(2026, 12, 15), None)
    assert [(r.status, r.reason) for r in results] == [("skipped", "no_enabled_mcx_item")]
    assert env.requests == []


def test_page_blocked_by_an_earlier_failure_then_a_later_run_does_no_catchup(env):
    first = env.run(ist(2026, 12, 15, 8, 0), None, page_answer=FakeResponse(403))
    assert [(r.status, r.reason) for r in first] == [("blocked", "http_403")]
    second = env.run(ist(2026, 12, 15, 8, 1), date(2026, 12, 14))
    assert [(r.source, r.status, r.reason) for r in second] == [("mcx_bhavcopy", "blocked", "guard_cooldown")]
    assert env.requests == []


def test_no_candidates_means_no_request_on_a_later_run(env):
    store_expected_session(env)
    for day in catchup_candidates(date(2026, 12, 15), set()):
        record_no_data(env.conn, day.isoformat(), raw_file=None, raw_sha256=None)
    results = env.run(ist(2026, 12, 15), None)
    assert [(r.status, r.reason) for r in results] == [("skipped", "snapshot_stored")]
    assert env.requests == []
    assert env.guards["mcx"].remaining_today() == 12  # nothing was counted


@pytest.mark.parametrize(
    ("answer", "reason"),
    [
        (FakeResponse(403), "http_403"),
        (FakeResponse(503), "http_503"),
        (FakeResponse(200, b"<html>Just a moment</html>"), "no_bhavcopy_div"),
    ],
)
def test_failed_or_blocked_page_runs_no_catchup(env, answer, reason):
    results = env.run(ist(2026, 12, 15), None, page_answer=answer)
    assert len(results) == 1 and results[0].reason == reason and results[0].bad
    assert env.past_params == [] and env.page_gets == 1


def test_no_new_date_runs_no_catchup(env):
    # first night stores 12-11; the page then keeps showing 12-11 on a later night
    results = env.run(ist(2026, 12, 15), date(2026, 12, 11))
    assert results[0].reason is None and len(results) == 1 + len(env.past_params)
    # the next day the page still shows 12-11: no new date, so no catch-up
    results = env.run(ist(2026, 12, 16), date(2026, 12, 11))
    assert [(r.source, r.reason) for r in results] == [("mcx_bhavcopy", "no_new_date")]
    assert env.past_params == []


def test_catchup_not_run_when_mcx_stopped(env):
    ctx = env.make_ctx()
    ctx.mcx_stopped = True
    assert run_catchup(ctx, date(2026, 12, 15)) == []
    assert env.requests == []


# --------------------------------------------------------------------------- #
# Task 2: what a past answer does
# --------------------------------------------------------------------------- #


def test_stores_past_day_and_no_data(env):
    results = env.run(ist(2026, 12, 15), date(2026, 12, 14), ok, empty, ok, ok)
    assert statuses(results) == [
        (None, "ok", None),
        ("2026-12-11", "ok", None),
        ("2026-12-10", "ok", "no_data"),
        ("2026-12-09", "ok", None),
        ("2026-12-08", "ok", None),
    ]
    assert env.past_params == ["11/12/2026", "10/12/2026", "09/12/2026", "08/12/2026"]  # dd/mm/yyyy
    assert all(r.source == "mcx_bhavcopy_catchup" for r in results[1:])
    stored = env.ledger("2026-12-11")
    assert (stored["status"], stored["source"], stored["futcom_rows"]) == ("stored", "past_date", 57)
    assert env.ledger("2026-12-10")["status"] == "no_data"
    assert env.ledger("2026-12-14")["source"] == "page"
    assert results[1].rows_new == 57 and results[1].min_date == results[1].max_date == "2026-12-11"
    assert count(env.conn, "mcx_futures_contracts") == 74 + 3 * 57
    assert not any(r.bad for r in results)

    # the no_data date is no candidate the next night; the stored ones neither
    known = stored_days(env.conn, "2026-11-01")
    assert {"2026-12-10", "2026-12-11", "2026-12-09", "2026-12-08"} <= known
    assert date(2026, 12, 10) not in catchup_candidates(date(2026, 12, 16), known)


def test_non_data_answers_do_not_block_older_gaps(env):
    # night 1: the newest candidate (12-11) is a holiday, the next (12-10) answers another day's rows
    night1 = env.run(ist(2026, 12, 15), date(2026, 12, 14), empty, wrong_day)
    assert statuses(night1)[1:] == [("2026-12-11", "ok", "no_data"), ("2026-12-10", "error", "date_mismatch")]
    assert len(env.past_params) == 2  # exactly two past requests: unusable stops the catch-up
    assert env.ledger("2026-12-11")["status"] == "no_data"
    unusable = env.ledger("2026-12-10")
    assert (unusable["status"], unusable["note"], unusable["futcom_rows"]) == ("unusable", "date_mismatch; attempts=1; last=2026-12-15", 0)
    assert unusable["raw_file"] and (env.raw_root / unusable["raw_file"]).is_file()
    assert night1[2].bad and not env.ctx.mcx_stopped  # a bad answer, but no MCX block
    assert env.mcx_state().get("blocked_until", 0) in (0, None)

    # night 2: neither date is asked again; the first request goes to 12-09 and is stored
    night2 = env.run(ist(2026, 12, 16), date(2026, 12, 15))
    assert night2[0].reason is None
    assert env.past_params[0] == "09/12/2026"
    assert "11/12/2026" not in env.past_params and "10/12/2026" not in env.past_params
    assert env.ledger("2026-12-09")["status"] == "stored"


def test_too_few_rows_is_unusable_too(env):
    results = env.run(ist(2026, 12, 15), date(2026, 12, 14), too_short)
    assert statuses(results)[1:] == [("2026-12-11", "error", "too_few_rows")]
    assert env.ledger("2026-12-11")["note"] == "too_few_rows; attempts=1; last=2026-12-15"
    assert len(env.past_params) == 1


def test_record_unusable_counts_attempts(tmp_db):
    """02-REVIEW WR-01: with attempted_on, a repeat failure counts one more attempt."""
    assert record_unusable(tmp_db, "2026-12-11", reason="too_few_rows", raw_file="a", raw_sha256="a" * 64,
                           attempted_on="2026-12-15")
    assert unusable_attempts(tmp_db)["2026-12-11"] == (1, "2026-12-15")
    assert record_unusable(tmp_db, "2026-12-11", reason="bad_value", raw_file="b", raw_sha256="b" * 64,
                           attempted_on="2026-12-18")
    assert unusable_attempts(tmp_db)["2026-12-11"] == (2, "2026-12-18")
    row = tmp_db.execute("SELECT note, raw_file FROM mcx_bhavcopy_days WHERE trade_date = '2026-12-11'").fetchone()
    # 02-REVIEW IN-R4: the first raw file stays; the later attempt's file is named in the note
    assert (row["note"], row["raw_file"]) == (
        "bad_value; later raw files: b; attempts=2; last=2026-12-18", "a")
    # a legacy row without a count is one attempt on its first-fetched day, and counts on from there
    assert record_unusable(tmp_db, "2026-12-10", reason="date_mismatch", raw_file=None, raw_sha256=None)
    attempts, _ = unusable_attempts(tmp_db)["2026-12-10"]
    assert attempts == 1
    assert record_unusable(tmp_db, "2026-12-10", reason="date_mismatch", raw_file=None, raw_sha256=None,
                           attempted_on="2026-12-20")
    assert unusable_attempts(tmp_db)["2026-12-10"] == (2, "2026-12-20")
    # stored and no_data days are never touched
    assert record_no_data(tmp_db, "2026-12-09", raw_file=None, raw_sha256=None)
    assert not record_unusable(tmp_db, "2026-12-09", reason="too_few_rows", raw_file=None, raw_sha256=None,
                               attempted_on="2026-12-20")
    assert "2026-12-09" not in unusable_attempts(tmp_db)


def test_retryable_unusable_waits_and_gives_up(tmp_db):
    record_unusable(tmp_db, "2026-12-11", reason="too_few_rows", raw_file=None, raw_sha256=None,
                    attempted_on="2026-12-15")
    assert retryable_unusable(tmp_db, date(2026, 12, 17)) == set()  # only 2 days later
    assert retryable_unusable(tmp_db, date(2026, 12, 18)) == {"2026-12-11"}
    for n in range(2, UNUSABLE_MAX_ATTEMPTS + 1):
        record_unusable(tmp_db, "2026-12-11", reason="too_few_rows", raw_file=None, raw_sha256=None,
                        attempted_on=f"2026-12-{15 + 3 * (n - 1)}")
    assert unusable_attempts(tmp_db)["2026-12-11"][0] == UNUSABLE_MAX_ATTEMPTS
    assert retryable_unusable(tmp_db, date(2027, 1, 10)) == set()  # given up after the last attempt


def test_unusable_date_is_asked_again_after_three_days(env):
    """02-REVIEW WR-01: one bad answer no longer loses the date for good."""
    env.run(ist(2026, 12, 15), date(2026, 12, 14), too_short)
    assert env.ledger("2026-12-11")["status"] == "unusable"
    env.run(ist(2026, 12, 16), date(2026, 12, 15))
    assert "11/12/2026" not in env.past_params  # too soon
    env.run(ist(2026, 12, 18), date(2026, 12, 17))
    assert "11/12/2026" in env.past_params
    row = env.ledger("2026-12-11")
    assert row["status"] == "stored" and row["note"].startswith("was unusable: too_few_rows")


def test_unusable_retry_failing_again_counts_an_attempt(env):
    env.run(ist(2026, 12, 15), date(2026, 12, 14), too_short)
    env.run(ist(2026, 12, 18), date(2026, 12, 17), ok, ok, too_short)  # 12-16, 12-15, then 12-11 again
    assert env.past_params == ["16/12/2026", "15/12/2026", "11/12/2026"]
    note = env.ledger("2026-12-11")["note"]
    # the second raw file is listed in the note since IN-R4; the attempt count is what this checks
    assert note.startswith("too_few_rows") and note.endswith("; attempts=2; last=2026-12-18")


@pytest.mark.parametrize(
    ("answer", "reason", "cooldown"),
    [
        (html_200, "html_instead_of_json", MCX_HARD_COOLDOWN_S),
        (not_json_200, "not_json", MCX_HARD_COOLDOWN_S),
        (code(429), "http_429", MCX_SOFT_COOLDOWN_S),
        (code(503), "http_503", MCX_SOFT_COOLDOWN_S),
        (code(403), "http_403", MCX_HARD_COOLDOWN_S),
        (code(404, b"<html>Not Found</html>"), "http_404", MCX_HARD_COOLDOWN_S),
        (code(404), "http_404", MCX_HARD_COOLDOWN_S),
        (failed_envelope, "bad_envelope", MCX_HARD_COOLDOWN_S),
        (TimeoutError("read timed out"), "timeout", MCX_SOFT_COOLDOWN_S),
        (ConnectionError("connection reset"), "connection_error", MCX_SOFT_COOLDOWN_S),
    ],
)
def test_server_state_answers_write_no_ledger_row(env, answer, reason, cooldown):
    results = env.run(ist(2026, 12, 15), date(2026, 12, 14), answer)
    past = results[1:]
    assert len(past) == 1 and past[0].reason == reason and past[0].bad
    assert env.past_params == ["11/12/2026"]  # one request, no retry, no second date
    assert env.ledger("2026-12-11") is None  # nothing written for the date
    assert env.mcx_state()["blocked_until"] == env.now + cooldown
    assert env.ctx.mcx_stopped

    # a minute later (cooldown running) nothing is asked, not even by the later-run catch-up
    # (WR-06); next night the same date is first again
    again = env.run(ist(2026, 12, 15, 8, 1), date(2026, 12, 14))
    assert env.past_params == []
    assert [(r.source, r.status) for r in again] == [("mcx_bhavcopy", "skipped")]
    env.run(ist(2026, 12, 16), date(2026, 12, 15))
    assert env.past_params[0] == "11/12/2026"


def test_block_stops_catchup(env):
    # the second past request answers 404
    results = env.run(ist(2026, 12, 15), date(2026, 12, 14), ok, code(404, b"<html>Not Found</html>"))
    assert statuses(results)[1:] == [("2026-12-11", "ok", None), ("2026-12-10", "blocked", "http_404")]
    assert env.past_params == ["11/12/2026", "10/12/2026"]  # no third request
    assert env.mcx_state()["blocked_until"] == env.now + MCX_HARD_COOLDOWN_S
    row = env.ledger("2026-12-10")
    assert row is None  # 02-REVIEW CR-02: a 404 is a block, the date stays askable
    assert results[2].raw_file and (env.raw_root / results[2].raw_file).is_file()  # body kept
    assert env.ctx.mcx_stopped


def test_404_with_empty_body_has_no_raw_file(env):
    results = env.run(ist(2026, 12, 15), date(2026, 12, 14), code(404))
    assert results[1].raw_file is None
    assert env.ledger("2026-12-11") is None


def test_404_date_is_asked_again_next_night(env):
    """02-REVIEW CR-02: a 404 night must not burn the date; the next night asks it first again."""
    night1 = env.run(ist(2026, 12, 15), date(2026, 12, 14), code(404, b"<html>nf</html>"))
    assert statuses(night1)[1:] == [("2026-12-11", "blocked", "http_404")]
    assert env.past_params == ["11/12/2026"]
    assert env.mcx_state()["blocked_until"] == env.now + MCX_HARD_COOLDOWN_S
    assert env.ledger("2026-12-11") is None

    night2 = env.run(ist(2026, 12, 16), date(2026, 12, 15))
    assert night2[0].reason is None
    assert env.past_params[0] == "11/12/2026"
    assert env.ledger("2026-12-11")["status"] == "stored"


def test_failed_envelope_date_is_asked_again_next_night(env):
    """02-REVIEW CR-01: a failed answer is not recorded as a holiday."""
    night1 = env.run(ist(2026, 12, 15), date(2026, 12, 14), failed_envelope)
    assert statuses(night1)[1:] == [("2026-12-11", "blocked", "bad_envelope")]
    assert env.ledger("2026-12-11") is None
    env.run(ist(2026, 12, 16), date(2026, 12, 15))
    assert env.past_params[0] == "11/12/2026"
    assert env.ledger("2026-12-11")["status"] == "stored"


def test_403_blocks_without_marking_the_date(env):
    results = env.run(ist(2026, 12, 15), date(2026, 12, 14), code(403))
    assert statuses(results)[1:] == [("2026-12-11", "blocked", "http_403")]
    assert env.mcx_state()["blocked_until"] == env.now + MCX_HARD_COOLDOWN_S
    assert env.ledger("2026-12-11") is None


def test_raw_saved_first(env, monkeypatch):
    def boom(*args, **kwargs):
        raise RuntimeError("parser exploded")

    monkeypatch.setattr(step, "parse_past_response", boom)
    results = env.run(ist(2026, 12, 15), date(2026, 12, 14))
    past = results[1]
    assert (past.status, past.reason) == ("error", "parse_error")
    assert past.raw_file.startswith("mcx_bhavcopy/2026-12/bhavcopy_past_2026-12-11_")
    assert past.raw_file.endswith(".json.gz")
    assert (env.raw_root / past.raw_file).is_file()  # saved even though parsing never succeeded
    assert len(env.past_params) == 1 and env.ctx.mcx_stopped
    assert env.ledger("2026-12-11") is None
    log = env.conn.execute(
        "SELECT raw_file FROM fetch_log WHERE source = 'mcx_bhavcopy_catchup'"
    ).fetchone()
    assert log["raw_file"] == past.raw_file


def test_raw_save_failure_stops_before_parsing(env, monkeypatch):
    real = step.save_gz

    def flaky(data, **kwargs):
        if str(kwargs.get("stem", "")).startswith("bhavcopy_past"):
            raise OSError("disk full")
        return real(data, **kwargs)

    def never(*args, **kwargs):
        raise AssertionError("parsed an answer that was not archived")

    monkeypatch.setattr(step, "save_gz", flaky)
    monkeypatch.setattr(step, "parse_past_response", never)
    results = env.run(ist(2026, 12, 15), date(2026, 12, 14))
    assert (results[1].status, results[1].reason) == ("error", "raw_save_failed")
    assert len(results) == 2 and len(env.past_params) == 1
    assert env.ledger("2026-12-11") is None


def test_old_gaps_logged_not_fetched(env):
    # the previous stored date is 45 days back; the window is only the last 30 days
    old = date(2026, 10, 30)  # a Friday, 46 days before 2026-12-15
    snap = parse_past_response(past_body(old), requested=old)
    store_snapshot(env.conn, snap, raw_file=None, raw_sha256=None)
    results = env.run(ist(2026, 12, 15), date(2026, 12, 14), empty, empty, empty, empty)
    assert len(results) == 5 and results[0].reason is None
    first = results[1]
    assert "gaps older than 30 days are left (D-03)" in first.message
    assert "2026-11-02" in first.message and "2026-11-13" in first.message  # the oldest gap days
    assert all("gaps older" not in (r.message or "") for r in results[2:])  # said once
    window_start = date(2026, 12, 15) - timedelta(days=CATCHUP_WINDOW_DAYS)
    asked = {datetime.strptime(p, "%d/%m/%Y").date() for p in env.past_params}
    assert asked and all(d >= window_start for d in asked)  # nothing older was requested
    assert env.ledger("2026-11-02") is None


def test_old_gaps_message_without_candidates(env):
    # every weekday of the window is already in the ledger; an old gap remains
    old = date(2026, 10, 26)
    snap = parse_past_response(past_body(old), requested=old)
    store_snapshot(env.conn, snap, raw_file=None, raw_sha256=None)
    for d in catchup_candidates(date(2026, 12, 15), set()):
        record_no_data(env.conn, d.isoformat(), raw_file=None, raw_sha256=None)
    results = run_catchup(env.make_ctx(), date(2026, 12, 15))
    assert [(r.status, r.reason) for r in results] == [("skipped", "no_candidates")]
    assert "gaps older than 30 days are left (D-03)" in results[0].message
    assert env.requests == []


def test_nothing_to_say_when_no_gaps_and_no_candidates(env):
    for d in catchup_candidates(date(2026, 12, 15), set()):
        record_no_data(env.conn, d.isoformat(), raw_file=None, raw_sha256=None)
    assert run_catchup(env.make_ctx(), date(2026, 12, 15)) == []
    assert env.requests == []


def test_fetch_log_rows(env):
    env.run(ist(2026, 12, 15), date(2026, 12, 14), ok, empty, ok, ok)
    rows = env.conn.execute(
        "SELECT label, status, reason, rows_new FROM fetch_log WHERE source = 'mcx_bhavcopy_catchup' ORDER BY log_id"
    ).fetchall()
    assert [(r["label"], r["status"], r["reason"]) for r in rows] == [
        ("2026-12-11", "ok", None),
        ("2026-12-10", "ok", "no_data"),
        ("2026-12-09", "ok", None),
        ("2026-12-08", "ok", None),
    ]
    assert rows[0]["rows_new"] == 57
    page = env.conn.execute("SELECT status FROM fetch_log WHERE source = 'mcx_bhavcopy'").fetchall()
    assert [r["status"] for r in page] == ["ok"]


def test_request_shape_matches_the_recorded_retry(env):
    env.run(ist(2026, 12, 15), date(2026, 12, 14), ok)
    assert PAST_URL == "https://www.mcxindia.com/market-data/bhavcopy/GetDateWiseBhavCopy"
    url, params = next(r for r in env.requests if r[0] == PAST_URL)
    assert params == {"InstrumentName": "FUTCOM", "fromDate": "11/12/2026"}


def test_catchup_crash_keeps_page_result(env, monkeypatch):
    def boom(ctx, today):
        raise RuntimeError("catch-up exploded")

    monkeypatch.setattr(step, "run_catchup", boom)
    results = env.run(ist(2026, 12, 15), date(2026, 12, 14))
    assert [(r.source, r.status, r.reason) for r in results] == [
        ("mcx_bhavcopy", "ok", None),
        ("mcx_bhavcopy_catchup", "error", "catchup_crashed"),
    ]
    assert latest_trade_date(env.conn) == "2026-12-14"


def test_a_stored_day_is_never_asked_again(env):
    """A date that already has real rows is no candidate, so a past answer can never replace it."""
    env.run(ist(2026, 12, 15), date(2026, 12, 14))
    assert "14/12/2026" not in env.past_params


@pytest.mark.parametrize("body", STILL_BLOCKED_ENVELOPES[:3])
def test_server_looking_failed_envelope_still_blocks_and_writes_no_row(env, body):
    """02-REVIEW WR-R1 keeps CR-01: an error-like failed envelope is a hard block, no ledger row."""
    results = env.run(
        ist(2026, 12, 15), date(2026, 12, 14), lambda day: FakeResponse(200, body, JSON_TYPE)
    )
    assert statuses(results)[1:] == [("2026-12-11", "blocked", "bad_envelope")]
    assert env.ledger("2026-12-11") is None
    assert env.mcx_state()["blocked_until"] == env.now + MCX_HARD_COOLDOWN_S
    assert env.ctx.mcx_stopped


def test_clean_empty_failed_envelope_is_unusable_with_an_attempt_and_no_cooldown(env):
    """02-REVIEW WR-R1: the first sighting records one bounded attempt, ends tonight's catch-up,
    and starts no cooldown."""
    results = env.run(ist(2026, 12, 15), date(2026, 12, 14), clean_empty_failed)
    assert statuses(results)[1:] == [("2026-12-11", "error", "empty_failed_envelope")]
    assert env.past_params == ["11/12/2026"]  # stopped after the first sighting
    row = env.ledger("2026-12-11")
    assert row["status"] == "unusable"
    assert row["note"] == "empty_failed_envelope; attempts=1; last=2026-12-15"
    assert row["raw_file"] and (env.raw_root / row["raw_file"]).is_file()  # the answer is archived
    assert env.mcx_state().get("blocked_until", 0) in (0, None)  # no cooldown
    assert not env.ctx.mcx_stopped


def test_repeated_clean_empty_failed_date_does_not_stall_older_gaps(env):
    """02-REVIEW WR-R1: a weekday holiday that MCX answers {"IsSuccess": false, "Data": null} is
    retried after 3 days, at most 3 attempts, and the older gaps behind it are still reached."""
    # night 1: 12-11 answers the clean empty failure; this run stops after it
    env.run(ist(2026, 12, 15, 8, 0), date(2026, 12, 14), clean_empty_failed)
    assert env.ledger("2026-12-11")["note"].endswith("attempts=1; last=2026-12-15")

    # the 14:00 run the same day does not ask 12-11 (not due) and reaches the dates behind it
    env.run(ist(2026, 12, 15, 14, 0), None)
    assert "11/12/2026" not in env.past_params
    assert env.past_params == ["10/12/2026", "09/12/2026", "08/12/2026"][: len(env.past_params)]
    assert env.past_params and env.ledger("2026-12-10")["status"] == "stored"
    assert env.mcx_state().get("blocked_until", 0) in (0, None)

    # three days later it is due again (attempt 2): the run goes on to the older dates
    env.run(ist(2026, 12, 18, 8, 0), date(2026, 12, 17), ok, ok, clean_empty_failed)
    assert env.past_params[:3] == ["16/12/2026", "15/12/2026", "11/12/2026"]
    assert len(env.past_params) > 3  # not stalled: the dates behind the holiday were asked too
    assert env.ledger("2026-12-11")["note"].endswith("attempts=2; last=2026-12-18")
    assert env.mcx_state().get("blocked_until", 0) in (0, None)

    # attempt 3
    env.run(ist(2026, 12, 21, 8, 0), date(2026, 12, 18), clean_empty_failed)
    assert env.past_params[0] == "11/12/2026"
    assert env.ledger("2026-12-11")["note"].endswith("attempts=3; last=2026-12-21")

    # given up: never asked again, later runs go straight to other dates
    for moment, page_day in ((ist(2026, 12, 24, 8, 0), date(2026, 12, 23)), (ist(2027, 1, 5, 8, 0), date(2027, 1, 4))):
        env.run(moment, page_day)
        assert "11/12/2026" not in env.past_params
    assert env.ledger("2026-12-11")["status"] == "unusable"
    assert env.mcx_state().get("blocked_until", 0) in (0, None)

