import argparse
import time
import sqlite3
import os
import sys
import logging
import threading
from database.config import DATA_DIR_ENV_VAR, data_dir, database_path
from database.migrations import migrate
from poller.session_handler import GameSessionRegistry
from poller.lock import acquire_single_instance_lock
from database.logging_setup import setup_logging
from poller.win_api import RichProcess, get_foreground_pids, get_seconds_since_input
from poller.config import POLLING_INTERVAL_SECONDS

logger = logging.getLogger(__name__)

STARTUP_TASK_NAME = "GameTrackerPoller"  # Must match scripts/install_startup.ps1


def poll_and_register_windows(tracking: threading.Event):
    """
    Main poller loop. Read all open windows at each poll,
    and translate window data to session data, writing or updating database rows.

    While `tracking` is cleared (paused), or after a gap between polls, no
    session stays open: GameSession.update counts the time since its previous
    update, so a session kept open across a pause or a sleep would count all of it.
    """

    sessions = GameSessionRegistry(get_database_connection())
    while True:
        if not tracking.is_set():
            if sessions.game_sessions:
                logger.debug(f"Paused, closing: {set(sessions.game_sessions)}")
            sessions.interrupt()
            # Sleeps until Resume sets it: nothing runs while paused.
            tracking.wait()
            continue

        sessions.start_poll()
        foreground_pids = get_foreground_pids()
        # Once per poll: input is system-wide, not per app.
        seconds_since_input = get_seconds_since_input()

        # Should this logic live in session handler? would require to move richProcess
        foreground_pids_dict: dict[str, RichProcess] = {}
        for p in foreground_pids:
            # Two different executables can resolve to the same display name
            # (e.g. "Launcher.exe" from two games). Keep the first one seen.
            if p.display_name in foreground_pids_dict:
                logger.warning(
                    "Display name collision on %r: keeping %s, ignoring %s",
                    p.display_name,
                    foreground_pids_dict[p.display_name].process.exe(),
                    p.process.exe(),
                )
                continue
            foreground_pids_dict[p.display_name] = p

        pid_names = set(foreground_pids_dict.keys())
        session_names = set(sessions.game_sessions.keys())

        to_update = set.intersection(pid_names, session_names)
        to_register = set.difference(pid_names, session_names)
        to_remove = set.difference(session_names, pid_names)
        logger.debug(f"new: {to_register},\ndied: {to_remove},\nkept: {to_update}")
        for name in to_update:
            sessions.update_session(
                name=name,
                is_foreground=foreground_pids_dict[name].is_foreground,
                seconds_since_input=seconds_since_input,
            )

        for name in to_register:
            sessions.register_session(name=name)

        for name in to_remove:
            sessions.close_session(name)

        logger.debug(sessions)

        time.sleep(POLLING_INTERVAL_SECONDS)


def get_database_connection():
    return sqlite3.connect(database_path())


def setup_database():
    """Create the DB if needed, and bring its schema up to date. Runs at every start."""
    if not os.path.exists(database_path()):
        logger.info(f"Setting up database at {database_path()}")
    # sqlite creates the file but not its folder, missing in a fresh data folder.
    os.makedirs(os.path.dirname(database_path()), exist_ok=True)
    con = get_database_connection()
    try:
        migrate(con)
    finally:
        con.close()


def reset_active_windows():
    """
    Clear is_active_window and is_idle on every stored session.

    A poller that is killed (Stop-ScheduledTask, shutdown) cannot write the end
    of its sessions, so the app in the foreground at that moment stays flagged.
    At startup no stored session can be live: the lock keeps other pollers off
    this DB, and this one has not started any session yet.
    """
    with get_database_connection() as con:
        cleared = con.execute(
            "UPDATE game_session SET is_active_window = 0, is_idle = 0 "
            "WHERE is_active_window = 1 OR is_idle = 1"
        ).rowcount
    if cleared:
        logger.info(
            f"Cleared is_active_window and is_idle on {cleared} session(s) left by a previous run"
        )


if __name__ == "__main__":

    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--data-dir",
        help=f"Folder for everything the poller writes. Same as setting {DATA_DIR_ENV_VAR}. "
        "Defaults to the project folder.",
    )
    parser.add_argument(
        "--tray",
        action="store_true",
        help="Show an icon in the notification area to see the status and pause tracking.",
    )
    args = parser.parse_args()
    if args.data_dir:
        # Through the environment so that every data_dir() call agrees.
        os.environ[DATA_DIR_ENV_VAR] = args.data_dir

    setup_logging("poller.log")
    logger.info(f"Attempting to start poller, data folder: {data_dir()}")

    tray = None
    try:
        # Keep a reference: the mutex is released when the handle is garbage collected.
        lock = acquire_single_instance_lock(data_dir())
        if lock is None:
            logger.warning(
                f"Another poller is already writing to {data_dir()}. "
                f"If it is the startup task: Stop-ScheduledTask {STARTUP_TASK_NAME}"
            )
            sys.exit(0)

        logger.info("Starting poller")
        setup_database()
        reset_active_windows()
        # Set while tracking runs; the tray's Pause clears it.
        tracking = threading.Event()
        tracking.set()
        if args.tray:
            # Imported here so that without --tray, pystray and Pillow are not needed.
            from poller.tray import PollerTrayIcon

            # The poll loop keeps the main thread: only there do its exceptions and
            # Ctrl+C reach the except/finally below. The icon gets a thread of its own.
            tray = PollerTrayIcon(tracking)
            tray.start()
        poll_and_register_windows(tracking)
    except Exception:
        logger.exception("Poller crashed")
        raise
    finally:
        # Covers a normal exit, a refused start, a crash and Ctrl+C. Not a kill
        # (Stop-ScheduledTask, Task Manager): the process gets no chance to run
        # code, and its tray icon lingers until the mouse hovers over it.
        if tray is not None:
            tray.stop()
        logger.info("Exiting")
