"""/poller: whether the poller tracks, for the sidebar."""

from fastapi import APIRouter

from backend.db_helper import get_database_connection
from database.config import data_dir
from poller.tracking import read_tracking_status

router = APIRouter()


@router.get("/poller")
def get_poller_status():
    """
    The status comes from the poller's process, not the DB: see poller/tracking.py.
    paused_at: when the pause started, while paused. None for a moment after the
    tray's Pause, until the poller has written the pause.
    """
    status = read_tracking_status(data_dir())
    paused_at = None
    if status == "paused":
        with get_database_connection() as connection:
            row = connection.execute(
                "select started_at from tracking_pause where ended_at is null"
            ).fetchone()
        paused_at = row["started_at"] if row else None
    return {"status": status, "paused_at": paused_at}
