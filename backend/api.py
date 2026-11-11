from typing import Annotated, Literal

from fastapi import APIRouter, Query
from fastapi.exceptions import RequestValidationError
from backend.db_helper import dictify_rows, get_database_connection
import datetime as dt
from poller.session_handler import datetime_to_naive_sqlite
from poller.config import POLLING_INTERVAL_SECONDS

api_router = APIRouter(prefix="/api")


def get_open_session_clause():
    """
    Sessions the poller updated in the last two polls. Revisit when the poller changes:
    - /ongoing: the only definition of an open session: the table has no ended_at or is_open.
    - Compares the OS clock (now) with last_updated_at, derived from time.monotonic()
      (GameSession.get_unix): an OS clock adjustment during a session shifts one against the other.
    - About one polling interval of headroom: a few seconds forward drops an open session
      from /ongoing until it ends; backward keeps a closed one live for that long.
    - Forward steps over 2 polling intervals already end sessions (poll gap check).
    - Possible fix: in poll(), interrupt when time.time() - get_unix(time.monotonic())
      exceeds a couple of seconds for any open session.
    """
    cutoff = dt.datetime.now() - dt.timedelta(seconds=2 * POLLING_INTERVAL_SECONDS)

    return "last_updated_at > :open_cutoff", {
        "open_cutoff": datetime_to_naive_sqlite(cutoff)
    }


@api_router.get("/ongoing")
def get_active_sessions():
    with get_database_connection() as connection:
        cur = connection.cursor()
        clause, params = get_open_session_clause()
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


def to_local_naive(moment: dt.datetime) -> dt.datetime:
    """
    The DB stores naive local time, to the second. A timezone-aware value
    (e.g. JavaScript's toISOString(), in UTC) is converted to local time first:
    dropping its offset would shift the range by hours.
    """
    if moment.tzinfo is not None:
        moment = moment.astimezone().replace(tzinfo=None)
    return moment.replace(microsecond=0)


def normalize_range(
    from_: dt.datetime, to: dt.datetime
) -> tuple[dt.datetime, dt.datetime]:
    """Convert and check the `from`/`to` pair shared by the range endpoints."""
    start, end = to_local_naive(from_), to_local_naive(to)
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
    return "started_at >= :range_start AND started_at < :range_end", {
        "range_start": datetime_to_naive_sqlite(start),
        "range_end": datetime_to_naive_sqlite(end),
    }


def get_app_totals(start: dt.datetime, end: dt.datetime):
    """
    Foreground seconds per app, over the sessions started in [start, end).

    A session counts entirely in the range containing its started_at, even
    when it runs past `end`: a session only stores one total of active
    seconds, so it cannot be split across days.

    is_active_window is the stored flag: the poller clears it when a session
    ends. A crashed poller leaves it set on its last foreground app until it restarts.
    """
    with get_database_connection() as connection:
        cur = connection.cursor()
        range_clause, range_params = get_started_in_range_clause(start, end)
        rows = cur.execute(
            f"""
            select
                name,
                sum(activity_duration_seconds) AS duration,
                max(is_active_window) AS is_active_window
            from game_session
            where {range_clause}
            group by name
            ;
        """,
            range_params,
        ).fetchall()

    return dictify_rows(rows)


@api_router.get("/summary")
def get_summary(from_: Annotated[dt.datetime, Query(alias="from")], to: dt.datetime):
    """
    Foreground seconds per app over [from, to). Timestamps are ISO 8601: naive
    ones are local time, timezone-aware ones are converted to it.

    `from` is inclusive and `to` exclusive, so adjacent ranges sharing a bound
    (yesterday's `to` is today's `from`) never count a session twice.
    """
    start, end = normalize_range(from_, to)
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
                    lead(lower, 1, :range_end) over (order by lower) as bucket_end
                from bucket
            )
            select bucket_start, bucket_end, name, sum(activity_duration_seconds) as duration
            from bounds
            left join game_session
                on started_at >= bucket_start and started_at < bucket_end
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
    from_: Annotated[dt.datetime, Query(alias="from")], to: dt.datetime, bucket: Bucket
):
    """
    Foreground seconds per app, split into day, week or month buckets over
    [from, to), same timestamps and validation as /summary.

    Every bucket of the range is listed, empty ones included, and each
    series has one value per bucket in the same order: the response is the
    chart's x-axis as is.
    """
    start, end = normalize_range(from_, to)
    return get_app_timeseries(start, end, bucket)
