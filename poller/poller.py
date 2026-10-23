import time
import sqlite3
import os
import sys
import logging
from logging.handlers import RotatingFileHandler
from database.config import DATABASE_FULLY_QUALIFIED_NAME
from poller.session_handler import GameSessionRegistry
from poller.win_api import (
    RichProcess,
    acquire_single_instance_lock,
    get_foreground_pids,
)
from poller.config import POLLING_INTERVAL_SECONDS

logger = logging.getLogger(__name__)

LOG_FILE = os.path.join(os.path.dirname(os.path.dirname(__file__)), "logs", "poller.log")
STARTUP_TASK_NAME = "GameTrackerPoller"  # Must match scripts/install_startup.ps1


def poll_and_register_windows():
    """
    Main poller loop. Read all open windows at each poll,
    and translate window data to session data, writing or updating database rows.
    """

    sessions = GameSessionRegistry(get_database_connection())
    while True:

        foreground_pids = get_foreground_pids()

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
                last_input_at_unix=time.time(),  # To change once we use the real API value.
            )

        for name in to_register:
            sessions.register_session(name=name)

        for name in to_remove:
            # If it's to remove, it doesn't exists from the PIDs
            # We're not really updating anything except the session end then.
            # we could make a function specific for that instead of a boolean.
            sessions.update_session(
                name=name,
                is_foreground=False,
                last_input_at_unix=time.time(),  # To change once we use the real API value.
            )
            sessions.remove_session(name=name)

        logger.debug(sessions)

        time.sleep(POLLING_INTERVAL_SECONDS)


def get_database_connection():
    return sqlite3.connect(DATABASE_FULLY_QUALIFIED_NAME)


def setup_database():
    # Install to change in production

    if os.path.exists(DATABASE_FULLY_QUALIFIED_NAME):
        logger.info("Database already exists, skipping setup")
        return

    logger.info("Setting up database")
    with get_database_connection() as con:
        cur = con.cursor()
        cur.execute("""
        CREATE TABLE IF NOT EXISTS game_session (
            name TEXT NOT NULL,
            started_at TEXT NOT NULL,
            last_updated_at TEXT NOT NULL,
            activity_duration_seconds REAL NOT NULL,
            is_active_window BOOL NOT NULL 
                CHECK (
                    typeof(is_active_window) = 'integer'
                    AND is_active_window IN (0, 1)
                ),
            idle_duration_seconds REAL NOT NULL,

            PRIMARY KEY (name, started_at)
        );
        """)


def setup_logging():
    """
    The startup task runs the poller under pythonw.exe, where sys.stdout and
    sys.stderr are None: print() and logging's fallback handler silently drop
    everything, tracebacks included. The log file is the only output that survives.
    """
    os.makedirs(os.path.dirname(LOG_FILE), exist_ok=True)
    file_handler = RotatingFileHandler(
        LOG_FILE, maxBytes=1_000_000, backupCount=3, encoding="utf-8"
    )
    file_handler.setLevel(logging.INFO)
    handlers: list[logging.Handler] = [file_handler]

    # From a terminal, keep the per-poll debug output that used to be printed.
    if sys.stderr is not None:
        console_handler = logging.StreamHandler()
        console_handler.setLevel(logging.DEBUG)
        handlers.append(console_handler)

    logging.basicConfig(
        level=logging.DEBUG,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=handlers,
    )


if __name__ == "__main__":

    setup_logging()

    # Keep a reference: the mutex is released when the handle is garbage collected.
    lock = acquire_single_instance_lock()
    if lock is None:
        logger.warning(
            "Another poller is already running in this session, exiting. "
            f"If it is the startup task: Stop-ScheduledTask {STARTUP_TASK_NAME}"
        )
        sys.exit(0)

    try:
        setup_database()
        poll_and_register_windows()
    except Exception:
        logger.exception("Poller crashed")
        raise
