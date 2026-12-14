"""/timeline: what was open and in the foreground during a day, one lane per app."""

import datetime as dt
import sqlite3

from fastapi import APIRouter

from backend.api.helpers import (
    get_app_name_column,
    get_foreground_seconds_per_bucket_statement,
)
from backend.db_helper import dictify_rows, get_database_connection
from poller.session_handler import datetime_to_naive_sqlite

router = APIRouter()

# Length of a timeline bucket. A bucket goes whole to the app with the most
# foreground time in it, so a shorter visit to another app can be absorbed. A visit
# longer than a bucket always shows.
TIMELINE_BUCKET_MINUTES = 2


def get_timeline_hours_since_day_start(column: str) -> str:
    """SQL: the timestamp `column` in hours since :day_start."""
    return f"""
        (julianday({column}) - julianday(:day_start)) * 24
    """


def get_timeline_grouped_foreground_intervals(
    connection: sqlite3.Connection, params: dict
) -> list[dict]:
    """
    What was in the foreground during the day of `params`: the day cut into
    TIMELINE_BUCKET_MINUTES buckets, each given to the app with the most foreground
    time in it (active and idle), idle when most of that time was. Consecutive buckets
    of the same app and state make one span. A span runs from the moment its app came
    to the foreground to the moment it left, not from bucket edge to bucket edge. So
    today's last span ends at the last poll, not at the end of the current bucket.

    Spans aren't cut at sessions: when an app restarts (closed and reopened, two
    sessions), its span goes on as long as it still wins the buckets around the
    restart. The open bars show the two sessions.
    """
    rows = connection.execute(
        f"""
        with recursive bucket_number(n) as (
            select 0
            union all
            select n + 1 from bucket_number where n + 1 < :bucket_count
        ),
        bounds as (
            select
                datetime(:day_start, '+' || (n * :bucket_minutes) || ' minutes')
                    as bucket_start,
                datetime(:day_start, '+' || ((n + 1) * :bucket_minutes) || ' minutes')
                    as bucket_end
            from bucket_number
        ),
        -- Active and idle seconds of each app in each bucket.
        foreground_per_app as ({get_foreground_seconds_per_bucket_statement("bounds")}),
        -- Each bucket's apps ranked by foreground time: the top one gets the whole
        -- bucket, idle when most of that time was.
        ranked_app_per_bucket as (
            select
                *,
                idle_duration_seconds > activity_duration_seconds as is_idle,
                row_number() over (
                    partition by bucket_start
                    order by activity_duration_seconds + idle_duration_seconds desc
                ) as rank
            from foreground_per_app
        ),
        -- A top app's bucket starts a span, unless the previous top app's bucket is
        -- right before it, for the same app in the same state.
        top_app_per_bucket as (
            select
                *,
                coalesce(
                    lag(bucket_start) over by_time
                        != datetime(bucket_start, '-' || :bucket_minutes || ' minutes')
                    or lag(app_id) over by_time != app_id
                    or lag(is_idle) over by_time != is_idle,
                    true
                ) as starts_span
            from ranked_app_per_bucket
            where rank = 1
            window by_time as (order by bucket_start)
        ),
        -- Reconstruction: each bucket's span_id is the number of spans started so far.
        top_app_span_per_bucket as (
            select *, sum(starts_span) over (order by bucket_start) as span_id
            from top_app_per_bucket
        )
        -- A span runs from its first bucket's first_start to its last bucket's
        -- last_end: what's inside it, other apps' alt-tabs or nothing in the
        -- foreground, is drawn as the span's.
        select
            app_id,
            {get_timeline_hours_since_day_start("min(first_start)")} as start,
            {get_timeline_hours_since_day_start("max(last_end)")} as "end",
            is_idle
        from top_app_span_per_bucket
        group by span_id, app_id, is_idle
        order by span_id
        ;
        """,
        params,
    ).fetchall()

    return dictify_rows(rows, bool_columns=("is_idle",))


def get_timeline_sessions(connection: sqlite3.Connection, params: dict) -> list[dict]:
    """
    What was open during the day of `params`: the sessions, started_at to
    last_updated_at, clipped to the day. A session running past midnight shows on
    both days.
    """
    rows = connection.execute(
        f"""
        select
            app_id,
            {get_timeline_hours_since_day_start("max(started_at, :day_start)")}
                as start,
            {get_timeline_hours_since_day_start("min(last_updated_at, :day_end)")}
                as "end"
        from game_session
        where started_at < :day_end and last_updated_at > :day_start
        order by started_at
        ;
        """,
        params,
    ).fetchall()

    return dictify_rows(rows)


def get_timeline_apps(connection: sqlite3.Connection, params: dict) -> list[dict]:
    """
    The lanes of the day of `params`: the apps with a session open during the day,
    the most active first (the day's active seconds).
    """
    rows = connection.execute(
        f"""
        with bounds as (
            select :day_start as bucket_start, :day_end as bucket_end
        ),
        day_total as ({get_foreground_seconds_per_bucket_statement("bounds")}),
        -- Every app with foreground time also has a session open during the day.
        lane as (
            select distinct app_id from game_session
            where started_at < :day_end and last_updated_at > :day_start
        )
        select
            lane.app_id,
            {get_app_name_column()},
            coalesce(day_total.activity_duration_seconds, 0.0) as duration
        from lane
        join app on app.id = lane.app_id
        left join day_total on day_total.app_id = lane.app_id
        order by duration desc, name
        ;
        """,
        params,
    ).fetchall()

    return dictify_rows(rows)


@router.get("/timeline")
def get_timeline(day: dt.date):
    """
    What was open and what was in the foreground during `day`, one lane per app.
    Times are hours since the day's midnight (14.5 is 14:30), clipped to the day.
    """
    start = dt.datetime.combine(day, dt.time())
    params = {
        "day_start": datetime_to_naive_sqlite(start),
        "day_end": datetime_to_naive_sqlite(start + dt.timedelta(days=1)),
        "bucket_minutes": TIMELINE_BUCKET_MINUTES,
        "bucket_count": 24 * 60 // TIMELINE_BUCKET_MINUTES,
    }
    with get_database_connection() as connection:
        return {
            "day": day.isoformat(),
            "bucket_minutes": TIMELINE_BUCKET_MINUTES,
            "apps": get_timeline_apps(connection, params),
            "open": get_timeline_sessions(connection, params),
            "foreground": get_timeline_grouped_foreground_intervals(connection, params),
        }
