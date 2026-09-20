from fastapi import APIRouter
from fastapi import APIRouter
from backend.db_helper import dictify_rows, get_database_connection
import datetime as dt
from poller.session_handler import datetime_to_naive_sqlite
from poller.config import POLLING_INTERVAL_SECONDS
import datetime as dt
import time

api_router = APIRouter(prefix="/api")


def get_active_window_clause():
    cutoff = dt.datetime.fromtimestamp(time.time()) - dt.timedelta(
        seconds=2 * POLLING_INTERVAL_SECONDS
    )

    return f"""last_updated_at > ?""", (datetime_to_naive_sqlite(cutoff),)


def get_todays_session_clause():
    """
    To test : do we get a timestamp truncated to 00:00?
    """
    return f"""started_at > ?""", (
        datetime_to_naive_sqlite(dt.datetime.fromtimestamp(time.time()).date()),
    )


@api_router.get("/ongoing")
def get_active_sessions():
    with get_database_connection() as connection:
        cur = connection.cursor()
        clause, params = get_active_window_clause()
        rows = cur.execute(
            f"""
            select *,
            ROUND((julianday('now', 'localtime') - julianday(started_at)) * 86400) AS open_since_seconds
            from game_session
            where {clause}
            ;
        """,
            params,
        ).fetchall()

    return dictify_rows(rows)


@api_router.get("/today")
def get_today_activity():
    with get_database_connection() as connection:
        cur = connection.cursor()
        clause, params = get_todays_session_clause()
        rows = cur.execute(
            f"""
            select 
                name,
                sum(activity_duration_seconds) AS duration,
                sum(is_active_window) != 0 AS is_active_window
            from game_session
            where {clause} AND activity_duration_seconds > 0 -- 2nd part to remove
            group by name
            ;
        """,
            params,
        ).fetchall()

    return dictify_rows(rows)
