"""/poller: whether the poller tracks, for the sidebar."""

from fastapi import APIRouter

from database.config import data_dir
from poller.tracking import TrackingStatus, read_tracking_status

router = APIRouter()


@router.get("/poller")
def get_poller_status() -> dict[str, TrackingStatus]:
    """Read from the poller's process, not the DB: see poller/tracking.py."""
    return {"status": read_tracking_status(data_dir())}
