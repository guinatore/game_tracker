"""/apps: the Apps page's list, the tags, the names a person chose, and the icons."""

import datetime as dt
import json
import sqlite3

from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel

from backend.api.helpers import (
    get_app_default_name_column,
    get_app_default_name_source_column,
    get_app_name_column,
    get_open_session_clause,
)
from backend.db_helper import dictify_rows, get_database_connection, merge_params
from poller.session_handler import datetime_to_naive_sqlite

router = APIRouter()

# How long a browser reuses an app icon before asking for it again.
ICON_CACHE_SECONDS = 24 * 60 * 60

# The Apps page's recently opened apps: those in the foreground in the last 30 days.
RECENT_APPS_DAYS = 30


@router.get("/apps/{app_id}/icon")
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


def get_app_list_columns() -> str:
    """
    An app's own columns, for a query joining `app`: `name` as every endpoint has
    it, the two names it comes from, where the default one comes from, and the exe it
    was read from.
    """
    return f"""
        app.id AS app_id,
        {get_app_name_column()},
        {get_app_default_name_column()} AS default_name,
        {get_app_default_name_source_column()} AS default_name_source,
        app.display_name,
        app.exe_path
    """


def get_last_seen_join():
    """
    Joins `app` to last_seen_per_app: last_seen_at, the poller's last update of the
    app's sessions, and is_open, whether one of them is open now. NULL for an app
    with no session.

    A join on a grouped read of the sessions: 1.2 ms on a simulated year (6,935
    sessions). A subquery per app took 3.2 ms, and grows with apps times sessions
    (measured 2026-12-14).
    """
    clause, params = get_open_session_clause()
    join = f"""
        left join (
            select app_id, max(last_updated_at) AS last_seen_at, max({clause}) AS is_open
            from game_session
            group by app_id
        ) AS last_seen_per_app on last_seen_per_app.app_id = app.id
    """
    return join, params


def get_recently_opened_apps(connection: sqlite3.Connection) -> list[dict]:
    """
    The apps in the foreground in the last RECENT_APPS_DAYS days, the most
    foreground time first.
    """
    since = dt.datetime.now() - dt.timedelta(days=RECENT_APPS_DAYS)
    last_seen_join, last_seen_params = get_last_seen_join()
    rows = connection.execute(
        f"""
        with
        -- Foreground seconds of each app, over the sessions started since :since.
        recent_foreground_per_app as (
            select
                app_id,
                sum(activity_duration_seconds + idle_duration_seconds) AS duration
            from game_session
            where started_at >= :since
            group by app_id
        )
        select
            {get_app_list_columns()},
            last_seen_per_app.last_seen_at,
            last_seen_per_app.is_open
        from recent_foreground_per_app
        join app on app.id = recent_foreground_per_app.app_id
        {last_seen_join}
        order by recent_foreground_per_app.duration desc
        ;
        """,
        merge_params({"since": datetime_to_naive_sqlite(since)}, last_seen_params),
    ).fetchall()
    return dictify_rows(rows, bool_columns=("is_open",))


def get_all_apps(connection: sqlite3.Connection) -> list[dict]:
    """Every app, by name."""
    last_seen_join, last_seen_params = get_last_seen_join()
    rows = connection.execute(
        f"""
        select
            {get_app_list_columns()},
            last_seen_per_app.last_seen_at,
            last_seen_per_app.is_open
        from app
        {last_seen_join}
        order by name collate nocase
        """,
        last_seen_params,
    ).fetchall()
    return dictify_rows(rows, bool_columns=("is_open",))


def get_tags_with_app_ids(connection: sqlite3.Connection) -> list[dict]:
    """Every tag, by name, with the ids of its apps (docs/tags.md)."""
    rows = connection.execute("""
        select
            tag.id AS tag_id,
            tag.name,
            json_group_array(app_tag.app_id) filter (where app_tag.app_id is not null)
                AS app_ids
        from tag
        left join app_tag on app_tag.tag_id = tag.id
        group by tag.id
        order by tag.name collate nocase
        """).fetchall()
    return [
        {**row, "app_ids": json.loads(row["app_ids"])} for row in dictify_rows(rows)
    ]


@router.get("/apps")
def get_apps():
    """
    The Apps page: the recently opened apps, then every app, the recent ones included.
    And every tag with its apps, for the Dashboard's app filter.
    """
    with get_database_connection() as connection:
        return {
            "recently_opened": get_recently_opened_apps(connection),
            "all": get_all_apps(connection),
            "tags": get_tags_with_app_ids(connection),
        }


class DisplayNameUpdate(BaseModel):
    display_name: str | None


@router.put("/apps/{app_id}/display-name")
def set_app_display_name(app_id: int, update: DisplayNameUpdate):
    """
    Set the name a person chose for an app, or remove it with null. Trimmed, as the
    column's CHECK wants it. A blank name, or the default one, removes it too.
    Returns the app's own columns, 404 when it doesn't exist. Waits for
    the poller's writes (docs/apps.md).
    """
    with get_database_connection() as connection:
        row = connection.execute(
            f"""
            update app set display_name = nullif(
                nullif(trim(:display_name), ''), {get_app_default_name_column()}
            )
            where id = :app_id
            returning {get_app_list_columns()}
            """,
            {"app_id": app_id, "display_name": update.display_name},
        ).fetchone()
        connection.commit()
    if row is None:
        raise HTTPException(status_code=404, detail="No such app")
    return dict(row)
