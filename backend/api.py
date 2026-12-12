from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query, Response
from fastapi.exceptions import RequestValidationError
from backend.db_helper import dictify_rows, get_database_connection
import datetime as dt
from poller.session_handler import datetime_to_naive_sqlite, datetime_to_naive_sqlite_ms
from poller.config import POLLING_INTERVAL_SECONDS

api_router = APIRouter(prefix="/api")

# How long a browser reuses an app icon before asking for it again.
ICON_CACHE_SECONDS = 24 * 60 * 60

# A session's flags, stored as 0 and 1, and sent as booleans.
SESSION_FLAGS = ("is_foreground_window", "is_idle")


def get_open_session_clause():
    """
    Sessions the poller updated in the last two polls. Revisit when the poller changes.
    Compares now() with last_updated_at: both must stay on the OS clock (see GameSession).
    """
    cutoff = dt.datetime.now() - dt.timedelta(seconds=2 * POLLING_INTERVAL_SECONDS)

    return "game_session.last_updated_at > :open_cutoff", {
        "open_cutoff": datetime_to_naive_sqlite_ms(cutoff)
    }


def get_app_name_column(session_name: str):
    """
    `name` column every endpoint adds to its rows, for a query joining `app`.
    The name is read from the exe, else from the session name.

    It should never be NULL because the front shows it as is.
    """
    return f"COALESCE(app.name, {session_name}) AS name"


def get_session_name_join(app_id: str) -> str:
    """
    SQL joining `session_name_per_app`, whose session_name is the name of the
    sessions of the app `app_id`: the fallback of get_app_name_column, for the
    queries that read no session. An app's sessions all have the same name: max()
    picks it.

    Temporary: the resolver doesn't always find a name in the exe, and then
    app.name stays NULL. To remove once app.name is always set (todo.md, "app.name
    as the only source of names").
    """
    return f"""
        left join (
            select app_id, max(name) as session_name from game_session group by app_id
        ) as session_name_per_app on session_name_per_app.app_id = {app_id}
    """


@api_router.get("/ongoing")
def get_active_sessions():
    with get_database_connection() as connection:
        cur = connection.cursor()
        clause, params = get_open_session_clause()
        rows = cur.execute(
            f"""
            select
                game_session.app_id,
                {get_app_name_column("game_session.name")},
                game_session.started_at,
                game_session.last_updated_at,
                game_session.activity_duration_seconds,
                game_session.is_foreground_window,
                game_session.idle_duration_seconds,
                game_session.is_idle,
                ROUND((julianday('now', 'localtime') - julianday(game_session.started_at)) * 86400) AS open_since_seconds
            from game_session
            left join app on app.id = game_session.app_id
            where {clause}
            ;
        """,
            params,
        ).fetchall()

    return dictify_rows(rows, bool_columns=SESSION_FLAGS)


