"""/summary: the foreground seconds per app over a range."""

import datetime as dt
from typing import Annotated

from fastapi import APIRouter, Query

from backend.api.helpers import (
    SESSION_FLAGS,
    get_app_name_column,
    get_foreground_seconds_per_bucket_statement,
    normalize_range,
)
from backend.db_helper import dictify_rows, get_database_connection
from poller.session_handler import datetime_to_naive_sqlite

router = APIRouter()


def get_app_totals(start: dt.datetime, end: dt.datetime):
    """
    Active foreground seconds per app in [start, end): the part of each foreground
    interval inside the range (docs/hourly-activity.md).

    is_foreground_window and is_idle are the flags of the sessions the poller last
    updated in the range. The poller clears both when a session ends, so only the
    app's open session can set them, and only in a range that holds the last poll. A
    crashed poller leaves them set on its last foreground app until it restarts.
    """
    with get_database_connection() as connection:
        rows = connection.execute(
            f"""
            with
                -- The range as a single bucket.
                bounds as (
                    select :range_start as bucket_start, :range_end as bucket_end
                ),
                -- Active and idle seconds of each app in the range.
                foreground_per_app as (
                    {get_foreground_seconds_per_bucket_statement("bounds")}
                ),
                -- The flags of each app's sessions last updated in the range.
                flags_per_app as (
                    select
                        app_id,
                        max(is_foreground_window) as is_foreground_window,
                        max(is_idle) as is_idle
                    from game_session
                    where last_updated_at >= :range_start
                        and last_updated_at < :range_end
                    group by app_id
                )
            select
                foreground_per_app.app_id,
                {get_app_name_column()},
                foreground_per_app.activity_duration_seconds as duration,
                coalesce(flags_per_app.is_foreground_window, 0) as is_foreground_window,
                coalesce(flags_per_app.is_idle, 0) as is_idle
            from foreground_per_app
            left join flags_per_app on flags_per_app.app_id = foreground_per_app.app_id
            left join app on app.id = foreground_per_app.app_id
            ;
        """,
            {
                "range_start": datetime_to_naive_sqlite(start),
                "range_end": datetime_to_naive_sqlite(end),
            },
        ).fetchall()

    return dictify_rows(rows, bool_columns=SESSION_FLAGS)


@router.get("/summary")
def get_summary(from_: Annotated[dt.datetime, Query(alias="from")], to: dt.datetime):
    """
    Foreground seconds per app over [from, to). Timestamps are ISO 8601: naive
    ones are local time, timezone-aware ones are converted to it.

    `from` is inclusive and `to` exclusive, so adjacent ranges sharing a bound
    (yesterday's `to` is today's `from`) split an interval between them and never
    count a second twice.
    """
    start, end = normalize_range(from_, to)
    return get_app_totals(start, end)
