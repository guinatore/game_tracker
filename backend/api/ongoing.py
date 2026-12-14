"""/ongoing: the open sessions, for the Live page."""

from fastapi import APIRouter

from backend.api.helpers import (
    SESSION_FLAGS,
    get_app_name_column,
    get_open_session_clause,
)
from backend.db_helper import dictify_rows, get_database_connection

router = APIRouter()


@router.get("/ongoing")
def get_active_sessions():
    with get_database_connection() as connection:
        cur = connection.cursor()
        clause, params = get_open_session_clause()
        rows = cur.execute(
            f"""
            select
                game_session.app_id,
                {get_app_name_column()},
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