@api_router.get("/apps/{app_id}/icon")
def get_app_icon(app_id: int):
    """
    The app's icon as a PNG, up to 256 px. The browser shrinks it. 404 when the
    app doesn't exist or has no icon yet.

    Cached, so dashboard refreshes don't fetch it again: a stored icon almost
    never changes.
    """
    with get_database_connection() as connection:
        row = connection.execute(
            "select icon_png from app where id = ?", (app_id,)
        ).fetchone()
    if row is None or row["icon_png"] is None:
        raise HTTPException(status_code=404, detail="No icon for this app")
    return Response(
        content=row["icon_png"],
        media_type="image/png",
        headers={"Cache-Control": f"max-age={ICON_CACHE_SECONDS}"},
    )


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

    is_foreground_window and is_idle are the stored flags: the poller clears both when a
    session ends, so only the app's open session can set them. A crashed poller leaves
    them set on its last foreground app until it restarts.
    """
    with get_database_connection() as connection:
        cur = connection.cursor()
        range_clause, range_params = get_started_in_range_clause(start, end)
        rows = cur.execute(
            f"""
            with totals as (
                select
                    app_id,
                    -- An app's sessions all have the same name: max() picks it.
                    max(name) AS session_name,
                    sum(activity_duration_seconds) AS duration,
                    max(is_foreground_window) AS is_foreground_window,
                    max(is_idle) AS is_idle
                from game_session
                where {range_clause}
                group by app_id
            )
            select
                totals.app_id,
                {get_app_name_column("totals.session_name")},
                totals.duration,
                totals.is_foreground_window,
                totals.is_idle
            from totals
            left join app on app.id = totals.app_id
            ;
        """,
            range_params,
        ).fetchall()

    return dictify_rows(rows, bool_columns=SESSION_FLAGS)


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


Bucket = Literal["hour", "day", "week", "month"]

# 12 months by day is 365 buckets. The cap stops the SQL that generates the
# buckets, so a typo'd range (e.g. year 0001 by day) cannot build hundreds of
# thousands of them, nor send them to the chart.
MAX_BUCKETS = 1000

# Start of the bucket containing a moment, and start of the next bucket, as
# SQLite date modifiers. Weeks start on Monday: from 6 days earlier, 'weekday 1'
# moves forward to the next Monday, or stays on it.
BUCKET_FLOOR = {
    "hour": "'start of day', strftime('+%H hours', :range_start)",
    "day": "'start of day'",
    "week": "'start of day', '-6 days', 'weekday 1'",
    "month": "'start of month'",
}
BUCKET_STEP = {
    "hour": "'+1 hour'",
    "day": "'+1 day'",
    "week": "'+7 days'",
    "month": "'+1 month'",
}


def get_foreground_seconds_per_bucket_statement(bounds: str) -> str:
    """
    SQL selecting, from the CTE named `bounds` (bucket_start, bucket_end), the
    active and idle seconds of game_session_foreground_interval in each bucket and
    app: the part of each interval inside the bucket. Columns: bucket_start, app_id,
    activity_duration_seconds, idle_duration_seconds; a bucket with no interval has
    no row.

    The join is bounded: an interval ends at most max_length after it starts, so a
    bucket reads only the rows whose ended_at is within [bucket_start, bucket_end +
    max_length). Unbounded, each bucket read every row ending after it: 5.6 s for 12
    months by day on a simulated year, 0.2 s bounded.
    """
    seconds_in_bucket = f"""
        (julianday(min(foreground_interval.ended_at, {bounds}.bucket_end))
        - julianday(max(foreground_interval.started_at, {bounds}.bucket_start))) * 86400
    """
    return f"""
        with
            bucket_range as (
                select min(bucket_start) as range_start, max(bucket_end) as range_end
                from {bounds}
            ),
            -- The longest interval that can overlap the buckets: it bounds the join.
            -- bucket_range read as scalars: joined, it made a day by hour 50% slower
            -- (measured 2026-12-12).
            longest_foreground_interval_in_scope as (
                select max(julianday(ended_at) - julianday(started_at)) as max_length
                from game_session_foreground_interval
                where ended_at > (select range_start from bucket_range)
                    and started_at < (select range_end from bucket_range)
            )
        select
            {bounds}.bucket_start,
            foreground_interval.app_id,
            sum(case when foreground_interval.is_idle then 0 else {seconds_in_bucket} end)
                as activity_duration_seconds,
            sum(case when foreground_interval.is_idle then {seconds_in_bucket} else 0 end)
                as idle_seconds
        from {bounds}
        join longest_foreground_interval_in_scope as longest
        join game_session_foreground_interval as foreground_interval
            on foreground_interval.ended_at > {bounds}.bucket_start
            -- 1 s more: the bound is rounded to the millisecond, like ended_at.
            and foreground_interval.ended_at < strftime(
                '%Y-%m-%d %H:%M:%f',
                julianday({bounds}.bucket_end) + longest.max_length + 1 / 86400.0
            )
            and foreground_interval.started_at < {bounds}.bucket_end
        group by {bounds}.bucket_start, foreground_interval.app_id
    """


def get_app_timeseries(start: dt.datetime, end: dt.datetime, bucket: Bucket):
    """
    Foreground seconds per app and per bucket over [start, end).

    - day, week, month: over the sessions started in the range. Same attribution
      as get_app_totals: a session counts entirely in the bucket containing its
      started_at, so the series sum to /summary.
    - hour: from game_session_foreground_interval, when the activity happened. An
      hour shows what was in the foreground during it, so a session running past
      the range's end counts only up to it, unlike /summary.

    The buckets come from a recursive CTE, so empty ones are listed too. The
    first and last are clipped to the range, so their bounds are what was
    actually counted (a "7 days" range starting on a Wednesday has a first
    week starting on that Wednesday, not on the Monday before).
    """
    floor, step = BUCKET_FLOOR[bucket], BUCKET_STEP[bucket]
    if bucket == "hour":
        totals = f"""
            foreground as ({get_foreground_seconds_per_bucket_statement("bounds")}),
            totals as (
                select
                    bounds.bucket_start,
                    bounds.bucket_end,
                    foreground.app_id,
                    session_name_per_app.session_name,
                    foreground.activity_duration_seconds as duration
                from bounds
                left join foreground on foreground.bucket_start = bounds.bucket_start
                {get_session_name_join("foreground.app_id")}
            )
        """
    else:
        totals = """
            totals as (
                select
                    bounds.bucket_start,
                    bounds.bucket_end,
                    game_session.app_id,
                    -- An app's sessions all have the same name: max() picks it.
                    max(game_session.name) as session_name,
                    sum(game_session.activity_duration_seconds) as duration
                from bounds
                left join game_session
                    on game_session.started_at >= bounds.bucket_start
                    and game_session.started_at < bounds.bucket_end
                group by bounds.bucket_start, game_session.app_id
            )
        """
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
            ),
            {totals}
            select
                totals.bucket_start,
                totals.bucket_end,
                totals.app_id,
                {get_app_name_column("totals.session_name")},
                totals.duration
            from totals
            left join app on app.id = totals.app_id
            order by totals.bucket_start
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
    durations: dict[int, dict[int, float]] = {}
    apps: dict[int, dict] = {}
    for row in rows:
        if not buckets or buckets[-1]["start"] != row["bucket_start"]:
            buckets.append({"start": row["bucket_start"], "end": row["bucket_end"]})
        app_id = row["app_id"]
        if app_id is not None:
            durations.setdefault(app_id, {})[len(buckets) - 1] = row["duration"]
            apps[app_id] = {key: row[key] for key in ("app_id", "name")}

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
                **apps[app_id],
                "durations": [
                    durations[app_id].get(i, 0.0) for i in range(len(buckets))
                ],
            }
            for app_id in sorted(durations, key=lambda app_id: apps[app_id]["name"])
        ],
    }


@api_router.get("/timeseries")
def get_timeseries(
    from_: Annotated[dt.datetime, Query(alias="from")], to: dt.datetime, bucket: Bucket
):
    """
    Foreground seconds per app, split into hour, day, week or month buckets over
    [from, to), same timestamps and validation as /summary. Hours count when the
    activity happened, the others count sessions by start (get_app_timeseries).

    Every bucket of the range is listed, empty ones included, and each
    series has one value per bucket in the same order: the response is the
    chart's x-axis as is.
    """
    start, end = normalize_range(from_, to)
    return get_app_timeseries(start, end, bucket)
