import logging
import os
import threading
import webbrowser

import pystray
from PIL import Image, ImageDraw

from database.config import data_dir, log_dir
from poller.tracking import TrackingEvent

logger = logging.getLogger(__name__)

RUNNING_COLOUR = (46, 160, 67)  # Green
PAUSED_COLOUR = (140, 140, 140)  # Grey
# NOTIFYICONDATAW.szTip is a WCHAR[128], terminator included: pystray raises
# on anything longer, which a deep data folder path could reach.
TOOLTIP_MAX_LENGTH = 127


def status_image(colour: tuple[int, int, int]) -> Image.Image:
    """A filled disc on a transparent background. Windows scales it to the tray size."""
    image = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    ImageDraw.Draw(image).ellipse((4, 4, 60, 60), fill=colour)
    return image


class BackgroundIcon(pystray.Icon):
    """
    A pystray icon whose loop runs on a daemon thread: start() returns once the
    icon is shown, stop() once it is removed.
    """

    def start(self):
        """
        Show the icon from a thread of its own, and return once it is shown.

        A daemon thread, not pystray's run_detached(), so that when the main
        thread (the poll loop) crashes, the process ends and the startup task's
        watchdog can restart it.
        """
        self._shown = threading.Event()
        # Not self._thread: pystray's Windows Icon already uses that name.
        self._loop_thread = threading.Thread(
            target=self.run, args=(self._on_ready,), name="tray", daemon=True
        )
        self._loop_thread.start()
        # pystray's Icon.stop() is a no-op until the icon's loop runs: wait for
        # it, so that a poll loop crash right after start still removes the icon.
        if not self._shown.wait(timeout=10):
            logger.warning("Tray icon not shown after 10s, tracking goes on without it")

    def _on_ready(self, icon: pystray.Icon):
        """
        The setup callback given to run() in start(): pystray executes it in a
        separate thread once the loop has started, and passes it the icon (self).

        Logs any error.
        """
        try:
            self.visible = True
            logger.info("Tray icon shown")
        except Exception:
            logger.exception("Could not show the tray icon")
        finally:
            self._shown.set()

    def stop(self):
        """
        Remove the icon, and return once it is gone. A process that exits
        without removing it leaves a ghost icon in the tray until the mouse
        hovers over it.
        """
        super().stop()
        self._loop_thread.join(timeout=5)


class PollerTrayIcon:
    """
    Notification area icon: shows whether tracking runs, pauses and resumes it,
    and installs a newer release.

    Pausing only clears `tracking`. The poll loop closes the open sessions itself:
    menu actions run on the icon's thread, and the sqlite
    connection belongs to the poll loop's thread (sqlite3 refuses to use a
    connection from another thread).
    """

    def __init__(self, tracking: TrackingEvent, server_port: int):
        self.tracking = tracking
        self._server_port = server_port
        # The newer release found by the last check, which the next click installs.
        self._release = None
        # Held while a check or an install runs: a second click meanwhile does nothing.
        self.__updating = threading.Lock()
        self._icon = self.make_tray_icon()
        self._refresh()

    def make_tray_icon(self) -> BackgroundIcon:
        # Texts are callables: pystray re-reads them every time it rebuilds the menu.
        return BackgroundIcon(
            "game_tracker_poller",
            menu=pystray.Menu(
                # default: what a left click on the icon runs. Opens the dashboard.
                pystray.MenuItem("Game Tracker", self.open_dashboard, default=True),
                pystray.MenuItem(
                    lambda item: "Pause" if self.tracking.is_set() else "Resume",
                    self.toggle_pause,
                ),
                pystray.MenuItem(
                    lambda item: (
                        f"Install {self._release.version}"
                        if self._release
                        else "Check for updates"
                    ),
                    self.update,
                ),
                pystray.MenuItem("Open log", self.open_log),
            ),
        )

    def _status(self) -> str:
        return "Running" if self.tracking.is_set() else "Paused"

    def _refresh(self):
        self._icon.icon = status_image(
            RUNNING_COLOUR if self.tracking.is_set() else PAUSED_COLOUR
        )
        self._icon.title = f"Game Tracker: {self._status()}\n{data_dir()}"[
            :TOOLTIP_MAX_LENGTH
        ]

    def toggle_pause(self):
        if self.tracking.is_set():
            self.tracking.clear()
            logger.info("Tracking paused from the tray icon")
        else:
            self.tracking.set()
            logger.info("Tracking resumed from the tray icon")
        self._refresh()

    def open_dashboard(self):
        # The dashboard of the server this poller notifies.
        webbrowser.open(f"http://localhost:{self._server_port}")

    def open_log(self):
        # The default app for .log files, Notepad unless changed.
        os.startfile(os.path.join(log_dir(), "poller.log"))

    def update(self):
        # Reading GitHub can take seconds, and the menu waits for its action.
        threading.Thread(target=self.__update, name="update", daemon=True).start()

    def __update(self):
        """Check for a newer release, or install the one the last check found."""
        if not self.__updating.acquire(blocking=False):
            return
        # Imported here: the poller pays for urllib only once the user clicks.
        from poller import update

        try:
            if self._release is None:
                self._release = update.newer_release()
                if self._release is None:
                    self.__notify("Game Tracker is up to date")
                else:
                    logger.info(f"Version {self._release.version} is available")
                    self.__notify(
                        f"Version {self._release.version} is available. To install it, "
                        f"right-click this icon, then Install {self._release.version}."
                    )
                    self._icon.update_menu()
            else:
                logger.info(f"Installing version {self._release.version}")
                self.__notify(
                    f"Installing version {self._release.version}. The icon goes away, "
                    "then comes back in a few seconds."
                )
                update.install(self._release)
                # Still held: the installer stops this poller, and a second download
                # would write over the file the installer runs from.
                return
        except Exception:
            logger.exception("Update failed")
            self.__notify("Update failed, see the log")
        self.__updating.release()

    def __notify(self, message: str):
        # Without a title, pystray shows the icon's tooltip, data folder included.
        self._icon.notify(message, "Game Tracker")

    def start(self):
        self._icon.start()

    def stop(self):
        self._icon.stop()
