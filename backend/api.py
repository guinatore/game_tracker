from typing import Literal
import bisect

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


def parse_range(from_: str, to: str) -> tuple[dt.datetime, dt.datetime]:
    """Parse and check the `from`/`to` pair shared by the range endpoints."""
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
    return start, end


def get_started_in_range_clause(start: dt.datetime, end: dt.datetime):
    """
    Which sessions count in [start, end): those whose started_at falls in it.

    Shared by /summary and /timeseries, so a timeseries always sums to the
    summary of the same range.
    """
    # Ends on a newline so the SQL comment cannot swallow what follows.
    return """started_at >= ? AND started_at < ?
                AND activity_duration_seconds > 0 -- 2nd part to remove
    """, (
        datetime_to_naive_sqlite(start),
        datetime_to_naive_sqlite(end),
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
        range_clause, range_params = get_started_in_range_clause(start, end)
        rows = cur.execute(
            f"""
            select
                name,
                sum(activity_duration_seconds) AS duration,
                sum(is_active_window AND {active_clause}) != 0 AS is_active_window
            from game_session
            where {range_clause}
            group by name
            ;
        """,
            (*active_params, *range_params),
        ).fetchall()

    return dictify_rows(rows)


@api_router.get("/summary")
def get_summary(from_: str = Query(alias="from"), to: str = Query()):
    """
    Foreground seconds per app over [from, to), naive local timestamps.

    `from` is inclusive and `to` exclusive, so adjacent ranges sharing a bound
    (yesterday's `to` is today's `from`) never count a session twice.
    """
    start, end = parse_range(from_, to)
    return get_app_totals(start, end)


Bucket = Literal["day", "week", "month"]

# 12 months by day is 365 buckets. The cap only stops a typo'd range from
# building millions of buckets in memory.
MAX_BUCKETS = 1000


def bucket_floor(moment: dt.datetime, bucket: Bucket) -> dt.datetime:
    """Start of the bucket containing `moment`. Weeks start on Monday."""
    day = dt.datetime.combine(moment.date(), dt.time.min)
    if bucket == "day":
        return day
    if bucket == "week":
        return day - dt.timedelta(days=day.weekday())
    return day.replace(day=1)


def bucket_after(start: dt.datetime, bucket: Bucket) -> dt.datetime:
    """Start of the bucket following the one starting at `start`."""
    if bucket == "day":
        return start + dt.timedelta(days=1)
    if bucket == "week":
        return start + dt.timedelta(days=7)
    return dt.datetime(start.year + start.month // 12, start.month % 12 + 1, 1)


def get_bucket_bounds(
    start: dt.datetime, end: dt.datetime, bucket: Bucket
) -> list[tuple[dt.datetime, dt.datetime]]:
    """
    The consecutive buckets covering [start, end), each as its own [lower, upper).

    The only place bucket boundaries are computed: the response carries them,
    so the frontend never recomputes them. The first and last buckets are
    clipped to the range, so their bounds are what was actually counted
    (a "7 days" range starting on a Wednesday has a first week starting on
    that Wednesday, not on the Monday before).
    """
    bounds = []
    lower = bucket_floor(start, bucket)
    while lower < end:
        try:
            upper = bucket_after(lower, bucket)
        except (OverflowError, ValueError):
            # The next boundary is past year 9999, so this bucket ends with the range.
            upper = end
        bounds.append((max(lower, start), min(upper, end)))
        if len(bounds) > MAX_BUCKETS:
            raise RequestValidationError(
                [
                    {
                        "type": "value_error",
                        "loc": ("query", "bucket"),
                        "msg": f"More than {MAX_BUCKETS} buckets in range, use a larger bucket",
                        "input": bucket,
                    }
                ]
            )
        lower = upper
    return bounds


def get_app_timeseries(start: dt.datetime, end: dt.datetime, bucket: Bucket):
    """
    Foreground seconds per app and per bucket, over the sessions started in
    [start, end).

    Same attribution as get_app_totals: a session counts entirely in the
    bucket containing its started_at.
    """
    bounds = get_bucket_bounds(start, end, bucket)
    lowers = [datetime_to_naive_sqlite(lower) for lower, _ in bounds]

    with get_database_connection() as connection:
        cur = connection.cursor()
        range_clause, range_params = get_started_in_range_clause(start, end)
        rows = cur.execute(
            f"""
            select name, started_at, activity_duration_seconds
            from game_session
            where {range_clause}
            ;
        """,
            range_params,
        ).fetchall()

    # Bucketed in Python rather than with SQL date functions, so the
    # boundaries come from get_bucket_bounds alone. started_at is compared as
    # text, like the SQL range clause does: the format sorts chronologically.
    durations: dict[str, list[float]] = {}
    for row in rows:
        index = bisect.bisect_right(lowers, row["started_at"]) - 1
        series = durations.setdefault(row["name"], [0.0] * len(bounds))
        series[index] += row["activity_duration_seconds"]

    return {
        "bucket": bucket,
        "buckets": [
            {
                "start": datetime_to_naive_sqlite(lower),
                "end": datetime_to_naive_sqlite(upper),
            }
            for lower, upper in bounds
        ],
        "series": [
            {"name": name, "durations": durations[name]} for name in sorted(durations)
        ],
    }


@api_router.get("/timeseries")
def get_timeseries(
    from_: str = Query(alias="from"), to: str = Query(), bucket: Bucket = Query()
):
    """
    Foreground seconds per app, split into day, week or month buckets over
    [from, to), same timestamps and validation as /summary.

    Every bucket of the range is listed, empty ones included, and each
    series has one value per bucket in the same order: the response is the
    chart's x-axis as is.
    """
    start, end = parse_range(from_, to)
    return get_app_timeseries(start, end, bucket)
