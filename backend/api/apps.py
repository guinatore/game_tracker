"""/apps: the Apps page's list, the names and tags a person chose, and the icons."""

import datetime as dt
import sqlite3
from typing import Annotated

from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, StringConstraints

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


def get_tag_ids_join() -> str:
    """
    Joins `app` to tag_ids_per_app: tag_ids, the ids of the app's tags as a JSON
    array. NULL for an app with no tag: read it with get_tag_ids_column().
    """
    return """
        left join (
            select app_id, json_group_array(tag_id) AS tag_ids
            from app_tag
            group by app_id
        ) AS tag_ids_per_app on tag_ids_per_app.app_id = app.id
    """


def get_tag_ids_column() -> str:
    """An app's tag ids from get_tag_ids_join(), [] when it has none."""
    return "coalesce(tag_ids_per_app.tag_ids, '[]') AS tag_ids"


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
            last_seen_per_app.is_open,
            {get_tag_ids_column()}
        from recent_foreground_per_app
        join app on app.id = recent_foreground_per_app.app_id
        {last_seen_join}
        {get_tag_ids_join()}
        order by recent_foreground_per_app.duration desc
        ;
        """,
        merge_params({"since": datetime_to_naive_sqlite(since)}, last_seen_params),
    ).fetchall()
    return dictify_rows(rows, bool_columns=("is_open",), json_columns=("tag_ids",))


def get_all_apps(connection: sqlite3.Connection) -> list[dict]:
    """Every app, by name."""
    last_seen_join, last_seen_params = get_last_seen_join()
    rows = connection.execute(
        f"""
        select
            {get_app_list_columns()},
            last_seen_per_app.last_seen_at,
            last_seen_per_app.is_open,
            {get_tag_ids_column()}
        from app
        {last_seen_join}
        {get_tag_ids_join()}
        order by name collate nocase
        """,
        last_seen_params,
    ).fetchall()
    return dictify_rows(rows, bool_columns=("is_open",), json_columns=("tag_ids",))


@router.get("/apps")
def get_apps():
    """
    The Apps page: the recently opened apps, then every app, the recent ones included.
    """
    with get_database_connection() as connection:
        return {
            "recently_opened": get_recently_opened_apps(connection),
            "all": get_all_apps(connection),
        }


class DisplayNameUpdate(BaseModel):
    # Trimmed, as the column's CHECK wants it, like a tag's name (TagName). A blank name
    # is no error: the route removes the name.
    display_name: Annotated[str, StringConstraints(strip_whitespace=True)] | None


@router.put("/apps/{app_id}/display-name", status_code=204)
def set_app_display_name(app_id: int, update: DisplayNameUpdate):
    """
    Set the name a person chose for an app, or remove it with null. Trimmed, as the
    column's CHECK wants it. A blank name, or the default one, removes it too.
    Returns no content, 404 when the app doesn't exist. Waits for the poller's
    writes (docs/apps.md).
    """
    with get_database_connection() as connection:
        row = connection.execute(
            f"""
            update app set display_name = nullif(
                nullif(:display_name, ''), {get_app_default_name_column()}
            )
            where id = :app_id
            returning id
            """,
            {"app_id": app_id, "display_name": update.display_name},
        ).fetchone()
        connection.commit()
    if row is None:
        raise HTTPException(status_code=404, detail="No such app")


def _raise_unless_app_and_tag_exist(connection, app_id, tag_id):
    """404 when the app or the tag doesn't exist: SQLite doesn't check app_tag's
    references here (docs/tags.md)."""
    app_count, tag_count = connection.execute(
        """
        select
            (select count(*) from app where id = :app_id),
            (select count(*) from tag where id = :tag_id)
        """,
        {"app_id": app_id, "tag_id": tag_id},
    ).fetchone()
    if app_count == 0:
        raise HTTPException(status_code=404, detail="No such app")
    if tag_count == 0:
        raise HTTPException(status_code=404, detail="No such tag")


@router.put("/apps/{app_id}/tags/{tag_id}", status_code=204)
def add_app_tag(app_id: int, tag_id: int):
    """
    Give an app a tag. Returns no content, 404 when the app or the tag doesn't
    exist. Waits for the poller's writes (docs/apps.md).
    """
    with get_database_connection() as connection:
        _raise_unless_app_and_tag_exist(connection, app_id, tag_id)
        connection.execute(
            """
            insert into app_tag (app_id, tag_id) values (:app_id, :tag_id)
            on conflict do nothing
            """,
            {"app_id": app_id, "tag_id": tag_id},
        )
        connection.commit()


@router.delete("/apps/{app_id}/tags/{tag_id}", status_code=204)
def remove_app_tag(app_id: int, tag_id: int):
    """
    Take a tag off an app. Returns no content, 404 when the app or the tag doesn't
    exist. Waits for the poller's writes (docs/apps.md).
    """
    with get_database_connection() as connection:
        _raise_unless_app_and_tag_exist(connection, app_id, tag_id)
        connection.execute(
            "delete from app_tag where app_id = :app_id and tag_id = :tag_id",
            {"app_id": app_id, "tag_id": tag_id},
        )
        connection.commit()
