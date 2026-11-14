"""
Tell the server reading this data folder that what the dashboard shows changed,
so it pushes a server-sent event to the open dashboards (backend/events.py).

Best effort: the dashboards poll every 30 s anyway. A failed notify is only
logged at debug level.
"""

import logging
import threading
import urllib.request

logger = logging.getLogger(__name__)


# When there is no server running, Windows retries the refused connection for about 2s.
# We close the connexion ourselves. A localhost server usually answers in milliseconds.
NOTIFY_TIMEOUT_SECONDS = 1


class ServerNotifier:
    """
    Called from the poll loop, send a POST request to the backend if it needs to be notified about something.

    The POST runs on a separate thread to prevent blocking the caller (poll loop).
    POST can be blocking if the server isn't running.
    """

    def __init__(self, port: int):
        self.url = f"http://127.0.0.1:{port}/api/events"  # Not localhost: ::1 first, then retried.
        self._pending = threading.Event()
        # What the server was last told about. None: the first call always notifies.
        self._last_state = None
        threading.Thread(target=self._run, name="server-notifier", daemon=True).start()

    def notify_if_changed(self, state) -> None:
        """Notify if `state` differs from the last one notified. Called from the poll loop only."""
        if state != self._last_state:
            self._last_state = state
            self.notify()

    def notify(self) -> None:
        """Never blocks the caller: the POST happens on the notifier thread."""
        self._pending.set()

    def _run(self) -> None:
        while True:
            self._pending.wait()
            self._pending.clear()
            try:
                request = urllib.request.Request(self.url, method="POST")
                urllib.request.urlopen(request, timeout=NOTIFY_TIMEOUT_SECONDS).close()
            except OSError as exc:  # URLError, HTTPError and timeouts are all OSError.
                logger.debug(f"Could not notify the server at {self.url}: {exc}")
