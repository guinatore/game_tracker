"""SQL fragments and request parsing shared by several endpoints."""

import datetime as dt
import sqlite3

from fastapi import HTTPException
from fastapi.exceptions import RequestValidationError

from poller.config import POLLING_INTERVAL_SECONDS
from poller.session_handler import datetime_to_naive_sqlite_ms

# A session's flags, stored as 0 and 1, and sent as booleans.
SESSION_FLAGS = ("is_foreground_window", "is_idle")


def row_or_404(row: sqlite3.Row | None, detail: str) -> sqlite3.Row:
    """The row a route needs, or a 404 with this detail when the query found none."""
    if row is None:
        raise HTTPException(status_code=404, detail=detail)
    return row


def check_existence(connection: sqlite3.Connection, table: str, row_id: int) -> None:
    """
    404 "No such <table>" when the table has no row with this id. The table's name goes
    into the SQL text, as a name can't be a bound parameter: pass a literal.
    """
    row = connection.execute(
        f"select 1 from {table} where id = :id", {"id": row_id}
    ).fetchone()
    row_or_404(row, f"No such {table}")


def get_open_session_clause():
    """
    Sessions the poller updated in the last two polls. Revisit when the poller changes.
    Compares now() with last_updated_at: both must stay on the OS clock (see GameSession).
    """
    cutoff = dt.datetime.now() - dt.timedelta(seconds=2 * POLLING_INTERVAL_SECONDS)

    return "game_session.last_updated_at > :open_cutoff", {
        "open_cutoff": datetime_to_naive_sqlite_ms(cutoff)
    }


def get_app_default_name_column():
    """
    An app's name when no person chose one, for a query on `app`: its store's name,
    else the name read from the exe, else the exe file name (docs/apps.md). Never
    NULL. Without an alias.
    """
    return "coalesce(app.store_name, app.exe_version_info_name, app.exe_stem)"


def get_app_default_name_source_column():
    """
    Where the default name comes from, in the order of get_app_default_name_column():
    the store ('steam', 'epic', 'windows'), else 'version_info' (the exe's version resource), else 'stem'.
    Without an alias.
    """
    return """
        case
            when app.store_name is not null then app.store
            when app.exe_version_info_name is not null then 'version_info'
            else 'stem'
        end
    """


def get_app_name_column():
    """
    `name` column every endpoint adds to its rows, for a query joining `app`: the
    name a person chose, else the default name. Never NULL.
    """
    return f"coalesce(app.display_name, {get_app_default_name_column()}) AS name"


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


def get_foreground_seconds_per_bucket_statement(bounds: str) -> str:
    """
    SQL selecting, from the CTE named `bounds` (bucket_start, bucket_end), the
    active and idle seconds of game_session_foreground_interval in each bucket and
    app: the part of each interval inside the bucket. Columns: bucket_start, app_id,
    activity_duration_seconds, idle_duration_seconds, and first_start, last_end:
    where the app's foreground time starts and ends inside the bucket. A bucket with
    no interval has no row.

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
                as idle_duration_seconds,
            min(max(foreground_interval.started_at, {bounds}.bucket_start)) as first_start,
            max(min(foreground_interval.ended_at, {bounds}.bucket_end)) as last_end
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
