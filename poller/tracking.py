"""
Whether the poller tracks or is paused, in a named Windows event that the server
reads to show the poller's status on the dashboard.

The poller creates the event, set while tracking and reset while paused. The kernel
deletes a named event when the last process holding it ends, so the server reads
three statuses from it: tracking, paused, or no poller running on this data folder.
Why an event, and what goes elsewhere: docs/tracking.md.
"""

from typing import Literal

import pywintypes
import win32con
import win32event
import winerror

from poller.lock import single_instance_mutex_name

TrackingStatus = Literal["tracking", "paused", "not_running"]


def _is_set(handle) -> bool:
    # WAIT_OBJECT_0 (0) if the event is set, WAIT_TIMEOUT (258) if not: a timeout of
    # 0 checks without waiting.
    return win32event.WaitForSingleObject(handle, 0) == win32event.WAIT_OBJECT_0


def _tracking_event_name(data_dir: str) -> str:
    """
    One event per data folder, like the poller's lock. The suffix keeps the names
    apart: a mutex and an event can't share a name.
    """
    return single_instance_mutex_name(data_dir) + "_tracking"


class TrackingEvent:
    """
    The same calls as threading.Event, on the named event: set while tracking runs,
    cleared while paused (the tray's Pause).
    """

    def __init__(self, data_dir: str):
        # A handle to a new manual-reset event, not set: it stays set until reset,
        # and wakes every waiter. e.g. <PyHANDLE:1234>
        self._handle = win32event.CreateEvent(
            None, True, False, _tracking_event_name(data_dir)
        )

    def is_set(self) -> bool:
        return _is_set(self._handle)

    def set(self) -> None:
        win32event.SetEvent(self._handle)

    def clear(self) -> None:
        win32event.ResetEvent(self._handle)

    def wait(self) -> None:
        """Block until the event is set. Like threading.Event.wait(), Ctrl+C waits too."""
        # WAIT_OBJECT_0 (0), once the event is set.
        win32event.WaitForSingleObject(self._handle, win32event.INFINITE)


def read_tracking_status(data_dir: str) -> TrackingStatus:
    """The status of the poller writing to data_dir, from another process. Takes ~3 µs."""
    try:
        # A handle to the poller's event, only allowed to wait on it. e.g. <PyHANDLE:1234>
        handle = win32event.OpenEvent(
            win32con.SYNCHRONIZE, False, _tracking_event_name(data_dir)
        )
    except pywintypes.error as error:
        # No process holds the event, so no poller runs.
        if error.winerror == winerror.ERROR_FILE_NOT_FOUND:
            return "not_running"
        raise
    try:
        return "tracking" if _is_set(handle) else "paused"
    finally:
        handle.Close()
