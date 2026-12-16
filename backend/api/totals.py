"""/summary: the foreground seconds per app over a range."""

import datetime as dt
from typing import Annotated

from fastapi import APIRouter, Query

from backend.api.helpers import (
    SESSION_FLAGS,
    get_app_filter_clause,
    get_app_name_column,
    normalize_range,
)
from backend.db_helper import dictify_rows, get_database_connection, merge_params
from poller.session_handler import datetime_to_naive_sqlite

router = APIRouter()


def get_started_in_range_clause(start: dt.datetime, end: dt.datetime):
    """The sessions /summary counts in [start, end): those whose started_at is in it."""
    return "started_at >= :range_start AND started_at < :range_end", {
        "range_start": datetime_to_naive_sqlite(start),
        "range_end": datetime_to_naive_sqlite(end),
    }


def get_app_totals(start: dt.datetime, end: dt.datetime, app_ids: list[int] | None):
    """
    Foreground seconds per app, over the sessions started in [start, end), of the
    apps in app_ids, or of every app when it is None.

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
        app_clause, app_params = get_app_filter_clause("app_id", app_ids)
        rows = cur.execute(
            f"""
            with totals as (
                select
                    app_id,
                    sum(activity_duration_seconds) AS duration,
                    max(is_foreground_window) AS is_foreground_window,
                    max(is_idle) AS is_idle
                from game_session
                where {range_clause} and {app_clause}
                group by app_id
            )
            select
                totals.app_id,
                {get_app_name_column()},
                totals.duration,
                totals.is_foreground_window,
                totals.is_idle
            from totals
            left join app on app.id = totals.app_id
            ;
        """,
            merge_params(range_params, app_params),
        ).fetchall()

    return dictify_rows(rows, bool_columns=SESSION_FLAGS)


@router.get("/summary")
def get_summary(
    from_: Annotated[dt.datetime, Query(alias="from")],
    to: dt.datetime,
    app_ids: Annotated[list[int] | None, Query(alias="app_id")] = None,
):
    """
    Foreground seconds per app over [from, to). Timestamps are ISO 8601: naive
    ones are local time, timezone-aware ones are converted to it.

    `from` is inclusive and `to` exclusive, so adjacent ranges sharing a bound
    (yesterday's `to` is today's `from`) never count a session twice.

    `app_id`, repeated (`?app_id=3&app_id=7`), keeps only these apps. Without it,
    every app.
    """
    start, end = normalize_range(from_, to)
    return get_app_totals(start, end, app_ids)
