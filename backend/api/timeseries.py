"""/timeseries: the foreground seconds per app and per bucket, for the charts."""

import datetime as dt
from typing import Annotated, Literal

from fastapi import APIRouter, Query
from fastapi.exceptions import RequestValidationError

from backend.api.helpers import (
    get_app_filter_clause,
    get_app_name_column,
    get_foreground_seconds_per_bucket_statement,
    normalize_range,
)
from backend.db_helper import get_database_connection, merge_params
from poller.session_handler import datetime_to_naive_sqlite

router = APIRouter()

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


def get_app_timeseries(
    start: dt.datetime, end: dt.datetime, bucket: Bucket, app_ids: list[int] | None
):
    """
    Foreground seconds per app and per bucket over [start, end), of the apps in
    app_ids, or of every app when it is None.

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
    # The filter is in the left join, not a where: a bucket where only other apps
    # were in the foreground keeps its row with no app, so it stays on the x-axis.
    if bucket == "hour":
        app_clause, app_params = get_app_filter_clause("foreground.app_id", app_ids)
        totals = f"""
            foreground as ({get_foreground_seconds_per_bucket_statement("bounds")}),
            totals as (
                select
                    bounds.bucket_start,
                    bounds.bucket_end,
                    foreground.app_id,
                    foreground.activity_duration_seconds as duration
                from bounds
                left join foreground
                    on foreground.bucket_start = bounds.bucket_start
                    and {app_clause}
            )
        """
    else:
        app_clause, app_params = get_app_filter_clause("game_session.app_id", app_ids)
        totals = f"""
            totals as (
                select
                    bounds.bucket_start,
                    bounds.bucket_end,
                    game_session.app_id,
                    sum(game_session.activity_duration_seconds) as duration
                from bounds
                left join game_session
                    on game_session.started_at >= bounds.bucket_start
                    and game_session.started_at < bounds.bucket_end
                    and {app_clause}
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
                {get_app_name_column()},
                totals.duration
            from totals
            left join app on app.id = totals.app_id
            order by totals.bucket_start
            ;
        """,
            merge_params(
                {
                    "range_start": datetime_to_naive_sqlite(start),
                    "range_end": datetime_to_naive_sqlite(end),
                    "bucket_limit": MAX_BUCKETS + 1,
                },
                app_params,
            ),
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


@router.get("/timeseries")
def get_timeseries(
    from_: Annotated[dt.datetime, Query(alias="from")],
    to: dt.datetime,
    bucket: Bucket,
    app_ids: Annotated[list[int] | None, Query(alias="app_id")] = None,
):
    """
    Foreground seconds per app, split into hour, day, week or month buckets over
    [from, to), same timestamps and validation as /summary. Hours count when the
    activity happened, the others count sessions by start (get_app_timeseries).

    Every bucket of the range is listed, empty ones included, and each
    series has one value per bucket in the same order: the response is the
    chart's x-axis as is. `app_id` keeps only these apps, as on /summary.
    """
    start, end = normalize_range(from_, to)
    return get_app_timeseries(start, end, bucket, app_ids)
