from fastapi import APIRouter, Query
from fastapi.exceptions import RequestValidationError
from backend.db_helper import dictify_rows, get_database_connection
import datetime as dt
from poller.session_handler import datetime_to_naive_sqlite
from poller.config import POLLING_INTERVAL_SECONDS
import datetime as dt
import time

api_router = APIRouter(prefix="/api")


def get_active_window_clause():
    cutoff = dt.datetime.fromtimestamp(time.time()) - dt.timedelta(
        seconds=2 * POLLING_INTERVAL_SECONDS
    )

    return f"""last_updated_at > ?""", (datetime_to_naive_sqlite(cutoff),)


@api_router.get("/ongoing")
def get_active_sessions():
    with get_database_connection() as connection:
        cur = connection.cursor()
        clause, params = get_active_window_clause()
        rows = cur.execute(
            f"""
            select *,
            ROUND((julianday('now', 'localtime') - julianday(started_at)) * 86400) AS open_since_seconds
            from game_session
            where {clause}
            ;
        """,
            params,
        ).fetchall()

    return dictify_rows(rows)


NAIVE_TIMESTAMP_FORMAT = "%Y-%m-%d %H:%M:%S"


def parse_naive_timestamp(value: str, param: str) -> dt.datetime:
    """
    Parse a query parameter in the format the poller writes (naive local time).

    Errors are raised as RequestValidationError so they get the same 422 body
    as FastAPI's own checks (e.g. a missing parameter).
    """
    try:
        return dt.datetime.strptime(value, NAIVE_TIMESTAMP_FORMAT)
    except ValueError:
        raise RequestValidationError(
            [
                {
                    "type": "value_error",
                    "loc": ("query", param),
                    "msg": "Expected a naive local timestamp 'YYYY-MM-DD HH:MM:SS'",
                    "input": value,
                }
            ]
        )


def get_app_totals(start: dt.datetime, end: dt.datetime):
    """
    Foreground seconds per app, over the sessions started in [start, end).

    A session counts entirely in the range containing its started_at, even
    when it runs past `end`: a session only stores one total of active
    seconds, so it cannot be split across days.

    is_active_window only counts sessions the poller still updates: a session
    keeps the flag it had at its last poll, so an app closed while in the
    foreground would otherwise show as live forever.
    """
    with get_database_connection() as connection:
        cur = connection.cursor()
        active_clause, active_params = get_active_window_clause()
        rows = cur.execute(
            f"""
            select
                name,
                sum(activity_duration_seconds) AS duration,
                sum(is_active_window AND {active_clause}) != 0 AS is_active_window
            from game_session
            where started_at >= ? AND started_at < ?
                AND activity_duration_seconds > 0 -- 2nd part to remove
            group by name
            ;
        """,
            (
                *active_params,
                datetime_to_naive_sqlite(start),
                datetime_to_naive_sqlite(end),
            ),
        ).fetchall()

    return dictify_rows(rows)


@api_router.get("/today")
def get_today_activity():
    """Kept for the legacy frontend: /summary over today's local day."""
    today = dt.datetime.combine(dt.date.today(), dt.time.min)
    return get_app_totals(today, today + dt.timedelta(days=1))


@api_router.get("/summary")
def get_summary(from_: str = Query(alias="from"), to: str = Query()):
    """
    Foreground seconds per app over [from, to), naive local timestamps.

    `from` is inclusive and `to` exclusive, so adjacent ranges sharing a bound
    (yesterday's `to` is today's `from`) never count a session twice.
    """
    start = parse_naive_timestamp(from_, "from")
    end = parse_naive_timestamp(to, "to")
    if start >= end:
        raise RequestValidationError(
            [
                {
                    "type": "value_error",
                    "loc": ("query", "to"),
                    "msg": "'to' must be after 'from'",
                    "input": to,
                }
            ]
        )
    return get_app_totals(start, end)
