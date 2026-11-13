"""
Server-sent events: the dashboards refetch as soon as the poller sees a change,
on top of their polling.

The poller POSTs /api/events when what the dashboard shows changed (see
poller.notify), and every open GET /api/events stream gets a `sessions-changed`
event. The event carries no data: the frontend refetches through the usual endpoints.
"""

import asyncio
from collections.abc import AsyncIterable

from fastapi import APIRouter
from fastapi.sse import EventSourceResponse, ServerSentEvent

events_router = APIRouter(prefix="/api")

# One event per open stream, set when a change happened since its last event.
# Setting a set event doesn't do anything, so multiple undistributed update
# are merged into a single message to the subscriber.
_subscribers: set[asyncio.Event] = set()


@events_router.get("/events", response_class=EventSourceResponse)
async def stream_events() -> AsyncIterable[ServerSentEvent]:
    """
    FastAPI sends a keep-alive comment every 15 s while idle, so that proxies
    don't close the connection.

    The stream never ends on its own since it's in an infinite loop,
    see backend.server.GRACEFUL_SHUTDOWN_SECONDS.
    """
    changed = asyncio.Event()
    _subscribers.add(changed)
    try:
        while True:
            await changed.wait()
            changed.clear()  # Ready to receive any new event
            yield ServerSentEvent(event="sessions-changed", data={})
    finally:
        _subscribers.discard(changed)


@events_router.post("/events", status_code=204)
async def publish_event() -> None:
    """Called by the poller. Set all the subscriber flags, to unblock each stream watching one."""
    for changed in _subscribers:
        changed.set()
