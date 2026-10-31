from typing import Literal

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

# 12 months by day is 365 buckets. The cap stops the SQL that generates the
# buckets, so a typo'd range (e.g. year 0001 by day) cannot build hundreds of
# thousands of them, nor send them to the chart.
MAX_BUCKETS = 1000

# Start of the bucket containing a moment, and start of the next bucket, as
# SQLite date modifiers. Weeks start on Monday: from 6 days earlier, 'weekday 1'
# moves forward to the next Monday, or stays on it.
BUCKET_FLOOR = {
    "day": "'start of day'",
    "week": "'start of day', '-6 days', 'weekday 1'",
    "month": "'start of month'",
}
BUCKET_STEP = {"day": "'+1 day'", "week": "'+7 days'", "month": "'+1 month'"}


def get_app_timeseries(start: dt.datetime, end: dt.datetime, bucket: Bucket):
    """
    Foreground seconds per app and per bucket, over the sessions started in
    [start, end).

    Same attribution as get_app_totals: a session counts entirely in the
    bucket containing its started_at.

    The buckets come from a recursive CTE, so empty ones are listed too. The
    first and last are clipped to the range, so their bounds are what was
    actually counted (a "7 days" range starting on a Wednesday has a first
    week starting on that Wednesday, not on the Monday before).
    """
    floor, step = BUCKET_FLOOR[bucket], BUCKET_STEP[bucket]
    with get_database_connection() as connection:
        rows = connection.execute(
            f"""
            with recursive bucket(lower) as (
                select datetime(:range_start, {floor})
                union all
                select datetime(lower, {step}) from bucket
                where datetime(lower, {step}) < :range_end
                limit :bucket_limit
            ),
            bounds as (
                select
                    max(lower, :range_start) as bucket_start,
                    -- A step past year 9999 gives NULL: that bucket ends with the range.
                    coalesce(min(lead(lower) over (order by lower), :range_end), :range_end)
                        as bucket_end
                from bucket
            )
            select bucket_start, bucket_end, name, sum(activity_duration_seconds) as duration
            from bounds
            left join game_session
                on started_at >= bucket_start and started_at < bucket_end
                and activity_duration_seconds > 0 -- 2nd part to remove
            group by bucket_start, name
            order by bucket_start, name
            ;
        """,
            {
                "range_start": datetime_to_naive_sqlite(start),
                "range_end": datetime_to_naive_sqlite(end),
                "bucket_limit": MAX_BUCKETS + 1,
            },
        ).fetchall()

    # One row per bucket and app, plus a row with no app for an empty bucket.
    buckets: list[dict[str, str]] = []
    durations: dict[str, dict[int, float]] = {}
    for row in rows:
        if not buckets or buckets[-1]["start"] != row["bucket_start"]:
            buckets.append({"start": row["bucket_start"], "end": row["bucket_end"]})
        if row["name"] is not None:
            durations.setdefault(row["name"], {})[len(buckets) - 1] = row["duration"]

    if len(buckets) > MAX_BUCKETS:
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

    return {
        "bucket": bucket,
        "buckets": buckets,
        "series": [
            {
                "name": name,
                "durations": [durations[name].get(i, 0.0) for i in range(len(buckets))],
            }
            for name in sorted(durations)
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
