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
            ),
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
    Foreground seconds per app, split into day, week or month buckets over
    [from, to), same timestamps and validation as /summary.

    Every bucket of the range is listed, empty ones included, and each
    series has one value per bucket in the same order: the response is the
    chart's x-axis as is.
    """
    start, end = normalize_range(from_, to)
    return get_app_timeseries(start, end, bucket)


# EXPERIMENT A (docs/hourly-activity.md)

# EXPERIMENT B (docs/hourly-activity.md)
@api_router.get("/experiments/hourly")
def get_hourly_activity(day: dt.date):
    """
    EXPERIMENT B: active and idle seconds per app for each hour of `day`, from
    focus_interval: the part of each interval inside the hour. Every series has 24
    values, hour 0 first, apps with the most active time first.
    """
    start = dt.datetime.combine(day, dt.time())
    with get_database_connection() as connection:
        rows = connection.execute(
            f"""
            with recursive hour(n) as (
                select 0
                union all
                select n + 1 from hour where n + 1 < 24
            ),
            bounds as (
                select
                    n,
                    datetime(:day_start, '+' || n || ' hours') as hour_start,
                    datetime(:day_start, '+' || (n + 1) || ' hours') as hour_end
                from hour
            ),
            -- The day's intervals first: the index on ended_at reads them once.
            day_focus as (
                select app_id, started_at, ended_at, is_idle
                from focus_interval
                where ended_at > :day_start and started_at < :day_end
            ),
            per_hour as (
                select
                    bounds.n as hour_of_day,
                    day_focus.app_id,
                    sum(case when day_focus.is_idle then 0 else
                        (julianday(min(day_focus.ended_at, bounds.hour_end))
                        - julianday(max(day_focus.started_at, bounds.hour_start))) * 86400
                        end) as active_seconds,
                    sum(case when day_focus.is_idle then
                        (julianday(min(day_focus.ended_at, bounds.hour_end))
                        - julianday(max(day_focus.started_at, bounds.hour_start))) * 86400
                        else 0 end) as idle_seconds
                from bounds
                join day_focus
                    on day_focus.started_at < bounds.hour_end
                    and day_focus.ended_at > bounds.hour_start
                group by bounds.n, day_focus.app_id
            )
            select
                per_hour.*,
                -- The dashboard's fallback: the app's session name.
                {get_app_name_column(
                    "(select max(name) from game_session where game_session.app_id = per_hour.app_id)"
                )}
            from per_hour
            left join app on app.id = per_hour.app_id
            ;
            """,
            {
                "day_start": datetime_to_naive_sqlite(start),
                "day_end": datetime_to_naive_sqlite(start + dt.timedelta(days=1)),
            },
        ).fetchall()

    series: dict[int, dict] = {}
    for row in rows:
        app = series.setdefault(
            row["app_id"],
            {
                "app_id": row["app_id"],
                "name": row["name"],
                "active": [0.0] * 24,
                "idle": [0.0] * 24,
            },
        )
        app["active"][row["hour_of_day"]] = row["active_seconds"]
        app["idle"][row["hour_of_day"]] = row["idle_seconds"]
    return {
        "day": day.isoformat(),
        "series": sorted(series.values(), key=lambda app: -sum(app["active"])),
    }
