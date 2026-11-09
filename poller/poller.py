import time
import sqlite3
import os
import logging
import threading
from database.config import database_path
from database.migrations import migrate
from poller.session_handler import GameSessionRegistry
from poller.win_api import RichProcess, get_foreground_pids, get_seconds_since_input
from poller.config import POLLING_INTERVAL_SECONDS

logger = logging.getLogger(__name__)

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

        # One transaction per poll: every session write below commits together.
        with sessions.poll():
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


def prepare_database():
    """Bring the DB's schema up to date, and clear what a previous run left live."""
    setup_database()
    reset_active_windows()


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
